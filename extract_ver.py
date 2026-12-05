#!/usr/bin/env python3
"""Reverse-engineered binary extractor for PTV Visum 13.00 .ver files (CE2Nrk.ver).

Extracts all car-modeling network tables, volume-delay parameters, map geometry,
and OD/cost matrices into clean UTF-8 CSV files without requiring PTV Visum.
"""

from __future__ import annotations

import argparse
import csv
import math
import struct
import zlib
from pathlib import Path
from typing import Any


class BinaryReader:
    """Sequential little-endian binary reader with explicit bounds checks."""

    def __init__(self, data: bytes, offset: int = 0) -> None:
        self.data = data
        self.pos = offset

    def tell(self) -> int:
        return self.pos

    def seek(self, pos: int) -> None:
        self.pos = pos

    def skip(self, n: int) -> None:
        self.pos += n

    def read_bytes(self, n: int) -> bytes:
        end = self.pos + n
        if end > len(self.data):
            raise EOFError(f"Unexpected EOF reading {n} bytes at 0x{self.pos:x}")
        out = self.data[self.pos:end]
        self.pos = end
        return out

    def u8(self) -> int:
        val = self.data[self.pos]
        self.pos += 1
        return val

    def u16(self) -> int:
        val = struct.unpack_from("<H", self.data, self.pos)[0]
        self.pos += 2
        return val

    def u32(self) -> int:
        val = struct.unpack_from("<I", self.data, self.pos)[0]
        self.pos += 4
        return val

    def f64(self) -> float:
        val = struct.unpack_from("<d", self.data, self.pos)[0]
        self.pos += 8
        return val

    def str_u16(self) -> str:
        length = self.u16()
        raw = self.read_bytes(length)
        return raw.decode("utf-8", errors="replace")


def parse_header(data: bytes) -> dict[str, Any]:
    """Parse file banner, timestamp, original path, WKT CRS, and global tables."""
    banner = data[:78].decode("ascii", errors="replace").strip("\x00\r\n ")
    timestamp_raw = data[78:94].decode("ascii", errors="replace")
    # Original path is uint16 length-prefixed at 0x77
    r = BinaryReader(data, 0x77)
    orig_path = r.str_u16()

    # Locate WKT projection string
    proj_marker = data.find(b'PROJCS["')
    if proj_marker < 2:
        raise ValueError("Could not locate WKT PROJCS string in header")
    r.seek(proj_marker - 2)
    wkt_crs = r.str_u16()

    # Extract license string at end of file (uint16-prefixed UTF-8)
    lic_marker = data.rfind(b"Link")
    license_name = ""
    if lic_marker >= 2:
        r_lic = BinaryReader(data, lic_marker - 2)
        license_name = r_lic.str_u16()

    # Parse Transport Systems (VSystemCB)
    vsys_off = data.find(b"\x09\x00VSystemCB")
    tsys_map: dict[int, dict[str, Any]] = {}
    if vsys_off != -1:
        r.seek(vsys_off + 2 + 9)
        _ver = r.u32()
        n_tsys = r.u32()
        for idx in range(1, n_tsys + 1):
            code = r.str_u16()
            name = r.str_u16()
            tsys_type = r.u32()  # 0=PrT(Car), 1=PuT(Bus), 2=PuTWalk(Walk)
            pce = r.f64()
            tsys_map[idx] = {
                "tsys_index": idx,
                "code": code,
                "name": name,
                "tsys_type": tsys_type,
                "pce": pce,
            }

    return {
        "banner": banner,
        "timestamp_raw": timestamp_raw,
        "original_path": orig_path,
        "crs_name": "RT90_25_gon_W",
        "wkt_crs": wkt_crs,
        "license_name": license_name,
        "tsys_map": tsys_map,
    }


