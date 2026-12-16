#!/usr/bin/env python3
"""MapNet — Local & Ubuntu-deployable web viewer/editor for extracted PTV Visum car model data.

Runs locally with:
    python app.py

Deploys on Ubuntu with Gunicorn:
    gunicorn -w 2 -b 127.0.0.1:8000 app:app
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import os
import shutil
import tempfile
import uuid
from collections.abc import Iterator
from datetime import datetime
from io import StringIO
from operator import itemgetter
from pathlib import Path
from typing import Any

from flask import Flask, Response, jsonify, render_template, request, stream_with_context
from pyproj import CRS, Transformer

import ue_solver

BASE_DIR = Path(__file__).resolve().parent


def _load_dotenv(path: Path) -> None:
    """Load KEY=VALUE pairs from a local .env file without overriding existing env vars."""
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        if key:
            os.environ.setdefault(key, val)


_load_dotenv(BASE_DIR / ".env")

_DEFAULT_DATA_DIR = BASE_DIR / "output2026" if (BASE_DIR / "output2026").is_dir() else BASE_DIR / "output"
DATA_DIR = Path(os.environ.get("MAPNET_DATA_DIR", _DEFAULT_DATA_DIR))
BACKUP_DIR = DATA_DIR / "_backups"
CARTO_API_KEY = os.environ.get("CARTO_API_KEY", "")


def _build_basemaps() -> dict[str, dict[str, Any]]:
    """Build raster basemap tile configs with Carto API key appended."""
    q = f"?key={CARTO_API_KEY}" if CARTO_API_KEY else ""
    carto_attr = "&copy; OpenStreetMap contributors &copy; CARTO"
    return {
        "positron": {
            "label": "CartoDB Positron",
            "tiles": [f"https://basemaps.cartocdn.com/rastertiles/light_all/{{z}}/{{x}}/{{y}}.png{q}"],
            "attribution": carto_attr,
        },
        "positron_nolabels": {
            "label": "CartoDB Positron (No Labels)",
            "tiles": [f"https://basemaps.cartocdn.com/rastertiles/light_nolabels/{{z}}/{{x}}/{{y}}.png{q}"],
            "attribution": carto_attr,
        },
        "dark": {
            "label": "CartoDB Dark Matter",
            "tiles": [f"https://basemaps.cartocdn.com/rastertiles/dark_all/{{z}}/{{x}}/{{y}}.png{q}"],
            "attribution": carto_attr,
        },
        "dark_nolabels": {
            "label": "CartoDB Dark Matter (No Labels)",
            "tiles": [f"https://basemaps.cartocdn.com/rastertiles/dark_nolabels/{{z}}/{{x}}/{{y}}.png{q}"],
            "attribution": carto_attr,
        },
        "voyager": {
            "label": "CartoDB Voyager",
            "tiles": [f"https://basemaps.cartocdn.com/rastertiles/voyager/{{z}}/{{x}}/{{y}}.png{q}"],
            "attribution": carto_attr,
        },
        "osm": {
            "label": "OpenStreetMap Standard",
            "tiles": ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"],
            "attribution": "&copy; OpenStreetMap contributors",
        },
    }

app = Flask(
    __name__,
    template_folder=str(BASE_DIR / "templates"),
    static_folder=str(BASE_DIR / "static"),
)
app.config["TEMPLATES_AUTO_RELOAD"] = True


@app.before_request
def enforce_read_only_server():
    if request.endpoint is None or request.method in {"GET", "HEAD", "OPTIONS"}:
        return None
    if request.method == "POST" and request.endpoint in {"api_ue_run", "api_compute_skims"}:
        return None
    return jsonify({"error": "Server data is read-only"}), 403


def _build_transformers() -> tuple[Transformer, Transformer]:
    """Auto-detect source CRS from output/metadata.csv (RT90 EPSG:3021 or SWEREF99 EPSG:3006)."""
    meta_path = DATA_DIR / "metadata.csv"
    src_crs: Any = "EPSG:3021"
    if meta_path.exists():
        with meta_path.open("r", encoding="utf-8", newline="") as f:
            meta = {r["key"]: r["value"] for r in csv.DictReader(line.replace("\x00", "") for line in f)}
        cname = meta.get("crs_name", "")
        if "SWEREF99" in cname:
            src_crs = "EPSG:3006"
        elif "RT90" in cname:
            src_crs = "EPSG:3021"
        elif meta.get("crs_wkt"):
            src_crs = CRS.from_wkt(meta["crs_wkt"])
    return (
        Transformer.from_crs(src_crs, "EPSG:4326", always_xy=True),
        Transformer.from_crs("EPSG:4326", src_crs, always_xy=True),
    )


TO_WGS84, TO_RT90 = _build_transformers()


def _ensure_backup(path: Path) -> None:
    """Create a one-time backup of an original CSV before the first edit."""
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    rel = path.relative_to(DATA_DIR)
    bak_path = BACKUP_DIR / rel
    if not bak_path.exists() and path.exists():
        bak_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, bak_path)


def _read_csv(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(line.replace("\x00", "") for line in f)
        fieldnames = list(reader.fieldnames or [])
        rows = list(reader)
    return fieldnames, rows


def _write_csv_atomic(path: Path, fieldnames: list[str], rows: list[dict[str, Any]]) -> None:
    _ensure_backup(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=str(path.parent), suffix=".tmp")
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(rows)
        os.replace(tmp_path, path)
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        raise


def _parse_wkt_linestring(wkt: str) -> list[tuple[float, float]]:
    inner = wkt.strip()
    if inner.upper().startswith("LINESTRING"):
        inner = inner[inner.find("(") + 1 : inner.rfind(")")]
    pts: list[tuple[float, float]] = []
    for tok in inner.split(","):
        parts = tok.strip().split()
        if len(parts) >= 2:
            pts.append((float(parts[0]), float(parts[1])))
    return pts


def _to_lonlat_coords(pts_rt90: list[tuple[float, float]]) -> list[list[float]]:
    out = []
    for x, y in pts_rt90:
        lon, lat = TO_WGS84.transform(x, y)
        out.append([round(lon, 6), round(lat, 6)])
    return out


def _recompute_link_metrics(row: dict[str, str]) -> None:
    length_m = float(row["length_m"])
    v0 = float(row["v0_prt_kmh"])
    cap = float(row["cap_prt"])
    vol = float(row["assigned_vol_prt"])
    c = float(row["vdf_c"])
    a = float(row["vdf_a"])
    b = float(row["vdf_b"])

    t0_sec = (length_m / (v0 / 3.6)) if v0 > 0 else math.nan
    t0_min = t0_sec / 60.0 if not math.isnan(t0_sec) else math.nan
    tcur_min = (
        t0_min * (1.0 + a * (vol / (c * cap)) ** b)
        if cap > 0 and c > 0 and not math.isnan(t0_min)
        else math.nan
    )
    row["length_km"] = f"{length_m / 1000.0:.6f}"
    row["t0_prt_sec"] = f"{t0_sec:.6f}"
    row["t0_prt_min"] = f"{t0_min:.6f}"
    row["tcur_prt_min"] = f"{tcur_min:.6f}"


def _load_matrix_index() -> list[dict[str, str]]:
    _, rows = _read_csv(DATA_DIR / "matrices_index.csv")
    return rows


def _compute_primary_demand_totals() -> tuple[dict[str, str] | None, dict[int, float], dict[int, float]]:
    """Compute per-zone origin (row) and destination (col) trip totals from the primary car demand matrix."""
    idx_path = DATA_DIR / "matrices_index.csv"
    if not idx_path.exists():
        return None, {}, {}
    idx_rows = _load_matrix_index()
    if not idx_rows:
        return None, {}, {}
    by_code = {r["code"]: r for r in idx_rows}
    meta_row = None
    for preferred in ("TotBil", "AdjD", "C"):
        if preferred in by_code:
            meta_row = by_code[preferred]
            break
    if meta_row is None:
        meta_row = idx_rows[0]
    wide_path = DATA_DIR / meta_row["wide_csv"]
    if not wide_path.exists():
        return meta_row, {}, {}
    zone_ids, values = _read_wide_matrix(wide_path)
    n = len(zone_ids)
    orig_sums = {zone_ids[i]: sum(values[i]) for i in range(n)}
    dest_sums = {zone_ids[j]: sum(values[i][j] for i in range(n)) for j in range(n)}
    return meta_row, orig_sums, dest_sums


def _read_wide_matrix(path: Path) -> tuple[list[int], list[list[float]]]:
    with path.open("r", encoding="utf-8", newline="") as f:
        raw = list(csv.reader(f))
    zone_ids = [int(x) for x in raw[0][1:]]
    values = [[float(x) for x in r[1:]] for r in raw[1:]]
    return zone_ids, values


def _filtered_matrix_cells(
    zone_ids: list[int], values: list[list[float]]
) -> Iterator[tuple[int, int, float]]:
    origin_filter = request.args.get("origin", type=int)
    dest_filter = request.args.get("dest", type=int)
    nonzero_only = request.args.get("nonzero", default="0") == "1"
    for i, oz in enumerate(zone_ids):
        if origin_filter is not None and oz != origin_filter:
            continue
        for j, dz in enumerate(zone_ids):
            if dest_filter is not None and dz != dest_filter:
                continue
            val = values[i][j]
            if not nonzero_only or val != 0.0:
                yield oz, dz, val


def _write_matrix_both(meta_row: dict[str, str], zone_ids: list[int], values: list[list[float]]) -> None:
    wide_path = DATA_DIR / meta_row["wide_csv"]
    long_path = DATA_DIR / meta_row["long_csv"]
    _ensure_backup(wide_path)
    _ensure_backup(long_path)

    # Atomic write wide CSV
    fd, tmp_name = tempfile.mkstemp(dir=str(wide_path.parent), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(["origin_zone_id"] + zone_ids)
            for i, zid in enumerate(zone_ids):
                w.writerow([zid] + [f"{v:.8g}" for v in values[i]])
        os.replace(tmp_name, wide_path)
    except Exception:
        Path(tmp_name).unlink(missing_ok=True)
        raise

    # Atomic write long CSV
    fd, tmp_name = tempfile.mkstemp(dir=str(long_path.parent), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(["origin_zone_id", "destination_zone_id", "value"])
            for i, oz in enumerate(zone_ids):
                for j, dz in enumerate(zone_ids):
                    w.writerow([oz, dz, f"{values[i][j]:.8g}"])
        os.replace(tmp_name, long_path)
    except Exception:
        Path(tmp_name).unlink(missing_ok=True)
        raise

    # Update matrices_index.csv stats
    fieldnames, idx_rows = _read_csv(DATA_DIR / "matrices_index.csv")
    flat = [v for row in values for v in row]
    nz = [v for v in flat if v != 0.0]
    diag = sum(values[i][i] for i in range(len(zone_ids)))
    for r in idx_rows:
        if r["code"] == meta_row["code"]:
            r["total_sum"] = f"{sum(flat):.6f}"
            r["diag_sum"] = f"{diag:.6f}"
            r["nonzero_cells"] = str(len(nz))
            r["min_nonzero"] = f"{min(nz):.6f}" if nz else "0"
            r["max_value"] = f"{max(flat):.6f}"
    _write_csv_atomic(DATA_DIR / "matrices_index.csv", fieldnames, idx_rows)


# ---------------------------------------------------------------------------
# Pages
# ---------------------------------------------------------------------------

@app.route("/")
def index():
    try:
        asset_v = int(
            max(
                (BASE_DIR / "static" / "app.js").stat().st_mtime,
                (BASE_DIR / "static" / "style.css").stat().st_mtime,
            )
        )
    except OSError:
        asset_v = 1
    return render_template("index.html", basemaps=_build_basemaps(), asset_v=asset_v)


# ---------------------------------------------------------------------------
# Read Endpoints
# ---------------------------------------------------------------------------

@app.route("/api/metadata")
def api_metadata():
    _, rows = _read_csv(DATA_DIR / "metadata.csv")
    meta = {r["key"]: r["value"] for r in rows}
    _, lt_rows = _read_csv(DATA_DIR / "link_types.csv")
    active_lt = [r for r in lt_rows if int(r["used_link_count"]) > 0 or r["name"]]
    _, vdf_rows = _read_csv(DATA_DIR / "vdf_parameters.csv")
    mat_rows = _load_matrix_index()
    mat_codes = {r["code"] for r in mat_rows}
    has_timeperiods = all(c in mat_codes for c in ("TotBil_FM", "TotBil_EM", "TotBil_LT"))
    truck_map = {
        car_c: tr_c
        for car_c, tr_c in ue_solver.CAR_TO_TRUCK_MATRIX.items()
        if car_c in mat_codes and tr_c in mat_codes
    }
    if has_timeperiods and all(c in mat_codes for c in ("Lastbilsmatris_FM", "Lastbilsmatris_EM", "Lastbilsmatris_LT")):
        truck_map["DAILY_COMPOSITE"] = "FM/EM/LT trucks"
    has_multimodal_alt = ("TT_Cykel" in mat_codes) or ("IVT" in mat_codes)
    if has_multimodal_alt:
        alt_mode_desc = "min(Bike [TT_Cykel], PuT [IVT+OWT+TWT+WKT+ACT+EGT])"
    elif "PuTtimes" in mat_codes:
        alt_mode_desc = "PuTtimes (CSV)"
    else:
        alt_mode_desc = "2.0 × untolled base car time"
    return jsonify(
        {
            "metadata": meta,
            "link_types": active_lt,
            "vdf_parameters": vdf_rows,
            "matrices": mat_rows,
            "has_backups": False,
            "has_zone_polygons": (DATA_DIR / "zone_polygons.geojson").exists(),
            "has_turns": (DATA_DIR / "turns.csv").exists(),
            "has_timeperiods": has_timeperiods,
            "has_multimodal_alt": has_multimodal_alt,
            "alt_mode_description": alt_mode_desc,
            "truck_matrix_map": truck_map,
            "base_c_factor": 1.0,
            "read_only_server": True,
        }
    )


@app.route("/api/network")
def api_network():
    """Return GeoJSON FeatureCollections (WGS84) for links, nodes, zones, and connectors."""
    _, node_rows = _read_csv(DATA_DIR / "nodes.csv")
    _, zone_rows = _read_csv(DATA_DIR / "zones.csv")
    _, link_rows = _read_csv(DATA_DIR / "links.csv")
    _, conn_rows = _read_csv(DATA_DIR / "connectors.csv")

    prev_c = max(_get_ue_prev_c_factor(), 1e-9)

    node_features = []
    for r in node_rows:
        x, y = float(r["x"]), float(r["y"])
        lon, lat = TO_WGS84.transform(x, y)
        node_features.append(
            {
                "type": "Feature",
                "id": int(r["node_id"]),
                "geometry": {"type": "Point", "coordinates": [round(lon, 6), round(lat, 6)]},
                "properties": {
                    "feature_type": "node",
                    "node_index": int(r["node_index"]),
                    "node_id": int(r["node_id"]),
                    "x": x,
                    "y": y,
                    "z": float(r["z"]),
                    "assigned_node_turn_vol_prt": 0.0,
                },
            }
        )

    zone_polygons_fc: dict[str, Any] = {"type": "FeatureCollection", "features": []}
    zp_path = DATA_DIR / "zone_polygons.geojson"
    poly_areas_by_id: dict[int, float] = {}
    if zp_path.exists():
        with zp_path.open("r", encoding="utf-8") as f:
            zone_polygons_fc = json.load(f)
        for feat in zone_polygons_fc.get("features", []):
            props = feat.get("properties") or {}
            if "zone_id" in props:
                poly_areas_by_id[int(props["zone_id"])] = float(props.get("area_km2", 0.0))

    dm_meta, orig_sums, dest_sums = _compute_primary_demand_totals()
    dm_id = int(dm_meta["matrix_id"]) if dm_meta else None
    dm_code = dm_meta["code"] if dm_meta else ""
    dm_name = dm_meta["name"] if dm_meta else ""

    for feat in zone_polygons_fc.get("features", []):
        props = feat.get("properties")
        if isinstance(props, dict) and "zone_id" in props:
            zid = int(props["zone_id"])
            props["demand_matrix_id"] = dm_id
            props["demand_matrix_code"] = dm_code
            props["demand_matrix_name"] = dm_name
            props["origin_trips"] = round(orig_sums.get(zid, 0.0), 2)
            props["dest_trips"] = round(dest_sums.get(zid, 0.0), 2)

    zone_features = []
    for r in zone_rows:
        x, y = float(r["x"]), float(r["y"])
        lon, lat = TO_WGS84.transform(x, y)
        zid = int(r["zone_id"])
        has_poly = zid in poly_areas_by_id
        zone_features.append(
            {
                "type": "Feature",
                "id": zid,
                "geometry": {"type": "Point", "coordinates": [round(lon, 6), round(lat, 6)]},
                "properties": {
                    "feature_type": "zone",
                    "zone_index": int(r["zone_index"]),
                    "zone_id": zid,
                    "name": r["name"],
                    "label": f"{r['zone_id']} {r['name']}".strip(),
                    "x": x,
                    "y": y,
                    "has_polygon": has_poly,
                    "area_km2": round(poly_areas_by_id[zid], 4) if has_poly else None,
                    "demand_matrix_id": dm_id,
                    "demand_matrix_code": dm_code,
                    "demand_matrix_name": dm_name,
                    "origin_trips": round(orig_sums.get(zid, 0.0), 2),
                    "dest_trips": round(dest_sums.get(zid, 0.0), 2),
                },
            }
        )

    link_features = []
    for r in link_rows:
        pts_rt90 = _parse_wkt_linestring(r["wkt_linestring"])
        coords = _to_lonlat_coords(pts_rt90)
        cap = float(r["cap_prt"])
        vdf_c = round(float(r["vdf_c"]) / prev_c, 6)
        t0 = float(r["t0_prt_min"])
        link_features.append(
            {
                "type": "Feature",
                "id": int(r["link_index"]),
                "geometry": {"type": "LineString", "coordinates": coords},
                "properties": {
                    "feature_type": "link",
                    "link_index": int(r["link_index"]),
                    "link_id": int(r["link_id"]),
                    "dir_seq": int(r["dir_seq"]),
                    "name": r["name"],
                    "from_node_id": int(r["from_node_id"]),
                    "to_node_id": int(r["to_node_id"]),
                    "link_type_id": int(r["link_type_id"]),
                    "link_type_name": r["link_type_name"],
                    "length_m": float(r["length_m"]),
                    "length_km": float(r["length_km"]),
                    "geom_length_m": float(r["geom_length_m"]),
                    "v0_prt_kmh": float(r["v0_prt_kmh"]),
                    "t0_prt_sec": float(r["t0_prt_sec"]),
                    "t0_prt_min": t0,
                    "cap_prt": cap,
                    "num_lanes": int(r["num_lanes"]),
                    "vdf_func_id": int(r["vdf_func_id"]),
                    "vdf_func_type": r["vdf_func_type"],
                    "vdf_c": vdf_c,
                    "vdf_a": float(r["vdf_a"]),
                    "vdf_b": float(r["vdf_b"]),
                    "toll_sek": float(r.get("toll_sek") or 0.0),
                    "assigned_vol_prt": 0.0,
                    "tcur_prt_min": t0,
                    "tgen_prt_min": t0,
                    "delay_min": 0.0,
                    "vc_ratio": 0.0,
                    "num_intermediate_points": int(r["num_intermediate_points"]),
                },
            }
        )

    conn_features = []
    for r in conn_rows:
        pts_rt90 = _parse_wkt_linestring(r["wkt_linestring"])
        coords = _to_lonlat_coords(pts_rt90)
        conn_features.append(
            {
                "type": "Feature",
                "id": int(r["directed_index"]),
                "geometry": {"type": "LineString", "coordinates": coords},
                "properties": {
                    "feature_type": "connector",
                    "directed_index": int(r["directed_index"]),
                    "connector_pair_index": int(r["connector_pair_index"]),
                    "direction": r["direction"],
                    "zone_id": int(r["zone_id"]),
                    "zone_name": r["zone_name"],
                    "node_id": int(r["node_id"]),
                    "length_m": float(r["length_m"]),
                    "cap_prt": int(r["cap_prt"]),
                    "t0_prt_sec": float(r["t0_prt_sec"]),
                    "t0_prt_min": float(r["t0_prt_min"]),
                    "assigned_vol_prt": 0.0,
                },
            }
        )

    turns_list = []
    turns_path = DATA_DIR / "turns.csv"
    if turns_path.exists():
        _, turn_rows = _read_csv(turns_path)
        for r in turn_rows:
            turns_list.append(
                {
                    "turn_index": int(r["turn_index"]),
                    "from_node_id": int(r["from_node_id"]),
                    "via_node_id": int(r["via_node_id"]),
                    "to_node_id": int(r["to_node_id"]),
                    "from_link_index": int(r["from_link_index"]),
                    "to_link_index": int(r["to_link_index"]),
                    "from_link_id": int(r["from_link_id"]),
                    "to_link_id": int(r["to_link_id"]),
                    "orientation": r.get("orientation", "other"),
                    "is_uturn": int(r.get("is_uturn", 0)) == 1,
                    "t0_prt_sec": float(r.get("t0_prt_sec", 0.0)),
                    "car_allowed": int(r.get("car_allowed", 1)) == 1,
                    "vol": 0.0,
                }
            )

    return jsonify(
        {
            "links": {"type": "FeatureCollection", "features": link_features},
            "nodes": {"type": "FeatureCollection", "features": node_features},
            "zones": {"type": "FeatureCollection", "features": zone_features},
            "zone_polygons": zone_polygons_fc,
            "connectors": {"type": "FeatureCollection", "features": conn_features},
            "turns": turns_list,
        }
    )


@app.route("/api/matrices/<code>")
def api_matrix_get(code: str):
    """Query a matrix by code with optional origin_zone / dest_zone filters."""
    idx_rows = _load_matrix_index()
    meta_row = next((r for r in idx_rows if r["code"] == code), None)
    if not meta_row:
        return jsonify({"error": f"Unknown matrix code: {code}"}), 404

    _, zone_rows = _read_csv(DATA_DIR / "zones.csv")
    zone_names = {int(z["zone_id"]): z["name"] for z in zone_rows}
    zone_ids, values = _read_wide_matrix(DATA_DIR / meta_row["wide_csv"])

    limit = min(request.args.get("limit", default=500, type=int), 5000)

    entries = [
        {
            "origin_zone_id": oz,
            "origin_name": zone_names.get(oz, ""),
            "destination_zone_id": dz,
            "destination_name": zone_names.get(dz, ""),
            "value": val,
        }
        for oz, dz, val in _filtered_matrix_cells(zone_ids, values)
    ]

    entries.sort(key=lambda e: e["value"], reverse=True)
    return jsonify(
        {
            "meta": meta_row,
            "zone_ids": zone_ids,
            "total_matching": len(entries),
            "entries": entries[:limit],
        }
    )


@app.route("/api/matrices/<code>/export")
def api_matrix_export(code: str):
    """Export all matching matrix cells in descending value order."""
    meta_row = next((r for r in _load_matrix_index() if r["code"] == code), None)
    if not meta_row:
        return jsonify({"error": f"Unknown matrix code: {code}"}), 404

    zone_ids, values = _read_wide_matrix(DATA_DIR / meta_row["wide_csv"])
    cells = sorted(_filtered_matrix_cells(zone_ids, values), key=itemgetter(2), reverse=True)
    output = StringIO()
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(["origin_zone_id", "destination_zone_id", "value"])
    writer.writerows(cells)
    return Response(output.getvalue(), mimetype="text/csv")


@app.route("/api/matrices/<code>/desire_lines")
def api_matrix_desire_lines(code: str):
    """Return GeoJSON LineStrings for a selected zone or top network-wide OD pairs."""
    zone_id = request.args.get("zone_id", type=int)
    direction = request.args.get("direction", default="outgoing")  # outgoing | incoming | all
    top_n = min(request.args.get("top", default=50, type=int), 300)

    idx_rows = _load_matrix_index()
    meta_row = next((r for r in idx_rows if r["code"] == code), None)
    if not meta_row:
        return jsonify({"error": f"Unknown matrix code: {code}"}), 404

    _, zone_rows = _read_csv(DATA_DIR / "zones.csv")
    z_coords: dict[int, list[float]] = {}
    z_names: dict[int, str] = {}
    for z in zone_rows:
        zid = int(z["zone_id"])
        lon, lat = TO_WGS84.transform(float(z["x"]), float(z["y"]))
        z_coords[zid] = [round(lon, 6), round(lat, 6)]
        z_names[zid] = z["name"]

    zone_ids, values = _read_wide_matrix(DATA_DIR / meta_row["wide_csv"])

    pairs = []
    if zone_id is not None:
        if zone_id not in zone_ids:
            return jsonify({"error": f"Unknown zone_id: {zone_id}"}), 404
        z_idx = zone_ids.index(zone_id)
        for k, other_zid in enumerate(zone_ids):
            if other_zid == zone_id:
                continue
            val = values[z_idx][k] if direction == "outgoing" else values[k][z_idx]
            if val > 0:
                oz, dz = (zone_id, other_zid) if direction == "outgoing" else (other_zid, zone_id)
                pairs.append((val, oz, dz))
    else:
        for i, oz in enumerate(zone_ids):
            row = values[i]
            for j, dz in enumerate(zone_ids):
                if i == j:
                    continue
                val = row[j]
                if val > 0:
                    pairs.append((val, oz, dz))

    pairs.sort(reverse=True)
    pairs = pairs[:top_n]
    max_val = pairs[0][0] if pairs else 1.0

    features = []
    for val, oz, dz in pairs:
        features.append(
            {
                "type": "Feature",
                "geometry": {"type": "LineString", "coordinates": [z_coords[oz], z_coords[dz]]},
                "properties": {
                    "feature_type": "desire",
                    "matrix_code": code,
                    "origin_zone_id": oz,
                    "origin_name": z_names.get(oz, ""),
                    "destination_zone_id": dz,
                    "destination_name": z_names.get(dz, ""),
                    "value": round(val, 4),
                    "norm": round(val / max_val, 4) if max_val > 0 else 0.0,
                },
            }
        )

    return jsonify({"type": "FeatureCollection", "features": features, "max_value": max_val})


# ---------------------------------------------------------------------------
# Edit / Mutation Endpoints (Atomic CSV Persistence + Auto Backup)
# ---------------------------------------------------------------------------

@app.route("/api/links/<int:link_index>", methods=["PATCH"])
def api_update_link(link_index: int):
    payload = request.get_json(force=True) or {}
    fieldnames, rows = _read_csv(DATA_DIR / "links.csv")
    _, lt_rows = _read_csv(DATA_DIR / "link_types.csv")
    lt_names = {int(r["link_type_id"]): r["name"] for r in lt_rows}

    target = next((r for r in rows if int(r["link_index"]) == link_index), None)
    if not target:
        return jsonify({"error": f"Link index {link_index} not found"}), 404

    editable_floats = ("length_m", "v0_prt_kmh", "vdf_c", "vdf_a", "vdf_b")
    editable_ints = ("cap_prt", "num_lanes", "link_type_id")
    for k in editable_floats:
        if k in payload:
            val = float(payload[k])
            if k in ("length_m", "v0_prt_kmh", "vdf_c") and val <= 0:
                return jsonify({"error": f"{k} must be > 0"}), 400
            target[k] = f"{val:.6f}"
    for k in editable_ints:
        if k in payload:
            val = int(payload[k])
            if k == "cap_prt" and val <= 0:
                return jsonify({"error": "cap_prt must be > 0"}), 400
            target[k] = str(val)
    if "link_type_id" in payload:
        target["link_type_name"] = lt_names.get(int(target["link_type_id"]), "")
    if "name" in payload:
        target["name"] = str(payload["name"])

    _recompute_link_metrics(target)
    _write_csv_atomic(DATA_DIR / "links.csv", fieldnames, rows)
    return jsonify({"status": "ok", "link": target})


@app.route("/api/connectors/<int:directed_index>", methods=["PATCH"])
def api_update_connector(directed_index: int):
    payload = request.get_json(force=True) or {}
    fieldnames, rows = _read_csv(DATA_DIR / "connectors.csv")
    target = next((r for r in rows if int(r["directed_index"]) == directed_index), None)
    if not target:
        return jsonify({"error": f"Connector {directed_index} not found"}), 404

    if "length_m" in payload:
        lm = float(payload["length_m"])
        target["length_m"] = f"{lm:.6f}"
        target["length_km"] = f"{lm / 1000.0:.6f}"
    if "t0_prt_sec" in payload:
        sec = float(payload["t0_prt_sec"])
        target["t0_prt_sec"] = f"{sec:g}"
        target["t0_prt_min"] = f"{sec / 60.0:.6f}"
    if "cap_prt" in payload:
        target["cap_prt"] = str(int(payload["cap_prt"]))

    _write_csv_atomic(DATA_DIR / "connectors.csv", fieldnames, rows)
    return jsonify({"status": "ok", "connector": target})


@app.route("/api/zones/<int:zone_id>", methods=["PATCH"])
def api_update_zone(zone_id: int):
    payload = request.get_json(force=True) or {}
    fieldnames, rows = _read_csv(DATA_DIR / "zones.csv")
    target = next((r for r in rows if int(r["zone_id"]) == zone_id), None)
    if not target:
        return jsonify({"error": f"Zone {zone_id} not found"}), 404

    if "name" in payload:
        target["name"] = str(payload["name"])
    if "x" in payload and "y" in payload:
        target["x"] = f"{float(payload['x']):.6f}"
        target["y"] = f"{float(payload['y']):.6f}"
    elif "lon" in payload and "lat" in payload:
        x, y = TO_RT90.transform(float(payload["lon"]), float(payload["lat"]))
        target["x"] = f"{x:.6f}"
        target["y"] = f"{y:.6f}"

    _write_csv_atomic(DATA_DIR / "zones.csv", fieldnames, rows)
    return jsonify({"status": "ok", "zone": target})


@app.route("/api/nodes/<int:node_id>", methods=["PATCH"])
def api_update_node(node_id: int):
    payload = request.get_json(force=True) or {}
    fieldnames, rows = _read_csv(DATA_DIR / "nodes.csv")
    target = next((r for r in rows if int(r["node_id"]) == node_id), None)
    if not target:
        return jsonify({"error": f"Node {node_id} not found"}), 404

    if "x" in payload and "y" in payload:
        target["x"] = f"{float(payload['x']):.6f}"
        target["y"] = f"{float(payload['y']):.6f}"
    elif "lon" in payload and "lat" in payload:
        x, y = TO_RT90.transform(float(payload["lon"]), float(payload["lat"]))
        target["x"] = f"{x:.6f}"
        target["y"] = f"{y:.6f}"
    if "z" in payload:
        target["z"] = f"{float(payload['z']):.6f}"

    _write_csv_atomic(DATA_DIR / "nodes.csv", fieldnames, rows)
    return jsonify({"status": "ok", "node": target})


@app.route("/api/vdf", methods=["PATCH"])
def api_update_vdf():
    """Update LINK BPR parameters (c, a, b) in vdf_parameters.csv and optionally all links."""
    payload = request.get_json(force=True) or {}
    c = float(payload["c"])
    a = float(payload["a"])
    b = float(payload["b"])
    apply_all = bool(payload.get("apply_to_all_links", True))
    if c <= 0 or a < 0 or b <= 0:
        return jsonify({"error": "Invalid BPR parameters (require c>0, a>=0, b>0)"}), 400

    vfields, vrows = _read_csv(DATA_DIR / "vdf_parameters.csv")
    for r in vrows:
        if r["object_type"] == "LINK":
            r["c"] = f"{c:g}"
            r["a"] = f"{a:g}"
            r["b"] = f"{b:g}"
    _write_csv_atomic(DATA_DIR / "vdf_parameters.csv", vfields, vrows)

    updated_links = 0
    if apply_all:
        lfields, lrows = _read_csv(DATA_DIR / "links.csv")
        for r in lrows:
            r["vdf_c"] = f"{c:.6f}"
            r["vdf_a"] = f"{a:.6f}"
            r["vdf_b"] = f"{b:.6f}"
            _recompute_link_metrics(r)
            updated_links += 1
        _write_csv_atomic(DATA_DIR / "links.csv", lfields, lrows)

    return jsonify({"status": "ok", "c": c, "a": a, "b": b, "updated_links": updated_links})


@app.route("/api/matrices/<code>/cell", methods=["PATCH"])
def api_update_matrix_cell(code: str):
    payload = request.get_json(force=True) or {}
    oz = int(payload["origin_zone_id"])
    dz = int(payload["destination_zone_id"])
    val = float(payload["value"])

    idx_rows = _load_matrix_index()
    meta_row = next((r for r in idx_rows if r["code"] == code), None)
    if not meta_row:
        return jsonify({"error": f"Unknown matrix code: {code}"}), 404

    zone_ids, values = _read_wide_matrix(DATA_DIR / meta_row["wide_csv"])
    if oz not in zone_ids or dz not in zone_ids:
        return jsonify({"error": f"Invalid zone pair ({oz}, {dz})"}), 400
    i, j = zone_ids.index(oz), zone_ids.index(dz)
    values[i][j] = val
    _write_matrix_both(meta_row, zone_ids, values)
    return jsonify({"status": "ok", "code": code, "origin_zone_id": oz, "destination_zone_id": dz, "value": val})


@app.route("/api/bookmarks", methods=["GET"])
def api_get_bookmarks():
    bm_path = DATA_DIR / "bookmarks.json"
    if not bm_path.exists():
        return jsonify({"bookmarks": []})
    with bm_path.open("r", encoding="utf-8") as f:
        return jsonify({"bookmarks": json.load(f)})


@app.route("/api/bookmarks", methods=["POST"])
def api_add_bookmark():
    payload = request.get_json(force=True) or {}
    label = str(payload.get("label", "")).strip()
    kind = str(payload.get("kind", "")).strip()
    if not label or kind not in ("view", "link", "zone", "node", "connector"):
        return jsonify({"error": "Invalid bookmark label or kind"}), 400

    bm_path = DATA_DIR / "bookmarks.json"
    bookmarks = json.loads(bm_path.read_text(encoding="utf-8")) if bm_path.exists() else []
    item: dict[str, Any] = {"id": uuid.uuid4().hex[:8], "label": label, "kind": kind}
    if kind == "view":
        item["center"] = payload.get("center")
        item["zoom"] = float(payload.get("zoom", 12.0))
    else:
        item["target_id"] = int(payload["target_id"])
    bookmarks.append(item)
    bm_path.write_text(json.dumps(bookmarks, ensure_ascii=False, indent=2), encoding="utf-8")
    return jsonify({"status": "ok", "bookmark": item, "bookmarks": bookmarks})


@app.route("/api/bookmarks/<bm_id>", methods=["DELETE"])
def api_delete_bookmark(bm_id: str):
    bm_path = DATA_DIR / "bookmarks.json"
    if not bm_path.exists():
        return jsonify({"bookmarks": []})
    bookmarks = json.loads(bm_path.read_text(encoding="utf-8"))
    bookmarks = [b for b in bookmarks if b.get("id") != bm_id]
    bm_path.write_text(json.dumps(bookmarks, ensure_ascii=False, indent=2), encoding="utf-8")
    return jsonify({"status": "ok", "bookmarks": bookmarks})


def _get_ue_prev_c_factor() -> float:
    state_path = DATA_DIR / "_ue_state.json"
    if state_path.exists():
        try:
            data = json.loads(state_path.read_text(encoding="utf-8"))
            val = float(data.get("c_factor", 1.0))
            if val > 0:
                return val
        except Exception:
            pass
    return 1.0


@app.route("/api/ue/run", methods=["POST"])
def api_ue_run():
    """Run Wardrop User Equilibrium (Frank-Wolfe + Armijo) streaming NDJSON per iteration."""
    payload = request.get_json(force=True) or {}
    matrix_code = str(payload.get("matrix_code", "")).strip()
    if not matrix_code:
        idx_rows = _load_matrix_index()
        by_code = {r["code"]: r for r in idx_rows}
        for pref in ("TotBil", "AdjD", "C"):
            if pref in by_code:
                matrix_code = pref
                break
        if not matrix_code and idx_rows:
            matrix_code = idx_rows[0]["code"]

    try:
        c_factor = float(payload.get("c_factor", 8.0 if matrix_code == "TotBil" else 1.0))
        max_iter = int(payload.get("max_iter", 100))
        rel_tol = float(payload.get("rel_tol", 1e-4))
        armijo_sigma = float(payload.get("armijo_sigma", 0.1))
        armijo_beta = float(payload.get("armijo_beta", 0.5))
        use_turns = bool(payload.get("use_turns", True))
        include_trucks = bool(payload.get("include_trucks", False))
        truck_pcu = float(payload.get("truck_pcu", 1.0))
        vot_sek_per_h = float(payload.get("vot_sek_per_h", 120.0))
        elastic_demand = bool(payload.get("elastic_demand", False))
        theta = float(payload.get("theta", 0.05))
        max_outer_iter = int(payload.get("max_outer_iter", 15))
        elastic_tol = float(payload.get("elastic_tol", 1e-3))
    except (TypeError, ValueError) as exc:
        return jsonify({"error": f"Invalid numeric parameter: {exc}"}), 400

    if c_factor <= 0:
        return jsonify({"error": "Capacity factor c must be > 0"}), 400
    if truck_pcu <= 0:
        return jsonify({"error": "Truck PCU factor must be > 0"}), 400
    if vot_sek_per_h <= 0:
        return jsonify({"error": "Value of Time (VoT) must be > 0"}), 400
    if elastic_demand and theta <= 0:
        return jsonify({"error": "Logit parameter theta must be > 0"}), 400
    if elastic_demand and (max_outer_iter < 1 or max_outer_iter > 100):
        return jsonify({"error": "Max outer elastic iterations must be between 1 and 100"}), 400
    if elastic_demand and elastic_tol <= 0:
        return jsonify({"error": "Elastic demand tolerance must be > 0"}), 400
    if max_iter < 1 or max_iter > 2000:
        return jsonify({"error": "Max iterations must be between 1 and 2000"}), 400
    if rel_tol <= 0:
        return jsonify({"error": "Relative error tolerance must be > 0"}), 400
    if not (0.0 < armijo_sigma < 1.0):
        return jsonify({"error": "Armijo sigma must be between 0 and 1"}), 400
    if not (0.0 < armijo_beta < 1.0):
        return jsonify({"error": "Armijo beta must be between 0 and 1"}), 400

    prev_c = _get_ue_prev_c_factor()
    overrides = payload.get("overrides") if isinstance(payload.get("overrides"), dict) else None
    is_daily_composite = matrix_code == "DAILY_COMPOSITE"
    idx_codes = {r["code"] for r in _load_matrix_index()}
    if is_daily_composite:
        if not all(c in idx_codes for c in ("TotBil_FM", "TotBil_EM", "TotBil_LT")):
            return jsonify({"error": "Daily Composite requires TotBil_FM, TotBil_EM, and TotBil_LT matrices"}), 400
    elif matrix_code not in idx_codes:
        return jsonify({"error": f"Unknown matrix code: {matrix_code}"}), 400

    def generate():
        try:
            if is_daily_composite:
                stream = ue_solver.run_daily_composite_ue(
                    DATA_DIR,
                    c_factor=c_factor,
                    prev_c_factor=prev_c,
                    use_turns=use_turns,
                    include_trucks=include_trucks,
                    truck_pcu=truck_pcu,
                    max_iter=max_iter,
                    rel_tol=rel_tol,
                    armijo_sigma=armijo_sigma,
                    armijo_beta=armijo_beta,
                    overrides=overrides,
                    vot_sek_per_h=vot_sek_per_h,
                    elastic_demand=elastic_demand,
                    theta=theta,
                    max_outer_iter=max_outer_iter,
                    elastic_tol=elastic_tol,
                )
            elif elastic_demand:
                stream = ue_solver.run_elastic_ue(
                    DATA_DIR,
                    matrix_code=matrix_code,
                    c_factor=c_factor,
                    prev_c_factor=prev_c,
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
                )
            else:
                stream = ue_solver.run_two_stage_ue(
                    DATA_DIR,
                    matrix_code=matrix_code,
                    c_factor=c_factor,
                    prev_c_factor=prev_c,
                    use_turns=use_turns,
                    include_trucks=include_trucks,
                    truck_pcu=truck_pcu,
                    max_iter=max_iter,
                    rel_tol=rel_tol,
                    armijo_sigma=armijo_sigma,
                    armijo_beta=armijo_beta,
                    overrides=overrides,
                    vot_sek_per_h=vot_sek_per_h,
                )
            for ev in stream:
                if ev["type"] == "done":
                    res = ev["result"]
                    compact_res = {
                        "c_factor": res["c_factor"],
                        "vot_sek_per_h": res.get("vot_sek_per_h", vot_sek_per_h),
                        "matrix_id": res["matrix_id"],
                        "matrix_code": res["matrix_code"],
                        "matrix_name": res["matrix_name"],
                        "link_vol": [round(v, 4) for v in res["link_vol"]],
                        "link_tcur": [round(v, 5) if v is not None else None for v in res["link_tcur"]],
                        "link_tgen": [round(v, 5) if v is not None else None for v in (res.get("link_tgen") or res["link_tcur"])],
                        "link_c_eff": [round(v, 6) if v is not None else None for v in res["link_c_eff"]],
                        "conn_vol": [round(v, 4) for v in res["conn_vol"]],
                        "node_turn_vol": [round(v, 4) for v in res["node_turn_vol"]],
                        "turn_vol": [round(v, 4) for v in res["turn_vol"]] if res.get("turn_vol") is not None else None,
                        "use_turns": bool(res.get("use_turns", use_turns)),
                        "summary": res["summary"],
                    }
                    if "session_matrices" in res:
                        compact_res["session_matrices"] = res["session_matrices"]
                    out_ev = {k: v for k, v in ev.items() if k != "result"}
                    out_ev["result"] = compact_res
                    yield json.dumps(out_ev) + "\n"
                else:
                    yield json.dumps(ev) + "\n"
        except GeneratorExit:
            raise
        except Exception as exc:
            yield json.dumps({"type": "error", "error": str(exc)}) + "\n"

    return Response(
        stream_with_context(generate()),
        mimetype="application/x-ndjson",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.route("/api/skims/compute", methods=["POST"])
def api_compute_skims():
    """Statelessly compute full OD car travel-time skims (tGen, tCur, t0) and fixed alt-mode skim."""
    import time as _time
    import numpy as np

    t0_wall = _time.perf_counter()
    payload = request.get_json(silent=True) or {}
    try:
        vot_sek_per_h = float(payload.get("vot_sek_per_h", 120.0))
        use_turns = bool(payload.get("use_turns", True))
    except (TypeError, ValueError) as exc:
        return jsonify({"error": f"Invalid numeric parameter: {exc}"}), 400
    if vot_sek_per_h <= 0:
        return jsonify({"error": "Value of Time (VoT) must be > 0"}), 400

    overrides = payload.get("overrides") if isinstance(payload.get("overrides"), dict) else None
    idx_rows = _load_matrix_index()
    ref_code = idx_rows[0]["code"] if idx_rows else "TotBil_FM"
    prev_c = _get_ue_prev_c_factor()

    net = ue_solver.load_network_for_ue(
        DATA_DIR,
        matrix_code=ref_code,
        c_factor=1.0,
        prev_c_factor=prev_c,
        use_turns=use_turns,
        overrides=overrides,
        vot_sek_per_h=vot_sek_per_h,
        apply_tolls=True,
    )

    # Use current browser session link tCur if supplied, otherwise baseline CSV tCur
    link_tcur_in = payload.get("link_tcur")
    if isinstance(link_tcur_in, list) and len(link_tcur_in) == net.n_links:
        full_tcur = np.array([float(v) if v is not None else 0.0 for v in link_tcur_in], dtype=np.float64)
        t_link_phys = np.maximum(full_tcur[net.routable_link_pos], 0.0)
    else:
        _, link_rows = _read_csv(DATA_DIR / "links.csv")
        full_tcur = np.array([float(r["tcur_prt_min"]) for r in link_rows], dtype=np.float64)
        t_link_phys = np.maximum(full_tcur[net.routable_link_pos], 0.0)

    t_link_gen = t_link_phys + net.toll_min
    tgen_skim = ue_solver.compute_od_skims(net, t_link_gen)
    tcur_skim = ue_solver.compute_od_skims(net, t_link_phys)
    t0_skim = ue_solver.compute_od_skims(net, net.t0_link)
    c_alt, alt_source, alt_label = ue_solver.load_alt_mode_time_matrix(DATA_DIR, net.zone_ids, c_car_base=tcur_skim)

    def _pack(arr: np.ndarray) -> list[list[float | None]]:
        return [[round(float(v), 3) if np.isfinite(v) else None for v in row] for row in arr]

    return jsonify(
        {
            "zone_ids": net.zone_ids,
            "vot_sek_per_h": vot_sek_per_h,
            "use_turns": net.use_turns,
            "tolled_links": net.n_tolled_links,
            "alt_source": alt_source,
            "alt_label": alt_label,
            "tgen_skim": _pack(tgen_skim),
            "tcur_skim": _pack(tcur_skim),
            "t0_skim": _pack(t0_skim),
            "alt_time_skim": _pack(c_alt),
            "elapsed_s": round(_time.perf_counter() - t0_wall, 3),
        }
    )


@app.route("/api/ue/apply", methods=["POST"])
def api_ue_apply():
    """Apply the latest computed Wardrop UE volumes & travel times to links/connectors/nodes CSVs."""
    result_path = DATA_DIR / "_ue_last_result.json"
    if not result_path.exists():
        return jsonify({"error": "No computed User Equilibrium result available to apply"}), 404

    res = json.loads(result_path.read_text(encoding="utf-8"))
    link_vol = res["link_vol"]
    link_tcur = res["link_tcur"]
    link_c_eff = res["link_c_eff"]
    conn_vol = res["conn_vol"]
    node_turn_vol = res["node_turn_vol"]

    lfields, lrows = _read_csv(DATA_DIR / "links.csv")
    if len(lrows) != len(link_vol):
        return jsonify({"error": "links.csv row count changed since UE run; please re-run"}), 409
    for i, r in enumerate(lrows):
        r["assigned_vol_prt"] = f"{float(link_vol[i]):.6f}"
        if link_tcur[i] is not None:
            r["tcur_prt_min"] = f"{float(link_tcur[i]):.6f}"
        if link_c_eff[i] is not None:
            r["vdf_c"] = f"{float(link_c_eff[i]):.6f}"
    _write_csv_atomic(DATA_DIR / "links.csv", lfields, lrows)

    cfields, crows = _read_csv(DATA_DIR / "connectors.csv")
    if len(crows) == len(conn_vol):
        for i, r in enumerate(crows):
            r["assigned_vol_prt"] = f"{float(conn_vol[i]):.6f}"
        _write_csv_atomic(DATA_DIR / "connectors.csv", cfields, crows)

    nfields, nrows = _read_csv(DATA_DIR / "nodes.csv")
    if len(nrows) == len(node_turn_vol):
        for i, r in enumerate(nrows):
            r["assigned_node_turn_vol_prt"] = f"{float(node_turn_vol[i]):.6f}"
        _write_csv_atomic(DATA_DIR / "nodes.csv", nfields, nrows)

    turn_vol = res.get("turn_vol")
    turns_path = DATA_DIR / "turns.csv"
    if turn_vol is not None and turns_path.exists():
        tfields, trows = _read_csv(turns_path)
        if len(trows) == len(turn_vol):
            for i, r in enumerate(trows):
                r["assigned_vol_prt"] = f"{float(turn_vol[i]):.6f}"
            _write_csv_atomic(turns_path, tfields, trows)

    state_path = DATA_DIR / "_ue_state.json"
    state_path.write_text(
        json.dumps(
            {
                "c_factor": float(res["c_factor"]),
                "matrix_id": res["matrix_id"],
                "matrix_code": res["matrix_code"],
                "applied_at": datetime.now().isoformat(),
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    return jsonify(
        {
            "status": "ok",
            "matrix_code": res["matrix_code"],
            "c_factor": res["c_factor"],
            "iterations": res.get("iterations"),
            "final_rel_err": res.get("final_rel_err"),
            "summary": res.get("summary"),
        }
    )


@app.route("/api/restore_backups", methods=["POST"])
def api_restore_backups():
    """Restore original unmodified CSV files from output/_backups/."""
    if not BACKUP_DIR.exists():
        return jsonify({"error": "No backups exist yet"}), 404
    restored = []
    for bak in BACKUP_DIR.rglob("*.csv"):
        rel = bak.relative_to(BACKUP_DIR)
        dst = DATA_DIR / rel
        shutil.copy2(bak, dst)
        restored.append(str(rel))
    for aux in ("_ue_state.json", "_ue_last_result.json"):
        p = DATA_DIR / aux
        if p.exists():
            p.unlink(missing_ok=True)
    return jsonify({"status": "ok", "restored_files": restored, "timestamp": datetime.now().isoformat()})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run Web viewer/editor")
    parser.add_argument("data_dir", nargs="?", default=None, help="CSV data folder (e.g. output or output2026)")
    parser.add_argument("--host", default=os.environ.get("MAPNET_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("MAPNET_PORT", "5050")))
    parser.add_argument("--no-debug", action="store_true", help="Disable Flask debug reloader")
    args = parser.parse_args()

    if args.data_dir:
        DATA_DIR = Path(args.data_dir).resolve()
        BACKUP_DIR = DATA_DIR / "_backups"
        TO_WGS84, TO_RT90 = _build_transformers()

    debug = (not args.no_debug) and (os.environ.get("MAPNET_DEBUG", "1") == "1")
    print(f"Web running at http://{args.host}:{args.port}  (data dir: {DATA_DIR})")
    app.run(host=args.host, port=args.port, debug=debug)
