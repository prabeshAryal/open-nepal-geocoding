# Open Nepal Geocoding (`kata.prabe.sh`)

**Live Demo (100% Static on GitHub Pages):** https://kata.prabe.sh

An open-source, offline-capable, reversible **multi-format geocoding & grid-visualization engine** focused on **Nepal**, running purely in the browser (client-side JavaScript) as well as via an optional FastAPI backend.

Convert any point on Earth—or any Nepal address—between **four deterministic grid formats** down to ~3.5m × 3.5m precision, with cascading **State → District → Municipality** selection across all **777 local bodies of Nepal**.

---

## Why This Exists

The spark for this project came from watching the final pitch in **[Shark Tank Nepal Season 2, Episode 01](https://www.youtube.com/watch?v=l5XnIS4C_w4&t=3053)** (from `00:50:53` onward), where a private grid-based addressing system ("Kata ho") was pitched at a 15 crore valuation and closed a milestone-based 7.5 crore deal (`01:10:10`).

Slicing the Earth's surface into mathematical grid blocks is **basic coordinate arithmetic** not a proprietary invention that should be enclosed behind institutional contracts or private gatekeeping. India Post and IIT Hyderabad proved this with **[DIGIPIN](https://www.indiapost.gov.in/documents/offerings/intiatives/DIGIPIN_Technical_document.pdf)** (an open national standard), and Google proved it globally with **[Open Location Code (Plus Codes)](https://github.com/google/open-location-code)**.

This repository exists to demonstrate two things:
1. **Transparency:** How grid-plus-word addressing works in a few dozen lines of deterministic, reversible math.
2. **A Better Open Standard for Nepal:** **MuniPin** (`K14-TR-3V6FRJ`, `B07-KT-85TY7`) gives Nepal an immediately recognizable, province-district-municipality-aware postal grid that anyone—citizens, local governments, delivery riders, and emergency responders, can inspect, self-host, and use **for free forever** under the MIT License.

---

## Supported Geocoding Formats

| Format | Scope | Cell Resolution | Example (Kathmandu Durbar Sq) | Reversible? |
| :--- | :--- | :--- | :--- | :--- |
| **MuniPin** *(Custom Nepal Admin Grid)* | All 777 Nepal local bodies | `~3.3m × 3.7m` | `B07-KT-85TY7` | 100% Exact |
| **KataPin** *(Kataho-style Nepali Word-Grid)* | Global (`10° × 10°` zones) | `~3.3m × 3.7m` | `422 देही अवर 2525` / `४२२ देही अवर २५२५` | 100% Exact |
| **Official DIGIPIN** *(India Post / IIT-H)* | `2.5°–38.5°N, 63.5°–99.5°E` (includes all of Nepal) | `~3.4m × 3.8m` | `2CP-8LC-J7CM` | 100% Exact |
| **Google Maps Plus Code** *(OLC)* | Global | `~3.1m × 2.8m` (11-char) | `7MS7P835+M26` | 100% Exact |

---

## How the Nepal Formats Work

### 1. MuniPin (`PDD-MM-XXXXX[X]`)
Designed specifically for Nepal's administrative hierarchy:
- **`P`** — Province letter:
  - `K` Koshi (Province 1, 14 districts: `K01`–`K14`)
  - `M` Madhesh (Province 2, 8 districts: `M01`–`M08`)
  - `B` Bagmati (Province 3, 13 districts: `B01`–`B13`)
  - `G` Gandaki (Province 4, 11 districts: `G01`–`G11`)
  - `L` Lumbini (Province 5, 12 districts: `L01`–`L12`)
  - `R` Karnali (Province 6, 10 districts: `R01`–`R10`)
  - `S` Sudurpashchim (Province 7, 9 districts: `S01`–`S09`)
- **`DD`** — District index inside the province (`01`–`14`).
- **`MM`** — Unique 2-character mnemonic per municipality within that district, always starting with the municipality's first letter (e.g., `K14-TR` = Triyuga in Udayapur, `B07-KT` = Kathmandu, `G04-PO` = Pokhara).
- **`XXXXX` / `XXXXXX`** — Base-32 (`23456789ABCDEFGHJKLMNPQRSTUVWXYZ`) bijective LCG permutation of `(row, col)` inside the municipality's `1/30000°` (~3.7m × 3.3m) grid. Provides `32^5 = 33.5M` to `32^6 = 1.07B` unique codes per municipality—far exceeding any municipality's population or structures—with zero collisions and exact reverse decoding.

### 2. KataPin (`<Zone3> <Word1> <Word2> <Sub4>`)
A transparent, mathematical Nepali word-grid inspired by word-addressing systems:
- Divides WGS84 into `10° × 10°` zones (`000`–`647`).
- Splits each zone into `3,000 × 3,000 = 9,000,000` neighborhood blocks (`~370m × 330m`).
- Maps each block bijectively via a coprime Linear Congruential Permutation (`(block_id * A + B) mod 9,000,000`) to a pair of clean Devanagari words from a curated **3,000-word Nepali dictionary** (`assets/nepali_vocab.json`).
- Splits each neighborhood block into a `100 × 100` micro-grid (`0000`–`9999`), isolating individual `~3.7m × 3.3m` doorsteps.

### 3. Official DIGIPIN (`XXX-XXX-XXXX`)
Implements the official Department of Posts (India) / IIT Hyderabad / NRSC-ISRO 10-level `4 × 4` anticlockwise spiral grid over `[2.5°N..38.5°N, 63.5°E..99.5°E]`, which fully encompasses Nepal.

### 4. Google Maps Format (Open Location Code)
Pure-Python encoder/decoder for 10-character and 11-character Google Plus Codes, decimal coordinates, DMS, and direct Google Maps links.

---

## Quickstart

### Option A: Live Static Web UI (`gh-pages` branch)
The standalone browser web app lives on the [`gh-pages`](https://github.com/prabeshAryal/open-nepal-geocoding/tree/gh-pages) branch and is deployed live at **https://kata.prabe.sh** (zero backend required).

### Option B: Core Python Library & FastAPI REST API (`main` branch)
1. Install dependencies:
```bash
pip install -r requirements.txt
```
2. Run the API server:
```bash
uvicorn app:app --host 127.0.0.1 --port 8088 --reload
```
On first launch, `app.py` automatically builds the local temporary SQLite index (`mapping_temp.db`) from `./assets`. Open interactive API docs at **http://127.0.0.1:8088/docs**.

---

## Interactive Web Features
- **Click or drag pin** on Street or Satellite tiles to compute all 4 formats simultaneously.
- **Visual Grid Overlays**: Toggle `Grid: KataPin`, `Grid: MuniPin`, `Grid: DIGIPIN`, or `Grid: Plus Code` on the map to inspect individual ~3.5m grid cells and parent blocks.
- **Universal Smart Decoder**: Paste `lat, lng`, a Google Maps URL, a MuniPin (`K14-TR-3V6FRJ`), a DIGIPIN (`2CP-8LC-J7CM`), a Plus Code (`7MS7P835+M26`), a KataPin (`422 देही अवर 2525` or `४२२ देही अवर २५२५`), or any Nepali/English municipality name.
- **Cascading Municipality Picker**: Select **State → District → Municipality/GaPa** across all 777 local bodies of Nepal.

---

## REST API Reference

| Method & Endpoint | Description | Example |
| :--- | :--- | :--- |
| `GET /api/geocode?lat=...&lng=...` | Encode `(lat, lng)` into MuniPin, KataPin, DIGIPIN, Plus Code + Nepal boundary | `/api/geocode?lat=27.70417&lng=85.3075` |
| `GET /api/decode?q=...` | Auto-detect and decode any coordinate, grid pin, or municipality name | `/api/decode?q=B07-KT-85TY7` |
| `GET /api/grid?lat=...&lng=...&mode=...` | Get grid cells (`katapin`, `munipin`, `digipin`, `pluscode`) for map rendering | `/api/grid?lat=27.70417&lng=85.3075&mode=munipin` |
| `GET /api/hierarchy` | List all 777 Nepal local bodies with State, District, `muni_code`, and centroids | `/api/hierarchy` |
| `GET /api/search?q=...&limit=15` | Search municipalities by name, district, or `muni_code` prefix | `/api/search?q=K14` |

---

## Python Library Usage

```python
from pathlib import Path
from geocoders import (
    encode_digipin,
    decode_digipin,
    encode_plus_code,
    decode_plus_code,
    KataPinCodec,
)

# DIGIPIN
dp = encode_digipin(27.70417, 85.30750)
print(dp["code"])  # 2CP-8LC-J7CM

# Google Plus Code
pc = encode_plus_code(27.70417, 85.30750, 11)
print(pc)          # 7MS7P835+M26

# KataPin (requires mapping_temp.db built via build_temp_db.py)
kata = KataPinCodec(Path("mapping_temp.db"))
kp = kata.encode(27.70417, 85.30750)
print(kp["code"])  # 422 देही अवर 2525
```

---

## Project Structure

```text
main (core engine, REST API & shared assets)
├── geocoders.py                        # DIGIPIN, Plus Code, KataPin, MuniPin engines
├── build_temp_db.py                    # Builds mapping_temp.db from ./assets
├── app.py                              # FastAPI REST API server & spatial index
├── assets/
│   ├── nepal_local_bodies.geojson.gz   # Simplified 777 Nepal local bodies (~2.0 MB)
│   └── nepali_vocab.json               # Curated 3,000 Nepali words (~776 KB)
├── .github/workflows/pages.yml         # Syncs ./assets updates into gh-pages
├── requirements.txt
├── LICENSE
└── README.md

gh-pages (deployment-only web UI at https://kata.prabe.sh)
├── index.html                          # Static Leaflet UI + cascading picker
├── js/geocoders.js                     # Client-side JS geocoding engines
├── assets/                             # Shared with main
├── CNAME                               # kata.prabe.sh
└── .nojekyll
```

---

## License
MIT License — see [LICENSE](LICENSE). Free for anyone to use, modify, and integrate into open-source or commercial projects in Nepal and beyond.
