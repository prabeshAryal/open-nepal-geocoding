"""Build temporary SQLite database strictly from local compact files in ./assets."""

from __future__ import annotations

import gzip
import json
import sqlite3
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent
ASSETS_DIR = BASE_DIR / "assets"
TEMP_DB_PATH = BASE_DIR / "mapping_temp.db"

VOCAB_ASSET = ASSETS_DIR / "nepali_vocab.json"
LOCAL_BODIES_ASSET = ASSETS_DIR / "nepal_local_bodies.geojson.gz"


def load_vocab() -> list[tuple[int, str, str, str]]:
    """Load the curated 3,000-word Nepali dictionary slice from ./assets/nepali_vocab.json."""
    items = json.loads(VOCAB_ASSET.read_text(encoding="utf-8"))
    return [(int(x["id"]), x["word"], x.get("pos", ""), x.get("meaning", "")) for x in items]


def load_local_bodies() -> list[tuple[Any, ...]]:
    """Load simplified Nepal local bodies from ./assets/nepal_local_bodies.geojson.gz."""
    raw = gzip.decompress(LOCAL_BODIES_ASSET.read_bytes()).decode("utf-8")
    fc = json.loads(raw)
    rows: list[tuple[Any, ...]] = []
    for feat in fc.get("features", []):
        props = feat["properties"]
        min_lat, max_lat, min_lon, max_lon = props["orig_bounds"]
        rows.append(
            (
                int(props["id"]),
                props["muni_code"],
                int(props["state_c"]),
                props["state_n"],
                int(props["dcode"]),
                props["district"],
                props["district_n"],
                int(props["gn_code"]),
                props["name_en"],
                props["name_np"],
                props["type_en"],
                props["type_np"],
                float(min_lat),
                float(max_lat),
                float(min_lon),
                float(max_lon),
                json.dumps(feat["geometry"], separators=(",", ":")),
            )
        )
    return rows


def build_db(db_path: Path = TEMP_DB_PATH) -> dict[str, int]:
    """Create and populate mapping_temp.db using only ./assets files."""
    if db_path.exists():
        db_path.unlink()

    conn = sqlite3.connect(db_path)
    cur = conn.cursor()

    cur.executescript(
        """
        CREATE TABLE vocab (
            id INTEGER PRIMARY KEY,
            word TEXT UNIQUE NOT NULL,
            pos TEXT,
            meaning TEXT
        );

        CREATE TABLE local_bodies (
            id INTEGER PRIMARY KEY,
            muni_code TEXT UNIQUE NOT NULL,
            state_c INTEGER,
            state_n TEXT,
            dcode INTEGER,
            district TEXT,
            district_n TEXT,
            gn_code INTEGER,
            name_en TEXT,
            name_np TEXT,
            type_en TEXT,
            type_np TEXT,
            min_lat REAL,
            max_lat REAL,
            min_lon REAL,
            max_lon REAL,
            geojson TEXT
        );
        CREATE INDEX idx_lb_bbox ON local_bodies (min_lat, max_lat, min_lon, max_lon);
        CREATE INDEX idx_lb_dcode ON local_bodies (dcode);

        CREATE TABLE saved_pins (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            label TEXT,
            lat REAL NOT NULL,
            lng REAL NOT NULL,
            digipin TEXT,
            plus_code TEXT,
            katapin TEXT,
            munipin TEXT,
            local_address TEXT,
            created_at TEXT DEFAULT (datetime('now', 'localtime'))
        );
        """
    )

    vocab_rows = load_vocab()
    cur.executemany("INSERT INTO vocab (id, word, pos, meaning) VALUES (?, ?, ?, ?)", vocab_rows)

    lb_rows = load_local_bodies()
    cur.executemany(
        """
        INSERT INTO local_bodies (
            id, muni_code, state_c, state_n, dcode, district, district_n, gn_code,
            name_en, name_np, type_en, type_np, min_lat, max_lat, min_lon, max_lon, geojson
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        lb_rows,
    )

    conn.commit()
    conn.close()

    return {
        "vocab": len(vocab_rows),
        "local_bodies": len(lb_rows),
    }


if __name__ == "__main__":
    stats = build_db()
    size_mb = TEMP_DB_PATH.stat().st_size / (1024 * 1024)
    print(f"Built {TEMP_DB_PATH.name} ({size_mb:.2f} MB) from ./assets: {stats}")
