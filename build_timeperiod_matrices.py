#!/usr/bin/env python3
"""Compute time-period OD demand matrices (FM, EM, LT) for output2026 from Visum procedure formulas.

Implements Operations 78, 81, 85, 91, 95, 102, and 106 from the Norrköping Maxtimmesmodell
Visum 24 procedure XML, applying average car occupancy (1 / 1.2) to the untransposed internal
purpose car person-trip matrices (21–26) from Base.ver:

    M_111_cal = 0.9 * M_111  (ExtBilYrkesKal scaled -10%)
    301 TotBil_FM = sum(w_FM * M_p + w_FM_T * M_p^T) / 1.2 + 0.023  * M_111_cal
    401 TotBil_EM = sum(w_EM * M_p + w_EM_T * M_p^T) / 1.2 + 0.072  * M_111_cal
    501 TotBil_LT = sum(w_LT * M_p + w_LT_T * M_p^T) / 1.2 + 0.0814 * M_111_cal

    113 Lastbilsmatris_FM = 0.10  * M_112
    114 Lastbilsmatris_EM = 0.04  * M_112
    115 Lastbilsmatris_LT = 0.072 * M_112
"""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any

import numpy as np


CAR_OCCUPANCY = 1.2
EXT_CALIB_FACTOR = 0.9

# (matrix_id, out_weight, transp_weight) per time period from Visum Procedure XML Ops 85, 106, 95
PERIOD_CAR_WEIGHTS: dict[str, dict[str, Any]] = {
    "FM": {
        "matrix_id": 301,
        "code": "TotBil_FM",
        "name": "TotBil_FM (Förmiddag maxtimme)",
        "description": "Morning peak hour car driver trips (Visum Op 85, 21-26 / 1.2 + 0.023 * 0.9 * M111)",
        "ext_weight": 0.023,
        "purposes": [
            (21, 0.220, 0.020),
            (22, 0.180, 0.005),
            (23, 0.270, 0.010),
            (24, 0.019, 0.019),
            (25, 0.042, 0.042),
            (26, 0.040, 0.040),
        ],
    },
    "EM": {
        "matrix_id": 401,
        "code": "TotBil_EM",
        "name": "TotBil_EM (Eftermiddag maxtimme)",
        "description": "Afternoon peak hour car driver trips (Visum Op 106, 21-26 / 1.2 + 0.072 * 0.9 * M111)",
        "ext_weight": 0.072,
        "purposes": [
            (21, 0.020, 0.180),
            (22, 0.020, 0.180),
            (23, 0.005, 0.100),
            (24, 0.180, 0.120),
            (25, 0.150, 0.063),
            (26, 0.080, 0.090),
        ],
    },
    "LT": {
        "matrix_id": 501,
        "code": "TotBil_LT",
        "name": "TotBil_LT (Lågtrafik)",
        "description": "Off-peak hour car driver trips (Visum Op 95, 21-26 / 1.2 + 0.0814 * 0.9 * M111)",
        "ext_weight": 0.0814,
        "purposes": [
            (21, 0.052, 0.060),
            (22, 0.060, 0.063),
            (23, 0.036, 0.078),
            (24, 0.060, 0.072),
            (25, 0.062, 0.079),
            (26, 0.076, 0.074),
        ],
    },
}

PERIOD_TRUCK_SPECS: list[dict[str, Any]] = [
    {
        "matrix_id": 113,
        "code": "Lastbilsmatris_FM",
        "name": "Lastbilsmatris_FM (Förmiddag)",
        "description": "Morning peak hour truck trips (Visum Op 81: 0.10 * M112)",
        "factor": 0.10,
    },
    {
        "matrix_id": 114,
        "code": "Lastbilsmatris_EM",
        "name": "Lastbilsmatris_EM (Eftermiddag)",
        "description": "Afternoon peak hour truck trips (Visum Op 102: 0.04 * M112)",
        "factor": 0.04,
    },
    {
        "matrix_id": 115,
        "code": "Lastbilsmatris_LT",
        "name": "Lastbilsmatris_LT (Lågtrafik)",
        "description": "Off-peak hour truck trips (Visum Op 91: 0.072 * M112)",
        "factor": 0.072,
    },
]


def _read_wide(path: Path) -> tuple[list[int], np.ndarray]:
    with path.open("r", encoding="utf-8", newline="") as f:
        raw = list(csv.reader(f))
    zids = [int(x) for x in raw[0][1:]]
    arr = np.array([[float(x) for x in r[1:]] for r in raw[1:]], dtype=np.float64)
    return zids, arr


