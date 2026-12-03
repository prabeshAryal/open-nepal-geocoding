"""Core geocoding engines: Official India Post DIGIPIN, Google Plus Codes (OLC), and KataPin."""

from __future__ import annotations

import math
import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# 1. Official India Post DIGIPIN (IIT Hyderabad / NRSC-ISRO specification)
# ---------------------------------------------------------------------------

DIGIPIN_GRID: list[list[str]] = [
    ["F", "C", "9", "8"],
    ["J", "3", "2", "7"],
    ["K", "4", "5", "6"],
    ["L", "M", "P", "T"],
]

DIGIPIN_BOUNDS = {
    "min_lat": 2.5,
    "max_lat": 38.5,
    "min_lon": 63.5,
    "max_lon": 99.5,
}

DIGIPIN_SYMBOL_POS: dict[str, tuple[int, int]] = {
    sym: (r, c)
    for r, row in enumerate(DIGIPIN_GRID)
    for c, sym in enumerate(row)
}


def encode_digipin(lat: float, lon: float) -> dict[str, Any]:
    """Encode WGS84 lat/lon to official 10-char DIGIPIN (`XXX-XXX-XXXX`) and return cell bounds."""
    if not (DIGIPIN_BOUNDS["min_lat"] <= lat <= DIGIPIN_BOUNDS["max_lat"]):
        return {
            "valid": False,
            "code": None,
            "reason": f"Latitude {lat:.6f} outside DIGIPIN range [{DIGIPIN_BOUNDS['min_lat']}, {DIGIPIN_BOUNDS['max_lat']}]",
        }
    if not (DIGIPIN_BOUNDS["min_lon"] <= lon <= DIGIPIN_BOUNDS["max_lon"]):
        return {
            "valid": False,
            "code": None,
            "reason": f"Longitude {lon:.6f} outside DIGIPIN range [{DIGIPIN_BOUNDS['min_lon']}, {DIGIPIN_BOUNDS['max_lon']}]",
        }

    min_lat = DIGIPIN_BOUNDS["min_lat"]
    max_lat = DIGIPIN_BOUNDS["max_lat"]
    min_lon = DIGIPIN_BOUNDS["min_lon"]
    max_lon = DIGIPIN_BOUNDS["max_lon"]

    chars: list[str] = []
    levels: list[dict[str, Any]] = []

    for level in range(1, 11):
        lat_div = (max_lat - min_lat) / 4.0
        lon_div = (max_lon - min_lon) / 4.0

        row = 3 - math.floor((lat - min_lat) / lat_div)
        col = math.floor((lon - min_lon) / lon_div)
        row = max(0, min(row, 3))
        col = max(0, min(col, 3))

        sym = DIGIPIN_GRID[row][col]
        chars.append(sym)
        if level in (3, 6):
            chars.append("-")

        new_max_lat = min_lat + lat_div * (4 - row)
        new_min_lat = min_lat + lat_div * (3 - row)
        new_min_lon = min_lon + lon_div * col
        new_max_lon = new_min_lon + lon_div

        min_lat, max_lat, min_lon, max_lon = new_min_lat, new_max_lat, new_min_lon, new_max_lon
        if level in (1, 3, 6, 10):
            levels.append(
                {
                    "level": level,
                    "symbol": sym,
                    "bounds": [min_lat, min_lon, max_lat, max_lon],
                }
            )

    return {
        "valid": True,
        "code": "".join(chars),
        "raw": "".join(c for c in chars if c != "-"),
        "center": [(min_lat + max_lat) / 2.0, (min_lon + max_lon) / 2.0],
        "bounds": [min_lat, min_lon, max_lat, max_lon],
        "cell_meters": _cell_size_meters(min_lat, max_lat, min_lon, max_lon),
        "levels": levels,
    }


