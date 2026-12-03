# Open Nepal Geocoding (`kata.prabe.sh`)

Live web app: https://kata.prabe.sh

Open Nepal Geocoding is an offline-capable, reversible geocoding engine for Nepal. It converts coordinates between four deterministic grid formats at roughly 3.5m × 3.5m resolution and resolves locations across all 777 local bodies of Nepal.

## Why this exists

The idea came from watching the final pitch in [Shark Tank Nepal Season 2, Episode 01](https://www.youtube.com/watch?v=l5XnIS4C_w4&t=3053) (from 00:50:53 onward), where a private grid-based addressing system ("Kata ho") was pitched at a 15 crore valuation and closed a milestone-based 7.5 crore deal at 01:10:10.

Dividing the Earth into grid squares is coordinate math. India Post and IIT Hyderabad published [DIGIPIN](https://www.indiapost.gov.in/documents/offerings/intiatives/DIGIPIN_Technical_document.pdf) as an open national standard, and Google released [Open Location Code (Plus Codes)](https://github.com/google/open-location-code) under an open license.

This repository shows how grid-and-word addressing works in a few dozen lines of reversible arithmetic, and proposes MuniPin (`K14-TR-3V6FRJ`, `B07-KT-85TY7`) as a free, MIT-licensed Nepal format that citizens, municipalities, delivery riders, and emergency services can host and inspect on their own.

## Supported formats

| Format | Scope | Cell size | Example (Kathmandu Durbar Sq) | Notes |
| :--- | :--- | :--- | :--- | :--- |
| MuniPin (primary Nepal grid) | All 777 Nepal local bodies | `~3.3m × 3.7m` | `B07-KT-85TY7` | Reversible |
| Official DIGIPIN (India Post / IIT-H) | `2.5° to 38.5°N, 63.5° to 99.5°E` (covers Nepal) | `~3.4m × 3.8m` | `2CP-8LC-J7CM` | Follows official spec |
| Google Maps Plus Code (OLC) | Global | `~3.1m × 2.8m` (11-char) | `7MS7P835+M26` | Follows official spec |
| KataPin (exemplary demo word-grid) | Global (`10° × 10°` zones) | `~3.3m × 3.7m` | `422 देही अवर 2525` / `४२२ देही अवर २५२५` | Demo using our 3,000-word list |

## How the Nepal formats work

### 1. MuniPin (`PDD-MM-XXXXX[X]`)

MuniPin encodes Nepal's administrative hierarchy directly into the prefix:

- `P` is the province letter: `K` for Koshi (14 districts, `K01` to `K14`), `M` for Madhesh (8 districts, `M01` to `M08`), `B` for Bagmati (13 districts, `B01` to `B13`), `G` for Gandaki (11 districts, `G01` to `G11`), `L` for Lumbini (12 districts, `L01` to `L12`), `R` for Karnali (10 districts, `R01` to `R10`), and `S` for Sudurpashchim (9 districts, `S01` to `S09`).
- `DD` is the two-digit district index inside that province (`01` to `14`).
- `MM` is a unique two-character code per municipality within the district, starting with the municipality's first letter (for example, `K14-TR` for Triyuga in Udayapur, `B07-KT` for Kathmandu, and `G04-PO` for Pokhara).
- `XXXXX` or `XXXXXX` is a base-32 (`23456789ABCDEFGHJKLMNPQRSTUVWXYZ`) linear congruential permutation of `(row, col)` inside the municipality's `1/30000°` (~3.7m × 3.3m) bounding grid. Five characters hold `32^5 = 33,554,432` cells and six characters hold `32^6 = 1,073,741,824` cells, giving every local body enough collision-free slots with exact reverse decoding.

Because MuniPin encodes exact province and district bounds in its prefix, forms and APIs can validate codes with a regular expression without looking up a database:

```regex
^(?:K(?:0[1-9]|1[0-4])|M0[1-8]|B(?:0[1-9]|1[0-3])|G(?:0[1-9]|1[0-1])|L(?:0[1-9]|1[0-2])|R(?:0[1-9]|10)|S0[1-9])-[A-Z][A-Z2-9]-[23456789ABCDEFGHJKLMNPQRSTUVWXYZ]{5,6}$
```

Compact form (when strict per-province district bounds are checked separately):

```regex
^[KMBGLRS](0[1-9]|1[0-4])-[A-Z][A-Z2-9]-[23456789A-HJ-NP-Z]{5,6}$
```

### 2. Official DIGIPIN (`XXX-XXX-XXXX`)

Implements the Department of Posts (India), IIT Hyderabad, and NRSC-ISRO 10-level `4 × 4` anticlockwise spiral grid over `2.5°N to 38.5°N, 63.5°E to 99.5°E`, which covers all of Nepal.

### 3. Google Maps format (Open Location Code)

Pure-Python encoder and decoder for 10-character and 11-character Google Plus Codes, decimal coordinates, DMS strings, and Google Maps links.

### 4. KataPin (`<Zone3> <Word1> <Word2> <Sub4>`, exemplary demo)

KataPin is an open demo showing how word-grid addressing works mathematically. Because Kataho's private wordlist is not public, this demo uses our own 3,000-word Nepali dictionary (`assets/nepali_vocab.json`):

- WGS84 coordinates are split into `10° × 10°` zones (`000` to `647`).
- Each zone is divided into `3,000 × 3,000 = 9,000,000` neighborhood blocks (`~370m × 330m`).
- A coprime linear congruential permutation (`(block_id * A + B) mod 9,000,000`) maps each block to two Devanagari words from `assets/nepali_vocab.json`.
- Each neighborhood block splits into a `100 × 100` micro-grid (`0000` to `9999`), giving `~3.7m × 3.3m` cells.

## Quickstart

### Live web app (`gh-pages` branch)

The browser app lives on the [`gh-pages`](https://github.com/prabeshAryal/open-nepal-geocoding/tree/gh-pages) branch and runs at https://kata.prabe.sh without a backend. It supports clicking or dragging a pin on Satellite tiles, overlaying grid cells (`MuniPin`, `DIGIPIN`, `Plus Code`, `KataPin`), decoding any format or place name, and picking locations from a State, District, and Municipality dropdown across all 777 local bodies.

### Python library and FastAPI server (`main` branch)

Install the Python dependencies and run the API server:

```bash
pip install -r requirements.txt
uvicorn app:app --host 127.0.0.1 --port 8088 --reload
```

On first launch, `app.py` builds the local temporary SQLite index (`mapping_temp.db`) from `./assets`. Interactive Swagger docs are served at `http://127.0.0.1:8088/docs`.

## REST API reference

| Endpoint | Purpose | Example |
| :--- | :--- | :--- |
| `GET /api/geocode?lat=...&lng=...` | Encode `(lat, lng)` into MuniPin, KataPin, DIGIPIN, Plus Code, and Nepal admin boundary | `/api/geocode?lat=27.70417&lng=85.3075` |
| `GET /api/decode?q=...` | Auto-detect and decode coordinates, any grid pin, or a municipality name | `/api/decode?q=B07-KT-85TY7` |
| `GET /api/grid?lat=...&lng=...&mode=...` | Return grid cells (`katapin`, `munipin`, `digipin`, `pluscode`) for map rendering | `/api/grid?lat=27.70417&lng=85.3075&mode=munipin` |
| `GET /api/hierarchy` | List all 777 Nepal local bodies with State, District, `muni_code`, and centroids | `/api/hierarchy` |
| `GET /api/search?q=...&limit=15` | Search municipalities by name, district, or `muni_code` prefix | `/api/search?q=K14` |

## Python library usage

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

## Project structure

```text
main (core engine, REST API, and shared assets)
├── geocoders.py                        # DIGIPIN, Plus Code, KataPin, MuniPin engines
├── build_temp_db.py                    # Builds mapping_temp.db from ./assets
├── app.py                              # FastAPI REST API server and spatial index
├── assets/
│   ├── nepal_local_bodies.geojson.gz   # Simplified 777 Nepal local bodies (~2.0 MB)
│   └── nepali_vocab.json               # Curated 3,000 Nepali words (~776 KB)
├── .github/workflows/pages.yml         # Syncs ./assets updates into gh-pages
├── requirements.txt
├── LICENSE
└── README.md

gh-pages (deployment-only web UI at https://kata.prabe.sh)
├── index.html                          # Static Leaflet UI and cascading picker
├── js/geocoders.js                     # Client-side JS geocoding engines
├── assets/                             # Shared with main
├── CNAME                               # kata.prabe.sh
└── .nojekyll
```

## License

MIT License. See [LICENSE](LICENSE). Anyone can use, modify, and redistribute this project for free.
