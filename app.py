"""FastAPI backend for the Multi-Format Geocoding & Grid Visualizer."""

from __future__ import annotations

import json
import math
import re
import sqlite3
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query
from shapely.geometry import Point, shape
from shapely.prepared import prep

from build_temp_db import build_db

from geocoders import (
    DIGIPIN_GRID,
    OLC_ALPHABET,
    OLC_GRID_COLS,
    OLC_GRID_ROWS,
    BLOCKS_PER_AXIS,
    CELLS_PER_DEG,
    LAT_ZONES,
    LON_ZONES,
    SUB_PER_AXIS,
    ZONE_SIZE_DEG,
    KataPinCodec,
    MuniPinCodec,
    _encode_base32,
    decode_digipin,
    decode_plus_code,
    encode_digipin,
    format_google_maps,
    parse_lat_lon_query,
)

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "mapping_temp.db"

app = FastAPI(title="Open Nepal Geocoding API — MuniPin · KataPin · DIGIPIN · Google Plus Code")

if not DB_PATH.exists():
    build_db(DB_PATH)


class SpatialIndex:
    """In-memory prepared Shapely geometries loaded from temporary SQLite DB."""

    def __init__(self, db_path: Path):
        self.db_path = db_path
        self.codec = KataPinCodec(db_path)
        self.local_bodies: list[dict[str, Any]] = []
        self._load()
        self.muni_codec = MuniPinCodec(self.local_bodies)

    def _load(self) -> None:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        lb_rows = conn.execute("SELECT * FROM local_bodies").fetchall()
        for r in lb_rows:
            geom_dict = json.loads(r["geojson"])
            shp = shape(geom_dict)
            rep = shp.representative_point()
            self.local_bodies.append(
                {
                    "id": r["id"],
                    "muni_code": r["muni_code"],
                    "state_c": r["state_c"],
                    "state_n": r["state_n"],
                    "dcode": r["dcode"],
                    "district": r["district"],
                    "district_n": r["district_n"],
                    "gn_code": r["gn_code"],
                    "name_en": r["name_en"],
                    "name_np": r["name_np"],
                    "type_en": r["type_en"],
                    "type_np": r["type_np"],
                    "min_lat": r["min_lat"],
                    "max_lat": r["max_lat"],
                    "min_lon": r["min_lon"],
                    "max_lon": r["max_lon"],
                    "centroid": [rep.y, rep.x],
                    "geojson": geom_dict,
                    "prepared": prep(shp),
                }
            )
        conn.close()

    def lookup_local_body(self, lat: float, lon: float) -> dict[str, Any] | None:
        pt = Point(lon, lat)
        for lb in self.local_bodies:
            if not (lb["min_lat"] <= lat <= lb["max_lat"] and lb["min_lon"] <= lon <= lb["max_lon"]):
                continue
            if lb["prepared"].contains(pt):
                return {
                    "id": lb["id"],
                    "muni_code": lb["muni_code"],
                    "state_c": lb["state_c"],
                    "state_n": lb["state_n"],
                    "dcode": lb["dcode"],
                    "district": lb["district"],
                    "district_n": lb["district_n"],
                    "gn_code": lb["gn_code"],
                    "name_en": lb["name_en"],
                    "name_np": lb["name_np"],
                    "type_en": lb["type_en"],
                    "type_np": lb["type_np"],
                    "geojson": lb["geojson"],
                }
        return None


STATE = SpatialIndex(DB_PATH)


def build_geocode_payload(lat: float, lon: float, local_body_override_id: int | None = None) -> dict[str, Any]:
    """Generate DIGIPIN, Google Maps formats, KataPin, MuniPin, and Nepal spatial context."""
    digipin = encode_digipin(lat, lon)
    google_maps = format_google_maps(lat, lon)
    katapin = STATE.codec.encode(lat, lon)
    lb = STATE.lookup_local_body(lat, lon)
    if local_body_override_id is not None and (lb is None or lb["id"] != local_body_override_id):
        lb_full = next((x for x in STATE.local_bodies if x["id"] == local_body_override_id), None)
        if lb_full:
            lb = {k: v for k, v in lb_full.items() if k not in ("centroid", "prepared", "min_lat", "max_lat", "min_lon", "max_lon")}
    munipin = STATE.muni_codec.encode(lat, lon, lb["id"] if lb else None)

    admin_text = None
    if lb:
        admin_text = f"{lb['state_n']} · {lb['district_n']} ({lb['district']}) · {lb['name_np']} ({lb['name_en']})"

    return {
        "input": {"lat": round(lat, 6), "lng": round(lon, 6)},
        "digipin": digipin,
        "google_maps": google_maps,
        "katapin": katapin,
        "munipin": munipin,
        "local_body": lb,
        "admin_text": admin_text,
    }