def decode_digipin(code: str) -> dict[str, Any]:
    """Decode an official DIGIPIN string (`XXX-XXX-XXXX` or `XXXXXXXXXX`) to center and bounds."""
    cleaned = re.sub(r"[\s\-]+", "", code.strip().upper())
    if len(cleaned) != 10:
        raise ValueError(f"DIGIPIN must be 10 characters (excluding hyphens), got {len(cleaned)}")

    min_lat = DIGIPIN_BOUNDS["min_lat"]
    max_lat = DIGIPIN_BOUNDS["max_lat"]
    min_lon = DIGIPIN_BOUNDS["min_lon"]
    max_lon = DIGIPIN_BOUNDS["max_lon"]

    for ch in cleaned:
        if ch not in DIGIPIN_SYMBOL_POS:
            raise ValueError(f"Invalid DIGIPIN symbol '{ch}'. Allowed: 23456789CFJKLMPT")
        row, col = DIGIPIN_SYMBOL_POS[ch]
        lat_div = (max_lat - min_lat) / 4.0
        lon_div = (max_lon - min_lon) / 4.0

        new_max_lat = min_lat + lat_div * (4 - row)
        new_min_lat = min_lat + lat_div * (3 - row)
        new_min_lon = min_lon + lon_div * col
        new_max_lon = new_min_lon + lon_div
        min_lat, max_lat, min_lon, max_lon = new_min_lat, new_max_lat, new_min_lon, new_max_lon

    formatted = f"{cleaned[:3]}-{cleaned[3:6]}-{cleaned[6:]}"
    return {
        "valid": True,
        "code": formatted,
        "center": [(min_lat + max_lat) / 2.0, (min_lon + max_lon) / 2.0],
        "bounds": [min_lat, min_lon, max_lat, max_lon],
        "cell_meters": _cell_size_meters(min_lat, max_lat, min_lon, max_lon),
    }


# ---------------------------------------------------------------------------
# 2. Google Maps Plus Codes (Open Location Code - OLC) & Coordinate Formats
# ---------------------------------------------------------------------------

OLC_ALPHABET = "23456789CFGHJMPQRSTVWX"
OLC_BASE = 20
OLC_PAIR_RESOLUTIONS = [20.0, 1.0, 0.05, 0.0025, 0.000125]
OLC_GRID_COLS = 4
OLC_GRID_ROWS = 5
OLC_SEPARATOR = "+"
OLC_SEPARATOR_POS = 8
OLC_MAX_DIGIT_COUNT = 15


def _clip_lat(lat: float) -> float:
    return min(90.0, max(-90.0, lat))


def _normalize_lon(lon: float) -> float:
    while lon < -180.0:
        lon += 360.0
    while lon >= 180.0:
        lon -= 360.0
    return lon


def encode_plus_code(lat: float, lon: float, code_length: int = 11) -> str:
    """Encode WGS84 coordinates into a full Google Plus Code (default 11 chars ~2.8m x 3.5m)."""
    code_length = max(10, min(code_length, OLC_MAX_DIGIT_COUNT))
    lat = _clip_lat(lat)
    lon = _normalize_lon(lon)
    if lat == 90.0:
        lat -= 1e-9
    return _olc_encode_exact(lat, lon, code_length)


def _olc_encode_exact(lat: float, lon: float, code_length: int) -> str:
    # Exact OLC scaling:
    # Pair 0..4 divide 400 deg? No: lat+90 in [0,180), lon+180 in [0,360).
    # Resolutions: 20, 1, 0.05, 0.0025, 0.000125 (= 1/8000 deg).
    # Then 5 grid steps divide by 5 (lat) and 4 (lon).
    # Total lat divisions = 8000 * 5^5 = 25,000,000 per degree.
    # Total lon divisions = 8000 * 4^5 = 8,192,000 per degree.
    lat_u = min(180 * 25_000_000 - 1, max(0, int(math.floor((lat + 90.0) * 25_000_000))))
    lon_u = min(360 * 8_192_000 - 1, max(0, int(math.floor((lon + 180.0) * 8_192_000))))

    grid_digits: list[str] = []
    for step in range(5):
        ld = lat_u % 5
        nd = lon_u % 4
        if 5 - step <= max(0, code_length - 10):
            grid_digits.append(OLC_ALPHABET[ld * 4 + nd])
        lat_u //= 5
        lon_u //= 4

    pair_digits: list[str] = []
    for _ in range(5):
        ld = lat_u % 20
        nd = lon_u % 20
        pair_digits.append(OLC_ALPHABET[nd])
        pair_digits.append(OLC_ALPHABET[ld])
        lat_u //= 20
        lon_u //= 20

    pair_digits.reverse()
    full_pairs = "".join(pair_digits)  # 10 chars
    extra = "".join(reversed(grid_digits))
    combined = full_pairs + extra
    return combined[:8] + "+" + combined[8:code_length]