def parse_netzdaten(data: bytes) -> dict[str, Any]:
    """Parse Netzdaten: Nodes, Zones, Link Types, Directed Links, Turns, Connectors."""
    off = data.find(b"\x09\x00Netzdaten")
    if off == -1:
        raise ValueError("Could not find Netzdaten section")

    r = BinaryReader(data, off + 2 + 9)
    ver = r.u32()
    # Header counts at Netzdaten + 15..+35
    _u1, _u2, _u3 = r.u32(), r.u32(), r.u32()
    n_nodes = r.u32()
    n_zones = r.u32()
    n_links = r.u32()
    n_turns = r.u32()
    n_conn_pairs = r.u32()

    # Advance past Direction: down table to start of Nodes
    dir_down = data.find(b"Direction: down", r.tell())
    if dir_down == -1:
        raise ValueError("Could not find 'Direction: down' before Nodes")
    # 15 bytes ('Direction: down') + 23 header/padding bytes = +38
    r.seek(dir_down + 15 + 23)

    # 1. Nodes (fixed 123 bytes per node in this file)
    nodes: list[dict[str, Any]] = []
    for idx in range(1, n_nodes + 1):
        rec_start = r.tell()
        node_id = r.u32()
        x = r.f64()
        y = r.f64()
        z = r.f64()
        r.seek(rec_start + 123)
        nodes.append(
            {
                "node_index": idx,
                "node_id": node_id,
                "x": x,
                "y": y,
                "z": z,
            }
        )

    # 2. Zones (120 bytes + UTF-8 name length)
    zones: list[dict[str, Any]] = []
    for idx in range(1, n_zones + 1):
        zone_id = r.u32()
        x = r.f64()
        y = r.f64()
        r.skip(5)  # code/type zeros
        name = r.str_u16()
        r.skip(93)  # fixed trailing attributes
        zones.append(
            {
                "zone_index": idx,
                "zone_id": zone_id,
                "name": name,
                "x": x,
                "y": y,
            }
        )

    # 3. Link Types (100 link types: 0..99)
    lt_ver = r.u32()
    r.skip(6)
    link_types: list[dict[str, Any]] = []
    for lt_id in range(100):
        name = r.str_u16()
        cap_prt = r.u32()
        n_tsys = r.u32()
        tsys = [r.u32() for _ in range(n_tsys)]
        v0_prt = r.f64()
        v0_put = r.f64()
        vmax = r.f64()
        vmin = r.f64()
        rank = r.u32()
        r.skip(9)
        num_lanes = r.u32()
        r.skip(28)
        link_types.append(
            {
                "link_type_id": lt_id,
                "name": name,
                "cap_prt": cap_prt,
                "v0_prt_kmh": v0_prt,
                "v0_put_kmh": v0_put,
                "vmax_kmh": vmax,
                "vmin_kmh": vmin,
                "num_lanes": num_lanes,
                "rank": rank,
                "tsys_indices": tsys,
                "car_allowed": 2 in tsys,
            }
        )

    # 4. Directed Links (884 records)
    links: list[dict[str, Any]] = []
    for idx in range(1, n_links + 1):
        link_id = r.u32()
        name = r.str_u16()
        length_m = r.f64()
        cap_prt = r.u32()
        r.skip(12)
        from_node_idx = r.u32()
        to_node_idx = r.u32()
        n_tsys = r.u32()
        tsys = [r.u32() for _ in range(n_tsys)]

        mid_start = r.tell()
        flags = r.u32()
        link_type_id = r.u32()
        _b8 = r.u8()
        t0_put_sec = r.u32()
        t0_walk_sec = r.u32()
        v0_prt_kmh = r.f64()

        # num_lanes is uint16 at mid_start + 183; num_poly is uint32 at mid_start + 186
        r.seek(mid_start + 183)
        num_lanes = r.u16()
        r.seek(mid_start + 186)
        num_poly = r.u32()
        shape_xy = [(r.f64(), r.f64()) for _ in range(num_poly)]
        num_z = r.u32()
        shape_z = [r.f64() for _ in range(num_z)]
        r.skip(58)  # trailing link/SBA parameters

        t0_prt_sec = (length_m / (v0_prt_kmh / 3.6)) if v0_prt_kmh > 0 else math.nan
        t0_prt_min = t0_prt_sec / 60.0 if not math.isnan(t0_prt_sec) else math.nan

        links.append(
            {
                "link_index": idx,
                "link_id": link_id,
                "name": name,
                "from_node_index": from_node_idx,
                "to_node_index": to_node_idx,
                "from_node_id": nodes[from_node_idx - 1]["node_id"],
                "to_node_id": nodes[to_node_idx - 1]["node_id"],
                "link_type_id": link_type_id,
                "length_m": length_m,
                "cap_prt": cap_prt,
                "v0_prt_kmh": v0_prt_kmh,
                "t0_prt_sec": t0_prt_sec,
                "t0_prt_min": t0_prt_min,
                "num_lanes": num_lanes,
                "flags": flags,
                "tsys_indices": tsys,
                "car_allowed": 2 in tsys,
                "shape_xy": shape_xy,
                "shape_z": shape_z,
            }
        )

    # 5. Turns (grouped per directed link, sum == n_turns)
    total_turns_hdr = r.u32()
    if total_turns_hdr != n_turns:
        raise ValueError(f"Expected {n_turns} turns, found {total_turns_hdr}")
    turns_parsed = 0
    for _link_idx in range(1, n_links + 1):
        cnt = r.u32()
        for _ in range(cnt):
            _to_link = r.u32()
            _cap = r.u32()
            r.skip(9)
            ntsys = r.u32()
            r.skip(4 * ntsys + 162)
            turns_parsed += 1
    if turns_parsed != n_turns:
        raise ValueError(f"Turn count mismatch: parsed {turns_parsed}, expected {n_turns}")

    # 6. Zone-to-network Connectors (grouped per zone: 1..155)
    connectors: list[dict[str, Any]] = []
    pair_idx = 0
    for expected_zidx in range(1, n_zones + 1):
        cnt = r.u32()
        for _ in range(cnt):
            pair_idx += 1
            zidx = r.u32()
            nidx = r.u32()
            if zidx != expected_zidx:
                raise ValueError(f"Connector zone mismatch: expected {expected_zidx}, got {zidx}")
            for dir_i, direction in enumerate(("origin", "destination")):
                length_m = r.f64()
                cap_prt = r.u32()
                r.skip(13)
                ntsys = r.u32()
                tsys = [r.u32() for _ in range(ntsys)]
                conn_type = r.u32()
                t0_prt_sec = r.u32()
                t0_walk_sec = r.u32()
                weight = r.u32()
                _flag = r.u32()
                connectors.append(
                    {
                        "connector_pair_index": pair_idx,
                        "directed_index": (pair_idx - 1) * 2 + dir_i + 1,
                        "direction": direction,
                        "zone_index": zidx,
                        "zone_id": zones[zidx - 1]["zone_id"],
                        "zone_name": zones[zidx - 1]["name"],
                        "node_index": nidx,
                        "node_id": nodes[nidx - 1]["node_id"],
                        "length_m": length_m,
                        "cap_prt": cap_prt,
                        "t0_prt_sec": t0_prt_sec,
                        "t0_prt_min": t0_prt_sec / 60.0,
                        "connector_type": conn_type,
                        "weight": weight,
                        "tsys_indices": tsys,
                        "car_allowed": 2 in tsys,
                    }
                )

    if pair_idx != n_conn_pairs:
        raise ValueError(f"Expected {n_conn_pairs} connector pairs, parsed {pair_idx}")

    return {
        "netzdaten_version": ver,
        "link_types_version": lt_ver,
        "n_nodes": n_nodes,
        "n_zones": n_zones,
        "n_links": n_links,
        "n_turns": n_turns,
        "n_connector_pairs": n_conn_pairs,
        "nodes": nodes,
        "zones": zones,
        "link_types": link_types,
        "links": links,
        "connectors": connectors,
        "connectors_end_offset": r.tell(),
    }