@app.get("/")
def index() -> dict[str, Any]:
    return {
        "service": "Open Nepal Geocoding API",
        "web_ui": "https://kata.prabe.sh",
        "endpoints": [
            "/api/geocode?lat=27.70417&lng=85.30750",
            "/api/decode?q=B07-KT-85TY7",
            "/api/grid?lat=27.70417&lng=85.30750&mode=munipin",
            "/api/hierarchy",
            "/api/search?q=K14",
        ],
    }


@app.get("/api/geocode")
def api_geocode(lat: float = Query(..., ge=-90.0, le=90.0), lng: float = Query(..., ge=-180.0, le=180.0)) -> dict[str, Any]:
    return build_geocode_payload(lat, lng)


@app.get("/api/decode")
def api_decode(q: str = Query(..., min_length=2)) -> dict[str, Any]:
    query = q.strip()

    # 1. Raw lat, lng or Google Maps URL
    coords = parse_lat_lon_query(query)
    if coords:
        payload = build_geocode_payload(coords[0], coords[1])
        payload["detected_type"] = "coordinates"
        return payload

    # 2. Google Plus Code (contains '+')
    if "+" in query:
        try:
            decoded = decode_plus_code(query)
            lat, lon = decoded["center"]
            payload = build_geocode_payload(lat, lon)
            payload["detected_type"] = "plus_code"
            return payload
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    # 3. MuniPin (<P><DD>-<MM>-<5..6 alphanumeric>, e.g. K14-TR-8F4P2M or B07-KA-7F9M2)
    mp_clean = re.sub(r"\s+", "", query.upper())
    if re.match(r"^[KMBGLRS]\d{2}-?[A-Z0-9]{2}-?[23456789A-HJ-NP-Z]{5,6}$", mp_clean):
        try:
            decoded = STATE.muni_codec.decode(mp_clean)
            lat, lon = decoded["center"]
            payload = build_geocode_payload(lat, lon, local_body_override_id=decoded["local_body_id"])
            payload["detected_type"] = "munipin"
            return payload
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    # 4. Official DIGIPIN (10 valid symbols, with or without hyphens)
    dp_clean = re.sub(r"[\s\-]+", "", query.upper())
    if len(dp_clean) == 10 and all(ch in "23456789CFJKLMPT" for ch in dp_clean):
        try:
            decoded = decode_digipin(query)
            lat, lon = decoded["center"]
            payload = build_geocode_payload(lat, lon)
            payload["detected_type"] = "digipin"
            return payload
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    # 4. KataPin (<zone> <word1> <word2> <sub4>)
    parts = re.split(r"[\s\-]+", query)
    if len(parts) == 4:
        try:
            decoded = STATE.codec.decode(query)
            lat, lon = decoded["center"]
            payload = build_geocode_payload(lat, lon)
            payload["detected_type"] = "katapin"
            return payload
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    # 5. Text search fallback against Nepal local bodies
    ql = query.lower()
    for lb in STATE.local_bodies:
        hay = f"{lb['muni_code']} {lb['name_en']} {lb['name_np']} {lb['district']} {lb['district_n']}".lower()
        if ql in hay:
            lat, lon = lb["centroid"]
            payload = build_geocode_payload(lat, lon)
            payload["detected_type"] = "local_body_match"
            payload["matched_place"] = {
                "muni_code": lb["muni_code"],
                "name_en": lb["name_en"],
                "name_np": lb["name_np"],
                "district": lb["district"],
            }
            return payload

    raise HTTPException(
        status_code=404,
        detail="Could not parse as lat,lng, MuniPin, DIGIPIN, Plus Code, KataPin, or Nepal municipality.",
    )


