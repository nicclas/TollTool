#!/usr/bin/env python3
"""Wardrop User Equilibrium (UE) solver using Frank-Wolfe with Armijo inexact line search.

Uses per-link BPR travel-time functions:
    t_a(x_a) = t0_a * (1 + a_a * (x_a / (c_a * cap_a))^b_a)

Supports optional constant intersection turn delays & turn prohibitions loaded
from `turns.csv` (Visum `TURNTCUR_TURNVDFUNCTION` with `Constant` turn VDF):
    t_turn(tau) = t0_tau

Connectors are modeled as fixed-travel-time (t0_prt_min) access/egress arcs so
shortest paths never shortcut through intermediate zone centroids.
"""

from __future__ import annotations

import csv
import hashlib
import json
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterator

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra

# In-memory cache of untolled baseline (c_car_base, c_alt, alt_source, alt_label)
_ELASTIC_BASELINE_CACHE: dict[str, dict[str, Any]] = {}


CAR_TO_TRUCK_MATRIX: dict[str, str] = {
    "TotBil": "Lastbilsmatris",
    "TotBil_FM": "Lastbilsmatris_FM",
    "TotBil_EM": "Lastbilsmatris_EM",
    "TotBil_LT": "Lastbilsmatris_LT",
}


def get_paired_truck_matrix(data_dir: Path, car_matrix_code: str) -> str | None:
    """Return the paired truck matrix code if available in data_dir/matrices_index.csv."""
    truck_code = CAR_TO_TRUCK_MATRIX.get(car_matrix_code)
    if not truck_code:
        return None
    idx_path = data_dir / "matrices_index.csv"
    if not idx_path.exists():
        return None
    rows = _read_csv_rows(idx_path)
    return truck_code if any(r["code"] == truck_code for r in rows) else None


@dataclass
class UENetworkData:
    n_nodes: int
    n_zones: int
    n_links: int
    n_conns: int
    n_turns: int
    use_turns: bool
    node_ids: list[int]
    zone_ids: list[int]
    link_indices: list[int]
    conn_directed_indices: list[int]
    # Road links (routable subset: car_allowed == 1 and cap > 0 and v0 > 0)
    routable_link_pos: np.ndarray        # indices into full link list (0..n_links-1)
    u_node: np.ndarray                   # 0-based road node index (from)
    v_node: np.ndarray                   # 0-based road node index (to)
    t0_link: np.ndarray                  # free-flow time (min)
    cap_eff_link: np.ndarray             # effective capacity = c_eff * cap_prt
    c_eff_link: np.ndarray               # effective per-link BPR c used in this run
    a_link: np.ndarray                   # per-link BPR a
    b_link: np.ndarray                   # per-link BPR b
    link_add_cost: np.ndarray            # constant additive link penalty (min: truck penalty + toll_min)
    toll_sek: np.ndarray                 # per-link toll p_a (SEK)
    toll_min: np.ndarray                 # generalized toll time (60 / VoT) * p_a (min)
    vot_sek_per_h: float                 # global Value of Time (SEK/h)
    n_tolled_links: int                  # count of routable links with toll_sek > 0
    bg_link_flow: np.ndarray             # fixed background PCU flow per routable link
    bg_oc_flow: np.ndarray               # fixed background PCU flow per origin connector
    bg_dc_flow: np.ndarray               # fixed background PCU flow per dest connector
    bg_turn_flow: np.ndarray             # fixed background PCU flow per routable turn
    n_penalized_links: int
    # Node-link CSR topology (used when use_turns == False)
    csr_indptr: np.ndarray
    csr_indices: np.ndarray
    csr_edge_idx: np.ndarray
    # Turn data & turn-expanded CSR topology (used when use_turns == True)
    turn_from_ridx: np.ndarray           # 0..n_routable-1
    turn_to_ridx: np.ndarray             # 0..n_routable-1
    turn_t0_min: np.ndarray              # constant turn delay (min)
    turn_full_pos: np.ndarray            # indices into full turns.csv list
    tgraph_indptr: np.ndarray            # CSR over N_states = n_routable + n_nodes
    tgraph_indices: np.ndarray
    tgraph_to_ridx: np.ndarray           # target routable link index for each CSR edge
    tgraph_turn_t0: np.ndarray           # 0.0 for entry edges, turn_t0_min for turn edges
    n_nonzero_turn_delays: int
    # Connectors (grouped by zone 0..n_zones-1)
    orig_conn_zone: np.ndarray
    orig_conn_node: np.ndarray
    orig_conn_t0: np.ndarray
    orig_conn_full_pos: np.ndarray
    dest_conn_zone: np.ndarray
    dest_conn_node: np.ndarray
    dest_conn_t0: np.ndarray
    dest_conn_full_pos: np.ndarray
    # Demand matrix (n_zones x n_zones, zeroed diagonal)
    demand: np.ndarray
    total_matrix_trips: float
    intrazonal_trips: float
    interzonal_trips: float
    matrix_id: int
    matrix_code: str
    matrix_name: str
    c_factor: float