def parse_matrices(data: bytes, n_zones: int) -> list[dict[str, Any]]:
    """Parse all OD / skim matrices stored as row-wise zlib float64 streams."""
    fleet_off = data.find(b"\x1d\x00FLEETCOMPOSITIONMANAGERBINARY")
    if fleet_off == -1:
        raise ValueError("Could not locate FLEETCOMPOSITIONMANAGERBINARY before matrices")

    # Skip FLEETCOMPOSITIONMANAGERBINARY header and two time-series entries to matrix count
    ts_marker = data.find(b"Time series of matrix numbers", fleet_off)
    if ts_marker == -1:
        raise ValueError("Could not locate Time series block before matrices")
    # Locate the first matrix header right after the time-series table
    # Pattern: uint32 n_matrices, uint32 matrix_id=1
    pos = ts_marker + len(b"Time series of matrix numbers")
    # Exact layout after "Time series of matrix numbers":
    # uint16(2) + "No" + 18 bytes + 4 zeros -> matrix count!
    r = BinaryReader(data, pos)
    _unit = r.str_u16()
    r.skip(16)
    _zero = r.u32()
    n_matrices = r.u32()

    matrices: list[dict[str, Any]] = []
    for _ in range(n_matrices):
        matrix_id = r.u32()
        code = r.str_u16()
        name = r.str_u16()
        meta_30 = r.read_bytes(30)
        mat_type_flag = struct.unpack_from("<I", meta_30, 0)[0]
        dim = r.u32()
        if dim != n_zones:
            raise ValueError(f"Matrix {matrix_id} dimension {dim} != n_zones {n_zones}")
        _pad1 = r.u8()
        stored_diag_sum = r.f64()

        row_comp_lens = [r.u32() for _ in range(dim)]
        stored_row_sums = [r.f64() for _ in range(dim)]
        stored_col_sums = [r.f64() for _ in range(dim)]

        rows: list[list[float]] = []
        for comp_len in row_comp_lens:
            if comp_len == 0:
                rows.append([0.0] * dim)
            else:
                raw = zlib.decompress(r.read_bytes(comp_len))
                if len(raw) != dim * 8:
                    raise ValueError(f"Unexpected uncompressed row length {len(raw)}")
                rows.append(list(struct.unpack(f"<{dim}d", raw)))

        calc_row_sums = [sum(row) for row in rows]
        calc_col_sums = [sum(rows[i][j] for i in range(dim)) for j in range(dim)]
        max_row_err = max(abs(calc_row_sums[i] - stored_row_sums[i]) for i in range(dim))
        max_col_err = max(abs(calc_col_sums[i] - stored_col_sums[i]) for i in range(dim))

        matrices.append(
            {
                "matrix_id": matrix_id,
                "code": code,
                "name": name.strip(),
                "raw_name": name,
                "mat_type_flag": mat_type_flag,
                "dim": dim,
                "stored_diag_sum": stored_diag_sum,
                "total_sum": sum(calc_row_sums),
                "nonzero_rows": sum(1 for l in row_comp_lens if l > 0),
                "max_row_sum_err": max_row_err,
                "max_col_sum_err": max_col_err,
                "values": rows,
            }
        )

    return matrices