def decode_plus_code(code: str) -> dict[str, Any]:
    """Decode a full Google Plus Code (e.g. `7MV7P8G3+X9` or `7MV7P8G3+X9R`)."""
    cleaned = code.strip().upper().replace(" ", "")
    if "+" not in cleaned:
        raise ValueError("Plus Code must contain '+' separator (e.g. 7MV7P8G3+X9R)")
    left, right = cleaned.split("+", 1)
    if len(left) != 8 or "0" in left:
        raise ValueError("Full Plus Code required (8 chars before '+', e.g. 7MV7P8G3+X9)")

    chars = left + right
    if len(chars) < 10 or len(chars) > 15:
        raise ValueError("Plus Code must have 10 to 15 alphanumeric symbols")

    lat_lo = -90.0
    lon_lo = -180.0
    lat_res = 20.0
    lon_res = 20.0

    for i in range(0, 10, 2):
        res = OLC_PAIR_RESOLUTIONS[i // 2]
        lat_ch = chars[i]
        lon_ch = chars[i + 1]
        if lat_ch not in OLC_ALPHABET or lon_ch not in OLC_ALPHABET:
            raise ValueError(f"Invalid Plus Code character in '{chars[i:i+2]}'")
        lat_lo += OLC_ALPHABET.index(lat_ch) * res
        lon_lo += OLC_ALPHABET.index(lon_ch) * res
        lat_res = res
        lon_res = res

    for ch in chars[10:]:
        if ch not in OLC_ALPHABET:
            raise ValueError(f"Invalid Plus Code character '{ch}'")
        idx = OLC_ALPHABET.index(ch)
        row = idx // OLC_GRID_COLS
        col = idx % OLC_GRID_COLS
        lat_res /= OLC_GRID_ROWS
        lon_res /= OLC_GRID_COLS
        lat_lo += row * lat_res
        lon_lo += col * lon_res

    lat_hi = lat_lo + lat_res
    lon_hi = lon_lo + lon_res

    return {
        "valid": True,
        "code": cleaned,
        "center": [(lat_lo + lat_hi) / 2.0, (lon_lo + lon_hi) / 2.0],
        "bounds": [lat_lo, lon_lo, lat_hi, lon_hi],
        "cell_meters": _cell_size_meters(lat_lo, lat_hi, lon_lo, lon_hi),
    }


def to_dms(deg: float, is_lat: bool) -> str:
    hemi = ("N" if deg >= 0 else "S") if is_lat else ("E" if deg >= 0 else "W")
    val = abs(deg)
    d = int(val)
    m_float = (val - d) * 60.0
    m = int(m_float)
    s = (m_float - m) * 60.0
    return f"{d}°{m:02d}'{s:04.1f}\"{hemi}"


def format_google_maps(lat: float, lon: float) -> dict[str, Any]:
    """Format coordinates into Google Maps formats: Plus Code (10 & 11 char), decimal, DMS, URL."""
    pc10 = encode_plus_code(lat, lon, 10)
    pc11 = encode_plus_code(lat, lon, 11)
    decoded = decode_plus_code(pc11)
    return {
        "plus_code": pc11,
        "plus_code_10": pc10,
        "decimal": f"{lat:.6f}, {lon:.6f}",
        "dms": f"{to_dms(lat, True)} {to_dms(lon, False)}",
        "url": f"https://www.google.com/maps/search/?api=1&query={lat:.6f},{lon:.6f}",
        "bounds": decoded["bounds"],
        "cell_meters": decoded["cell_meters"],
    }


# ---------------------------------------------------------------------------
# 3. KataPin: Reversible Nepali Word-Grid (Kataho-style mathematical clone)
# ---------------------------------------------------------------------------

ZONE_SIZE_DEG = 10.0
LAT_ZONES = 18
LON_ZONES = 36
BLOCKS_PER_AXIS = 3000
SUB_PER_AXIS = 100
CELLS_PER_DEG = 30000  # 10 deg / (3000 * 100) = 1 / 30000 deg (~3.7m x 3.3m)
TOTAL_BLOCKS = BLOCKS_PER_AXIS * BLOCKS_PER_AXIS  # 9,000,000

# Coprime LCG constants modulo 9,000,000 so adjacent neighborhoods get distinct word pairs
LCG_A = 4_912_349
LCG_B = 3_141_593
LCG_A_INV = pow(LCG_A, -1, TOTAL_BLOCKS)

DEVANAGARI_DIGITS = str.maketrans("0123456789", "०१२३४५६७८९")
ASCII_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")


@dataclass
class VocabEntry:
    id: int
    word: str
    pos: str
    meaning: str


class KataPinCodec:
    """Deterministic, reversible global grid-to-Nepali-word encoder/decoder."""

    def __init__(self, db_path: Path):
        conn = sqlite3.connect(db_path)
        rows = conn.execute("SELECT id, word, pos, meaning FROM vocab ORDER BY id").fetchall()
        conn.close()
        if len(rows) != BLOCKS_PER_AXIS:
            raise ValueError(f"Expected {BLOCKS_PER_AXIS} vocab words, got {len(rows)}")
        self.vocab: list[VocabEntry] = [VocabEntry(r[0], r[1], r[2], r[3]) for r in rows]
        self.word_to_id: dict[str, int] = {e.word: e.id for e in self.vocab}

    def encode(self, lat: float, lon: float) -> dict[str, Any]:
        lat = _clip_lat(lat)
        lon = _normalize_lon(lon)

        zone_lat = min(LAT_ZONES - 1, max(0, math.floor((lat + 90.0) / ZONE_SIZE_DEG)))
        zone_lon = min(LON_ZONES - 1, max(0, math.floor((lon + 180.0) / ZONE_SIZE_DEG)))
        zone_id = zone_lat * LON_ZONES + zone_lon

        z_lat_min = -90.0 + zone_lat * ZONE_SIZE_DEG
        z_lon_min = -180.0 + zone_lon * ZONE_SIZE_DEG

        max_cell = BLOCKS_PER_AXIS * SUB_PER_AXIS - 1  # 299,999
        cell_y = min(max_cell, max(0, math.floor((lat - z_lat_min) * CELLS_PER_DEG)))
        cell_x = min(max_cell, max(0, math.floor((lon - z_lon_min) * CELLS_PER_DEG)))

        block_y, sub_y = divmod(cell_y, SUB_PER_AXIS)
        block_x, sub_x = divmod(cell_x, SUB_PER_AXIS)

        block_id = block_y * BLOCKS_PER_AXIS + block_x
        shuffled = (block_id * LCG_A + LCG_B) % TOTAL_BLOCKS
        w1_idx, w2_idx = divmod(shuffled, BLOCKS_PER_AXIS)

        e1 = self.vocab[w1_idx]
        e2 = self.vocab[w2_idx]

        zone_str = f"{zone_id:03d}"
        sub_str = f"{sub_y:02d}{sub_x:02d}"
        code_ascii = f"{zone_str} {e1.word} {e2.word} {sub_str}"
        code_nepali = code_ascii.translate(DEVANAGARI_DIGITS)

        min_lat = z_lat_min + cell_y / CELLS_PER_DEG
        max_lat = z_lat_min + (cell_y + 1) / CELLS_PER_DEG
        min_lon = z_lon_min + cell_x / CELLS_PER_DEG
        max_lon = z_lon_min + (cell_x + 1) / CELLS_PER_DEG

        blk_min_lat = z_lat_min + (block_y * SUB_PER_AXIS) / CELLS_PER_DEG
        blk_max_lat = z_lat_min + ((block_y + 1) * SUB_PER_AXIS) / CELLS_PER_DEG
        blk_min_lon = z_lon_min + (block_x * SUB_PER_AXIS) / CELLS_PER_DEG
        blk_max_lon = z_lon_min + ((block_x + 1) * SUB_PER_AXIS) / CELLS_PER_DEG

        return {
            "valid": True,
            "code": code_ascii,
            "code_nepali": code_nepali,
            "zone_id": zone_id,
            "words": [
                {"word": e1.word, "pos": e1.pos, "meaning": e1.meaning, "id": e1.id},
                {"word": e2.word, "pos": e2.pos, "meaning": e2.meaning, "id": e2.id},
            ],
            "sub_code": sub_str,
            "center": [(min_lat + max_lat) / 2.0, (min_lon + max_lon) / 2.0],
            "bounds": [min_lat, min_lon, max_lat, max_lon],
            "block_bounds": [blk_min_lat, blk_min_lon, blk_max_lat, blk_max_lon],
            "cell_meters": _cell_size_meters(min_lat, max_lat, min_lon, max_lon),
            "math_trace": {
                "zone_lat": zone_lat,
                "zone_lon": zone_lon,
                "block_y": block_y,
                "block_x": block_x,
                "block_id": block_id,
                "shuffled_id": shuffled,
                "w1_idx": w1_idx,
                "w2_idx": w2_idx,
                "sub_y": sub_y,
                "sub_x": sub_x,
            },
        }

    def decode(self, code: str) -> dict[str, Any]:
        normalized = code.strip().translate(ASCII_DIGITS)
        parts = re.split(r"[\s\-]+", normalized)
        if len(parts) != 4:
            raise ValueError(
                "KataPin format must be '<Zone3> <Word1> <Word2> <Sub4>', e.g. '422 नगर बगैंचा 0735'"
            )

        zone_str, w1, w2, sub_str = parts
        if not zone_str.isdigit():
            raise ValueError(f"Zone must be numeric (000-647), got '{zone_str}'")
        zone_id = int(zone_str)
        if not (0 <= zone_id < LAT_ZONES * LON_ZONES):
            raise ValueError(f"Zone out of range (0-647): {zone_id}")

        if w1 not in self.word_to_id:
            raise ValueError(f"Word '{w1}' is not in the 3,000-word KataPin dictionary")
        if w2 not in self.word_to_id:
            raise ValueError(f"Word '{w2}' is not in the 3,000-word KataPin dictionary")

        if not (sub_str.isdigit() and len(sub_str) == 4):
            raise ValueError(f"Sub-grid must be 4 digits (0000-9999), got '{sub_str}'")

        w1_idx = self.word_to_id[w1]
        w2_idx = self.word_to_id[w2]
        shuffled = w1_idx * BLOCKS_PER_AXIS + w2_idx
        block_id = ((shuffled - LCG_B) * LCG_A_INV) % TOTAL_BLOCKS
        block_y, block_x = divmod(block_id, BLOCKS_PER_AXIS)

        sub_y = int(sub_str[:2])
        sub_x = int(sub_str[2:])

        cell_y = block_y * SUB_PER_AXIS + sub_y
        cell_x = block_x * SUB_PER_AXIS + sub_x

        zone_lat, zone_lon = divmod(zone_id, LON_ZONES)
        z_lat_min = -90.0 + zone_lat * ZONE_SIZE_DEG
        z_lon_min = -180.0 + zone_lon * ZONE_SIZE_DEG

        min_lat = z_lat_min + cell_y / CELLS_PER_DEG
        max_lat = z_lat_min + (cell_y + 1) / CELLS_PER_DEG
        min_lon = z_lon_min + cell_x / CELLS_PER_DEG
        max_lon = z_lon_min + (cell_x + 1) / CELLS_PER_DEG

        return self.encode((min_lat + max_lat) / 2.0, (min_lon + max_lon) / 2.0)


# ---------------------------------------------------------------------------
# 4. MuniPin: Nepal Province + District + Municipality + Alphanumeric Hash
# ---------------------------------------------------------------------------

MUNIPIN_ALPHA = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"
MUNIPIN_BASE = len(MUNIPIN_ALPHA)  # 32
MUNIPIN_INDEX = {ch: idx for idx, ch in enumerate(MUNIPIN_ALPHA)}


def _encode_base32(num: int, width: int) -> str:
    chars: list[str] = []
    for _ in range(width):
        num, rem = divmod(num, MUNIPIN_BASE)
        chars.append(MUNIPIN_ALPHA[rem])
    return "".join(reversed(chars))


def _decode_base32(text: str) -> int:
    val = 0
    for ch in text:
        if ch not in MUNIPIN_INDEX:
            raise ValueError(f"Invalid MuniPin symbol '{ch}'. Allowed: {MUNIPIN_ALPHA}")
        val = val * MUNIPIN_BASE + MUNIPIN_INDEX[ch]
    return val


@dataclass
class MuniGridSpec:
    id: int
    muni_code: str
    state_c: int
    state_n: str
    dcode: int
    district: str
    district_n: str
    name_en: str
    name_np: str
    type_en: str
    type_np: str
    min_lat: float
    max_lat: float
    min_lon: float
    max_lon: float
    n_rows: int
    n_cols: int
    total_cells: int
    tail_len: int
    lcg_a: int
    lcg_b: int
    lcg_a_inv: int


class MuniPinCodec:
    """Reversible Nepal administrative + alphanumeric micro-grid codec (e.g. K14-TR-8F4P2M)."""

    def __init__(self, local_bodies: list[dict[str, Any]]):
        self.by_id: dict[int, MuniGridSpec] = {}
        self.by_code: dict[str, MuniGridSpec] = {}
        for lb in local_bodies:
            min_lat, max_lat = lb["min_lat"], lb["max_lat"]
            min_lon, max_lon = lb["min_lon"], lb["max_lon"]
            n_rows = max(1, math.ceil((max_lat - min_lat) * CELLS_PER_DEG))
            n_cols = max(1, math.ceil((max_lon - min_lon) * CELLS_PER_DEG))
            m = n_rows * n_cols
            tail_len = 5 if m <= MUNIPIN_BASE**5 else 6

            if m == 1:
                a, b, a_inv = 1, 0, 1
            else:
                a = max(3, (m * 37) // 100) | 1
                while math.gcd(a, m) != 1:
                    a += 2
                b = (m // 7 + 12345) % m
                a_inv = pow(a, -1, m)

            spec = MuniGridSpec(
                id=lb["id"],
                muni_code=lb["muni_code"],
                state_c=lb["state_c"],
                state_n=lb["state_n"],
                dcode=lb["dcode"],
                district=lb["district"],
                district_n=lb["district_n"],
                name_en=lb["name_en"],
                name_np=lb["name_np"],
                type_en=lb["type_en"],
                type_np=lb["type_np"],
                min_lat=min_lat,
                max_lat=max_lat,
                min_lon=min_lon,
                max_lon=max_lon,
                n_rows=n_rows,
                n_cols=n_cols,
                total_cells=m,
                tail_len=tail_len,
                lcg_a=a,
                lcg_b=b,
                lcg_a_inv=a_inv,
            )
            self.by_id[spec.id] = spec
            self.by_code[spec.muni_code] = spec

    def encode(self, lat: float, lon: float, local_body_id: int | None) -> dict[str, Any]:
        if local_body_id is None or local_body_id not in self.by_id:
            return {
                "valid": False,
                "code": None,
                "reason": "Outside Nepal local body boundaries (777 municipalities)",
            }
        spec = self.by_id[local_body_id]
        row = min(spec.n_rows - 1, max(0, math.floor((lat - spec.min_lat) * CELLS_PER_DEG)))
        col = min(spec.n_cols - 1, max(0, math.floor((lon - spec.min_lon) * CELLS_PER_DEG)))
        cell_id = row * spec.n_cols + col
        hashed = (cell_id * spec.lcg_a + spec.lcg_b) % spec.total_cells
        tail = _encode_base32(hashed, spec.tail_len)
        code = f"{spec.muni_code}-{tail}"

        c_min_lat = spec.min_lat + row / CELLS_PER_DEG
        c_max_lat = c_min_lat + 1.0 / CELLS_PER_DEG
        c_min_lon = spec.min_lon + col / CELLS_PER_DEG
        c_max_lon = c_min_lon + 1.0 / CELLS_PER_DEG

        return {
            "valid": True,
            "code": code,
            "prefix": spec.muni_code,
            "province_code": spec.muni_code[0],
            "district_idx": spec.muni_code[1:3],
            "muni_short": spec.muni_code[4:],
            "tail": tail,
            "total_capacity": MUNIPIN_BASE**spec.tail_len,
            "muni_cells": spec.total_cells,
            "local_body_id": spec.id,
            "center": [(c_min_lat + c_max_lat) / 2.0, (c_min_lon + c_max_lon) / 2.0],
            "bounds": [c_min_lat, c_min_lon, c_max_lat, c_max_lon],
            "cell_meters": _cell_size_meters(c_min_lat, c_max_lat, c_min_lon, c_max_lon),
            "trace": {
                "grid_dims": f"{spec.n_rows} × {spec.n_cols}",
                "row": row,
                "col": col,
                "cell_id": cell_id,
                "hashed_id": hashed,
                "tail_len": spec.tail_len,
            },
        }

    def decode(self, code: str) -> dict[str, Any]:
        cleaned = re.sub(r"[\s]+", "", code.strip().upper())
        m = re.match(r"^([A-Z]\d{2})-?([A-Z0-9]{2})-?([23456789A-HJ-NP-Z]{5,6})$", cleaned)
        if not m:
            raise ValueError("MuniPin must match '<P><DD>-<MM>-<5..6 alphanumeric>', e.g. 'B07-KA-7F9M2'")
        prefix = f"{m.group(1)}-{m.group(2)}"
        tail = m.group(3)
        if prefix not in self.by_code:
            raise ValueError(f"Unknown municipality prefix '{prefix}'")
        spec = self.by_code[prefix]
        if len(tail) != spec.tail_len:
            raise ValueError(f"Municipality {prefix} uses a {spec.tail_len}-char tail, got {len(tail)}")

        hashed = _decode_base32(tail)
        if hashed >= spec.total_cells:
            raise ValueError(f"Tail '{tail}' exceeds cell space for {prefix} ({spec.total_cells:,} cells)")

        cell_id = ((hashed - spec.lcg_b) * spec.lcg_a_inv) % spec.total_cells
        row, col = divmod(cell_id, spec.n_cols)

        c_min_lat = spec.min_lat + row / CELLS_PER_DEG
        c_max_lat = c_min_lat + 1.0 / CELLS_PER_DEG
        c_min_lon = spec.min_lon + col / CELLS_PER_DEG
        c_max_lon = c_min_lon + 1.0 / CELLS_PER_DEG

        res = self.encode((c_min_lat + c_max_lat) / 2.0, (c_min_lon + c_max_lon) / 2.0, spec.id)
        res["local_body_id"] = spec.id
        return res


def _cell_size_meters(min_lat: float, max_lat: float, min_lon: float, max_lon: float) -> dict[str, float]:
    mid_lat = math.radians((min_lat + max_lat) / 2.0)
    height_m = (max_lat - min_lat) * 111_320.0
    width_m = (max_lon - min_lon) * 111_320.0 * max(0.01, math.cos(mid_lat))
    return {
        "width_m": round(width_m, 2),
        "height_m": round(height_m, 2),
        "area_m2": round(width_m * height_m, 2),
    }


def parse_lat_lon_query(q: str) -> tuple[float, float] | None:
    """Parse raw `lat, lon` or Google Maps URL containing coordinates."""
    s = q.strip()
    m = re.search(r"(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)", s)
    if m:
        lat, lon = float(m.group(1)), float(m.group(2))
        if -90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0:
            return lat, lon
    return None