@app.get("/api/search")
def api_search(q: str = Query("", min_length=0), limit: int = Query(15, ge=1, le=50)) -> dict[str, Any]:
    ql = q.strip().lower()
    results: list[dict[str, Any]] = []

    for lb in STATE.local_bodies:
        hay = f"{lb['muni_code']} {lb['name_en']} {lb['name_np']} {lb['district']} {lb['district_n']} {lb['state_n']}".lower()
        if not ql or ql in hay:
            results.append(
                {
                    "kind": "local_body",
                    "muni_code": lb["muni_code"],
                    "title": f"[{lb['muni_code']}] {lb['name_np']} ({lb['name_en']})",
                    "subtitle": f"{lb['district_n']} ({lb['district']}) · {lb['state_n']}",
                    "lat": lb["centroid"][0],
                    "lng": lb["centroid"][1],
                }
            )
            if len(results) >= limit:
                return {"results": results}

    return {"results": results}


@app.get("/api/hierarchy")
def api_hierarchy() -> dict[str, Any]:
    """Return State -> District -> Municipality hierarchy for cascading dropdowns."""
    items = [
        {
            "id": lb["id"],
            "muni_code": lb["muni_code"],
            "state_c": lb["state_c"],
            "state_n": lb["state_n"],
            "dcode": lb["dcode"],
            "district": lb["district"],
            "district_n": lb["district_n"],
            "name_en": lb["name_en"],
            "name_np": lb["name_np"],
            "type_np": lb["type_np"],
            "lat": lb["centroid"][0],
            "lng": lb["centroid"][1],
        }
        for lb in sorted(STATE.local_bodies, key=lambda x: (x["state_c"], x["dcode"], x["name_en"]))
    ]
    return {"items": items}