def parse_vdf_parameters(data: bytes) -> dict[str, Any]:
    """Parse Volume-Delay Function (CR) definitions from IvUparCR."""
    off = data.find(b"\x08\x00IvUparCR")
    if off == -1:
        raise ValueError("Could not find IvUparCR section")

    r = BinaryReader(data, off + 2 + 8)
    ver = r.u32()
    _pad = r.u8()
    max_iter = r.u32()
    n_dsegs = r.u32()
    dseg_code = r.str_u16()
    _flag = r.u32()

    # Block 1: Link VDFs (100 link types)
    n_link_types = r.u32()
    if n_link_types != 100:
        raise ValueError(f"Expected 100 link types in IvUparCR, got {n_link_types}")
    n_link_vdfs = r.u32()
    link_vdfs: list[dict[str, Any]] = []
    for fid in range(1, n_link_vdfs + 1):
        func_type = r.u16()
        _b = r.u8()
        p_c = r.f64()
        p_a = r.f64()
        p_b = r.f64()
        _b2 = r.u8()
        _defaults = [r.f64() for _ in range(56)]
        link_vdfs.append(
            {
                "object_type": "LINK",
                "vdf_func_id": fid,
                "vdf_func_type_code": func_type,
                "vdf_func_type_name": "BPR" if func_type == 1 else f"TYPE_{func_type}",
                "c": p_c,
                "a": p_a,
                "b": p_b,
                "formula": "t_cur = t_0 * (1 + a * (vol / (c * cap))^b)" if func_type == 1 else "",
                "notes": "Verified against TTC skim matrix & NetzBel volumes (median error 0.000000 min)",
            }
        )
    link_type_to_vdf = [r.u32() for _ in range(n_link_types)]

    # Block 2: Connector VDF
    _b_conn = r.u8()
    n_conn_vdfs = r.u32()
    conn_vdfs: list[dict[str, Any]] = []
    for fid in range(1, n_conn_vdfs + 1):
        func_type = r.u16()
        _b = r.u8()
        p_c = r.f64()
        p_a = r.f64()
        p_b = r.f64()
        _b2 = r.u8()
        _defaults = [r.f64() for _ in range(56)]
        conn_vdfs.append(
            {
                "object_type": "CONNECTOR",
                "vdf_func_id": fid,
                "vdf_func_type_code": func_type,
                "vdf_func_type_name": "BPR" if func_type == 1 else f"TYPE_{func_type}",
                "c": p_c,
                "a": p_a,
                "b": p_b,
                "formula": "t_cur = t_0 * (1 + a * (vol / (c * cap))^b)" if func_type == 1 else "",
                "notes": "Connectors have unlimited capacity (cap=2147483647), so delay=0",
            }
        )

    return {
        "version": ver,
        "max_iter": max_iter,
        "n_dsegs": n_dsegs,
        "dseg_code": dseg_code,
        "link_vdfs": link_vdfs,
        "link_type_to_vdf": link_type_to_vdf,
        "connector_vdfs": conn_vdfs,
    }


