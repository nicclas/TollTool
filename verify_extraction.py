#!/usr/bin/env python3
"""Automated verification suite for CSVs extracted from CE2Nrk.ver."""

from __future__ import annotations

import csv
import heapq
import math
from pathlib import Path


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def read_wide_matrix(path: Path) -> tuple[list[int], list[list[float]]]:
    with path.open("r", encoding="utf-8", newline="") as f:
        rows = list(csv.reader(f))
    zone_ids = [int(x) for x in rows[0][1:]]
    mat = [[float(x) for x in r[1:]] for r in rows[1:]]
    return zone_ids, mat


def main() -> None:
    out_dir = Path("output")

    nodes = read_csv(out_dir / "nodes.csv")
    zones = read_csv(out_dir / "zones.csv")
    link_types = read_csv(out_dir / "link_types.csv")
    links = read_csv(out_dir / "links.csv")
    link_geom = read_csv(out_dir / "link_geometry.csv")
    connectors = read_csv(out_dir / "connectors.csv")
    vdf_params = read_csv(out_dir / "vdf_parameters.csv")
    mat_index = read_csv(out_dir / "matrices_index.csv")

    # 1. Exact record counts
    assert len(nodes) == 334, f"Expected 334 nodes, got {len(nodes)}"
    assert len(zones) == 155, f"Expected 155 zones, got {len(zones)}"
    assert len(link_types) == 100, f"Expected 100 link types, got {len(link_types)}"
    assert len(links) == 884, f"Expected 884 directed links, got {len(links)}"
    assert len(connectors) == 460, f"Expected 460 directed connectors, got {len(connectors)}"
    assert len(mat_index) == 6, f"Expected 6 matrices, got {len(mat_index)}"
    print("[PASS] 1. Record counts verified (334 nodes, 155 zones, 884 links, 460 connectors, 6 matrices)")

    # 2. Coordinate bounds check (RT90 2.5 gon W around Norrkoping)
    node_map = {int(n["node_id"]): (float(n["x"]), float(n["y"])) for n in nodes}
    zone_map = {int(z["zone_id"]): (float(z["x"]), float(z["y"])) for z in zones}
    for label, cmap in [("node", node_map), ("zone", zone_map)]:
        for oid, (x, y) in cmap.items():
            assert 1.48e6 < x < 1.57e6 and 6.47e6 < y < 6.53e6, f"{label} {oid} out of RT90 bounds: ({x}, {y})"
    for g in link_geom:
        x, y = float(g["x"]), float(g["y"])
        assert 1.48e6 < x < 1.57e6 and 6.47e6 < y < 6.53e6, f"link geom out of bounds: ({x}, {y})"
    print(f"[PASS] 2. RT90 coordinate bounds verified across {len(node_map)} nodes, {len(zone_map)} zones, {len(link_geom)} geometry vertices")

    # 3. Referential integrity & geometry checks
    len_diffs = []
    anomalies = []
    for lk in links:
        fn, tn = int(lk["from_node_id"]), int(lk["to_node_id"])
        assert fn in node_map and tn in node_map, f"Missing node on link {lk['link_id']}"
        len_diffs.append(abs(float(lk["length_m"]) - float(lk["geom_length_m"])))
        v0 = float(lk["v0_prt_kmh"])
        if v0 > 130.0 or v0 <= 0.0:
            anomalies.append((int(lk["link_index"]), int(lk["link_id"]), fn, tn, v0))
    len_diffs.sort()
    assert len_diffs[len(len_diffs) // 2] < 0.1, f"Median link length error too high: {len_diffs[len(len_diffs)//2]}"

    conn_diffs = []
    for c in connectors:
        zid, nid = int(c["zone_id"]), int(c["node_id"])
        assert zid in zone_map and nid in node_map
        zx, zy = zone_map[zid]
        nx, ny = node_map[nid]
        conn_diffs.append(abs(float(c["length_m"]) - math.hypot(zx - nx, zy - ny)))
    assert max(conn_diffs) < 0.2, f"Max connector length error too high: {max(conn_diffs)}"
    print(f"[PASS] 3. Referential & geometry integrity verified (median link geom diff={len_diffs[len(len_diffs)//2]:.4f}m, max conn diff={max(conn_diffs):.4f}m)")

    # 4. Node flow conservation check using exported CSVs
    in_flow = {nid: 0.0 for nid in node_map}
    out_flow = {nid: 0.0 for nid in node_map}
    for lk in links:
        v = float(lk["assigned_vol_prt"])
        out_flow[int(lk["from_node_id"])] += v
        in_flow[int(lk["to_node_id"])] += v
    for c in connectors:
        v = float(c["assigned_vol_prt"])
        if c["direction"] == "origin":
            in_flow[int(c["node_id"])] += v
        else:
            out_flow[int(c["node_id"])] += v
    max_imbal = max(abs(in_flow[nid] - out_flow[nid]) for nid in node_map)
    assert max_imbal < 1e-4, f"Flow conservation violated: max |in-out| = {max_imbal}"
    print(f"[PASS] 4. Node flow conservation across all 334 nodes verified (max |in - out| = {max_imbal:.3e})")

    # 5. Matrix wide vs long consistency + checksums
    wide_mats = {}
    for row in mat_index:
        code = row["code"]
        zids_w, mat_w = read_wide_matrix(out_dir / row["wide_csv"])
        assert len(zids_w) == 155 and len(mat_w) == 155
        long_rows = read_csv(out_dir / row["long_csv"])
        assert len(long_rows) == 155 * 155
        max_wl_diff = 0.0
        for idx, lr in enumerate(long_rows):
            i, j = divmod(idx, 155)
            assert int(lr["origin_zone_id"]) == zids_w[i] and int(lr["destination_zone_id"]) == zids_w[j]
            diff = abs(float(lr["value"]) - mat_w[i][j])
            if diff > max_wl_diff:
                max_wl_diff = diff
        assert max_wl_diff < 1e-12
        assert float(row["max_row_sum_err"]) < 1e-6
        assert float(row["max_col_sum_err"]) < 1e-6
        wide_mats[code] = (zids_w, mat_w)
    print("[PASS] 5. All 6 matrices verified (wide == long exact match, stored row/col sum checksums < 1e-6)")

    # 6. End-to-end Dijkstra verification of t0 and VDF tcur from exported CSVs against TT0 and TTC
    zids, ttc_mat = wide_mats["TTC"]
    _, tt0_mat = wide_mats["TT0"]

    for mode_label, link_col, target_mat in [
        ("t0 vs TT0", "t0_prt_min", tt0_mat),
        ("BPR tcur vs TTC", "tcur_prt_min", ttc_mat),
    ]:
        adj: dict[str, list[tuple[str, float]]] = {}
        for lk in links:
            if int(lk["car_allowed"]) == 1:
                adj.setdefault(f"N{lk['from_node_id']}", []).append((f"N{lk['to_node_id']}", float(lk[link_col])))
        for c in connectors:
            if int(c["car_allowed"]) == 1:
                if c["direction"] == "origin":
                    adj.setdefault(f"O{c['zone_id']}", []).append((f"N{c['node_id']}", float(c["t0_prt_min"])))
                else:
                    adj.setdefault(f"N{c['node_id']}", []).append((f"D{c['zone_id']}", float(c["t0_prt_min"])))

        errs = []
        for i in range(0, 155, 5):
            src = f"O{zids[i]}"
            dist = {src: 0.0}
            pq = [(0.0, src)]
            while pq:
                d, u = heapq.heappop(pq)
                if d > dist[u]:
                    continue
                for v, w in adj.get(u, ()):
                    nd = d + w
                    if nd < dist.get(v, 1e18):
                        dist[v] = nd
                        heapq.heappush(pq, (nd, v))
            for j in range(155):
                if i == j:
                    continue
                errs.append(abs(dist[f"D{zids[j]}"] - target_mat[i][j]))
        errs.sort()
        med = errs[len(errs) // 2]
        assert med < 1e-4, f"{mode_label} median error too high: {med}"
        print(f"[PASS] 6. Shortest-path check ({mode_label}): median_err={med:.6f} min, p90={errs[int(0.9*len(errs))]:.6f} min")

    # 7. Report any raw source-model anomalies
    if anomalies:
        print(f"[INFO] 7. Raw source-file data anomalies preserved verbatim: {len(anomalies)}")
        for lidx, lid, fn, tn, v0 in anomalies:
            print(f"       Link index={lidx} (link_id={lid}, {fn}->{tn}): raw v0_prt_kmh={v0} (likely original model typo)")

    print("\nALL VERIFICATION CHECKS PASSED!")


if __name__ == "__main__":
    main()