@app.get("/api/grid")
def api_grid(
    lat: float = Query(..., ge=-90.0, le=90.0),
    lng: float = Query(..., ge=-180.0, le=180.0),
    mode: str = Query("katapin"),
) -> dict[str, Any]:
    """Return grid cells around (lat, lng) for visual overlay on the interactive map."""
    cells: list[dict[str, Any]] = []
    parent_bounds: list[float] | None = None

    if mode == "digipin":
        dp = encode_digipin(lat, lon := lng)
        if not dp.get("valid"):
            return {"mode": mode, "cells": [], "parent_bounds": None}
        # Recompute level-9 bounding box and emit its 4x4 level-10 child cells
        code_raw = dp["raw"]
        min_lat, max_lat, min_lon, max_lon = 2.5, 38.5, 63.5, 99.5
        from geocoders import DIGIPIN_SYMBOL_POS

        for ch in code_raw[:9]:
            r, c = DIGIPIN_SYMBOL_POS[ch]
            lat_div = (max_lat - min_lat) / 4.0
            lon_div = (max_lon - min_lon) / 4.0
            max_lat = min_lat + lat_div * (4 - r)
            min_lat = min_lat + lat_div * (3 - r)
            min_lon = min_lon + lon_div * c
            max_lon = min_lon + lon_div

        parent_bounds = [min_lat, min_lon, max_lat, max_lon]
        lat_div = (max_lat - min_lat) / 4.0
        lon_div = (max_lon - min_lon) / 4.0
        for r in range(4):
            for c in range(4):
                sym = DIGIPIN_GRID[r][c]
                c_min_lat = min_lat + lat_div * (3 - r)
                c_max_lat = min_lat + lat_div * (4 - r)
                c_min_lon = min_lon + lon_div * c
                c_max_lon = c_min_lon + lon_div
                cells.append(
                    {
                        "label": sym,
                        "bounds": [c_min_lat, c_min_lon, c_max_lat, c_max_lon],
                        "active": sym == code_raw[9],
                    }
                )
        return {"mode": mode, "cells": cells, "parent_bounds": parent_bounds}

    if mode == "pluscode":
        gm = format_google_maps(lat, lng)
        pc10 = gm["plus_code_10"]
        pc11 = gm["plus_code"]
        p10 = decode_plus_code(pc10)
        min_lat, min_lon, max_lat, max_lon = p10["bounds"]
        parent_bounds = [min_lat, min_lon, max_lat, max_lon]
        lat_step = (max_lat - min_lat) / OLC_GRID_ROWS
        lon_step = (max_lon - min_lon) / OLC_GRID_COLS
        active_ch = pc11[-1]
        for r in range(OLC_GRID_ROWS):
            for c in range(OLC_GRID_COLS):
                ch = OLC_ALPHABET[r * OLC_GRID_COLS + c]
                c_min_lat = min_lat + r * lat_step
                c_max_lat = c_min_lat + lat_step
                c_min_lon = min_lon + c * lon_step
                c_max_lon = c_min_lon + lon_step
                cells.append(
                    {
                        "label": ch,
                        "bounds": [c_min_lat, c_min_lon, c_max_lat, c_max_lon],
                        "active": ch == active_ch,
                    }
                )
        return {"mode": mode, "cells": cells, "parent_bounds": parent_bounds}

    if mode == "munipin":
        lb = STATE.lookup_local_body(lat, lng)
        if not lb:
            return {"mode": mode, "cells": [], "parent_bounds": None}
        spec = STATE.muni_codec.by_id[lb["id"]]
        mp = STATE.muni_codec.encode(lat, lng, lb["id"])
        center_r = mp["trace"]["row"]
        center_c = mp["trace"]["col"]
        for dr in range(-4, 5):
            for dc in range(-4, 5):
                rr = center_r + dr
                cc = center_c + dc
                if not (0 <= rr < spec.n_rows and 0 <= cc < spec.n_cols):
                    continue
                cell_id = rr * spec.n_cols + cc
                hashed = (cell_id * spec.lcg_a + spec.lcg_b) % spec.total_cells
                tail = _encode_base32(hashed, spec.tail_len)
                c_min_lat = spec.min_lat + rr / CELLS_PER_DEG
                c_max_lat = c_min_lat + 1.0 / CELLS_PER_DEG
                c_min_lon = spec.min_lon + cc / CELLS_PER_DEG
                c_max_lon = c_min_lon + 1.0 / CELLS_PER_DEG
                cells.append(
                    {
                        "label": tail,
                        "bounds": [c_min_lat, c_min_lon, c_max_lat, c_max_lon],
                        "active": (dr == 0 and dc == 0),
                    }
                )
        return {
            "mode": "munipin",
            "cells": cells,
            "parent_bounds": [spec.min_lat, spec.min_lon, spec.max_lat, spec.max_lon],
        }

    # Default: katapin — emit 9x9 neighborhood of ~3.7m x 3.3m micro-cells around the target
    kp = STATE.codec.encode(lat, lng)
    trace = kp["math_trace"]
    zone_lat = trace["zone_lat"]
    zone_lon = trace["zone_lon"]
    z_lat_min = -90.0 + zone_lat * ZONE_SIZE_DEG
    z_lon_min = -180.0 + zone_lon * ZONE_SIZE_DEG
    center_cy = trace["block_y"] * SUB_PER_AXIS + trace["sub_y"]
    center_cx = trace["block_x"] * SUB_PER_AXIS + trace["sub_x"]

    max_cell = BLOCKS_PER_AXIS * SUB_PER_AXIS - 1
    for dy in range(-4, 5):
        for dx in range(-4, 5):
            cy = max(0, min(max_cell, center_cy + dy))
            cx = max(0, min(max_cell, center_cx + dx))
            c_min_lat = z_lat_min + cy / CELLS_PER_DEG
            c_max_lat = z_lat_min + (cy + 1) / CELLS_PER_DEG
            c_min_lon = z_lon_min + cx / CELLS_PER_DEG
            c_max_lon = z_lon_min + (cx + 1) / CELLS_PER_DEG
            sub_y = cy % SUB_PER_AXIS
            sub_x = cx % SUB_PER_AXIS
            cells.append(
                {
                    "label": f"{sub_y:02d}{sub_x:02d}",
                    "bounds": [c_min_lat, c_min_lon, c_max_lat, c_max_lon],
                    "active": (dy == 0 and dx == 0),
                }
            )
    return {"mode": "katapin", "cells": cells, "parent_bounds": kp["block_bounds"]}