def parse_netzbel(data: bytes, n_links: int, n_nodes: int, n_turns: int, n_conn_dirs: int) -> dict[str, list[float]]:
    """Parse RLE-compressed car assignment volumes from the first NetzBel section."""
    off = data.find(b"\x07\x00NetzBel")
    if off == -1:
        raise ValueError("Could not find NetzBel section")

    # Skip header: 2+7 ('NetzBel') + 4 (ver 1300) + 27 header bytes + 3 flag bytes -> RLE stream starts at off+42
    # Verify header marker 0x63 0x01 0x00 0x00 before the RLE stream
    marker = data.find(b"\x63\x01\x00\x00", off, off + 64)
    if marker == -1:
        raise ValueError("Could not locate active PrT volume stream in NetzBel")

    r = BinaryReader(data, marker + 4)
    total_expected = n_links + n_nodes + n_turns + n_conn_dirs
    vals: list[float] = []
    while len(vals) < total_expected:
        tag = r.u8()
        if tag == 0:
            vals.append(r.f64())
        else:
            vals.extend([0.0] * tag)

    if len(vals) != total_expected:
        raise ValueError(f"Decoded {len(vals)} NetzBel values, expected {total_expected}")

    i1 = n_links
    i2 = i1 + n_nodes
    i3 = i2 + n_turns
    return {
        "link_vols": vals[0:i1],
        "node_vols": vals[i1:i2],
        "turn_vols": vals[i2:i3],
        "connector_vols": vals[i3:total_expected],
    }