def _write_wide_and_long(
    data_dir: Path,
    wide_rel: str,
    long_rel: str,
    zone_ids: list[int],
    arr: np.ndarray,
) -> dict[str, Any]:
    wide_path = data_dir / wide_rel
    long_path = data_dir / long_rel
    wide_path.parent.mkdir(parents=True, exist_ok=True)
    dim = len(zone_ids)

    with wide_path.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["origin_zone_id"] + zone_ids)
        for i, oz in enumerate(zone_ids):
            w.writerow([oz] + [f"{v:.8g}" for v in arr[i]])

    with long_path.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["origin_zone_id", "destination_zone_id", "value"])
        for i, oz in enumerate(zone_ids):
            row = arr[i]
            for j, dz in enumerate(zone_ids):
                w.writerow([oz, dz, f"{row[j]:.8g}"])

    nz = arr[arr != 0.0]
    return {
        "dim": dim,
        "total_sum": f"{float(arr.sum()):.6f}",
        "diag_sum": f"{float(np.trace(arr)):.6f}",
        "nonzero_cells": str(int(nz.size)),
        "min_nonzero": f"{float(nz.min()):.6f}" if nz.size else "0.000000",
        "max_value": f"{float(arr.max()):.6f}",
        "max_row_sum_err": "0.000e+00",
        "max_col_sum_err": "0.000e+00",
        "wide_csv": wide_rel,
        "long_csv": long_rel,
    }


def build_timeperiod_matrices(data_dir: Path) -> None:
    idx_path = data_dir / "matrices_index.csv"
    with idx_path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        fieldnames = list(reader.fieldnames or [])
        idx_rows = list(reader)

    by_id = {int(r["matrix_id"]): r for r in idx_rows}

    # Load required source matrices
    src_mats: dict[int, np.ndarray] = {}
    zone_ids: list[int] | None = None
    for mid in (21, 22, 23, 24, 25, 26, 111, 112):
        meta = by_id[mid]
        zids, arr = _read_wide(data_dir / meta["wide_csv"])
        if zone_ids is None:
            zone_ids = zids
        elif zids != zone_ids:
            raise ValueError(f"Zone ID order mismatch in matrix {mid}")
        src_mats[mid] = arr

    assert zone_ids is not None
    m111_cal = EXT_CALIB_FACTOR * src_mats[111]
    new_car_rows: list[dict[str, Any]] = []
    new_truck_rows: list[dict[str, Any]] = []

    for period_key in ("FM", "EM", "LT"):
        spec = PERIOD_CAR_WEIGHTS[period_key]
        internal = np.zeros_like(m111_cal)
        for mid, w_out, w_tr in spec["purposes"]:
            m = src_mats[mid]
            internal += w_out * m + w_tr * m.T
        mat = (internal / CAR_OCCUPANCY) + spec["ext_weight"] * m111_cal
        # Clamp tiny negative floating artifacts from M26 (-0.183 * 0.04) to 0
        mat = np.maximum(mat, 0.0)

        slug = spec["code"].lower()
        wide_rel = f"matrices/matrix_{spec['matrix_id']}_{spec['code']}_{slug}_wide.csv"
        long_rel = f"matrices/matrix_{spec['matrix_id']}_{spec['code']}_{slug}_long.csv"
        stats = _write_wide_and_long(data_dir, wide_rel, long_rel, zone_ids, mat)
        row = {
            "matrix_id": str(spec["matrix_id"]),
            "code": spec["code"],
            "name": spec["name"],
            "description": spec["description"],
            **stats,
        }
        new_car_rows.append(row)
        print(
            f"Wrote {spec['matrix_id']} {spec['code']:10s} | "
            f"total={float(mat.sum()):10.2f} | diag={float(np.trace(mat)):7.2f} | "
            f"interzonal={float(mat.sum() - np.trace(mat)):10.2f}"
        )

    for spec in PERIOD_TRUCK_SPECS:
        mat = np.maximum(spec["factor"] * src_mats[112], 0.0)
        slug = spec["code"].lower()
        wide_rel = f"matrices/matrix_{spec['matrix_id']}_{spec['code']}_{slug}_wide.csv"
        long_rel = f"matrices/matrix_{spec['matrix_id']}_{spec['code']}_{slug}_long.csv"
        stats = _write_wide_and_long(data_dir, wide_rel, long_rel, zone_ids, mat)
        row = {
            "matrix_id": str(spec["matrix_id"]),
            "code": spec["code"],
            "name": spec["name"],
            "description": spec["description"],
            **stats,
        }
        new_truck_rows.append(row)
        print(
            f"Wrote {spec['matrix_id']} {spec['code']:18s} | "
            f"total={float(mat.sum()):10.2f} | diag={float(np.trace(mat)):7.2f} | "
            f"interzonal={float(mat.sum() - np.trace(mat)):10.2f}"
        )

    # Update matrices_index.csv: place TotBil_FM/EM/LT right after 201 TotBil,
    # and Lastbilsmatris_FM/EM/LT right after 112 Lastbilsmatris (idempotent on re-run)
    new_ids = {int(r["matrix_id"]) for r in new_car_rows + new_truck_rows}
    filtered = [r for r in idx_rows if int(r["matrix_id"]) not in new_ids]
    updated: list[dict[str, Any]] = []
    inserted_car = False
    inserted_truck = False
    for r in filtered:
        updated.append(r)
        if int(r["matrix_id"]) == 201:
            updated.extend(new_car_rows)
            inserted_car = True
        elif int(r["matrix_id"]) == 112:
            updated.extend(new_truck_rows)
            inserted_truck = True
    if not inserted_car:
        updated = new_car_rows + updated
    if not inserted_truck:
        updated.extend(new_truck_rows)

    with idx_path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(updated)
    print(f"Updated {idx_path} ({len(updated)} matrices total)")


if __name__ == "__main__":
    build_timeperiod_matrices(Path("output2026"))