def _read_csv_rows(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def _read_wide_matrix(path: Path) -> tuple[list[int], np.ndarray]:
    with path.open("r", encoding="utf-8", newline="") as f:
        raw = list(csv.reader(f))
    zone_ids = [int(x) for x in raw[0][1:]]
    arr = np.array([[float(x) for x in r[1:]] for r in raw[1:]], dtype=np.float64)
    return zone_ids, arr


def load_network_for_ue(
    data_dir: Path,
    matrix_code: str,
    c_factor: float = 1.0,
    prev_c_factor: float = 1.0,
    use_turns: bool = True,
    demand_scale: float = 1.0,
    use_truck_penalties: bool = False,
    overrides: dict[str, Any] | None = None,
    vot_sek_per_h: float = 120.0,
    apply_tolls: bool = True,
) -> UENetworkData:
    """Load network CSVs, optional turns.csv, and selected OD matrix into NumPy/CSR structures.

    Optional `overrides` applies per-session in-browser edits (links, connectors, matrix_cells)
    purely in memory without modifying any CSV files on disk.
    """
    if c_factor <= 0:
        raise ValueError("Capacity factor c must be > 0")
    if demand_scale <= 0:
        raise ValueError("Demand scale / PCU factor must be > 0")
    if vot_sek_per_h <= 0:
        raise ValueError("Value of Time (VoT) must be > 0")
    if prev_c_factor <= 0:
        prev_c_factor = 1.0

    ov = overrides or {}
    link_ov = ov.get("links") or {}
    conn_ov = ov.get("connectors") or {}
    mat_ov_map = ov.get("matrix_cells") or {}

    nodes_rows = _read_csv_rows(data_dir / "nodes.csv")
    zones_rows = _read_csv_rows(data_dir / "zones.csv")
    links_rows = _read_csv_rows(data_dir / "links.csv")
    conns_rows = _read_csv_rows(data_dir / "connectors.csv")
    mat_idx_rows = _read_csv_rows(data_dir / "matrices_index.csv")

    mat_meta = next((r for r in mat_idx_rows if r["code"] == matrix_code), None)
    if mat_meta is None:
        raise ValueError(f"Unknown matrix code: {matrix_code}")

    node_ids = [int(r["node_id"]) for r in nodes_rows]
    node_id_to_pos = {nid: i for i, nid in enumerate(node_ids)}
    zone_ids = [int(r["zone_id"]) for r in zones_rows]
    zone_id_to_pos = {zid: i for i, zid in enumerate(zone_ids)}

    n_nodes = len(node_ids)
    n_zones = len(zone_ids)
    n_links = len(links_rows)
    n_conns = len(conns_rows)

    link_indices = [int(r["link_index"]) for r in links_rows]
    conn_directed_indices = [int(r["directed_index"]) for r in conns_rows]

    # Collect routable car links
    routable_pos_list: list[int] = []
    u_list: list[int] = []
    v_list: list[int] = []
    t0_list: list[float] = []
    cap_list: list[float] = []
    c_eff_list: list[float] = []
    a_list: list[float] = []
    b_list: list[float] = []
    toll_sek_list: list[float] = []
    link_index_to_ridx: dict[int, int] = {}

    c_ratio = c_factor / prev_c_factor

    for pos, r in enumerate(links_rows):
        lidx_key = str(r["link_index"])
        ov_l = link_ov.get(lidx_key)
        car_allowed = int(r.get("car_allowed", "1"))
        cap = float(ov_l["cap_prt"]) if (ov_l and "cap_prt" in ov_l) else float(r["cap_prt"])
        v0 = float(ov_l["v0_prt_kmh"]) if (ov_l and "v0_prt_kmh" in ov_l) else float(r["v0_prt_kmh"])
        if car_allowed != 1 or cap <= 0.0 or v0 <= 0.0:
            continue
        u = node_id_to_pos.get(int(r["from_node_id"]))
        v = node_id_to_pos.get(int(r["to_node_id"]))
        if u is None or v is None or u == v:
            continue
        length_m = float(ov_l["length_m"]) if (ov_l and "length_m" in ov_l) else float(r["length_m"])
        if ov_l and ("length_m" in ov_l or "v0_prt_kmh" in ov_l):
            t0_min = (length_m / (v0 / 3.6)) / 60.0
        else:
            t0_min = float(r["t0_prt_min"])
            if t0_min <= 0.0:
                t0_min = (length_m / (v0 / 3.6)) / 60.0
        raw_c = float(ov_l["vdf_c"]) if (ov_l and "vdf_c" in ov_l) else float(r["vdf_c"])
        # If user explicitly edited this link's BPR c in their browser session, honor it directly
        # relative to the session's active c_ref (if provided), otherwise scale by c_ratio.
        if ov_l and "vdf_c" in ov_l:
            ov_base_c = float(ov_l.get("_base_c", prev_c_factor))
            c_eff = max(raw_c * (c_factor / max(ov_base_c, 1e-9)), 1e-9)
        else:
            c_eff = max(raw_c * c_ratio, 1e-9)
        a_val = max(float(ov_l["vdf_a"]) if (ov_l and "vdf_a" in ov_l) else float(r["vdf_a"]), 0.0)
        b_val = max(float(ov_l["vdf_b"]) if (ov_l and "vdf_b" in ov_l) else float(r["vdf_b"]), 0.0)
        if apply_tolls:
            raw_toll = ov_l["toll_sek"] if (ov_l and "toll_sek" in ov_l) else (r.get("toll_sek") or 0.0)
            toll_val = max(float(raw_toll), 0.0)
        else:
            toll_val = 0.0
        ridx = len(routable_pos_list)
        link_index_to_ridx[int(r["link_index"])] = ridx
        routable_pos_list.append(pos)
        u_list.append(u)
        v_list.append(v)
        t0_list.append(t0_min)
        cap_list.append(cap * c_eff)
        c_eff_list.append(c_eff)
        a_list.append(a_val)
        b_list.append(b_val)
        toll_sek_list.append(toll_val)

    routable_link_pos = np.array(routable_pos_list, dtype=np.int32)
    u_node = np.array(u_list, dtype=np.int32)
    v_node = np.array(v_list, dtype=np.int32)
    t0_link = np.array(t0_list, dtype=np.float64)
    cap_eff_link = np.array(cap_list, dtype=np.float64)
    c_eff_link = np.array(c_eff_list, dtype=np.float64)
    a_link = np.array(a_list, dtype=np.float64)
    b_link = np.array(b_list, dtype=np.float64)
    toll_sek = np.array(toll_sek_list, dtype=np.float64)
    toll_min = (60.0 / float(vot_sek_per_h)) * toll_sek
    n_tolled_links = int((toll_sek > 0.0).sum())
    n_routable = len(routable_link_pos)

    # Constant additive link cost (minutes): optional truck penalties + generalized car toll time (60/VoT)*p_a
    link_add_cost = toll_min.copy()
    n_penalized_links = 0
    pen_path = data_dir / "truck_link_penalties.csv"
    if use_truck_penalties and pen_path.exists():
        for r in _read_csv_rows(pen_path):
            ridx = link_index_to_ridx.get(int(r["link_index"]))
            if ridx is not None:
                pmin = max(float(r["penalty_min"]), 0.0)
                if pmin > 0.0:
                    link_add_cost[ridx] += pmin
                    n_penalized_links += 1

    # Node-link CSR topology (used when use_turns == False)
    pair_best: dict[tuple[int, int], int] = {}
    for eidx in range(n_routable):
        key = (int(u_node[eidx]), int(v_node[eidx]))
        prev = pair_best.get(key)
        if prev is None or t0_link[eidx] < t0_link[prev]:
            pair_best[key] = eidx

    adj_rows: list[list[tuple[int, int]]] = [[] for _ in range(n_nodes)]
    for (u, v), eidx in pair_best.items():
        adj_rows[u].append((v, eidx))
    for u in range(n_nodes):
        adj_rows[u].sort(key=lambda t: t[0])

    indptr = np.zeros(n_nodes + 1, dtype=np.int32)
    indices_list: list[int] = []
    edge_idx_list: list[int] = []
    for u in range(n_nodes):
        for v, eidx in adj_rows[u]:
            indices_list.append(v)
            edge_idx_list.append(eidx)
        indptr[u + 1] = len(indices_list)
    csr_indices = np.array(indices_list, dtype=np.int32)
    csr_edge_idx = np.array(edge_idx_list, dtype=np.int32)

    # Optional turns.csv & turn-expanded CSR topology
    turns_path = data_dir / "turns.csv"
    actual_use_turns = bool(use_turns and turns_path.exists())
    n_turns = 0
    tf_list: list[int] = []
    tt_list: list[int] = []
    tt0_list: list[float] = []
    tpos_list: list[int] = []
    n_nonzero_turn_delays = 0

    if actual_use_turns:
        turns_rows = _read_csv_rows(turns_path)
        n_turns = len(turns_rows)
        seen_turn_pair: set[tuple[int, int]] = set()
        for pos, r in enumerate(turns_rows):
            if int(r.get("car_allowed", "1")) != 1:
                continue
            fr = link_index_to_ridx.get(int(r["from_link_index"]))
            tr = link_index_to_ridx.get(int(r["to_link_index"]))
            if fr is None or tr is None:
                continue
            if (fr, tr) in seen_turn_pair:
                continue
            seen_turn_pair.add((fr, tr))
            t0_min = max(float(r["t0_prt_min"]), 0.0)
            if t0_min > 0.0:
                n_nonzero_turn_delays += 1
            tf_list.append(fr)
            tt_list.append(tr)
            tt0_list.append(t0_min)
            tpos_list.append(pos)

    turn_from_ridx = np.array(tf_list, dtype=np.int32)
    turn_to_ridx = np.array(tt_list, dtype=np.int32)
    turn_t0_min = np.array(tt0_list, dtype=np.float64)
    turn_full_pos = np.array(tpos_list, dtype=np.int32)

    # Build turn-expanded CSR graph over N_states = n_routable + n_nodes
    # States 0..n_routable-1: arrived at end of routable link ridx
    # States n_routable..n_routable+n_nodes-1: starting at road node u (from origin connector)
    if actual_use_turns:
        n_states = n_routable + n_nodes
        tadj: list[list[tuple[int, int, float]]] = [[] for _ in range(n_states)]
        # Entry edges: (n_routable + u_node[ridx]) -> ridx, turn_t0 = 0.0
        for ridx in range(n_routable):
            s_state = n_routable + int(u_node[ridx])
            tadj[s_state].append((ridx, ridx, 0.0))
        # Turn edges: fr -> tr, turn_t0 = turn_t0_min[ti]
        for ti in range(len(turn_from_ridx)):
            fr = int(turn_from_ridx[ti])
            tr = int(turn_to_ridx[ti])
            tadj[fr].append((tr, tr, float(turn_t0_min[ti])))
        for s in range(n_states):
            tadj[s].sort(key=lambda x: x[0])

        tgraph_indptr = np.zeros(n_states + 1, dtype=np.int32)
        tg_idx_l: list[int] = []
        tg_ridx_l: list[int] = []
        tg_t0_l: list[float] = []
        for s in range(n_states):
            for dst, ridx, tt0 in tadj[s]:
                tg_idx_l.append(dst)
                tg_ridx_l.append(ridx)
                tg_t0_l.append(tt0)
            tgraph_indptr[s + 1] = len(tg_idx_l)
        tgraph_indices = np.array(tg_idx_l, dtype=np.int32)
        tgraph_to_ridx = np.array(tg_ridx_l, dtype=np.int32)
        tgraph_turn_t0 = np.array(tg_t0_l, dtype=np.float64)
    else:
        tgraph_indptr = np.zeros(1, dtype=np.int32)
        tgraph_indices = np.zeros(0, dtype=np.int32)
        tgraph_to_ridx = np.zeros(0, dtype=np.int32)
        tgraph_turn_t0 = np.zeros(0, dtype=np.float64)

    # Connectors (car_allowed == 1)
    oc_z, oc_n, oc_t0, oc_pos = [], [], [], []
    dc_z, dc_n, dc_t0, dc_pos = [], [], [], []
    for pos, r in enumerate(conns_rows):
        if int(r.get("car_allowed", "1")) != 1:
            continue
        z = zone_id_to_pos.get(int(r["zone_id"]))
        n = node_id_to_pos.get(int(r["node_id"]))
        if z is None or n is None:
            continue
        ov_c = conn_ov.get(str(r["directed_index"]))
        if ov_c and "t0_prt_sec" in ov_c:
            t0_min = max(float(ov_c["t0_prt_sec"]) / 60.0, 0.0)
        else:
            t0_min = max(float(r["t0_prt_min"]), 0.0)
        d = r["direction"].strip().lower()
        if d == "origin":
            oc_z.append(z)
            oc_n.append(n)
            oc_t0.append(t0_min)
            oc_pos.append(pos)
        elif d == "destination":
            dc_z.append(z)
            dc_n.append(n)
            dc_t0.append(t0_min)
            dc_pos.append(pos)

    # Demand matrix aligned to zone_ids order
    mat_zids, mat_raw = _read_wide_matrix(data_dir / mat_meta["wide_csv"])
    if mat_zids == zone_ids:
        demand_full = np.maximum(mat_raw, 0.0)
    else:
        demand_full = np.zeros((n_zones, n_zones), dtype=np.float64)
        mat_pos = {zid: i for i, zid in enumerate(mat_zids)}
        for i, oz in enumerate(zone_ids):
            mi = mat_pos.get(oz)
            if mi is None:
                continue
            for j, dz in enumerate(zone_ids):
                mj = mat_pos.get(dz)
                if mj is not None:
                    demand_full[i, j] = max(mat_raw[mi, mj], 0.0)

    # Apply any per-session matrix cell overrides for this matrix_code
    for cell in mat_ov_map.get(matrix_code, []):
        oi = zone_id_to_pos.get(int(cell["origin_zone_id"]))
        di = zone_id_to_pos.get(int(cell["destination_zone_id"]))
        if oi is not None and di is not None:
            demand_full[oi, di] = max(float(cell["value"]), 0.0)

    demand_full = demand_full * float(demand_scale)
    total_matrix_trips = float(demand_full.sum())
    intrazonal_trips = float(np.trace(demand_full))
    demand = demand_full.copy()
    np.fill_diagonal(demand, 0.0)
    interzonal_trips = float(demand.sum())

    return UENetworkData(
        n_nodes=n_nodes,
        n_zones=n_zones,
        n_links=n_links,
        n_conns=n_conns,
        n_turns=n_turns,
        use_turns=actual_use_turns,
        node_ids=node_ids,
        zone_ids=zone_ids,
        link_indices=link_indices,
        conn_directed_indices=conn_directed_indices,
        routable_link_pos=routable_link_pos,
        u_node=u_node,
        v_node=v_node,
        t0_link=t0_link,
        cap_eff_link=cap_eff_link,
        c_eff_link=c_eff_link,
        a_link=a_link,
        b_link=b_link,
        link_add_cost=link_add_cost,
        toll_sek=toll_sek,
        toll_min=toll_min,
        vot_sek_per_h=float(vot_sek_per_h),
        n_tolled_links=n_tolled_links,
        bg_link_flow=np.zeros(n_routable, dtype=np.float64),
        bg_oc_flow=np.zeros(len(oc_t0), dtype=np.float64),
        bg_dc_flow=np.zeros(len(dc_t0), dtype=np.float64),
        bg_turn_flow=np.zeros(len(turn_t0_min), dtype=np.float64),
        n_penalized_links=n_penalized_links,
        csr_indptr=indptr,
        csr_indices=csr_indices,
        csr_edge_idx=csr_edge_idx,
        turn_from_ridx=turn_from_ridx,
        turn_to_ridx=turn_to_ridx,
        turn_t0_min=turn_t0_min,
        turn_full_pos=turn_full_pos,
        tgraph_indptr=tgraph_indptr,
        tgraph_indices=tgraph_indices,
        tgraph_to_ridx=tgraph_to_ridx,
        tgraph_turn_t0=tgraph_turn_t0,
        n_nonzero_turn_delays=n_nonzero_turn_delays,
        orig_conn_zone=np.array(oc_z, dtype=np.int32),
        orig_conn_node=np.array(oc_n, dtype=np.int32),
        orig_conn_t0=np.array(oc_t0, dtype=np.float64),
        orig_conn_full_pos=np.array(oc_pos, dtype=np.int32),
        dest_conn_zone=np.array(dc_z, dtype=np.int32),
        dest_conn_node=np.array(dc_n, dtype=np.int32),
        dest_conn_t0=np.array(dc_t0, dtype=np.float64),
        dest_conn_full_pos=np.array(dc_pos, dtype=np.int32),
        demand=demand,
        total_matrix_trips=total_matrix_trips,
        intrazonal_trips=intrazonal_trips,
        interzonal_trips=interzonal_trips,
        matrix_id=int(mat_meta["matrix_id"]),
        matrix_code=mat_meta["code"],
        matrix_name=mat_meta["name"],
        c_factor=c_factor,
    )


def _bpr_travel_time(net: UENetworkData, x_link: np.ndarray) -> np.ndarray:
    """Compute per-link BPR travel time t_a(bg_a + x_a) + add_cost_a in minutes."""
    ratio = (net.bg_link_flow + x_link) / net.cap_eff_link
    return net.t0_link * (1.0 + net.a_link * np.power(ratio, net.b_link)) + net.link_add_cost


def _beckmann_objective(
    net: UENetworkData,
    x_link: np.ndarray,
    x_oc: np.ndarray,
    x_dc: np.ndarray,
    x_turn: np.ndarray,
) -> float:
    """Exact Beckmann UE objective with fixed background flow b_a and additive link penalty p_a:
        Z(x) = sum integral_0^{x_a} t_a(b_a + w) dw + sum t0_e * x_e + sum t0_tau * x_tau.
    """
    bp1 = net.b_link + 1.0
    r_tot = (net.bg_link_flow + x_link) / net.cap_eff_link
    r_bg = net.bg_link_flow / net.cap_eff_link
    cong_int = (
        net.t0_link
        * net.a_link
        * (net.cap_eff_link / bp1)
        * (np.power(r_tot, bp1) - np.power(r_bg, bp1))
    )
    link_int = (net.t0_link + net.link_add_cost) * x_link + cong_int
    conn_int = float(np.dot(net.orig_conn_t0, x_oc) + np.dot(net.dest_conn_t0, x_dc))
    turn_int = float(np.dot(net.turn_t0_min, x_turn)) if net.use_turns else 0.0
    return float(link_int.sum()) + conn_int + turn_int


def _build_aon_helpers(net: UENetworkData) -> dict[str, Any]:
    """Precompute lookup tables for fast All-or-Nothing assignment without through-zone paths."""
    n_nodes = net.n_nodes
    n_zones = net.n_zones
    n_routable = len(net.t0_link)

    edge_lookup: dict[tuple[int, int], int] = {}
    for u in range(n_nodes):
        s, e = int(net.csr_indptr[u]), int(net.csr_indptr[u + 1])
        for slot in range(s, e):
            edge_lookup[(u, int(net.csr_indices[slot]))] = int(net.csr_edge_idx[slot])

    turn_lookup: dict[tuple[int, int], int] = {}
    in_links_by_node: list[list[int]] = [[] for _ in range(n_nodes)]
    if net.use_turns:
        for ti in range(len(net.turn_from_ridx)):
            turn_lookup[(int(net.turn_from_ridx[ti]), int(net.turn_to_ridx[ti]))] = ti
        for ridx in range(n_routable):
            in_links_by_node[int(net.v_node[ridx])].append(ridx)

    orig_by_zone: list[list[tuple[int, int, float]]] = [[] for _ in range(n_zones)]
    for ci in range(len(net.orig_conn_zone)):
        z = int(net.orig_conn_zone[ci])
        orig_by_zone[z].append((ci, int(net.orig_conn_node[ci]), float(net.orig_conn_t0[ci])))

    dest_by_zone: list[list[tuple[int, int, float]]] = [[] for _ in range(n_zones)]
    for ci in range(len(net.dest_conn_zone)):
        z = int(net.dest_conn_zone[ci])
        dest_by_zone[z].append((ci, int(net.dest_conn_node[ci]), float(net.dest_conn_t0[ci])))

    active_origins = [z for z in range(n_zones) if float(net.demand[z].sum()) > 0.0]
    needed_start_nodes = sorted({n for z in active_origins for (_, n, _) in orig_by_zone[z]})
    start_node_to_row = {n: i for i, n in enumerate(needed_start_nodes)}

    origin_dests: dict[int, tuple[np.ndarray, np.ndarray]] = {}
    for z in active_origins:
        dz = np.nonzero(net.demand[z] > 0.0)[0]
        origin_dests[z] = (dz, net.demand[z, dz])

    return {
        "edge_lookup": edge_lookup,
        "turn_lookup": turn_lookup,
        "in_links_by_node": in_links_by_node,
        "orig_by_zone": orig_by_zone,
        "dest_by_zone": dest_by_zone,
        "active_origins": active_origins,
        "needed_start_nodes": np.array(needed_start_nodes, dtype=np.int32),
        "needed_start_states": np.array([n_routable + n for n in needed_start_nodes], dtype=np.int32),
        "start_node_to_row": start_node_to_row,
        "origin_dests": origin_dests,
    }


def _all_or_nothing_turns(
    net: UENetworkData,
    t_link: np.ndarray,
    helpers: dict[str, Any],
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, float]:
    """AON assignment on the link-to-link turn-expanded graph with constant turn delays."""
    n_routable = len(net.t0_link)
    n_states = n_routable + net.n_nodes
    y_link = np.zeros(n_routable, dtype=np.float64)
    y_oc = np.zeros(len(net.orig_conn_t0), dtype=np.float64)
    y_dc = np.zeros(len(net.dest_conn_t0), dtype=np.float64)
    y_turn = np.zeros(len(net.turn_t0_min), dtype=np.float64)

    needed_states = helpers["needed_start_states"]
    if len(needed_states) == 0:
        return y_link, y_oc, y_dc, y_turn, net.interzonal_trips

    # Vectorized edge-weight update: link BPR time + constant turn delay
    tg_data = t_link[net.tgraph_to_ridx] + net.tgraph_turn_t0
    graph = csr_matrix(
        (tg_data, net.tgraph_indices, net.tgraph_indptr),
        shape=(n_states, n_states),
    )
    dist_mat, pred_mat = dijkstra(
        graph,
        directed=True,
        indices=needed_states,
        return_predecessors=True,
    )

    turn_lookup = helpers["turn_lookup"]
    in_links_by_node = helpers["in_links_by_node"]
    orig_by_zone = helpers["orig_by_zone"]
    dest_by_zone = helpers["dest_by_zone"]
    start_node_to_row = helpers["start_node_to_row"]
    origin_dests = helpers["origin_dests"]

    unreachable_trips = 0.0

    for oz in helpers["active_origins"]:
        o_conns = orig_by_zone[oz]
        dest_zones, dest_flows = origin_dests[oz]
        if not o_conns:
            unreachable_trips += float(dest_flows.sum())
            continue

        # Accumulate flows by (s_node -> terminal_link_state) to backtrack each tree path once
        per_start_acc: dict[int, dict[int, float]] = {}

        for k in range(len(dest_zones)):
            dz = int(dest_zones[k])
            vol = float(dest_flows[k])
            d_conns = dest_by_zone[dz]
            if not d_conns:
                unreachable_trips += vol
                continue

            best_cost = np.inf
            best_oc_idx = -1
            best_s_node = -1
            best_dc_idx = -1
            best_end_state = -1  # -1 means zero-link (s_node == e_node)

            for oc_idx, s_node, oc_t in o_conns:
                d_row = dist_mat[start_node_to_row[s_node]]
                for dc_idx, e_node, dc_t in d_conns:
                    if s_node == e_node:
                        c0 = oc_t + dc_t
                        if c0 < best_cost:
                            best_cost = c0
                            best_oc_idx = oc_idx
                            best_s_node = s_node
                            best_dc_idx = dc_idx
                            best_end_state = -1
                    for il in in_links_by_node[e_node]:
                        c = oc_t + d_row[il] + dc_t
                        if c < best_cost:
                            best_cost = c
                            best_oc_idx = oc_idx
                            best_s_node = s_node
                            best_dc_idx = dc_idx
                            best_end_state = il

            if not np.isfinite(best_cost):
                unreachable_trips += vol
                continue

            y_oc[best_oc_idx] += vol
            y_dc[best_dc_idx] += vol
            if best_end_state >= 0:
                acc = per_start_acc.setdefault(best_s_node, {})
                acc[best_end_state] = acc.get(best_end_state, 0.0) + vol

        for s_node, acc in per_start_acc.items():
            start_state = n_routable + s_node
            p_row = pred_mat[start_node_to_row[s_node]]
            for end_link_state, vol in acc.items():
                cur = end_link_state
                while cur != start_state:
                    y_link[cur] += vol
                    prev = int(p_row[cur])
                    if prev < 0:
                        break
                    if prev < n_routable:
                        y_turn[turn_lookup[(prev, cur)]] += vol
                    cur = prev

    return y_link, y_oc, y_dc, y_turn, unreachable_trips


def _all_or_nothing_nodes(
    net: UENetworkData,
    t_link: np.ndarray,
    helpers: dict[str, Any],
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, float]:
    """AON assignment on the standard node-link graph (no turn delays)."""
    n_nodes = net.n_nodes
    n_routable = len(net.t0_link)
    y_link = np.zeros(n_routable, dtype=np.float64)
    y_oc = np.zeros(len(net.orig_conn_t0), dtype=np.float64)
    y_dc = np.zeros(len(net.dest_conn_t0), dtype=np.float64)
    y_turn = np.zeros(len(net.turn_t0_min), dtype=np.float64)

    csr_data = t_link[net.csr_edge_idx]
    graph = csr_matrix(
        (csr_data, net.csr_indices, net.csr_indptr),
        shape=(n_nodes, n_nodes),
    )
    needed_starts = helpers["needed_start_nodes"]
    if len(needed_starts) == 0:
        return y_link, y_oc, y_dc, y_turn, net.interzonal_trips

    dist_mat, pred_mat = dijkstra(
        graph,
        directed=True,
        indices=needed_starts,
        return_predecessors=True,
    )

    edge_lookup = helpers["edge_lookup"]
    orig_by_zone = helpers["orig_by_zone"]
    dest_by_zone = helpers["dest_by_zone"]
    start_node_to_row = helpers["start_node_to_row"]
    origin_dests = helpers["origin_dests"]

    unreachable_trips = 0.0

    for oz in helpers["active_origins"]:
        o_conns = orig_by_zone[oz]
        dest_zones, dest_flows = origin_dests[oz]
        if not o_conns:
            unreachable_trips += float(dest_flows.sum())
            continue

        per_start_acc: dict[int, dict[int, float]] = {}
        for k in range(len(dest_zones)):
            dz = int(dest_zones[k])
            vol = float(dest_flows[k])
            d_conns = dest_by_zone[dz]
            if not d_conns:
                unreachable_trips += vol
                continue
            best_cost = np.inf
            best_oc_idx = -1
            best_s_node = -1
            best_dc_idx = -1
            best_end_node = -1
            for oc_idx, s_node, oc_t in o_conns:
                d_row = dist_mat[start_node_to_row[s_node]]
                for dc_idx, e_node, dc_t in d_conns:
                    c = oc_t + d_row[e_node] + dc_t
                    if c < best_cost:
                        best_cost = c
                        best_oc_idx = oc_idx
                        best_s_node = s_node
                        best_dc_idx = dc_idx
                        best_end_node = e_node
            if not np.isfinite(best_cost):
                unreachable_trips += vol
                continue
            y_oc[best_oc_idx] += vol
            y_dc[best_dc_idx] += vol
            acc = per_start_acc.setdefault(best_s_node, {})
            acc[best_end_node] = acc.get(best_end_node, 0.0) + vol

        for s_node, acc in per_start_acc.items():
            p_row = pred_mat[start_node_to_row[s_node]]
            for end_node, vol in acc.items():
                cur = end_node
                while cur != s_node:
                    prev = int(p_row[cur])
                    if prev < 0:
                        break
                    y_link[edge_lookup[(prev, cur)]] += vol
                    cur = prev

    return y_link, y_oc, y_dc, y_turn, unreachable_trips


def _all_or_nothing(
    net: UENetworkData,
    t_link: np.ndarray,
    helpers: dict[str, Any],
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, float]:
    if net.use_turns:
        return _all_or_nothing_turns(net, t_link, helpers)
    return _all_or_nothing_nodes(net, t_link, helpers)


def compute_od_skims(
    net: UENetworkData,
    t_link: np.ndarray,
    active_origins: list[int] | None = None,
) -> np.ndarray:
    """Compute shortest-path OD travel-time skim matrix (minutes, n_zones x n_zones).

    Respects connector access/egress times (without allowing through-zone shortcuts)
    and optional turn delays/prohibitions identically to `_all_or_nothing`.
    Diagonal entries are 0.0; unreachable OD pairs are np.inf.
    """
    n_zones = net.n_zones
    n_nodes = net.n_nodes
    n_routable = len(net.t0_link)

    orig_by_zone: list[list[tuple[int, float]]] = [[] for _ in range(n_zones)]
    for ci in range(len(net.orig_conn_zone)):
        orig_by_zone[int(net.orig_conn_zone[ci])].append(
            (int(net.orig_conn_node[ci]), float(net.orig_conn_t0[ci]))
        )

    dest_by_zone: list[list[tuple[int, float]]] = [[] for _ in range(n_zones)]
    for ci in range(len(net.dest_conn_zone)):
        dest_by_zone[int(net.dest_conn_zone[ci])].append(
            (int(net.dest_conn_node[ci]), float(net.dest_conn_t0[ci]))
        )

    # Pre-pack destination connector arrays for vectorized OD extraction
    dc_zone = net.dest_conn_zone
    dc_node = net.dest_conn_node
    dc_t0 = net.dest_conn_t0

    origins = active_origins if active_origins is not None else [z for z in range(n_zones) if orig_by_zone[z]]
    start_nodes = sorted({n for oz in origins for n, _ in orig_by_zone[oz]})
    skim = np.full((n_zones, n_zones), np.inf, dtype=np.float64)
    np.fill_diagonal(skim, 0.0)
    if not start_nodes:
        return skim

    start_node_to_row = {n: r for r, n in enumerate(start_nodes)}

    if net.use_turns:
        n_states = n_routable + n_nodes
        edge_weights = t_link[net.tgraph_to_ridx] + net.tgraph_turn_t0
        graph = csr_matrix(
            (edge_weights, net.tgraph_indices, net.tgraph_indptr),
            shape=(n_states, n_states),
        )
        start_states = np.array([n_routable + n for n in start_nodes], dtype=np.int32)
        dist_mat = dijkstra(graph, directed=True, indices=start_states, return_predecessors=False)

        # Collapse state distances (0..n_routable-1) to arrival-node distances per start_node
        node_dist_by_row = np.full((len(start_nodes), n_nodes), np.inf, dtype=np.float64)
        v_node = net.v_node
        for r, s_node in enumerate(start_nodes):
            nd = node_dist_by_row[r]
            np.minimum.at(nd, v_node, dist_mat[r, :n_routable])
            nd[s_node] = 0.0
    else:
        edge_weights = t_link[net.csr_edge_idx]
        graph = csr_matrix(
            (edge_weights, net.csr_indices, net.csr_indptr),
            shape=(n_nodes, n_nodes),
        )
        node_dist_by_row = dijkstra(
            graph,
            directed=True,
            indices=np.array(start_nodes, dtype=np.int32),
            return_predecessors=False,
        )

    # Combine origin connectors + road network + destination connectors cleanly in NumPy
    for oz in origins:
        o_conns = orig_by_zone[oz]
        if not o_conns:
            continue
        best_o_to_node = np.full(n_nodes, np.inf, dtype=np.float64)
        for s_node, oc_t in o_conns:
            cand = node_dist_by_row[start_node_to_row[s_node]] + oc_t
            np.minimum(best_o_to_node, cand, out=best_o_to_node)
        row_out = np.full(n_zones, np.inf, dtype=np.float64)
        if len(dc_zone) > 0:
            dc_costs = best_o_to_node[dc_node] + dc_t0
            np.minimum.at(row_out, dc_zone, dc_costs)
        row_out[oz] = 0.0
        skim[oz] = row_out

    return skim


def _align_matrix_to_zones(
    mat_zids: list[int],
    mat_raw: np.ndarray,
    zone_ids: list[int],
) -> np.ndarray:
    if mat_zids == zone_ids:
        return mat_raw.astype(np.float64, copy=True)
    n = len(zone_ids)
    out = np.full((n, n), np.inf, dtype=np.float64)
    pos = {zid: i for i, zid in enumerate(mat_zids)}
    for i, oz in enumerate(zone_ids):
        mi = pos.get(oz)
        if mi is None:
            continue
        for j, dz in enumerate(zone_ids):
            mj = pos.get(dz)
            if mj is not None:
                out[i, j] = float(mat_raw[mi, mj])
    return out


def load_alt_mode_time_matrix(
    data_dir: Path,
    zone_ids: list[int],
    c_car_base: np.ndarray | None = None,
) -> tuple[np.ndarray, str, str]:
    """Build fixed alternative-mode generalized travel time matrix c_alt (minutes).

    Priority:
      1. Real multimodal CSV skims: min(TT_Cykel, IVT + OWT + TWT + WKT + ACT + EGT)
         with 2.0 * c_car_base fallback only for unreachable cells (>= 1e5 or <= 0).
      2. 2014 CE2Nrk PuTtimes CSV skim (if present).
      3. Fallback 2.0 * c_car_base.
    """
    idx_rows = _read_csv_rows(data_dir / "matrices_index.csv")
    by_code = {r["code"]: r for r in idx_rows}
    n = len(zone_ids)

    def _load_valid(code: str) -> np.ndarray | None:
        meta = by_code.get(code)
        if not meta:
            return None
        path = data_dir / meta["wide_csv"]
        if not path.exists():
            return None
        mz, mr = _read_wide_matrix(path)
        arr = _align_matrix_to_zones(mz, mr, zone_ids)
        return arr

    has_bike = "TT_Cykel" in by_code
    has_put = "IVT" in by_code

    if has_bike or has_put:
        bike_clean = np.full((n, n), np.inf, dtype=np.float64)
        if has_bike:
            b_raw = _load_valid("TT_Cykel")
            if b_raw is not None:
                bike_clean = np.where((b_raw > 0.0) & (b_raw < 1e5), b_raw, np.inf)

        put_tot = np.full((n, n), np.inf, dtype=np.float64)
        if has_put:
            ivt = _load_valid("IVT")
            if ivt is not None:
                put_ok = (ivt > 0.0) & (ivt < 1e5)
                acc = np.where(put_ok, ivt, 0.0)
                for comp in ("OWT", "TWT", "WKT", "ACT", "EGT"):
                    c_arr = _load_valid(comp)
                    if c_arr is not None:
                        acc += np.where(put_ok & (c_arr > 0.0) & (c_arr < 1e5), c_arr, 0.0)
                put_tot = np.where(put_ok, acc, np.inf)

        c_alt = np.minimum(bike_clean, put_tot)
        if c_car_base is not None:
            c_alt = np.where(np.isfinite(c_alt), c_alt, 2.0 * c_car_base)
        np.fill_diagonal(c_alt, 0.0)
        return (
            c_alt,
            "multimodal_bike_put",
            "min(Bike [TT_Cykel], PuT [IVT+OWT+TWT+WKT+ACT+EGT])",
        )

    if "PuTtimes" in by_code:
        p_raw = _load_valid("PuTtimes")
        if p_raw is not None:
            c_alt = np.where((p_raw > 0.0) & (p_raw < 1e5), p_raw, np.inf)
            if c_car_base is not None:
                c_alt = np.where(np.isfinite(c_alt), c_alt, 2.0 * c_car_base)
            np.fill_diagonal(c_alt, 0.0)
            return c_alt, "put_times_csv", "PuTtimes (from CSV)"

    if c_car_base is not None:
        c_alt = 2.0 * c_car_base
        np.fill_diagonal(c_alt, 0.0)
        return c_alt, "car_2x_fallback", "2.0 × untolled base car time"

    return np.full((n, n), np.inf, dtype=np.float64), "none", "Unavailable"


def _strip_toll_overrides(overrides: dict[str, Any] | None) -> dict[str, Any]:
    """Return a copy of session overrides with `toll_sek` stripped so untolled baselines stay toll-invariant."""
    if not overrides:
        return {}
    clean_links: dict[str, Any] = {}
    for k, v in (overrides.get("links") or {}).items():
        if isinstance(v, dict):
            sub = {fk: fv for fk, fv in v.items() if fk != "toll_sek"}
            if sub:
                clean_links[str(k)] = sub
    out: dict[str, Any] = {}
    if clean_links:
        out["links"] = clean_links
    if overrides.get("connectors"):
        out["connectors"] = overrides["connectors"]
    if overrides.get("matrix_cells"):
        out["matrix_cells"] = overrides["matrix_cells"]
    return out


def _stream_or_get_elastic_baseline(
    data_dir: Path,
    matrix_code: str,
    c_factor: float,
    prev_c_factor: float,
    use_turns: bool,
    include_trucks: bool,
    truck_pcu: float,
    overrides: dict[str, Any] | None,
) -> Iterator[dict[str, Any]]:
    """Yield live baseline progress events if uncached, ending with `_baseline_ready`."""
    t0_b = time.perf_counter()
    clean_ov = _strip_toll_overrides(overrides)
    ov_hash = hashlib.sha256(json.dumps(clean_ov, sort_keys=True).encode("utf-8")).hexdigest()[:16]
    cache_key = f"{data_dir}|{matrix_code}|{c_factor:.6f}|{use_turns}|{include_trucks}|{truck_pcu:.4f}|{ov_hash}"
    cached = _ELASTIC_BASELINE_CACHE.get(cache_key)
    if cached is not None:
        yield {"type": "_baseline_ready", "baseline": cached, "from_cache": True, "elapsed_s": 0.0}
        return

    # Solve untolled baseline equilibrium (p_a = 0 everywhere) to obtain c_car_0
    base_net = load_network_for_ue(
        data_dir,
        matrix_code=matrix_code,
        c_factor=c_factor,
        prev_c_factor=prev_c_factor,
        use_turns=use_turns,
        overrides=clean_ov,
        vot_sek_per_h=120.0,
        apply_tolls=False,
    )
    truck_code = get_paired_truck_matrix(data_dir, matrix_code) if include_trucks else None
    if truck_code is not None:
        tr_net = load_network_for_ue(
            data_dir,
            matrix_code=truck_code,
            c_factor=c_factor,
            prev_c_factor=prev_c_factor,
            use_turns=use_turns,
            demand_scale=truck_pcu,
            use_truck_penalties=True,
            overrides=clean_ov,
            vot_sek_per_h=120.0,
            apply_tolls=False,
        )
        tr_done = next(
            ev for ev in run_frank_wolfe_ue(tr_net, max_iter=60, rel_tol=1e-4) if ev["type"] == "done"
        )
        tr_res = tr_done["result"]
        base_net.bg_link_flow = np.array(tr_res["link_vol"], dtype=np.float64)[base_net.routable_link_pos]
        full_tr_conn = np.array(tr_res["conn_vol"], dtype=np.float64)
        base_net.bg_oc_flow = full_tr_conn[base_net.orig_conn_full_pos]
        base_net.bg_dc_flow = full_tr_conn[base_net.dest_conn_full_pos]
        if base_net.use_turns and tr_res.get("turn_vol") is not None:
            base_net.bg_turn_flow = np.array(tr_res["turn_vol"], dtype=np.float64)[base_net.turn_full_pos]

    base_done = None
    for bev in run_frank_wolfe_ue(base_net, max_iter=100, rel_tol=1e-4):
        if bev["type"] == "iter":
            yield {
                "type": "elastic_baseline_iter",
                "iter": bev["iter"],
                "rel_err": bev["rel_err"],
                "elapsed_s": round(time.perf_counter() - t0_b, 3),
            }
        elif bev["type"] == "done":
            base_done = bev
    assert base_done is not None
    base_res = base_done["result"]
    full_tcur = np.array([v if v is not None else 0.0 for v in base_res["link_tcur"]], dtype=np.float64)
    t_link_base = full_tcur[base_net.routable_link_pos]

    active_origins = [oz for oz in range(base_net.n_zones) if float(base_net.demand[oz].sum()) > 0.0]
    c_car_base = compute_od_skims(base_net, t_link_base, active_origins=active_origins)
    c_alt, alt_source, alt_label = load_alt_mode_time_matrix(data_dir, base_net.zone_ids, c_car_base=c_car_base)

    base_demand = base_net.demand.copy()
    entry = {
        "zone_ids": base_net.zone_ids,
        "base_demand": base_demand,
        "c_car_base": c_car_base,
        "c_alt": c_alt,
        "alt_source": alt_source,
        "alt_label": alt_label,
        "active_origins": active_origins,
    }
    if len(_ELASTIC_BASELINE_CACHE) > 24:
        _ELASTIC_BASELINE_CACHE.clear()
    _ELASTIC_BASELINE_CACHE[cache_key] = entry
    yield {
        "type": "_baseline_ready",
        "baseline": entry,
        "from_cache": False,
        "base_iters": int(base_done["iterations"]),
        "elapsed_s": round(time.perf_counter() - t0_b, 3),
    }


def _get_or_compute_elastic_baseline(
    data_dir: Path,
    matrix_code: str,
    c_factor: float,
    prev_c_factor: float,
    use_turns: bool,
    include_trucks: bool,
    truck_pcu: float,
    overrides: dict[str, Any] | None,
) -> dict[str, Any]:
    for ev in _stream_or_get_elastic_baseline(
        data_dir, matrix_code, c_factor, prev_c_factor, use_turns, include_trucks, truck_pcu, overrides
    ):
        if ev["type"] == "_baseline_ready":
            return ev["baseline"]
    raise RuntimeError("Failed to compute elastic baseline")


def _pack_full_results(
    net: UENetworkData,
    x_link: np.ndarray,
    x_oc: np.ndarray,
    x_dc: np.ndarray,
    x_turn: np.ndarray,
    truck_info: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Expand routable link/connector/turn arrays (including background PCU flow) to full CSV lists."""
    tot_link = net.bg_link_flow + x_link
    tot_oc = net.bg_oc_flow + x_oc
    tot_dc = net.bg_dc_flow + x_dc
    tot_turn = net.bg_turn_flow + x_turn
    # Car physical travel time at total PCU load, plus generalized travel time with toll (60/VoT)*p_a
    tcur_routable = net.t0_link * (
        1.0 + net.a_link * np.power(tot_link / net.cap_eff_link, net.b_link)
    )
    tgen_routable = tcur_routable + net.toll_min

    full_link_vol = [0.0] * net.n_links
    full_link_tcur = [None] * net.n_links
    full_link_tgen = [None] * net.n_links
    full_link_c_eff = [None] * net.n_links
    for ridx in range(len(net.routable_link_pos)):
        fpos = int(net.routable_link_pos[ridx])
        full_link_vol[fpos] = float(tot_link[ridx])
        full_link_tcur[fpos] = float(tcur_routable[ridx])
        full_link_tgen[fpos] = float(tgen_routable[ridx])
        full_link_c_eff[fpos] = float(net.c_eff_link[ridx])

    full_conn_vol = [0.0] * net.n_conns
    for ci in range(len(net.orig_conn_full_pos)):
        full_conn_vol[int(net.orig_conn_full_pos[ci])] = float(tot_oc[ci])
    for ci in range(len(net.dest_conn_full_pos)):
        full_conn_vol[int(net.dest_conn_full_pos[ci])] = float(tot_dc[ci])

    full_turn_vol = None
    if net.use_turns and net.n_turns > 0:
        full_turn_vol = [0.0] * net.n_turns
        for ti in range(len(net.turn_full_pos)):
            full_turn_vol[int(net.turn_full_pos[ti])] = float(tot_turn[ti])

    node_turn_vol = np.zeros(net.n_nodes, dtype=np.float64)
    np.add.at(node_turn_vol, net.v_node, tot_link)
    np.add.at(node_turn_vol, net.orig_conn_node, tot_oc)

    vc_arr = tot_link / net.cap_eff_link
    turn_delay_total = float(np.dot(net.turn_t0_min, tot_turn)) if net.use_turns else 0.0
    tstt = (
        float(np.dot(tcur_routable, tot_link) + np.dot(net.orig_conn_t0, tot_oc) + np.dot(net.dest_conn_t0, tot_dc))
        + turn_delay_total
    )
    toll_revenue_sek = float(np.dot(net.toll_sek, x_link))

    summary = {
        "tstt_veh_min": round(tstt, 2),
        "turn_delay_veh_min": round(turn_delay_total, 2),
        "max_vc": round(float(vc_arr.max()) if len(vc_arr) else 0.0, 4),
        "congested_links": int((vc_arr >= 1.0).sum()),
        "total_routable_links": int(len(vc_arr)),
        "use_turns": net.use_turns,
        "vot_sek_per_h": round(net.vot_sek_per_h, 2),
        "tolled_links": net.n_tolled_links,
        "toll_revenue_sek": round(toll_revenue_sek, 2),
    }
    if truck_info:
        summary["truck_preassign"] = truck_info

    return {
        "c_factor": net.c_factor,
        "vot_sek_per_h": net.vot_sek_per_h,
        "use_turns": net.use_turns,
        "matrix_id": net.matrix_id,
        "matrix_code": net.matrix_code,
        "matrix_name": net.matrix_name,
        "link_vol": full_link_vol,
        "link_tcur": full_link_tcur,
        "link_tgen": full_link_tgen,
        "link_c_eff": full_link_c_eff,
        "conn_vol": full_conn_vol,
        "turn_vol": full_turn_vol,
        "node_turn_vol": [float(v) for v in node_turn_vol],
        "summary": summary,
    }


def run_frank_wolfe_ue(
    net: UENetworkData,
    max_iter: int = 100,
    rel_tol: float = 1e-4,
    armijo_sigma: float = 0.1,
    armijo_beta: float = 0.5,
    min_alpha: float = 1e-12,
    latest_holder: dict[str, Any] | None = None,
    truck_info: dict[str, Any] | None = None,
) -> Iterator[dict[str, Any]]:
    """Run Frank-Wolfe with Armijo backtracking, yielding live progress events."""
    t_start = time.perf_counter()
    helpers = _build_aon_helpers(net)

    # Iteration 0: AON initialization at zero car flow (respecting fixed background flow + penalties)
    t_init = _bpr_travel_time(net, np.zeros(len(net.t0_link), dtype=np.float64))
    x_link, x_oc, x_dc, x_turn, unreachable_trips = _all_or_nothing(net, t_init, helpers)
    assigned_trips = net.interzonal_trips - unreachable_trips

    yield {
        "type": "init",
        "matrix_id": net.matrix_id,
        "matrix_code": net.matrix_code,
        "matrix_name": net.matrix_name,
        "c_factor": net.c_factor,
        "use_turns": net.use_turns,
        "n_turns_allowed": int(len(net.turn_t0_min)),
        "n_nonzero_turn_delays": int(net.n_nonzero_turn_delays),
        "total_matrix_trips": round(net.total_matrix_trips, 2),
        "intrazonal_trips": round(net.intrazonal_trips, 2),
        "assigned_trips": round(assigned_trips, 2),
        "unreachable_trips": round(unreachable_trips, 2),
        "routable_links": int(len(net.t0_link)),
        "truck_info": truck_info,
        "elapsed_s": round(time.perf_counter() - t_start, 3),
    }

    best_lb = -np.inf
    cur_obj = _beckmann_objective(net, x_link, x_oc, x_dc, x_turn)
    converged = False
    stop_reason = "max_iter"
    last_iter = 0
    last_rel_err = float("inf")

    try:
        for k in range(1, max_iter + 1):
            last_iter = k
            t_link = _bpr_travel_time(net, x_link)
            y_link, y_oc, y_dc, y_turn, _ = _all_or_nothing(net, t_link, helpers)

            d_link = y_link - x_link
            d_oc = y_oc - x_oc
            d_dc = y_dc - x_dc
            d_turn = y_turn - x_turn

            grad_dot_d = float(
                np.dot(t_link, d_link)
                + np.dot(net.orig_conn_t0, d_oc)
                + np.dot(net.dest_conn_t0, d_dc)
                + (np.dot(net.turn_t0_min, d_turn) if net.use_turns else 0.0)
            )

            ub_pre = cur_obj
            lb_k = ub_pre + grad_dot_d
            if lb_k > best_lb:
                best_lb = lb_k

            alpha = 0.0
            backtracks = 0
            if grad_dot_d < 0.0:
                alpha_try = 1.0
                accepted = False
                while alpha_try >= min_alpha:
                    cand_obj = _beckmann_objective(
                        net,
                        x_link + alpha_try * d_link,
                        x_oc + alpha_try * d_oc,
                        x_dc + alpha_try * d_dc,
                        x_turn + alpha_try * d_turn,
                    )
                    if cand_obj <= ub_pre + armijo_sigma * alpha_try * grad_dot_d:
                        alpha = alpha_try
                        cur_obj = cand_obj
                        accepted = True
                        break
                    alpha_try *= armijo_beta
                    backtracks += 1

                if accepted:
                    x_link = x_link + alpha * d_link
                    x_oc = x_oc + alpha * d_oc
                    x_dc = x_dc + alpha * d_dc
                    if net.use_turns:
                        x_turn = x_turn + alpha * d_turn
                else:
                    stop_reason = "min_step"
                    ub_post = cur_obj
                    denom = max(abs(best_lb), 1e-12)
                    last_rel_err = max(0.0, (ub_post - best_lb) / denom)
                    yield {
                        "type": "iter",
                        "iter": k,
                        "ub": ub_post,
                        "lb": best_lb,
                        "rel_err": last_rel_err,
                        "alpha": 0.0,
                        "backtracks": backtracks,
                        "elapsed_s": round(time.perf_counter() - t_start, 3),
                    }
                    break
            else:
                converged = True
                stop_reason = "optimal"

            ub_post = cur_obj
            denom = max(abs(best_lb), 1e-12)
            last_rel_err = max(0.0, (ub_post - best_lb) / denom)

            yield {
                "type": "iter",
                "iter": k,
                "ub": ub_post,
                "lb": best_lb,
                "rel_err": last_rel_err,
                "alpha": alpha,
                "backtracks": backtracks,
                "elapsed_s": round(time.perf_counter() - t_start, 3),
            }

            if last_rel_err <= rel_tol:
                converged = True
                stop_reason = "converged"
                break
            if converged:
                break
    finally:
        if latest_holder is not None and last_iter > 0:
            packed = _pack_full_results(net, x_link, x_oc, x_dc, x_turn, truck_info=truck_info)
            packed["converged"] = converged
            packed["stop_reason"] = stop_reason
            packed["iterations"] = last_iter
            packed["final_ub"] = cur_obj
            packed["final_lb"] = best_lb
            packed["final_rel_err"] = last_rel_err
            packed["elapsed_s"] = round(time.perf_counter() - t_start, 3)
            latest_holder["result"] = packed

    result_payload = (
        latest_holder["result"]
        if (latest_holder is not None and "result" in latest_holder)
        else _pack_full_results(net, x_link, x_oc, x_dc, x_turn, truck_info=truck_info)
    )
    result_payload["converged"] = converged
    result_payload["stop_reason"] = stop_reason
    result_payload["iterations"] = last_iter
    result_payload["final_ub"] = cur_obj
    result_payload["final_lb"] = best_lb
    result_payload["final_rel_err"] = last_rel_err
    result_payload["elapsed_s"] = round(time.perf_counter() - t_start, 3)

    yield {
        "type": "done",
        "converged": converged,
        "stop_reason": stop_reason,
        "iterations": last_iter,
        "final_ub": cur_obj,
        "final_lb": best_lb,
        "final_rel_err": last_rel_err,
        "elapsed_s": result_payload["elapsed_s"],
        "summary": result_payload["summary"],
        "result": result_payload,
    }


def _build_session_skim_matrices(
    data_dir: Path,
    net: UENetworkData,
    link_tcur: list[float | None],
    link_tgen: list[float | None] | None = None,
    adjusted_demand: np.ndarray | None = None,
    precomputed_tgen_skim: np.ndarray | None = None,
    precomputed_c_alt: np.ndarray | None = None,
) -> dict[str, Any]:
    """Compute and pack OD car skims (tGen, tCur, t0) and alt-mode skim for browser session inspection."""
    full_tcur = np.array([float(v) if v is not None else 0.0 for v in link_tcur], dtype=np.float64)
    src_tgen = link_tgen if link_tgen is not None else link_tcur
    full_tgen = np.array([float(v) if v is not None else 0.0 for v in src_tgen], dtype=np.float64)

    tcur_skim = compute_od_skims(net, full_tcur[net.routable_link_pos])
    tgen_skim = (
        precomputed_tgen_skim
        if precomputed_tgen_skim is not None
        else compute_od_skims(net, full_tgen[net.routable_link_pos])
    )
    t0_skim = compute_od_skims(net, net.t0_link)
    if precomputed_c_alt is not None:
        c_alt = precomputed_c_alt
    else:
        c_alt, _, _ = load_alt_mode_time_matrix(data_dir, net.zone_ids, c_car_base=tcur_skim)

    def _pack(arr: np.ndarray, decimals: int = 3) -> list[list[float | None]]:
        return [[round(float(v), decimals) if np.isfinite(v) else None for v in row] for row in arr]

    out: dict[str, Any] = {
        "zone_ids": net.zone_ids,
        "tgen_skim": _pack(tgen_skim, 3),
        "tcur_skim": _pack(tcur_skim, 3),
        "t0_skim": _pack(t0_skim, 3),
        "alt_time_skim": _pack(c_alt, 3),
    }
    if adjusted_demand is not None:
        out["adjusted_demand"] = _pack(adjusted_demand, 4)
    return out


def run_two_stage_ue(
    data_dir: Path,
    matrix_code: str,
    c_factor: float = 1.0,
    prev_c_factor: float = 1.0,
    use_turns: bool = True,
    include_trucks: bool = False,
    truck_pcu: float = 1.0,
    max_iter: int = 100,
    rel_tol: float = 1e-4,
    armijo_sigma: float = 0.1,
    armijo_beta: float = 0.5,
    latest_holder: dict[str, Any] | None = None,
    overrides: dict[str, Any] | None = None,
    vot_sek_per_h: float = 120.0,
    include_session_matrices: bool = True,
) -> Iterator[dict[str, Any]]:
    """Run optional Stage-1 Truck UE (in PCU with truck link penalties) followed by Stage-2 Car UE."""
    truck_code = get_paired_truck_matrix(data_dir, matrix_code) if include_trucks else None
    car_net = load_network_for_ue(
        data_dir,
        matrix_code=matrix_code,
        c_factor=c_factor,
        prev_c_factor=prev_c_factor,
        use_turns=use_turns,
        overrides=overrides,
        vot_sek_per_h=vot_sek_per_h,
        apply_tolls=True,
    )

    truck_info: dict[str, Any] | None = None
    if truck_code is not None:
        t0_tr = time.perf_counter()
        truck_net = load_network_for_ue(
            data_dir,
            matrix_code=truck_code,
            c_factor=c_factor,
            prev_c_factor=prev_c_factor,
            use_turns=use_turns,
            demand_scale=truck_pcu,
            use_truck_penalties=True,
            overrides=overrides,
            vot_sek_per_h=vot_sek_per_h,
            apply_tolls=False,
        )
        yield {
            "type": "truck_start",
            "truck_matrix_code": truck_code,
            "truck_pcu": truck_pcu,
            "truck_trips_veh": round(truck_net.interzonal_trips / truck_pcu, 2),
            "truck_trips_pcu": round(truck_net.interzonal_trips, 2),
            "penalized_links": truck_net.n_penalized_links,
        }

        truck_done = None
        for tev in run_frank_wolfe_ue(
            truck_net,
            max_iter=min(max_iter, 60),
            rel_tol=rel_tol,
            armijo_sigma=armijo_sigma,
            armijo_beta=armijo_beta,
        ):
            if tev["type"] == "done":
                truck_done = tev

        assert truck_done is not None
        tr_res = truck_done["result"]
        full_tr_link = np.array(tr_res["link_vol"], dtype=np.float64)
        full_tr_conn = np.array(tr_res["conn_vol"], dtype=np.float64)
        car_net.bg_link_flow = full_tr_link[car_net.routable_link_pos]
        car_net.bg_oc_flow = full_tr_conn[car_net.orig_conn_full_pos]
        car_net.bg_dc_flow = full_tr_conn[car_net.dest_conn_full_pos]
        if car_net.use_turns and tr_res.get("turn_vol") is not None:
            full_tr_turn = np.array(tr_res["turn_vol"], dtype=np.float64)
            car_net.bg_turn_flow = full_tr_turn[car_net.turn_full_pos]

        truck_info = {
            "truck_matrix_code": truck_code,
            "truck_pcu": truck_pcu,
            "truck_trips_veh": round(truck_net.interzonal_trips / truck_pcu, 2),
            "truck_trips_pcu": round(truck_net.interzonal_trips, 2),
            "truck_iters": truck_done["iterations"],
            "truck_rel_err": truck_done["final_rel_err"],
            "truck_max_vc": truck_done["summary"]["max_vc"],
            "penalized_links": truck_net.n_penalized_links,
            "elapsed_s": round(time.perf_counter() - t0_tr, 3),
        }
        yield {"type": "truck_done", **truck_info}

    for ev in run_frank_wolfe_ue(
        car_net,
        max_iter=max_iter,
        rel_tol=rel_tol,
        armijo_sigma=armijo_sigma,
        armijo_beta=armijo_beta,
        latest_holder=latest_holder,
        truck_info=truck_info,
    ):
        if ev["type"] == "done" and include_session_matrices:
            res_d = dict(ev["result"])
            res_d["session_matrices"] = _build_session_skim_matrices(
                data_dir,
                car_net,
                res_d["link_tcur"],
                res_d.get("link_tgen"),
            )
            ev = dict(ev)
            ev["result"] = res_d
        yield ev


def run_elastic_ue(
    data_dir: Path,
    matrix_code: str,
    c_factor: float = 1.0,
    prev_c_factor: float = 1.0,
    use_turns: bool = True,
    include_trucks: bool = False,
    truck_pcu: float = 1.0,
    max_iter: int = 100,
    rel_tol: float = 1e-4,
    armijo_sigma: float = 0.1,
    armijo_beta: float = 0.5,
    overrides: dict[str, Any] | None = None,
    vot_sek_per_h: float = 120.0,
    theta: float = 0.05,
    max_outer_iter: int = 15,
    elastic_tol: float = 1e-3,
    include_session_matrices: bool = True,
) -> Iterator[dict[str, Any]]:
    """Run Elastic-Demand Wardrop Equilibrium iterating Logit Eq. (1) with Frank-Wolfe UE:
        T_ij(c_ij^car) = T_ij^max / (1 + exp(theta * (c_ij^car - c_ij^alt)))
    where c_ij^alt is fixed from real multimodal CSV skims min(Bike, PuT) and T_ij^max is
    pivot-calibrated once from the untolled baseline at theta_0 = 0.05.
    """
    if theta <= 0:
        raise ValueError("Logit sensitivity parameter theta must be > 0")
    if max_outer_iter < 1 or max_outer_iter > 100:
        raise ValueError("Max outer elastic iterations must be between 1 and 100")

    t_all = time.perf_counter()
    yield {
        "type": "elastic_baseline_start",
        "matrix_code": matrix_code,
    }
    baseline = None
    for bev in _stream_or_get_elastic_baseline(
        data_dir=data_dir,
        matrix_code=matrix_code,
        c_factor=c_factor,
        prev_c_factor=prev_c_factor,
        use_turns=use_turns,
        include_trucks=include_trucks,
        truck_pcu=truck_pcu,
        overrides=overrides,
    ):
        if bev["type"] == "_baseline_ready":
            baseline = bev["baseline"]
            yield {
                "type": "elastic_baseline_done",
                "from_cache": bev["from_cache"],
                "base_iters": bev.get("base_iters", 0),
                "elapsed_s": bev["elapsed_s"],
            }
        else:
            yield bev
    assert baseline is not None

    c_alt = baseline["c_alt"]
    c_car_base = baseline["c_car_base"]
    base_demand = baseline["base_demand"]
    active_origins = baseline["active_origins"]

    # Pivot-calibrate T_max at the active theta so zero-toll elastic equilibrium reproduces the
    # exact consultant-calibrated base demand for ANY chosen value of theta
    valid_cal = (base_demand > 0.0) & np.isfinite(c_car_base) & np.isfinite(c_alt)
    diff0 = np.where(valid_cal, np.where(valid_cal, c_car_base, 0.0) - np.where(valid_cal, c_alt, 0.0), 0.0)
    arg0 = np.clip(theta * diff0, -50.0, 50.0)
    p0 = np.where(valid_cal, 1.0 / (1.0 + np.exp(arg0)), 1.0)
    p0 = np.maximum(p0, 1e-6)
    t_max = np.where(valid_cal, base_demand / p0, 0.0)
    np.fill_diagonal(t_max, 0.0)

    base_total = float(base_demand.sum())
    potential_total = float(t_max.sum())

    # Load car network with active tolls & VoT
    car_net = load_network_for_ue(
        data_dir,
        matrix_code=matrix_code,
        c_factor=c_factor,
        prev_c_factor=prev_c_factor,
        use_turns=use_turns,
        overrides=overrides,
        vot_sek_per_h=vot_sek_per_h,
        apply_tolls=True,
    )

    # Optional Stage 1 truck pre-assignment (fixed background flow across outer iterations)
    truck_code = get_paired_truck_matrix(data_dir, matrix_code) if include_trucks else None
    truck_info: dict[str, Any] | None = None
    if truck_code is not None:
        t0_tr = time.perf_counter()
        truck_net = load_network_for_ue(
            data_dir,
            matrix_code=truck_code,
            c_factor=c_factor,
            prev_c_factor=prev_c_factor,
            use_turns=use_turns,
            demand_scale=truck_pcu,
            use_truck_penalties=True,
            overrides=overrides,
            vot_sek_per_h=vot_sek_per_h,
            apply_tolls=False,
        )
        yield {
            "type": "truck_start",
            "truck_matrix_code": truck_code,
            "truck_pcu": truck_pcu,
            "truck_trips_veh": round(truck_net.interzonal_trips / truck_pcu, 2),
            "truck_trips_pcu": round(truck_net.interzonal_trips, 2),
            "penalized_links": truck_net.n_penalized_links,
        }
        truck_done = next(
            ev
            for ev in run_frank_wolfe_ue(
                truck_net,
                max_iter=min(max_iter, 60),
                rel_tol=rel_tol,
                armijo_sigma=armijo_sigma,
                armijo_beta=armijo_beta,
            )
            if ev["type"] == "done"
        )
        tr_res = truck_done["result"]
        car_net.bg_link_flow = np.array(tr_res["link_vol"], dtype=np.float64)[car_net.routable_link_pos]
        full_tr_conn = np.array(tr_res["conn_vol"], dtype=np.float64)
        car_net.bg_oc_flow = full_tr_conn[car_net.orig_conn_full_pos]
        car_net.bg_dc_flow = full_tr_conn[car_net.dest_conn_full_pos]
        if car_net.use_turns and tr_res.get("turn_vol") is not None:
            car_net.bg_turn_flow = np.array(tr_res["turn_vol"], dtype=np.float64)[car_net.turn_full_pos]

        truck_info = {
            "truck_matrix_code": truck_code,
            "truck_pcu": truck_pcu,
            "truck_trips_veh": round(truck_net.interzonal_trips / truck_pcu, 2),
            "truck_trips_pcu": round(truck_net.interzonal_trips, 2),
            "truck_iters": truck_done["iterations"],
            "truck_rel_err": truck_done["final_rel_err"],
            "truck_max_vc": truck_done["summary"]["max_vc"],
            "penalized_links": truck_net.n_penalized_links,
            "elapsed_s": round(time.perf_counter() - t0_tr, 3),
        }
        yield {"type": "truck_done", **truck_info}

    yield {
        "type": "elastic_init",
        "matrix_id": car_net.matrix_id,
        "matrix_code": car_net.matrix_code,
        "matrix_name": car_net.matrix_name,
        "c_factor": c_factor,
        "vot_sek_per_h": vot_sek_per_h,
        "theta": theta,
        "alt_source": baseline["alt_source"],
        "alt_label": baseline["alt_label"],
        "base_demand": round(base_total, 2),
        "potential_demand": round(potential_total, 2),
        "base_car_share_pct": round(100.0 * base_total / max(potential_total, 1e-9), 2),
        "tolled_links": car_net.n_tolled_links,
        "use_turns": car_net.use_turns,
        "max_outer_iter": max_outer_iter,
        "truck_info": truck_info,
        "elapsed_s": round(time.perf_counter() - t_all, 3),
    }

    cur_demand = base_demand.copy()
    valid_od = (t_max > 0.0) & np.isfinite(c_alt)
    last_inner_done: dict[str, Any] | None = None
    last_c_car_gen: np.ndarray | None = None
    elastic_converged = False
    outer_iters_done = 0
    total_inner_iters = 0
    last_max_cell_diff = float("inf")
    last_rel_l1_diff = float("inf")
    last_target_total = base_total

    for m in range(1, max_outer_iter + 1):
        outer_iters_done = m
        car_net.demand = cur_demand
        car_net.interzonal_trips = float(cur_demand.sum())
        car_net.total_matrix_trips = car_net.interzonal_trips + car_net.intrazonal_trips

        yield {
            "type": "elastic_outer_start",
            "outer_iter": m,
            "max_outer_iter": max_outer_iter,
            "assigned_demand": round(car_net.interzonal_trips, 2),
            "base_demand": round(base_total, 2),
            "elapsed_s": round(time.perf_counter() - t_all, 3),
        }

        inner_done = None
        for ev in run_frank_wolfe_ue(
            car_net,
            max_iter=max_iter,
            rel_tol=rel_tol,
            armijo_sigma=armijo_sigma,
            armijo_beta=armijo_beta,
            truck_info=truck_info,
        ):
            if ev["type"] == "iter":
                yield {
                    "type": "elastic_inner_iter",
                    "outer_iter": m,
                    "iter": ev["iter"],
                    "ub": ev["ub"],
                    "lb": ev["lb"],
                    "rel_err": ev["rel_err"],
                    "alpha": ev["alpha"],
                    "backtracks": ev["backtracks"],
                    "elapsed_s": round(time.perf_counter() - t_all, 3),
                }
            elif ev["type"] == "done":
                inner_done = ev
        assert inner_done is not None
        last_inner_done = inner_done
        total_inner_iters += int(inner_done["iterations"])

        # Extract generalized link travel times (BPR tcur + (60/VoT)*p_a) and compute OD skim matrix
        res_m = inner_done["result"]
        full_tgen = np.array([v if v is not None else 0.0 for v in res_m["link_tgen"]], dtype=np.float64)
        t_link_gen = full_tgen[car_net.routable_link_pos]
        c_car_gen = compute_od_skims(car_net, t_link_gen, active_origins=active_origins)
        last_c_car_gen = c_car_gen

        # Logit Equation (1) target demand
        ok = valid_od & np.isfinite(c_car_gen)
        diff_t = np.where(ok, np.where(ok, c_car_gen, 0.0) - np.where(ok, c_alt, 0.0), 0.0)
        arg = np.clip(theta * diff_t, -50.0, 50.0)
        target_demand = np.where(ok, t_max / (1.0 + np.exp(arg)), 0.0)
        np.fill_diagonal(target_demand, 0.0)

        cur_total = float(cur_demand.sum())
        target_total = float(target_demand.sum())
        last_target_total = target_total
        diff = target_demand - cur_demand
        max_cell_diff = float(np.abs(diff).max()) if diff.size else 0.0
        rel_l1_diff = float(np.abs(diff).sum()) / max(cur_total, 1e-9)
        last_max_cell_diff = max_cell_diff
        last_rel_l1_diff = rel_l1_diff

        mean_tgen = (
            float(np.sum(cur_demand[ok] * c_car_gen[ok]) / max(cur_total, 1e-9))
            if cur_total > 0
            else 0.0
        )

        yield {
            "type": "elastic_iter",
            "outer_iter": m,
            "inner_iters": int(inner_done["iterations"]),
            "inner_rel_err": float(inner_done["final_rel_err"]),
            "total_demand": round(cur_total, 2),
            "target_demand": round(target_total, 2),
            "base_demand": round(base_total, 2),
            "demand_change_pct": round(100.0 * (target_total - base_total) / max(base_total, 1e-9), 2),
            "car_share_pct": round(100.0 * target_total / max(potential_total, 1e-9), 2),
            "mean_tgen_min": round(mean_tgen, 3),
            "toll_revenue_sek": float(inner_done["summary"]["toll_revenue_sek"]),
            "max_vc": float(inner_done["summary"]["max_vc"]),
            "max_cell_diff": round(max_cell_diff, 4),
            "rel_l1_diff": rel_l1_diff,
            "elapsed_s": round(time.perf_counter() - t_all, 3),
        }

        if rel_l1_diff <= elastic_tol and max_cell_diff <= 0.1:
            elastic_converged = True
            cur_demand = target_demand
            break

        # Smooth MSA damping to prevent congested / high-theta oscillation
        step = 1.0 if m == 1 else (1.0 / (1.0 + 0.5 * (m - 1)))
        cur_demand = (1.0 - step) * cur_demand + step * target_demand

    assert last_inner_done is not None
    final_res = dict(last_inner_done["result"])
    final_summary = dict(final_res["summary"])
    final_total = float(cur_demand.sum())
    final_summary["elastic_demand"] = True
    final_summary["theta"] = float(theta)
    final_summary["alt_source"] = baseline["alt_source"]
    final_summary["alt_label"] = baseline["alt_label"]
    final_summary["outer_iters"] = outer_iters_done
    final_summary["total_inner_iters"] = total_inner_iters
    final_summary["elastic_converged"] = elastic_converged
    final_summary["base_demand"] = round(base_total, 2)
    final_summary["potential_demand"] = round(potential_total, 2)
    final_summary["final_demand"] = round(final_total, 2)
    final_summary["demand_change_pct"] = round(100.0 * (final_total - base_total) / max(base_total, 1e-9), 2)
    final_summary["car_share_pct"] = round(100.0 * final_total / max(potential_total, 1e-9), 2)
    final_summary["max_cell_diff"] = round(last_max_cell_diff, 4)
    final_summary["rel_l1_diff"] = last_rel_l1_diff
    final_res["summary"] = final_summary

    # Compute full OD physical + generalized + free-flow skims for inspection in the Matrices dialog
    if include_session_matrices:
        pre_tgen = (
            last_c_car_gen
            if (last_c_car_gen is not None and len(active_origins) == car_net.n_zones)
            else None
        )
        final_res["session_matrices"] = _build_session_skim_matrices(
            data_dir,
            car_net,
            final_res["link_tcur"],
            final_res.get("link_tgen"),
            adjusted_demand=cur_demand,
            precomputed_tgen_skim=pre_tgen,
            precomputed_c_alt=c_alt,
        )

    elapsed_total = round(time.perf_counter() - t_all, 3)
    yield {
        "type": "done",
        "elastic_demand": True,
        "converged": elastic_converged,
        "stop_reason": "converged" if elastic_converged else "max_outer_iter",
        "iterations": outer_iters_done,
        "total_inner_iters": total_inner_iters,
        "final_ub": last_inner_done["final_ub"],
        "final_lb": last_inner_done["final_lb"],
        "final_rel_err": last_rel_l1_diff,
        "elapsed_s": elapsed_total,
        "summary": final_summary,
        "result": final_res,
    }


DAILY_COMPOSITE_WEIGHTS: list[tuple[str, str, str, float]] = [
    ("FM", "TotBil_FM", "Morning Peak (FM)", 1.85),
    ("EM", "TotBil_EM", "Afternoon Peak (EM)", 2.95),
    ("LT", "TotBil_LT", "Off-Peak (LT)", 8.40),
]


def run_daily_composite_ue(
    data_dir: Path,
    c_factor: float = 1.0,
    prev_c_factor: float = 1.0,
    use_turns: bool = True,
    include_trucks: bool = False,
    truck_pcu: float = 1.0,
    max_iter: int = 100,
    rel_tol: float = 1e-4,
    armijo_sigma: float = 0.1,
    armijo_beta: float = 0.5,
    overrides: dict[str, Any] | None = None,
    vot_sek_per_h: float = 120.0,
    elastic_demand: bool = False,
    theta: float = 0.05,
    max_outer_iter: int = 15,
    elastic_tol: float = 1e-3,
) -> Iterator[dict[str, Any]]:
    """Run FM, EM, and LT hourly Wardrop UE (fixed or elastic) and combine via manual formula:
        VOL_DY = 1.85 * VOL_FM + 2.95 * VOL_EM + 8.40 * VOL_LT
    """
    t_all = time.perf_counter()
    period_results: list[tuple[str, float, dict[str, Any]]] = []
    total_iters = 0
    all_converged = True
    worst_rel_err = 0.0
    weighted_ub = 0.0
    weighted_lb = 0.0
    total_daily_car_trips = 0.0
    total_daily_base_trips = 0.0
    total_daily_truck_pcu = 0.0

    for idx_p, (pkey, mcode, plabel, weight) in enumerate(DAILY_COMPOSITE_WEIGHTS, start=1):
        yield {
            "type": "period_start",
            "period_index": idx_p,
            "period_total": len(DAILY_COMPOSITE_WEIGHTS),
            "period_key": pkey,
            "matrix_code": mcode,
            "period_label": plabel,
            "weight": weight,
        }

        period_done = None
        sub_stream = (
            run_elastic_ue(
                data_dir,
                matrix_code=mcode,
                c_factor=c_factor,
                prev_c_factor=prev_c_factor,
                use_turns=use_turns,
                include_trucks=include_trucks,
                truck_pcu=truck_pcu,
                max_iter=max_iter,
                rel_tol=rel_tol,
                armijo_sigma=armijo_sigma,
                armijo_beta=armijo_beta,
                overrides=overrides,
                vot_sek_per_h=vot_sek_per_h,
                theta=theta,
                max_outer_iter=max_outer_iter,
                elastic_tol=elastic_tol,
                include_session_matrices=False,
            )
            if elastic_demand
            else run_two_stage_ue(
                data_dir,
                matrix_code=mcode,
                c_factor=c_factor,
                prev_c_factor=prev_c_factor,
                use_turns=use_turns,
                include_trucks=include_trucks,
                truck_pcu=truck_pcu,
                max_iter=max_iter,
                rel_tol=rel_tol,
                armijo_sigma=armijo_sigma,
                armijo_beta=armijo_beta,
                overrides=overrides,
                vot_sek_per_h=vot_sek_per_h,
                include_session_matrices=False,
            )
        )
        for ev in sub_stream:
            ev_out = dict(ev)
            ev_out["period_key"] = pkey
            if ev["type"] == "init":
                total_daily_car_trips += weight * float(ev.get("assigned_trips", 0.0))
                total_daily_base_trips += weight * float(ev.get("assigned_trips", 0.0))
                if ev.get("truck_info"):
                    total_daily_truck_pcu += weight * float(ev["truck_info"].get("truck_trips_pcu", 0.0))
                yield ev_out
            elif ev["type"] == "elastic_init":
                total_daily_base_trips += weight * float(ev.get("base_demand", 0.0))
                if ev.get("truck_info"):
                    total_daily_truck_pcu += weight * float(ev["truck_info"].get("truck_trips_pcu", 0.0))
                yield ev_out
            elif ev["type"] == "done":
                period_done = ev
                if elastic_demand:
                    total_daily_car_trips += weight * float(ev["summary"].get("final_demand", 0.0))
                total_iters += int(ev["iterations"])
                all_converged = all_converged and bool(ev["converged"])
                worst_rel_err = max(worst_rel_err, float(ev["final_rel_err"]))
                weighted_ub += weight * float(ev.get("final_ub", 0.0))
                weighted_lb += weight * float(ev.get("final_lb", 0.0))
                yield {
                    "type": "period_done",
                    "period_key": pkey,
                    "period_label": plabel,
                    "matrix_code": mcode,
                    "weight": weight,
                    "iterations": ev["iterations"],
                    "converged": ev["converged"],
                    "final_rel_err": ev["final_rel_err"],
                    "summary": ev["summary"],
                    "elapsed_s": round(time.perf_counter() - t_all, 3),
                }
            else:
                yield ev_out

        if period_done is None:
            raise RuntimeError(f"Daily composite failed during period {pkey} ({mcode})")
        period_results.append((pkey, weight, period_done["result"]))

    # Combine hourly results via VOL_DY = 1.85*FM + 2.95*EM + 8.40*LT
    first_res = period_results[0][2]
    n_links = len(first_res["link_vol"])
    n_conns = len(first_res["conn_vol"])
    n_nodes = len(first_res["node_turn_vol"])
    sum_weights = sum(w for _, w, _ in period_results)  # 13.20

    dy_link_vol = np.zeros(n_links, dtype=np.float64)
    dy_tcur_num = np.zeros(n_links, dtype=np.float64)
    dy_tgen_num = np.zeros(n_links, dtype=np.float64)
    dy_link_t0_fallback = [None] * n_links
    dy_link_tgen_fallback = [None] * n_links
    dy_link_c_eff = [None] * n_links
    dy_conn_vol = np.zeros(n_conns, dtype=np.float64)
    dy_node_vol = np.zeros(n_nodes, dtype=np.float64)
    first_turn_vol = first_res.get("turn_vol")
    dy_turn_vol = np.zeros(len(first_turn_vol), dtype=np.float64) if first_turn_vol is not None else None

    for _, weight, res in period_results:
        lv = np.array(res["link_vol"], dtype=np.float64)
        dy_link_vol += weight * lv
        dy_conn_vol += weight * np.array(res["conn_vol"], dtype=np.float64)
        dy_node_vol += weight * np.array(res["node_turn_vol"], dtype=np.float64)
        if dy_turn_vol is not None and res.get("turn_vol") is not None:
            dy_turn_vol += weight * np.array(res["turn_vol"], dtype=np.float64)
        res_tgen = res.get("link_tgen") or res["link_tcur"]
        for i in range(n_links):
            tc = res["link_tcur"][i]
            if tc is not None:
                dy_tcur_num[i] += weight * lv[i] * float(tc)
                if dy_link_t0_fallback[i] is None:
                    dy_link_t0_fallback[i] = float(tc)
            tg = res_tgen[i]
            if tg is not None:
                dy_tgen_num[i] += weight * lv[i] * float(tg)
                if dy_link_tgen_fallback[i] is None:
                    dy_link_tgen_fallback[i] = float(tg)
            ce = res["link_c_eff"][i]
            if ce is not None and dy_link_c_eff[i] is None:
                dy_link_c_eff[i] = float(ce) * sum_weights

    # Flow-weighted average physical & generalized travel time across FM/EM/LT
    dy_link_tcur: list[float | None] = [None] * n_links
    dy_link_tgen: list[float | None] = [None] * n_links
    for i in range(n_links):
        if dy_link_t0_fallback[i] is not None:
            if dy_link_vol[i] > 1e-9:
                dy_link_tcur[i] = float(dy_tcur_num[i] / dy_link_vol[i])
                dy_link_tgen[i] = float(dy_tgen_num[i] / dy_link_vol[i])
            else:
                dy_link_tcur[i] = float(dy_link_t0_fallback[i])
                dy_link_tgen[i] = float(dy_link_tgen_fallback[i])

    # Load base caps to compute composite daily V/C summary (vol_DY / (13.2 * c * cap))
    ref_net = load_network_for_ue(
        data_dir,
        matrix_code="TotBil_FM",
        c_factor=c_factor,
        prev_c_factor=prev_c_factor,
        use_turns=use_turns,
        overrides=overrides,
        vot_sek_per_h=vot_sek_per_h,
        apply_tolls=True,
    )
    routable_vol = dy_link_vol[ref_net.routable_link_pos]
    routable_cap_dy = ref_net.cap_eff_link * sum_weights
    vc_arr = routable_vol / routable_cap_dy
    tstt_dy = sum(w * float(r["summary"]["tstt_veh_min"]) for _, w, r in period_results)
    turn_delay_dy = sum(w * float(r["summary"]["turn_delay_veh_min"]) for _, w, r in period_results)
    toll_revenue_dy = sum(w * float(r["summary"].get("toll_revenue_sek", 0.0)) for _, w, r in period_results)
    elapsed_total = round(time.perf_counter() - t_all, 3)

    summary = {
        "tstt_veh_min": round(tstt_dy, 2),
        "turn_delay_veh_min": round(turn_delay_dy, 2),
        "max_vc": round(float(vc_arr.max()) if len(vc_arr) else 0.0, 4),
        "congested_links": int((vc_arr >= 1.0).sum()),
        "total_routable_links": int(len(vc_arr)),
        "use_turns": use_turns,
        "vot_sek_per_h": round(float(vot_sek_per_h), 2),
        "tolled_links": ref_net.n_tolled_links,
        "toll_revenue_sek": round(toll_revenue_dy, 2),
        "daily_weights": "1.85*FM + 2.95*EM + 8.40*LT",
        "daily_car_trips": round(total_daily_car_trips, 2),
        "daily_base_trips": round(total_daily_base_trips, 2),
        "daily_truck_pcu": round(total_daily_truck_pcu, 2),
        "elastic_demand": elastic_demand,
        "theta": float(theta) if elastic_demand else None,
        "demand_change_pct": round(
            100.0 * (total_daily_car_trips - total_daily_base_trips) / max(total_daily_base_trips, 1e-9), 2
        ) if elastic_demand else 0.0,
    }

    result_payload = {
        "c_factor": round(c_factor * sum_weights, 4),
        "vot_sek_per_h": float(vot_sek_per_h),
        "use_turns": use_turns,
        "matrix_id": 0,
        "matrix_code": "DAILY_COMPOSITE",
        "matrix_name": "Daily Composite (1.85·FM + 2.95·EM + 8.40·LT)",
        "link_vol": [float(v) for v in dy_link_vol],
        "link_tcur": dy_link_tcur,
        "link_tgen": dy_link_tgen,
        "link_c_eff": dy_link_c_eff,
        "conn_vol": [float(v) for v in dy_conn_vol],
        "turn_vol": [float(v) for v in dy_turn_vol] if dy_turn_vol is not None else None,
        "node_turn_vol": [float(v) for v in dy_node_vol],
        "session_matrices": _build_session_skim_matrices(data_dir, ref_net, dy_link_tcur, dy_link_tgen),
        "summary": summary,
    }

    yield {
        "type": "done",
        "converged": all_converged,
        "stop_reason": "converged" if all_converged else "max_iter",
        "iterations": total_iters,
        "final_ub": round(weighted_ub, 4),
        "final_lb": round(weighted_lb, 4),
        "final_rel_err": worst_rel_err,
        "elapsed_s": elapsed_total,
        "summary": summary,
        "result": result_payload,
    }