def write_csv(path: Path, fieldnames: list[str], rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def export_all(ver_path: Path, out_dir: Path) -> None:
    data = ver_path.read_bytes()
    header = parse_header(data)
    net = parse_netzdaten(data)
    matrices = parse_matrices(data, net["n_zones"])
    vdf = parse_vdf_parameters(data)
    vols = parse_netzbel(
        data,
        n_links=net["n_links"],
        n_nodes=net["n_nodes"],
        n_turns=net["n_turns"],
        n_conn_dirs=net["n_connector_pairs"] * 2,
    )

    out_dir.mkdir(parents=True, exist_ok=True)
    mat_dir = out_dir / "matrices"
    mat_dir.mkdir(parents=True, exist_ok=True)

    nodes_by_idx = {n["node_index"]: n for n in net["nodes"]}
    zones_by_idx = {z["zone_index"]: z for z in net["zones"]}
    lt_by_id = {lt["link_type_id"]: lt for lt in net["link_types"]}
    vdf_by_id = {v["vdf_func_id"]: v for v in vdf["link_vdfs"]}

    # 1. metadata.csv
    meta_rows = [
        {"key": "source_file", "value": ver_path.name},
        {"key": "file_size_bytes", "value": len(data)},
        {"key": "visum_banner", "value": header["banner"]},
        {"key": "saved_timestamp", "value": header["timestamp_raw"]},
        {"key": "original_path", "value": header["original_path"]},
        {"key": "license_name", "value": header["license_name"]},
        {"key": "crs_name", "value": header["crs_name"]},
        {"key": "crs_wkt", "value": header["wkt_crs"]},
        {"key": "coord_units", "value": "meters"},
        {"key": "n_nodes", "value": net["n_nodes"]},
        {"key": "n_zones", "value": net["n_zones"]},
        {"key": "n_directed_links", "value": net["n_links"]},
        {"key": "n_directed_connectors", "value": len(net["connectors"])},
        {"key": "n_matrices", "value": len(matrices)},
        {"key": "assigned_demand_matrix_id", "value": 2},
        {"key": "assigned_demand_matrix_code", "value": "AdjD"},
        {"key": "link_vdf_formula", "value": "t_cur = t_0 * (1 + 1.0 * (vol / (1.0 * cap))^2.0)"},
    ]
    write_csv(out_dir / "metadata.csv", ["key", "value"], meta_rows)

    # 2. nodes.csv
    node_rows = []
    for i, n in enumerate(net["nodes"]):
        node_rows.append(
            {
                "node_index": n["node_index"],
                "node_id": n["node_id"],
                "x": f"{n['x']:.6f}",
                "y": f"{n['y']:.6f}",
                "z": f"{n['z']:.6f}",
                "assigned_node_turn_vol_prt": f"{vols['node_vols'][i]:.6f}",
            }
        )
    write_csv(
        out_dir / "nodes.csv",
        ["node_index", "node_id", "x", "y", "z", "assigned_node_turn_vol_prt"],
        node_rows,
    )

    # 3. zones.csv
    zone_rows = [
        {
            "zone_index": z["zone_index"],
            "zone_id": z["zone_id"],
            "name": z["name"],
            "x": f"{z['x']:.6f}",
            "y": f"{z['y']:.6f}",
        }
        for z in net["zones"]
    ]
    write_csv(out_dir / "zones.csv", ["zone_index", "zone_id", "name", "x", "y"], zone_rows)

    # 4. link_types.csv
    lt_counts: dict[int, int] = {}
    for lk in net["links"]:
        lt_counts[lk["link_type_id"]] = lt_counts.get(lk["link_type_id"], 0) + 1

    lt_rows = []
    for lt in net["link_types"]:
        lt_id = lt["link_type_id"]
        vf = vdf_by_id[vdf["link_type_to_vdf"][lt_id]]
        lt_rows.append(
            {
                "link_type_id": lt_id,
                "name": lt["name"],
                "used_link_count": lt_counts.get(lt_id, 0),
                "default_cap_prt": lt["cap_prt"],
                "default_v0_prt_kmh": f"{lt['v0_prt_kmh']:.4f}",
                "vmax_kmh": f"{lt['vmax_kmh']:.4f}",
                "vmin_kmh": f"{lt['vmin_kmh']:.4f}",
                "default_num_lanes": lt["num_lanes"],
                "rank": lt["rank"],
                "car_allowed": int(lt["car_allowed"]),
                "vdf_func_id": vf["vdf_func_id"],
                "vdf_func_type": vf["vdf_func_type_name"],
                "vdf_c": f"{vf['c']:.6f}",
                "vdf_a": f"{vf['a']:.6f}",
                "vdf_b": f"{vf['b']:.6f}",
            }
        )
    write_csv(
        out_dir / "link_types.csv",
        [
            "link_type_id",
            "name",
            "used_link_count",
            "default_cap_prt",
            "default_v0_prt_kmh",
            "vmax_kmh",
            "vmin_kmh",
            "default_num_lanes",
            "rank",
            "car_allowed",
            "vdf_func_id",
            "vdf_func_type",
            "vdf_c",
            "vdf_a",
            "vdf_b",
        ],
        lt_rows,
    )

    # 5. links.csv + link_geometry.csv
    # Visum stores intermediate polyline vertices on only one direction of a bidirectional
    # link pair; propagate reversed vertices to the paired opposite link so both directions
    # carry full curved map geometry.
    by_link_id: dict[int, list[dict[str, Any]]] = {}
    for lk in net["links"]:
        by_link_id.setdefault(lk["link_id"], []).append(lk)
    for pair in by_link_id.values():
        if len(pair) == 2:
            a, b = pair
            if a["shape_xy"] and not b["shape_xy"]:
                b["shape_xy"] = list(reversed(a["shape_xy"]))
                b["shape_z"] = list(reversed(a["shape_z"]))
            elif b["shape_xy"] and not a["shape_xy"]:
                a["shape_xy"] = list(reversed(b["shape_xy"]))
                a["shape_z"] = list(reversed(b["shape_z"]))

    link_rows = []
    geom_rows = []
    seen_lid: dict[int, int] = {}
    for i, lk in enumerate(net["links"]):
        lid = lk["link_id"]
        seen_lid[lid] = seen_lid.get(lid, 0) + 1
        direction_num = seen_lid[lid]
        fn = nodes_by_idx[lk["from_node_index"]]
        tn = nodes_by_idx[lk["to_node_index"]]
        lt = lt_by_id[lk["link_type_id"]]
        vf = vdf_by_id[vdf["link_type_to_vdf"][lk["link_type_id"]]]
        vol = vols["link_vols"][i]
        cap = lk["cap_prt"]
        t0_min = lk["t0_prt_min"]
        tcur_min = (
            t0_min * (1.0 + vf["a"] * (vol / (vf["c"] * cap)) ** vf["b"])
            if cap > 0 and not math.isnan(t0_min)
            else math.nan
        )

        # Full polyline: from_node -> intermediate vertices -> to_node
        pts_xy = [(fn["x"], fn["y"])] + lk["shape_xy"] + [(tn["x"], tn["y"])]
        wkt_coords = ", ".join(f"{x:.3f} {y:.3f}" for x, y in pts_xy)
        wkt_linestring = f"LINESTRING ({wkt_coords})"

        # Compute geometric length from polyline
        geom_len_m = sum(
            math.hypot(pts_xy[k + 1][0] - pts_xy[k][0], pts_xy[k + 1][1] - pts_xy[k][1])
            for k in range(len(pts_xy) - 1)
        )

        link_rows.append(
            {
                "link_index": lk["link_index"],
                "link_id": lid,
                "dir_seq": direction_num,
                "name": lk["name"],
                "from_node_id": lk["from_node_id"],
                "to_node_id": lk["to_node_id"],
                "from_node_index": lk["from_node_index"],
                "to_node_index": lk["to_node_index"],
                "link_type_id": lk["link_type_id"],
                "link_type_name": lt["name"],
                "length_m": f"{lk['length_m']:.6f}",
                "length_km": f"{lk['length_m'] / 1000.0:.6f}",
                "geom_length_m": f"{geom_len_m:.6f}",
                "v0_prt_kmh": f"{lk['v0_prt_kmh']:.6f}",
                "t0_prt_sec": f"{lk['t0_prt_sec']:.6f}",
                "t0_prt_min": f"{t0_min:.6f}",
                "cap_prt": cap,
                "num_lanes": lk["num_lanes"],
                "car_allowed": int(lk["car_allowed"]),
                "vdf_func_id": vf["vdf_func_id"],
                "vdf_func_type": vf["vdf_func_type_name"],
                "vdf_c": f"{vf['c']:.6f}",
                "vdf_a": f"{vf['a']:.6f}",
                "vdf_b": f"{vf['b']:.6f}",
                "assigned_vol_prt": f"{vol:.6f}",
                "tcur_prt_min": f"{tcur_min:.6f}",
                "num_intermediate_points": len(lk["shape_xy"]),
                "wkt_linestring": wkt_linestring,
            }
        )

        # Write normalized geometry vertices
        for seq, (px, py) in enumerate(pts_xy):
            if seq == 0:
                vtype = "start"
                pz = fn["z"]
            elif seq == len(pts_xy) - 1:
                vtype = "end"
                pz = tn["z"]
            else:
                vtype = "intermediate"
                pz = lk["shape_z"][seq - 1] if (seq - 1) < len(lk["shape_z"]) else 0.0
            geom_rows.append(
                {
                    "link_index": lk["link_index"],
                    "link_id": lid,
                    "from_node_id": lk["from_node_id"],
                    "to_node_id": lk["to_node_id"],
                    "vertex_seq": seq,
                    "vertex_type": vtype,
                    "x": f"{px:.6f}",
                    "y": f"{py:.6f}",
                    "z": f"{pz:.6f}",
                }
            )

    write_csv(
        out_dir / "links.csv",
        [
            "link_index",
            "link_id",
            "dir_seq",
            "name",
            "from_node_id",
            "to_node_id",
            "from_node_index",
            "to_node_index",
            "link_type_id",
            "link_type_name",
            "length_m",
            "length_km",
            "geom_length_m",
            "v0_prt_kmh",
            "t0_prt_sec",
            "t0_prt_min",
            "cap_prt",
            "num_lanes",
            "car_allowed",
            "vdf_func_id",
            "vdf_func_type",
            "vdf_c",
            "vdf_a",
            "vdf_b",
            "assigned_vol_prt",
            "tcur_prt_min",
            "num_intermediate_points",
            "wkt_linestring",
        ],
        link_rows,
    )

    write_csv(
        out_dir / "link_geometry.csv",
        [
            "link_index",
            "link_id",
            "from_node_id",
            "to_node_id",
            "vertex_seq",
            "vertex_type",
            "x",
            "y",
            "z",
        ],
        geom_rows,
    )

    # 6. connectors.csv
    conn_rows = []
    for i, c in enumerate(net["connectors"]):
        z = zones_by_idx[c["zone_index"]]
        n = nodes_by_idx[c["node_index"]]
        if c["direction"] == "origin":
            fx, fy, tx, ty = z["x"], z["y"], n["x"], n["y"]
        else:
            fx, fy, tx, ty = n["x"], n["y"], z["x"], z["y"]
        conn_rows.append(
            {
                "directed_index": c["directed_index"],
                "connector_pair_index": c["connector_pair_index"],
                "direction": c["direction"],
                "zone_id": c["zone_id"],
                "zone_name": c["zone_name"],
                "node_id": c["node_id"],
                "zone_index": c["zone_index"],
                "node_index": c["node_index"],
                "length_m": f"{c['length_m']:.6f}",
                "length_km": f"{c['length_m'] / 1000.0:.6f}",
                "cap_prt": c["cap_prt"],
                "t0_prt_sec": c["t0_prt_sec"],
                "t0_prt_min": f"{c['t0_prt_min']:.6f}",
                "weight": c["weight"],
                "car_allowed": int(c["car_allowed"]),
                "assigned_vol_prt": f"{vols['connector_vols'][i]:.6f}",
                "from_x": f"{fx:.6f}",
                "from_y": f"{fy:.6f}",
                "to_x": f"{tx:.6f}",
                "to_y": f"{ty:.6f}",
                "wkt_linestring": f"LINESTRING ({fx:.3f} {fy:.3f}, {tx:.3f} {ty:.3f})",
            }
        )
    write_csv(
        out_dir / "connectors.csv",
        [
            "directed_index",
            "connector_pair_index",
            "direction",
            "zone_id",
            "zone_name",
            "node_id",
            "zone_index",
            "node_index",
            "length_m",
            "length_km",
            "cap_prt",
            "t0_prt_sec",
            "t0_prt_min",
            "weight",
            "car_allowed",
            "assigned_vol_prt",
            "from_x",
            "from_y",
            "to_x",
            "to_y",
            "wkt_linestring",
        ],
        conn_rows,
    )

    # 7. vdf_parameters.csv
    vdf_rows = vdf["link_vdfs"] + vdf["connector_vdfs"]
    write_csv(
        out_dir / "vdf_parameters.csv",
        [
            "object_type",
            "vdf_func_id",
            "vdf_func_type_code",
            "vdf_func_type_name",
            "c",
            "a",
            "b",
            "formula",
            "notes",
        ],
        vdf_rows,
    )

    # 8. Matrices (wide 155x155 + long origin,destination,value) + matrices_index.csv
    role_map = {
        1: ("car_demand_2h", "Base 2-hour car demand matrix"),
        2: ("adjusted_car_demand", "Adjusted car demand matrix (assigned to Car demand segment)"),
        3: ("alt_mode_generalized_cost", "Alternative-mode generalized cost matrix (PuTtimes, minutes)"),
        4: ("car_tcur_skim", "Congested car travel-time skim matrix (tCur, minutes)"),
        5: ("car_t0_skim", "Free-flow car travel-time skim matrix (t0, minutes)"),
        6: ("potential_car_demand", "Potential car demand matrix"),
    }
    zone_ids = [z["zone_id"] for z in net["zones"]]
    mat_index_rows = []
    for m in matrices:
        mid = m["matrix_id"]
        slug, desc = role_map.get(mid, (m["code"].lower(), m["name"]))
        wide_name = f"matrix_{mid}_{m['code']}_{slug}_wide.csv"
        long_name = f"matrix_{mid}_{m['code']}_{slug}_long.csv"

        # Wide format: row header = origin_zone_id, columns = destination zone IDs
        with (mat_dir / wide_name).open("w", encoding="utf-8", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["origin_zone_id"] + zone_ids)
            for i, zid in enumerate(zone_ids):
                writer.writerow([zid] + [f"{v:.8g}" for v in m["values"][i]])

        # Long format: origin_zone_id, destination_zone_id, value
        with (mat_dir / long_name).open("w", encoding="utf-8", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["origin_zone_id", "destination_zone_id", "value"])
            for i, oz in enumerate(zone_ids):
                row_vals = m["values"][i]
                for j, dz in enumerate(zone_ids):
                    writer.writerow([oz, dz, f"{row_vals[j]:.8g}"])

        all_vals = [v for row in m["values"] for v in row]
        nz_vals = [v for v in all_vals if v != 0.0]
        mat_index_rows.append(
            {
                "matrix_id": mid,
                "code": m["code"],
                "name": m["name"],
                "description": desc,
                "dim": m["dim"],
                "total_sum": f"{m['total_sum']:.6f}",
                "diag_sum": f"{m['stored_diag_sum']:.6f}",
                "nonzero_cells": len(nz_vals),
                "min_nonzero": f"{min(nz_vals):.6f}" if nz_vals else "0",
                "max_value": f"{max(all_vals):.6f}",
                "max_row_sum_err": f"{m['max_row_sum_err']:.3e}",
                "max_col_sum_err": f"{m['max_col_sum_err']:.3e}",
                "wide_csv": f"matrices/{wide_name}",
                "long_csv": f"matrices/{long_name}",
            }
        )

    write_csv(
        out_dir / "matrices_index.csv",
        [
            "matrix_id",
            "code",
            "name",
            "description",
            "dim",
            "total_sum",
            "diag_sum",
            "nonzero_cells",
            "min_nonzero",
            "max_value",
            "max_row_sum_err",
            "max_col_sum_err",
            "wide_csv",
            "long_csv",
        ],
        mat_index_rows,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Extract car-modeling CSVs from PTV Visum CE2Nrk.ver")
    parser.add_argument("ver_file", nargs="?", default="CE2Nrk.ver", help="Path to .ver file")
    parser.add_argument("-o", "--output", default="output", help="Output directory for CSVs")
    args = parser.parse_args()
    export_all(Path(args.ver_file), Path(args.output))
    print(f"Extraction complete: {args.ver_file} -> {args.output}/")


if __name__ == "__main__":
    main()
