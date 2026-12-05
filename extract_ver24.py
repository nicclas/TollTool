#!/usr/bin/env python3
"""Reverse-engineered binary extractor for PTV Visum 24 ZIP+Zstd .ver files.

Extracts car-modeling network tables, volume-delay parameters, map geometry,
and OD/cost matrices into CSV files with the exact same schema as extract_ver.py.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import re
import struct
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any

import pyarrow as pa
from pyproj import Transformer
from shapely.geometry import MultiPolygon, Polygon, mapping
from shapely.ops import unary_union


def _rd(zf: zipfile.ZipFile, name: str) -> bytes:
    raw = zf.read(name)
    if name.endswith(".zst"):
        return pa.CompressedInputStream(pa.BufferReader(raw), "zstd").read()
    return raw


def _slugify(text: str) -> str:
    s = text.strip().lower()
    for a, b in (("å", "a"), ("ä", "a"), ("ö", "o"), ("é", "e")):
        s = s.replace(a, b)
    s = re.sub(r"[^a-z0-9]+", "_", s).strip("_")
    return s or "matrix"


def parse_header(zf: zipfile.ZipFile) -> dict[str, Any]:
    vh = _rd(zf, "VersionHeader.bin")
    banner = vh[:66].decode("ascii", errors="replace").strip("\x00\r\n ")
    ts_match = re.search(rb"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}", vh)
    timestamp_raw = ts_match.group(0).decode("ascii") if ts_match else ""

    nh = _rd(zf, "Network/NetworkHeader.bin")
    plen = struct.unpack_from("<H", nh, 4)[0]
    orig_path = nh[6 : 6 + plen].decode("utf-8", errors="replace")

    nb = _rd(zf, "Network/Network.bin.zst")
    pm = nb.find(b'PROJCS["')
    if pm < 2:
        raise ValueError("Could not locate WKT PROJCS in Network/Network.bin.zst")
    wlen = struct.unpack_from("<H", nb, pm - 2)[0]
    wkt_crs = nb[pm : pm + wlen].decode("utf-8", errors="replace")
    crs_m = re.match(r'PROJCS\["([^"]+)"', wkt_crs)
    crs_name = crs_m.group(1) if crs_m else "UNKNOWN"

    return {
        "banner": banner,
        "timestamp_raw": timestamp_raw,
        "original_path": orig_path,
        "license_name": "",
        "crs_name": crs_name,
        "wkt_crs": wkt_crs,
    }


def parse_network(zf: zipfile.ZipFile) -> dict[str, Any]:
    # 1. Nodes (546 x 195 bytes)
    bn = _rd(zf, "Network/Node.bin.zst")
    _, n_nodes = struct.unpack_from("<II", bn, 0)
    node_stride = (len(bn) - 8) // n_nodes
    nodes: list[dict[str, Any]] = []
    for idx in range(n_nodes):
        nid, x, y, z = struct.unpack_from("<Iddd", bn, 8 + node_stride * idx)
        nodes.append(
            {
                "node_index": idx + 1,
                "node_id": nid,
                "x": x,
                "y": y,
                "z": z,
            }
        )

    # 2. Zones (235)
    bz = _rd(zf, "Network/Zone.bin.zst")
    _, n_zones = struct.unpack_from("<II", bz, 0)
    cur = 8
    zones: list[dict[str, Any]] = []
    for idx in range(n_zones):
        zid = struct.unpack_from("<I", bz, cur)[0]
        x, y = struct.unpack_from("<dd", bz, cur + 4)
        cur += 25
        nl = struct.unpack_from("<H", bz, cur)[0]
        name = bz[cur + 2 : cur + 2 + nl].decode("utf-8", errors="replace")
        cur += 2 + nl
        cl = struct.unpack_from("<H", bz, cur)[0]
        _code = bz[cur + 2 : cur + 2 + cl].decode("utf-8", errors="replace")
        cur += 2 + cl
        surface_idx = struct.unpack_from("<I", bz, cur + 12)[0]
        cur += 135
        zones.append(
            {
                "zone_index": idx + 1,
                "zone_id": zid,
                "name": name,
                "x": x,
                "y": y,
                "surface_idx": surface_idx,
            }
        )
    if cur != len(bz):
        raise ValueError(f"Zone.bin.zst alignment mismatch: {cur} != {len(bz)}")

    # 3. LinkTypes (100)
    blt = _rd(zf, "Network/LinkType.bin.zst")
    _, n_lt = struct.unpack_from("<II", blt, 0)
    cur = 8
    link_types: list[dict[str, Any]] = []
    for _ in range(n_lt):
        lt_id = struct.unpack_from("<I", blt, cur)[0]
        cur += 8
        nl = struct.unpack_from("<H", blt, cur)[0]
        name = blt[cur + 2 : cur + 2 + nl].decode("utf-8", errors="replace")
        cur += 2 + nl
        cap_prt = struct.unpack_from("<I", blt, cur)[0]
        cur += 4
        ntsys = struct.unpack_from("<I", blt, cur)[0]
        tsys = list(struct.unpack_from(f"<{ntsys}I", blt, cur + 4))
        cur += 4 + 4 * ntsys
        tail = blt[cur : cur + 105]
        v0_prt = struct.unpack_from("<d", tail, 0)[0]
        vmax = struct.unpack_from("<d", tail, 8)[0]
        vmin = struct.unpack_from("<d", tail, 32)[0]
        rank = struct.unpack_from("<I", tail, 57)[0]
        num_lanes = struct.unpack_from("<I", tail, 69)[0]
        cur += 105
        link_types.append(
            {
                "link_type_id": lt_id,
                "name": name,
                "cap_prt": cap_prt,
                "v0_prt_kmh": v0_prt,
                "vmax_kmh": vmax,
                "vmin_kmh": vmin,
                "num_lanes": num_lanes if num_lanes <= 20 else 1,
                "rank": rank if rank <= 20 else 1,
                "tsys_indices": tsys,
                "car_allowed": 2 in tsys,
            }
        )
    if cur != len(blt):
        raise ValueError(f"LinkType.bin.zst alignment mismatch: {cur} != {len(blt)}")

    # 4. Directed Links (1372) with polyline vertices
    blk = _rd(zf, "Network/Link.bin.zst")
    _, n_links = struct.unpack_from("<II", blk, 0)

    def _is_valid_link_at(pos: int) -> bool:
        if pos == len(blk):
            return True
        if pos + 40 > len(blk):
            return False
        lid, nl = struct.unpack_from("<IH", blk, pos)
        if lid == 0 or lid > 1_000_000 or nl > 100:
            return False
        q = pos + 6 + nl
        if q + 36 > len(blk):
            return False
        lm, cap, v0, f, t, ntsys = struct.unpack_from("<dIdIII", blk, q)
        return (
            0.0 < lm < 100_000.0
            and cap <= 200_000
            and 0.0 <= v0 <= 250.0
            and 1 <= f <= n_nodes
            and 1 <= t <= n_nodes
            and 0 <= ntsys <= 6
        )

    cur = 8
    links: list[dict[str, Any]] = []
    for idx in range(n_links):
        lid, nl = struct.unpack_from("<IH", blk, cur)
        name = blk[cur + 6 : cur + 6 + nl].decode("utf-8", errors="replace")
        q = cur + 6 + nl
        length_m, cap_prt, v0_prt, fidx, tidx, ntsys = struct.unpack_from("<dIdIII", blk, q)
        tsys = list(struct.unpack_from(f"<{ntsys}I", blk, q + 32))
        q2 = q + 32 + 4 * ntsys
        flags, lt_id = struct.unpack_from("<II", blk, q2)
        num_lanes = blk[q2 + 8]
        num_poly = struct.unpack_from("<I", blk, q2 + 14)[0]
        shape_xy = [struct.unpack_from("<dd", blk, q2 + 18 + 16 * k) for k in range(num_poly)]
        p_after = q2 + 18 + 16 * num_poly
        num_z = struct.unpack_from("<I", blk, p_after)[0]
        shape_z = list(struct.unpack_from(f"<{num_z}d", blk, p_after + 4))
        nxt = p_after + 4 + 8 * num_z + 12
        while nxt <= len(blk):
            if blk[nxt - 1] == 0x22 and _is_valid_link_at(nxt):
                break
            nxt += 1
        if nxt > len(blk):
            raise ValueError(f"Could not find end of Link {idx} (id={lid})")
        cur = nxt

        t0_sec = (length_m / (v0_prt / 3.6)) if v0_prt > 0 else 0.0
        t0_min = t0_sec / 60.0 if v0_prt > 0 else 0.0

        links.append(
            {
                "link_index": idx + 1,
                "link_id": lid,
                "name": name,
                "from_node_index": fidx,
                "to_node_index": tidx,
                "from_node_id": nodes[fidx - 1]["node_id"],
                "to_node_id": nodes[tidx - 1]["node_id"],
                "link_type_id": lt_id,
                "length_m": length_m,
                "cap_prt": cap_prt,
                "v0_prt_kmh": v0_prt,
                "t0_prt_sec": t0_sec,
                "t0_prt_min": t0_min,
                "num_lanes": num_lanes,
                "flags": flags,
                "tsys_indices": tsys,
                "car_allowed": (2 in tsys) and (v0_prt > 0) and (cap_prt > 0),
                "shape_xy": shape_xy,
                "shape_z": shape_z,
            }
        )
    if cur != len(blk):
        raise ValueError(f"Link.bin.zst alignment mismatch: {cur} != {len(blk)}")

    # 5. Turns (3,992 directed link-to-link turns with constant t0 penalties & mode permissions)
    bt = _rd(zf, "Network/Turn.bin.zst")
    _, n_turns = struct.unpack_from("<II", bt, 0)
    orient_names = {0: "other", 1: "right", 2: "straight", 3: "left", 4: "uturn"}
    cur = 8
    turns: list[dict[str, Any]] = []
    for idx in range(n_turns):
        fl_idx, tl_idx, cap_prt, t0_sec = struct.unpack_from("<IIId", bt, cur)
        has_tsys_t0 = bt[cur + 20]
        p = cur + 21 + (16 if has_tsys_t0 else 0)
        ntsys = struct.unpack_from("<I", bt, p)[0]
        tsys = list(struct.unpack_from(f"<{ntsys}I", bt, p + 4))
        p2 = p + 4 + 4 * ntsys
        orient_code = bt[p2]
        tail_n = struct.unpack_from("<I", bt, p2 + 1)[0]
        cur = p2 + 5 + tail_n

        lf = links[fl_idx - 1]
        lt = links[tl_idx - 1]
        is_uturn = lf["link_id"] == lt["link_id"]
        turns.append(
            {
                "turn_index": idx + 1,
                "from_link_index": fl_idx,
                "to_link_index": tl_idx,
                "from_link_id": lf["link_id"],
                "to_link_id": lt["link_id"],
                "from_node_id": lf["from_node_id"],
                "via_node_id": lf["to_node_id"],
                "to_node_id": lt["to_node_id"],
                "orientation_code": orient_code,
                "orientation": "uturn" if is_uturn else orient_names.get(orient_code, "other"),
                "is_uturn": is_uturn,
                "cap_prt": cap_prt,
                "t0_prt_sec": t0_sec,
                "t0_prt_min": t0_sec / 60.0,
                "tsys_indices": tsys,
                "car_allowed": (2 in tsys) and lf["car_allowed"] and lt["car_allowed"],
            }
        )
    if cur != len(bt):
        raise ValueError(f"Turn.bin.zst alignment mismatch: {cur} != {len(bt)}")

    # 6. Connectors (556 directed = 278 pairs)
    bcn = _rd(zf, "Network/Connector.bin.zst")
    _, n_conns = struct.unpack_from("<II", bcn, 0)
    cur = 8
    connectors: list[dict[str, Any]] = []
    for idx in range(n_conns):
        zidx, nidx = struct.unpack_from("<II", bcn, cur)
        length_m = struct.unpack_from("<d", bcn, cur + 8)[0]
        cap_prt = struct.unpack_from("<I", bcn, cur + 16)[0]
        ntsys = struct.unpack_from("<I", bcn, cur + 36)[0]
        tsys = list(struct.unpack_from(f"<{ntsys}I", bcn, cur + 40))
        q2 = cur + 40 + 4 * ntsys
        _ctype = struct.unpack_from("<I", bcn, q2)[0]
        t0_slots = struct.unpack_from("<6I", bcn, q2 + 4)
        cur = q2 + 48

        # Slot 1 corresponds to TSys 2 (Car)
        t0_car_sec = t0_slots[1]
        direction = "origin" if (idx % 2 == 0) else "destination"
        connectors.append(
            {
                "directed_index": idx + 1,
                "connector_pair_index": (idx // 2) + 1,
                "direction": direction,
                "zone_index": zidx,
                "zone_id": zones[zidx - 1]["zone_id"],
                "zone_name": zones[zidx - 1]["name"],
                "node_index": nidx,
                "node_id": nodes[nidx - 1]["node_id"],
                "length_m": length_m,
                "cap_prt": cap_prt,
                "t0_prt_sec": t0_car_sec,
                "t0_prt_min": t0_car_sec / 60.0,
                "weight": 1,
                "tsys_indices": tsys,
                "car_allowed": 2 in tsys,
            }
        )
    if cur != len(bcn):
        raise ValueError(f"Connector.bin.zst alignment mismatch: {cur} != {len(bcn)}")

    return {
        "n_nodes": n_nodes,
        "n_zones": n_zones,
        "n_links": n_links,
        "n_turns": n_turns,
        "n_connectors": n_conns,
        "nodes": nodes,
        "zones": zones,
        "link_types": link_types,
        "links": links,
        "turns": turns,
        "connectors": connectors,
    }


def parse_truck_penalties(zf: zipfile.ZipFile, n_links: int) -> list[float]:
    """Decode sparse RLE link UDA GENOMFARTSSTRAFFLASTBIL (seconds penalty for trucks)."""
    uda_name = "Network/UDAs/LINK/GENOMFARTSSTRAFFLASTBIL.bin.zst"
    penalties = [0.0] * n_links
    if uda_name not in zf.namelist():
        return penalties
    b = _rd(zf, uda_name)
    # Header: ver(u4) + u16-len str("LINK") + u16-len str("GENOMFARTSSTRAFFLASTBIL") + type(u4) + flag(u4) + z0(u4)
    off = 4
    slen1 = struct.unpack_from("<H", b, off)[0]
    off += 2 + slen1
    slen2 = struct.unpack_from("<H", b, off)[0]
    off += 2 + slen2
    _tcode, flag, _z0 = struct.unpack_from("<3I", b, off)
    off += 12
    if flag != 1:
        return penalties
    runs: list[tuple[int, int]] = []
    while off + 12 <= len(b):
        skip, rlen, _pad = struct.unpack_from("<3I", b, off)
        off += 12
        runs.append((skip, rlen))
        if rlen == 0:
            break
    n_vals = sum(r for _, r in runs)
    if n_vals == 0:
        return penalties
    vals = struct.unpack_from(f"<{n_vals}i", b, off)
    pos = 0
    vi = 0
    for skip, rlen in runs:
        pos += skip
        for _ in range(rlen):
            if pos < n_links:
                penalties[pos] = float(vals[vi])
            pos += 1
            vi += 1
    return penalties


def parse_vdf_xml(zf: zipfile.ZipFile) -> dict[str, Any]:
    xml_txt = _rd(zf, "ProcedureSettings/ProcedureSettings.xml").decode("utf-8", errors="replace")
    root = ET.fromstring(xml_txt)
    parent_map = {c: p for p in root.iter() for c in p}

    link_vdfs: list[dict[str, Any]] = []
    conn_vdfs: list[dict[str, Any]] = []
    for elem in root.iter("VDFUNCTION"):
        par = parent_map.get(elem)
        if par is None:
            continue
        fid = int(elem.attrib.get("NO", "1"))
        vtype = elem.attrib.get("VDFUNCTIONTYPE", "BPR")
        c = float(elem.attrib.get("CAPACITYFACTOR", "1"))
        a = float(elem.attrib.get("BPR_A", "1"))
        b = float(elem.attrib.get("BPR_B", "2"))
        name = elem.attrib.get("NAME", "")
        entry = {
            "vdf_func_id": fid,
            "vdf_func_type_code": 1 if vtype == "BPR" else 0,
            "vdf_func_type_name": vtype,
            "c": c,
            "a": a,
            "b": b,
            "formula": "t_cur = t_0 * (1 + a * (vol / (c * cap))^b)" if vtype == "BPR" else vtype,
            "notes": f"Visum 24 ProcedureSettings.xml ({name})" if name else "Visum 24 ProcedureSettings.xml",
        }
        if par.tag == "LINKVDFUNCTIONSPARAMETERS":
            entry["object_type"] = "LINK"
            link_vdfs.append(entry)
        elif par.tag == "CONNECTORVDFUNCTIONSPARAMETERS":
            entry["object_type"] = "CONNECTOR"
            conn_vdfs.append(entry)

    lt_map = [2] * 100
    for attr in root.iter("ATTRIBUTE"):
        if attr.attrib.get("NAME") == "VDFUNCTIONNO_LINKTYPE":
            for it in attr:
                lt_id = int(it.attrib["SUBATTR1"])
                if 0 <= lt_id < 100:
                    lt_map[lt_id] = int(it.attrib["VALUE"])

    return {"link_vdfs": link_vdfs, "connector_vdfs": conn_vdfs, "link_type_to_vdf": lt_map}


def parse_volumes(
    zf: zipfile.ZipFile,
    seg_name: str,
    n_links: int,
    n_nodes: int,
    n_turns: int,
    n_conns: int,
) -> dict[str, list[float]]:
    bv = _rd(zf, f"AssignmentResults/AssignResult_Unfiltered_Volumes_{seg_name}.bin.zst")
    total_expected = n_links + n_nodes + n_turns + n_conns
    cur = 9
    vals: list[float] = []
    while len(vals) < total_expected:
        tag = bv[cur]
        cur += 1
        if tag == 0:
            vals.append(struct.unpack_from("<d", bv, cur)[0])
            cur += 8
        else:
            vals.extend([0.0] * tag)
    if len(vals) != total_expected:
        raise ValueError(f"Decoded {len(vals)} volume values, expected {total_expected}")

    i1 = n_links
    i2 = i1 + n_nodes
    i3 = i2 + n_turns
    return {
        "link_vols": vals[0:i1],
        "node_vols": vals[i1:i2],
        "turn_vols": vals[i2:i3],
        "connector_vols": vals[i3:total_expected],
    }


def parse_matrices_meta(zf: zipfile.ZipFile) -> list[dict[str, Any]]:
    bm = _rd(zf, "Matrices/Matrices.bin.zst")
    _, nmat = struct.unpack_from("<II", bm, 0)
    cur = 8
    out: list[dict[str, Any]] = []
    for _ in range(nmat):
        mid = struct.unpack_from("<I", bm, cur)[0]
        cur += 4
        cl = struct.unpack_from("<H", bm, cur)[0]
        code = bm[cur + 2 : cur + 2 + cl].decode("utf-8", errors="replace")
        cur += 2 + cl
        nl = struct.unpack_from("<H", bm, cur)[0]
        name = bm[cur + 2 : cur + 2 + nl].decode("utf-8", errors="replace")
        cur += 2 + nl
        mtype = struct.unpack_from("<I", bm, cur)[0]
        cur += 4
        fl = struct.unpack_from("<H", bm, cur)[0]
        cur += 2 + fl
        h17 = bm[cur : cur + 17]
        cur += 17
        mdt = struct.unpack_from("<I", h17, 13)[0]
        form_l = struct.unpack_from("<H", bm, cur)[0]
        formula = bm[cur + 2 : cur + 2 + form_l].decode("utf-8", errors="replace")
        cur += 2 + form_l + 41
        out.append(
            {
                "matrix_id": mid,
                "raw_code": code,
                "name": name.strip(),
                "mtype": mtype,
                "data_type": mdt,
                "formula": formula,
            }
        )
    if cur != len(bm):
        raise ValueError(f"Matrices.bin.zst alignment mismatch: {cur} != {len(bm)}")
    return out


def decode_matrix_bin(mb: bytes, expected_dim: int) -> dict[str, Any]:
    _, dim = struct.unpack_from("<II", mb, 0)
    if dim != expected_dim:
        raise ValueError(f"Matrix dim {dim} != {expected_dim}")
    rls = struct.unpack_from(f"<{dim}I", mb, 26)
    flags = mb[26 + 4 * dim : 26 + 5 * dim]
    v1 = struct.unpack_from(f"<{dim}d", mb, 26 + 5 * dim)
    v2 = struct.unpack_from(f"<{dim}d", mb, 26 + 5 * dim + 8 * dim)
    cur = 26 + 5 * dim + 16 * dim + 16
    rows: list[list[float]] = []
    for r in range(dim):
        fl, rl = flags[r], rls[r]
        if fl == 0:
            rows.append([0.0] * dim)
        elif fl == 1:
            raw = pa.CompressedInputStream(pa.BufferReader(mb[cur : cur + rl]), "zstd").read()
            rows.append(list(struct.unpack(f"<{dim}d", raw)))
            cur += rl + 16
        elif fl == 2:
            rows.append(list(struct.unpack_from(f"<{dim}d", mb, cur)))
            cur += rl + 16
        else:
            raise ValueError(f"Unknown matrix row flag {fl} at row {r}")
    if cur != len(mb):
        raise ValueError(f"Matrix payload alignment mismatch: {cur} != {len(mb)}")

    rsums = [sum(row) for row in rows]
    csums = [sum(rows[i][j] for i in range(dim)) for j in range(dim)]
    max_r_err = max(abs(rsums[i] - v1[i]) for i in range(dim))
    max_c_err = max(abs(csums[j] - v2[j]) for j in range(dim))
    diag_sum = sum(rows[i][i] for i in range(dim))
    return {
        "dim": dim,
        "values": rows,
        "total_sum": sum(rsums),
        "diag_sum": diag_sum,
        "max_row_sum_err": max_r_err,
        "max_col_sum_err": max_c_err,
    }


def parse_zone_polygons_geojson(
    zf: zipfile.ZipFile,
    zones: list[dict[str, Any]],
    totbil_rows: list[list[float]] | None = None,
) -> dict[str, Any]:
    """Reconstruct GIS zone polygons from Point/Edge/Face/Surface and convert to WGS84 GeoJSON."""
    bp = _rd(zf, "Network/Point.bin.zst")
    _, npts = struct.unpack_from("<II", bp, 0)
    pts = [struct.unpack_from("<Idd", bp, 8 + 20 * i) for i in range(npts)]

    be = _rd(zf, "Network/Edge.bin.zst")
    _, ned = struct.unpack_from("<II", be, 0)
    cur = 8
    edges = []
    for _ in range(ned):
        fp, tp, eid, nmid = struct.unpack_from("<IIII", be, cur)
        cur += 16
        mid = [struct.unpack_from("<dd", be, cur + 16 * k) for k in range(nmid)]
        cur += 16 * nmid
        edges.append((fp, tp, eid, mid))
    if cur != len(be):
        raise ValueError(f"Edge.bin.zst alignment mismatch: {cur} != {len(be)}")

    bf = _rd(zf, "Network/Face.bin.zst")
    _, nfc = struct.unpack_from("<II", bf, 0)
    cur = 8
    faces = []
    for _ in range(nfc):
        fid, ne = struct.unpack_from("<II", bf, cur)
        cur += 8
        elist = [struct.unpack_from("<IB", bf, cur + 5 * k) for k in range(ne)]
        cur += 5 * ne
        faces.append((fid, elist))
    if cur != len(bf):
        raise ValueError(f"Face.bin.zst alignment mismatch: {cur} != {len(bf)}")

    bs = _rd(zf, "Network/Surface.bin.zst")
    _, nsf = struct.unpack_from("<II", bs, 0)
    cur = 8
    surfs = []
    for _ in range(nsf):
        sid, nf = struct.unpack_from("<II", bs, cur)
        cur += 8
        flist = [struct.unpack_from("<IB", bs, cur + 5 * k) for k in range(nf)]
        cur += 5 * nf
        surfs.append((sid, flist))
    if cur != len(bs):
        raise ValueError(f"Surface.bin.zst alignment mismatch: {cur} != {len(bs)}")

    def _face_ring(fidx: int) -> list[tuple[float, float]]:
        _, elist = faces[fidx - 1]
        ring: list[tuple[float, float]] = []
        for eidx, d in elist:
            fp, tp, _, mid = edges[eidx - 1]
            seg = [(pts[fp - 1][1], pts[fp - 1][2])] + mid + [(pts[tp - 1][1], pts[tp - 1][2])]
            if d == 1:
                seg = list(reversed(seg))
            if not ring:
                ring.extend(seg)
            else:
                ring.extend(seg[1:])
        return ring

    to_wgs84 = Transformer.from_crs("EPSG:3006", "EPSG:4326", always_xy=True)

    def _reproject_coords(obj: Any) -> Any:
        if isinstance(obj, (list, tuple)) and len(obj) >= 2 and isinstance(obj[0], (int, float)):
            lon, lat = to_wgs84.transform(obj[0], obj[1])
            return [round(lon, 6), round(lat, 6)]
        return [_reproject_coords(item) for item in obj]

    def _clean_polygonal(geom: Any, min_part_m2: float = 500.0) -> Any:
        """Keep only valid Polygon/MultiPolygon parts above min_part_m2 (removes sliver/line artifacts)."""
        if geom.is_empty:
            return geom
        g = geom.buffer(0)
        parts: list[Polygon] = []
        if g.geom_type == "Polygon":
            parts = [g]
        elif g.geom_type == "MultiPolygon":
            parts = list(g.geoms)
        elif g.geom_type == "GeometryCollection":
            for sub in g.geoms:
                if sub.geom_type == "Polygon":
                    parts.append(sub)
                elif sub.geom_type == "MultiPolygon":
                    parts.extend(sub.geoms)
        kept = [p for p in parts if p.area >= min_part_m2]
        if not kept and parts:
            kept = [max(parts, key=lambda p: p.area)]
        return kept[0] if len(kept) == 1 else MultiPolygon(kept)

    # First build all raw SWEREF99_TM geometries
    raw_items: list[dict[str, Any]] = []
    for idx, z in enumerate(zones):
        sidx = z.get("surface_idx", 0)
        if not sidx or sidx > len(surfs):
            continue
        sid, flist = surfs[sidx - 1]
        outers = [_face_ring(fidx) for fidx, encl in flist if encl == 0]
        holes = [_face_ring(fidx) for fidx, encl in flist if encl == 1]
        if not outers:
            continue
        geom_tm = unary_union([Polygon(o).buffer(0) for o in outers])
        if holes:
            geom_tm = geom_tm.difference(unary_union([Polygon(h).buffer(0) for h in holes]))
        geom_tm = _clean_polygonal(geom_tm, min_part_m2=1.0)
        if geom_tm.is_empty:
            continue
        raw_items.append({"idx": idx, "zone": z, "sid": sid, "geom": geom_tm})

    # Resolve large overlaps (> 0.05 km^2 = 50,000 m^2): smaller/specific zones take
    # priority and are subtracted from larger surrounding zones (preserving all zone IDs).
    LARGE_OVERLAP_M2 = 50_000.0
    order = sorted(range(len(raw_items)), key=lambda i: raw_items[i]["geom"].area)
    bounds_cache = [it["geom"].bounds for it in raw_items]
    for pos_a in range(len(order)):
        ia = order[pos_a]
        ga = raw_items[ia]["geom"]
        ba = bounds_cache[ia]
        for pos_b in range(pos_a + 1, len(order)):
            ib = order[pos_b]
            bb = bounds_cache[ib]
            if ba[2] <= bb[0] or bb[2] <= ba[0] or ba[3] <= bb[1] or bb[3] <= ba[1]:
                continue
            gb = raw_items[ib]["geom"]
            if not ga.intersects(gb):
                continue
            inter_area = ga.intersection(gb).area
            if inter_area > LARGE_OVERLAP_M2:
                new_gb = _clean_polygonal(gb.difference(ga), min_part_m2=500.0)
                raw_items[ib]["geom"] = new_gb
                bounds_cache[ib] = new_gb.bounds

    features = []
    dim = len(zones)
    for item in raw_items:
        idx = item["idx"]
        z = item["zone"]
        sid = item["sid"]
        geom_tm = item["geom"]
        area_km2 = geom_tm.area / 1e6
        gm = mapping(geom_tm)
        gm_wgs84 = {"type": gm["type"], "coordinates": _reproject_coords(gm["coordinates"])}

        orig_trips = sum(totbil_rows[idx]) if totbil_rows else 0.0
        dest_trips = sum(totbil_rows[r][idx] for r in range(dim)) if totbil_rows else 0.0

        features.append(
            {
                "type": "Feature",
                "id": z["zone_id"],
                "geometry": gm_wgs84,
                "properties": {
                    "feature_type": "zone_polygon",
                    "zone_index": z["zone_index"],
                    "zone_id": z["zone_id"],
                    "name": z["name"],
                    "surface_id": sid,
                    "x": round(z["x"], 3),
                    "y": round(z["y"], 3),
                    "area_km2": round(area_km2, 4),
                    "totbil_origin_trips": round(orig_trips, 2),
                    "totbil_dest_trips": round(dest_trips, 2),
                },
            }
        )

    return {"type": "FeatureCollection", "features": features}


def write_csv(path: Path, fieldnames: list[str], rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)


# Curated car-modeling, potential-demand, skim, and alternative-mode generalized-cost matrices
SELECTED_MATRICES: dict[int, tuple[str, str]] = {
    # Primary Car Demand matrices
    201: ("TotBil", "Total daily car driver trips (Totalt antal resor med bil som förare)"),
    61: ("InternBil", "Internal municipal car trips (Kommunresor med bil)"),
    101: ("ExtBilKal", "Calibrated external car trips"),
    111: ("ExtBilYrkesKal", "Calibrated external & commercial car trips"),
    112: ("Lastbilsmatris", "Daily truck / HGV demand matrix"),
    # Car demand by trip purpose
    21: ("ArbTjaBil", "Work & business car trips"),
    22: ("SkolaBil", "School car trips"),
    23: ("LamnaHamtaBil", "Drop-off / pick-up car trips"),
    24: ("InkopBil", "Shopping car trips"),
    25: ("FritidBil", "Leisure car trips"),
    26: ("OvrigtBil", "Other purpose car trips"),
    # All-mode potential demand by trip purpose
    11: ("ArbTja", "All-mode potential demand: Work & business"),
    12: ("Skola", "All-mode potential demand: School"),
    13: ("LamnaHamta", "All-mode potential demand: Drop-off / pick-up"),
    14: ("Inkop", "All-mode potential demand: Shopping"),
    15: ("Fritid", "All-mode potential demand: Leisure"),
    16: ("Ovrigt", "All-mode potential demand: Other"),
    # Car travel-time, distance, and impedance skims (Daily + FM/EM/LT)
    211: ("TT0", "Free-flow car travel-time skim (t0 C, minutes)"),
    212: ("TTC", "Congested car travel-time skim (tCur C, minutes)"),
    213: ("IMP", "Car generalized impedance skim (Impedance C)"),
    214: ("DIS", "Car trip distance skim (Trip distance C, km)"),
    215: ("DID", "Car direct (crow-fly) distance skim (Direct distance C, km)"),
    311: ("TT0_FM", "Free-flow car travel-time skim — Morning peak (t0 Car_FM, min)"),
    312: ("TTC_FM", "Congested car travel-time skim — Morning peak (tCur Car_FM, min)"),
    411: ("TT0_EM", "Free-flow car travel-time skim — Afternoon peak (t0 Car_EM, min)"),
    412: ("TTC_EM", "Congested car travel-time skim — Afternoon peak (tCur Car_EM, min)"),
    511: ("TT0_LT", "Free-flow car travel-time skim — Off-peak (t0 Car_LT, min)"),
    512: ("TTC_LT", "Congested car travel-time skim — Off-peak (tCur Car_LT, min)"),
    # Alternative-mode generalized cost & skim matrices
    240: ("DIS_Generaliserat", "Alternative-mode / generalized distance cost matrix"),
    221: ("DIS_Cykel", "Alternative mode (Bicycle) distance skim"),
    222: ("TT_Cykel", "Alternative mode (Bicycle) travel-time skim"),
    226: ("DIS_Gang", "Alternative mode (Walk) distance skim"),
    231: ("IVT", "Alternative mode (PuT) in-vehicle time skim"),
    232: ("OWT", "Alternative mode (PuT) origin wait time skim"),
    233: ("TWT", "Alternative mode (PuT) transfer wait time skim"),
    234: ("WKT", "Alternative mode (PuT) walk time skim"),
    235: ("ACT", "Alternative mode (PuT) access time skim"),
    236: ("EGT", "Alternative mode (PuT) egress time skim"),
    237: ("NTR", "Alternative mode (PuT) number of transfers skim"),
}


def export_all(ver_path: Path, out_dir: Path) -> None:
    file_size = ver_path.stat().st_size
    with zipfile.ZipFile(ver_path, "r") as zf:
        header = parse_header(zf)
        net = parse_network(zf)
        vdf = parse_vdf_xml(zf)
        vols = parse_volumes(
            zf,
            seg_name="Car_FM",
            n_links=net["n_links"],
            n_nodes=net["n_nodes"],
            n_turns=net["n_turns"],
            n_conns=net["n_connectors"],
        )
        mats_meta = {m["matrix_id"]: m for m in parse_matrices_meta(zf)}

        out_dir.mkdir(parents=True, exist_ok=True)
        mat_dir = out_dir / "matrices"
        mat_dir.mkdir(parents=True, exist_ok=True)

        nodes_by_idx = {n["node_index"]: n for n in net["nodes"]}
        zones_by_idx = {z["zone_index"]: z for z in net["zones"]}
        lt_by_id = {lt["link_type_id"]: lt for lt in net["link_types"]}
        vdf_by_id = {v["vdf_func_id"]: v for v in vdf["link_vdfs"]}

        # 1. metadata.csv
        active_vdf = vdf_by_id.get(vdf["link_type_to_vdf"][2], vdf["link_vdfs"][0])
        meta_rows = [
            {"key": "source_file", "value": ver_path.name},
            {"key": "file_size_bytes", "value": file_size},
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
            {"key": "n_directed_connectors", "value": net["n_connectors"]},
            {"key": "n_matrices", "value": len(SELECTED_MATRICES)},
            {"key": "assigned_demand_matrix_id", "value": 201},
            {"key": "assigned_demand_matrix_code", "value": "TotBil"},
            {
                "key": "link_vdf_formula",
                "value": f"t_cur = t_0 * (1 + {active_vdf['a']} * (vol / ({active_vdf['c']} * cap))^{active_vdf['b']})",
            },
        ]
        write_csv(out_dir / "metadata.csv", ["key", "value"], meta_rows)

        # 2. nodes.csv
        node_rows = [
            {
                "node_index": n["node_index"],
                "node_id": n["node_id"],
                "x": f"{n['x']:.6f}",
                "y": f"{n['y']:.6f}",
                "z": f"{n['z']:.6f}",
                "assigned_node_turn_vol_prt": f"{vols['node_vols'][i]:.6f}",
            }
            for i, n in enumerate(net["nodes"])
        ]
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

        # 5. links.csv + link_geometry.csv (mirror single-direction polylines onto paired link)
        by_lid: dict[int, list[dict[str, Any]]] = {}
        for lk in net["links"]:
            by_lid.setdefault(lk["link_id"], []).append(lk)
        for pair in by_lid.values():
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
            fn = nodes_by_idx[lk["from_node_index"]]
            tn = nodes_by_idx[lk["to_node_index"]]
            lt = lt_by_id[lk["link_type_id"]]
            vf = vdf_by_id[vdf["link_type_to_vdf"][lk["link_type_id"]]]
            vol = vols["link_vols"][i]
            cap = lk["cap_prt"]
            t0_min = lk["t0_prt_min"]
            tcur_min = (
                t0_min * (1.0 + vf["a"] * (vol / (vf["c"] * cap)) ** vf["b"])
                if cap > 0 and vf["c"] > 0 and t0_min > 0
                else 0.0
            )

            pts_xy = [(fn["x"], fn["y"])] + lk["shape_xy"] + [(tn["x"], tn["y"])]
            wkt_coords = ", ".join(f"{x:.3f} {y:.3f}" for x, y in pts_xy)
            geom_len_m = sum(
                math.hypot(pts_xy[k + 1][0] - pts_xy[k][0], pts_xy[k + 1][1] - pts_xy[k][1])
                for k in range(len(pts_xy) - 1)
            )

            link_rows.append(
                {
                    "link_index": lk["link_index"],
                    "link_id": lid,
                    "dir_seq": seen_lid[lid],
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
                    "wkt_linestring": f"LINESTRING ({wkt_coords})",
                }
            )

            for seq, (px, py) in enumerate(pts_xy):
                if seq == 0:
                    vtype, pz = "start", fn["z"]
                elif seq == len(pts_xy) - 1:
                    vtype, pz = "end", tn["z"]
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

        # 5b. turns.csv
        turn_rows = [
            {
                "turn_index": t["turn_index"],
                "from_link_index": t["from_link_index"],
                "to_link_index": t["to_link_index"],
                "from_link_id": t["from_link_id"],
                "to_link_id": t["to_link_id"],
                "from_node_id": t["from_node_id"],
                "via_node_id": t["via_node_id"],
                "to_node_id": t["to_node_id"],
                "orientation_code": t["orientation_code"],
                "orientation": t["orientation"],
                "is_uturn": int(t["is_uturn"]),
                "cap_prt": t["cap_prt"],
                "t0_prt_sec": f"{t['t0_prt_sec']:.6f}",
                "t0_prt_min": f"{t['t0_prt_min']:.6f}",
                "car_allowed": int(t["car_allowed"]),
                "assigned_vol_prt": f"{vols['turn_vols'][i]:.6f}",
            }
            for i, t in enumerate(net["turns"])
        ]
        write_csv(
            out_dir / "turns.csv",
            [
                "turn_index",
                "from_link_index",
                "to_link_index",
                "from_link_id",
                "to_link_id",
                "from_node_id",
                "via_node_id",
                "to_node_id",
                "orientation_code",
                "orientation",
                "is_uturn",
                "cap_prt",
                "t0_prt_sec",
                "t0_prt_min",
                "car_allowed",
                "assigned_vol_prt",
            ],
            turn_rows,
        )

        # 5c. truck_link_penalties.csv (sparse through-traffic truck penalties from GENOMFARTSSTRAFFLASTBIL)
        truck_pen_sec = parse_truck_penalties(zf, net["n_links"])
        pen_rows = [
            {
                "link_index": lk["link_index"],
                "link_id": lk["link_id"],
                "from_node_id": lk["from_node_id"],
                "to_node_id": lk["to_node_id"],
                "penalty_sec": f"{truck_pen_sec[i]:.6f}",
                "penalty_min": f"{truck_pen_sec[i] / 60.0:.6f}",
            }
            for i, lk in enumerate(net["links"])
            if truck_pen_sec[i] > 0.0
        ]
        write_csv(
            out_dir / "truck_link_penalties.csv",
            ["link_index", "link_id", "from_node_id", "to_node_id", "penalty_sec", "penalty_min"],
            pen_rows,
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

        # 7. vdf_parameters.csv (place active LINK VDF #2 first so UI defaults to active BPR c=1,a=1,b=2)
        sorted_link_vdfs = sorted(vdf["link_vdfs"], key=lambda v: (0 if v["vdf_func_id"] == 2 else 1, v["vdf_func_id"]))
        vdf_rows = sorted_link_vdfs + vdf["connector_vdfs"]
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

        # 8. Matrices (wide 235x235 + long origin,destination,value) + matrices_index.csv
        zone_ids = [z["zone_id"] for z in net["zones"]]
        mat_index_rows = []
        totbil_rows: list[list[float]] | None = None
        for mid, (unique_code, desc) in SELECTED_MATRICES.items():
            m_entry = f"Matrices/Matrix{mid}.bin"
            if m_entry not in zf.namelist():
                continue
            mm = mats_meta[mid]
            dec = decode_matrix_bin(zf.read(m_entry), net["n_zones"])
            if mid == 201:
                totbil_rows = dec["values"]
            slug = _slugify(mm["name"] or unique_code)
            wide_name = f"matrix_{mid}_{unique_code}_{slug}_wide.csv"
            long_name = f"matrix_{mid}_{unique_code}_{slug}_long.csv"

            with (mat_dir / wide_name).open("w", encoding="utf-8", newline="") as f:
                w = csv.writer(f)
                w.writerow(["origin_zone_id"] + zone_ids)
                for i, zid in enumerate(zone_ids):
                    w.writerow([zid] + [f"{v:.8g}" for v in dec["values"][i]])

            with (mat_dir / long_name).open("w", encoding="utf-8", newline="") as f:
                w = csv.writer(f)
                w.writerow(["origin_zone_id", "destination_zone_id", "value"])
                for i, oz in enumerate(zone_ids):
                    row_vals = dec["values"][i]
                    for j, dz in enumerate(zone_ids):
                        w.writerow([oz, dz, f"{row_vals[j]:.8g}"])

            flat = [v for row in dec["values"] for v in row]
            nz = [v for v in flat if v != 0.0]
            mat_index_rows.append(
                {
                    "matrix_id": mid,
                    "code": unique_code,
                    "name": mm["name"],
                    "description": desc,
                    "dim": dec["dim"],
                    "total_sum": f"{dec['total_sum']:.6f}",
                    "diag_sum": f"{dec['diag_sum']:.6f}",
                    "nonzero_cells": len(nz),
                    "min_nonzero": f"{min(nz):.6f}" if nz else "0",
                    "max_value": f"{max(flat):.6f}",
                    "max_row_sum_err": f"{dec['max_row_sum_err']:.3e}",
                    "max_col_sum_err": f"{dec['max_col_sum_err']:.3e}",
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

        # 9. Zone boundary polygons GeoJSON (WGS84, RFC 7946)
        zone_polys_fc = parse_zone_polygons_geojson(zf, net["zones"], totbil_rows=totbil_rows)
        with (out_dir / "zone_polygons.geojson").open("w", encoding="utf-8") as f:
            json.dump(zone_polys_fc, f, ensure_ascii=False)


def main() -> None:
    parser = argparse.ArgumentParser(description="Extract car-modeling CSVs from PTV Visum 24 .ver files")
    parser.add_argument("ver_file", help="Path to Visum 24 .ver file")
    parser.add_argument("-o", "--output", default="output2026", help="Output directory")
    args = parser.parse_args()
    export_all(Path(args.ver_file), Path(args.output))
    print(f"Extraction complete: {args.ver_file} -> {args.output}/")


if __name__ == "__main__":
    main()
