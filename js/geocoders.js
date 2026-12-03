/**
 * Open Nepal Geocoding — Client-side JS Engines (100% parity with geocoders.py)
 * Supports: MuniPin, KataPin, Official DIGIPIN, Google Plus Codes (OLC), and Point-in-Polygon.
 */
(function (root) {
  "use strict";

  // ---------------------------------------------------------------------------
  // 1. Official India Post DIGIPIN
  // ---------------------------------------------------------------------------
  const DIGIPIN_GRID = [
    ["F", "C", "9", "8"],
    ["J", "3", "2", "7"],
    ["K", "4", "5", "6"],
    ["L", "M", "P", "T"],
  ];

  const DIGIPIN_BOUNDS = {
    min_lat: 2.5,
    max_lat: 38.5,
    min_lon: 63.5,
    max_lon: 99.5,
  };

  const DIGIPIN_SYMBOL_POS = {};
  for (let r = 0; r < 4; r++) {
    for (let c = 0; c < 4; c++) {
      DIGIPIN_SYMBOL_POS[DIGIPIN_GRID[r][c]] = [r, c];
    }
  }

  function cellSizeMeters(minLat, maxLat, minLon, maxLon) {
    const midLat = ((minLat + maxLat) / 2.0) * (Math.PI / 180.0);
    const heightM = (maxLat - minLat) * 111320.0;
    const widthM = (maxLon - minLon) * 111320.0 * Math.max(0.01, Math.cos(midLat));
    return {
      width_m: Math.round(widthM * 100) / 100,
      height_m: Math.round(heightM * 100) / 100,
      area_m2: Math.round(widthM * heightM * 100) / 100,
    };
  }

  function encodeDigipin(lat, lon) {
    if (lat < DIGIPIN_BOUNDS.min_lat || lat > DIGIPIN_BOUNDS.max_lat) {
      return {
        valid: false,
        code: null,
        reason: `Latitude ${lat.toFixed(6)} outside DIGIPIN range [2.5, 38.5]`,
      };
    }
    if (lon < DIGIPIN_BOUNDS.min_lon || lon > DIGIPIN_BOUNDS.max_lon) {
      return {
        valid: false,
        code: null,
        reason: `Longitude ${lon.toFixed(6)} outside DIGIPIN range [63.5, 99.5]`,
      };
    }

    let minLat = DIGIPIN_BOUNDS.min_lat;
    let maxLat = DIGIPIN_BOUNDS.max_lat;
    let minLon = DIGIPIN_BOUNDS.min_lon;
    let maxLon = DIGIPIN_BOUNDS.max_lon;
    const chars = [];

    for (let level = 1; level <= 10; level++) {
      const latDiv = (maxLat - minLat) / 4.0;
      const lonDiv = (maxLon - minLon) / 4.0;

      let row = 3 - Math.floor((lat - minLat) / latDiv);
      let col = Math.floor((lon - minLon) / lonDiv);
      row = Math.max(0, Math.min(row, 3));
      col = Math.max(0, Math.min(col, 3));

      chars.push(DIGIPIN_GRID[row][col]);
      if (level === 3 || level === 6) chars.push("-");

      const newMaxLat = minLat + latDiv * (4 - row);
      const newMinLat = minLat + latDiv * (3 - row);
      const newMinLon = minLon + lonDiv * col;
      const newMaxLon = newMinLon + lonDiv;

      minLat = newMinLat;
      maxLat = newMaxLat;
      minLon = newMinLon;
      maxLon = newMaxLon;
    }

    const code = chars.join("");
    return {
      valid: true,
      code,
      raw: code.replace(/-/g, ""),
      center: [(minLat + maxLat) / 2.0, (minLon + maxLon) / 2.0],
      bounds: [minLat, minLon, maxLat, maxLon],
      cell_meters: cellSizeMeters(minLat, maxLat, minLon, maxLon),
    };
  }

  function decodeDigipin(code) {
    const cleaned = code.trim().toUpperCase().replace(/[\s-]+/g, "");
    if (cleaned.length !== 10) {
      throw new Error(`DIGIPIN must be 10 characters (excluding hyphens), got ${cleaned.length}`);
    }

    let minLat = DIGIPIN_BOUNDS.min_lat;
    let maxLat = DIGIPIN_BOUNDS.max_lat;
    let minLon = DIGIPIN_BOUNDS.min_lon;
    let maxLon = DIGIPIN_BOUNDS.max_lon;

    for (const ch of cleaned) {
      const pos = DIGIPIN_SYMBOL_POS[ch];
      if (!pos) {
        throw new Error(`Invalid DIGIPIN symbol '${ch}'. Allowed: 23456789CFJKLMPT`);
      }
      const [row, col] = pos;
      const latDiv = (maxLat - minLat) / 4.0;
      const lonDiv = (maxLon - minLon) / 4.0;

      const newMaxLat = minLat + latDiv * (4 - row);
      const newMinLat = minLat + latDiv * (3 - row);
      const newMinLon = minLon + lonDiv * col;
      const newMaxLon = newMinLon + lonDiv;

      minLat = newMinLat;
      maxLat = newMaxLat;
      minLon = newMinLon;
      maxLon = newMaxLon;
    }

    return {
      valid: true,
      code: `${cleaned.slice(0, 3)}-${cleaned.slice(3, 6)}-${cleaned.slice(6)}`,
      center: [(minLat + maxLat) / 2.0, (minLon + maxLon) / 2.0],
      bounds: [minLat, minLon, maxLat, maxLon],
      cell_meters: cellSizeMeters(minLat, maxLat, minLon, maxLon),
    };
  }

  // ---------------------------------------------------------------------------
  // 2. Google Maps Plus Codes (Open Location Code - OLC)
  // ---------------------------------------------------------------------------
  const OLC_ALPHABET = "23456789CFGHJMPQRSTVWX";
  const OLC_PAIR_RESOLUTIONS = [20.0, 1.0, 0.05, 0.0025, 0.000125];
  const OLC_GRID_COLS = 4;
  const OLC_GRID_ROWS = 5;

  function clipLat(lat) {
    return Math.min(90.0, Math.max(-90.0, lat));
  }

  function normalizeLon(lon) {
    while (lon < -180.0) lon += 360.0;
    while (lon >= 180.0) lon -= 360.0;
    return lon;
  }

  function encodePlusCode(lat, lon, codeLength = 11) {
    codeLength = Math.max(10, Math.min(codeLength, 15));
    lat = clipLat(lat);
    lon = normalizeLon(lon);
    if (lat === 90.0) lat -= 1e-9;

    let latU = Math.min(180 * 25000000 - 1, Math.max(0, Math.floor((lat + 90.0) * 25000000)));
    let lonU = Math.min(360 * 8192000 - 1, Math.max(0, Math.floor((lon + 180.0) * 8192000)));

    const gridDigits = [];
    for (let step = 0; step < 5; step++) {
      const ld = latU % 5;
      const nd = lonU % 4;
      if (5 - step <= Math.max(0, codeLength - 10)) {
        gridDigits.push(OLC_ALPHABET[ld * 4 + nd]);
      }
      latU = Math.floor(latU / 5);
      lonU = Math.floor(lonU / 4);
    }

    const pairDigits = [];
    for (let i = 0; i < 5; i++) {
      const ld = latU % 20;
      const nd = lonU % 20;
      pairDigits.push(OLC_ALPHABET[nd]);
      pairDigits.push(OLC_ALPHABET[ld]);
      latU = Math.floor(latU / 20);
      lonU = Math.floor(lonU / 20);
    }

    const fullPairs = pairDigits.reverse().join("");
    const extra = gridDigits.reverse().join("");
    const combined = fullPairs + extra;
    return combined.slice(0, 8) + "+" + combined.slice(8, codeLength);
  }

  function decodePlusCode(code) {
    const cleaned = code.trim().toUpperCase().replace(/\s+/g, "");
    if (!cleaned.includes("+")) {
      throw new Error("Plus Code must contain '+' separator (e.g. 7MS7P835+M26)");
    }
    const [left, right] = cleaned.split("+", 2);
    if (left.length !== 8 || left.includes("0")) {
      throw new Error("Full Plus Code required (8 chars before '+', e.g. 7MS7P835+M26)");
    }

    const chars = left + right;
    if (chars.length < 10 || chars.length > 15) {
      throw new Error("Plus Code must have 10 to 15 alphanumeric symbols");
    }

    let latLo = -90.0;
    let lonLo = -180.0;
    let latRes = 20.0;
    let lonRes = 20.0;

    for (let i = 0; i < 10; i += 2) {
      const res = OLC_PAIR_RESOLUTIONS[i / 2];
      const latIdx = OLC_ALPHABET.indexOf(chars[i]);
      const lonIdx = OLC_ALPHABET.indexOf(chars[i + 1]);
      if (latIdx === -1 || lonIdx === -1) {
        throw new Error(`Invalid Plus Code character in '${chars.slice(i, i + 2)}'`);
      }
      latLo += latIdx * res;
      lonLo += lonIdx * res;
      latRes = res;
      lonRes = res;
    }

    for (let i = 10; i < chars.length; i++) {
      const idx = OLC_ALPHABET.indexOf(chars[i]);
      if (idx === -1) throw new Error(`Invalid Plus Code character '${chars[i]}'`);
      const row = Math.floor(idx / OLC_GRID_COLS);
      const col = idx % OLC_GRID_COLS;
      latRes /= OLC_GRID_ROWS;
      lonRes /= OLC_GRID_COLS;
      latLo += row * latRes;
      lonLo += col * lonRes;
    }

    const latHi = latLo + latRes;
    const lonHi = lonLo + lonRes;
    return {
      valid: true,
      code: cleaned,
      center: [(latLo + latHi) / 2.0, (lonLo + lonHi) / 2.0],
      bounds: [latLo, lonLo, latHi, lonHi],
      cell_meters: cellSizeMeters(latLo, latHi, lonLo, lonHi),
    };
  }

  function toDms(deg, isLat) {
    const hemi = isLat ? (deg >= 0 ? "N" : "S") : deg >= 0 ? "E" : "W";
    const val = Math.abs(deg);
    const d = Math.floor(val);
    const mFloat = (val - d) * 60.0;
    const m = Math.floor(mFloat);
    const s = (mFloat - m) * 60.0;
    return `${d}°${String(m).padStart(2, "0")}'${s.toFixed(1).padStart(4, "0")}"${hemi}`;
  }

  function formatGoogleMaps(lat, lon) {
    const pc10 = encodePlusCode(lat, lon, 10);
    const pc11 = encodePlusCode(lat, lon, 11);
    const decoded = decodePlusCode(pc11);
    return {
      plus_code: pc11,
      plus_code_10: pc10,
      decimal: `${lat.toFixed(6)}, ${lon.toFixed(6)}`,
      dms: `${toDms(lat, true)} ${toDms(lon, false)}`,
      url: `https://www.google.com/maps/search/?api=1&query=${lat.toFixed(6)},${lon.toFixed(6)}`,
      bounds: decoded.bounds,
      cell_meters: decoded.cell_meters,
    };
  }

  // ---------------------------------------------------------------------------
  // BigInt modular helpers (exact Python parity for KataPin & MuniPin)
  // ---------------------------------------------------------------------------
  function gcdBig(a, b) {
    while (b !== 0n) {
      const t = a % b;
      a = b;
      b = t;
    }
    return a;
  }

  function modInverse(a, m) {
    if (m === 1n) return 0n;
    let m0 = m;
    let x0 = 0n;
    let x1 = 1n;
    a = ((a % m) + m) % m;
    while (a > 1n) {
      const q = a / m;
      let t = m;
      m = a % m;
      a = t;
      t = x0;
      x0 = x1 - q * x0;
      x1 = t;
    }
    if (x1 < 0n) x1 += m0;
    return x1;
  }

  // ---------------------------------------------------------------------------
  // 3. KataPin: Reversible Nepali Word-Grid
  // ---------------------------------------------------------------------------
  const ZONE_SIZE_DEG = 10.0;
  const LAT_ZONES = 18;
  const LON_ZONES = 36;
  const BLOCKS_PER_AXIS = 3000;
  const SUB_PER_AXIS = 100;
  const CELLS_PER_DEG = 30000;
  const TOTAL_BLOCKS_BIG = 9000000n;
  const KATA_A = 4912349n;
  const KATA_B = 3141593n;
  const KATA_A_INV = modInverse(KATA_A, TOTAL_BLOCKS_BIG);

  const DEV_DIGITS = "०१२३४५६७८९";
  function toDevanagariDigits(str) {
    return str.replace(/[0-9]/g, (d) => DEV_DIGITS[Number(d)]);
  }
  function toAsciiDigits(str) {
    return str.replace(/[०-९]/g, (d) => String(DEV_DIGITS.indexOf(d)));
  }

  class KataPinCodec {
    constructor(vocabItems) {
      if (vocabItems.length !== BLOCKS_PER_AXIS) {
        throw new Error(`Expected ${BLOCKS_PER_AXIS} vocab words, got ${vocabItems.length}`);
      }
      this.vocab = vocabItems;
      this.wordToId = new Map();
      for (const item of vocabItems) {
        this.wordToId.set(item.word, item.id);
      }
    }

    encode(lat, lon) {
      lat = clipLat(lat);
      lon = normalizeLon(lon);

      const zoneLat = Math.min(LAT_ZONES - 1, Math.max(0, Math.floor((lat + 90.0) / ZONE_SIZE_DEG)));
      const zoneLon = Math.min(LON_ZONES - 1, Math.max(0, Math.floor((lon + 180.0) / ZONE_SIZE_DEG)));
      const zoneId = zoneLat * LON_ZONES + zoneLon;

      const zLatMin = -90.0 + zoneLat * ZONE_SIZE_DEG;
      const zLonMin = -180.0 + zoneLon * ZONE_SIZE_DEG;

      const maxCell = BLOCKS_PER_AXIS * SUB_PER_AXIS - 1;
      const cellY = Math.min(maxCell, Math.max(0, Math.floor((lat - zLatMin) * CELLS_PER_DEG)));
      const cellX = Math.min(maxCell, Math.max(0, Math.floor((lon - zLonMin) * CELLS_PER_DEG)));

      const blockY = Math.floor(cellY / SUB_PER_AXIS);
      const subY = cellY % SUB_PER_AXIS;
      const blockX = Math.floor(cellX / SUB_PER_AXIS);
      const subX = cellX % SUB_PER_AXIS;

      const blockId = BigInt(blockY * BLOCKS_PER_AXIS + blockX);
      const shuffled = Number((blockId * KATA_A + KATA_B) % TOTAL_BLOCKS_BIG);
      const w1Idx = Math.floor(shuffled / BLOCKS_PER_AXIS);
      const w2Idx = shuffled % BLOCKS_PER_AXIS;

      const e1 = this.vocab[w1Idx];
      const e2 = this.vocab[w2Idx];

      const zoneStr = String(zoneId).padStart(3, "0");
      const subStr = String(subY).padStart(2, "0") + String(subX).padStart(2, "0");
      const codeAscii = `${zoneStr} ${e1.word} ${e2.word} ${subStr}`;
      const codeNepali = toDevanagariDigits(codeAscii);

      const minLat = zLatMin + cellY / CELLS_PER_DEG;
      const maxLat = zLatMin + (cellY + 1) / CELLS_PER_DEG;
      const minLon = zLonMin + cellX / CELLS_PER_DEG;
      const maxLon = zLonMin + (cellX + 1) / CELLS_PER_DEG;

      const blkMinLat = zLatMin + (blockY * SUB_PER_AXIS) / CELLS_PER_DEG;
      const blkMaxLat = zLatMin + ((blockY + 1) * SUB_PER_AXIS) / CELLS_PER_DEG;
      const blkMinLon = zLonMin + (blockX * SUB_PER_AXIS) / CELLS_PER_DEG;
      const blkMaxLon = zLonMin + ((blockX + 1) * SUB_PER_AXIS) / CELLS_PER_DEG;

      return {
        valid: true,
        code: codeAscii,
        code_nepali: codeNepali,
        zone_id: zoneId,
        words: [e1, e2],
        sub_code: subStr,
        center: [(minLat + maxLat) / 2.0, (minLon + maxLon) / 2.0],
        bounds: [minLat, minLon, maxLat, maxLon],
        block_bounds: [blkMinLat, blkMinLon, blkMaxLat, blkMaxLon],
        cell_meters: cellSizeMeters(minLat, maxLat, minLon, maxLon),
        math_trace: {
          zone_lat: zoneLat,
          zone_lon: zoneLon,
          block_y: blockY,
          block_x: blockX,
          block_id: Number(blockId),
          shuffled_id: shuffled,
          w1_idx: w1Idx,
          w2_idx: w2Idx,
          sub_y: subY,
          sub_x: subX,
        },
      };
    }

    decode(code) {
      const normalized = toAsciiDigits(code.trim());
      const parts = normalized.split(/[\s-]+/);
      if (parts.length !== 4) {
        throw new Error(
          "KataPin format must be '<Zone3> <Word1> <Word2> <Sub4>', e.g. '422 देही अवर 2525'"
        );
      }
      const [zoneStr, w1, w2, subStr] = parts;
      if (!/^\d+$/.test(zoneStr)) throw new Error(`Zone must be numeric (000-647), got '${zoneStr}'`);
      const zoneId = parseInt(zoneStr, 10);
      if (zoneId < 0 || zoneId >= LAT_ZONES * LON_ZONES) {
        throw new Error(`Zone out of range (0-647): ${zoneId}`);
      }
      if (!this.wordToId.has(w1)) throw new Error(`Word '${w1}' is not in the 3,000-word KataPin dictionary`);
      if (!this.wordToId.has(w2)) throw new Error(`Word '${w2}' is not in the 3,000-word KataPin dictionary`);
      if (!/^\d{4}$/.test(subStr)) throw new Error(`Sub-grid must be 4 digits (0000-9999), got '${subStr}'`);

      const w1Idx = this.wordToId.get(w1);
      const w2Idx = this.wordToId.get(w2);
      const shuffled = BigInt(w1Idx * BLOCKS_PER_AXIS + w2Idx);
      const blockId = Number((((shuffled - KATA_B) * KATA_A_INV) % TOTAL_BLOCKS_BIG + TOTAL_BLOCKS_BIG) % TOTAL_BLOCKS_BIG);
      const blockY = Math.floor(blockId / BLOCKS_PER_AXIS);
      const blockX = blockId % BLOCKS_PER_AXIS;

      const subY = parseInt(subStr.slice(0, 2), 10);
      const subX = parseInt(subStr.slice(2), 10);
      const cellY = blockY * SUB_PER_AXIS + subY;
      const cellX = blockX * SUB_PER_AXIS + subX;

      const zoneLat = Math.floor(zoneId / LON_ZONES);
      const zoneLon = zoneId % LON_ZONES;
      const zLatMin = -90.0 + zoneLat * ZONE_SIZE_DEG;
      const zLonMin = -180.0 + zoneLon * ZONE_SIZE_DEG;

      const minLat = zLatMin + cellY / CELLS_PER_DEG;
      const maxLat = zLatMin + (cellY + 1) / CELLS_PER_DEG;
      const minLon = zLonMin + cellX / CELLS_PER_DEG;
      const maxLon = zLonMin + (cellX + 1) / CELLS_PER_DEG;

      return this.encode((minLat + maxLat) / 2.0, (minLon + maxLon) / 2.0);
    }
  }

  // ---------------------------------------------------------------------------
  // 4. MuniPin: Province + District + Municipality + Base-32 Alphanumeric Hash
  // ---------------------------------------------------------------------------
  const MUNIPIN_ALPHA = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ";
  const MUNIPIN_BASE = 32n;
  const MUNIPIN_INDEX = {};
  for (let i = 0; i < MUNIPIN_ALPHA.length; i++) {
    MUNIPIN_INDEX[MUNIPIN_ALPHA[i]] = BigInt(i);
  }

  function encodeBase32(numBig, width) {
    const chars = [];
    let n = numBig;
    for (let i = 0; i < width; i++) {
      const rem = Number(n % MUNIPIN_BASE);
      n = n / MUNIPIN_BASE;
      chars.push(MUNIPIN_ALPHA[rem]);
    }
    return chars.reverse().join("");
  }

  function decodeBase32(text) {
    let val = 0n;
    for (const ch of text) {
      if (!(ch in MUNIPIN_INDEX)) {
        throw new Error(`Invalid MuniPin symbol '${ch}'. Allowed: ${MUNIPIN_ALPHA}`);
      }
      val = val * MUNIPIN_BASE + MUNIPIN_INDEX[ch];
    }
    return val;
  }

  class MuniPinCodec {
    constructor(localBodies) {
      this.byId = new Map();
      this.byCode = new Map();

      for (const lb of localBodies) {
        const minLat = lb.min_lat;
        const maxLat = lb.max_lat;
        const minLon = lb.min_lon;
        const maxLon = lb.max_lon;
        const nRows = Math.max(1, Math.ceil((maxLat - minLat) * CELLS_PER_DEG));
        const nCols = Math.max(1, Math.ceil((maxLon - minLon) * CELLS_PER_DEG));
        const m = BigInt(nRows) * BigInt(nCols);
        const tailLen = m <= 32n ** 5n ? 5 : 6;

        let a = 1n;
        let b = 0n;
        let aInv = 1n;
        if (m > 1n) {
          const candidate = (m * 37n) / 100n;
          a = (candidate > 3n ? candidate : 3n) | 1n;
          while (gcdBig(a, m) !== 1n) {
            a += 2n;
          }
          b = (m / 7n + 12345n) % m;
          aInv = modInverse(a, m);
        }

        const spec = {
          id: lb.id,
          muni_code: lb.muni_code,
          min_lat: minLat,
          max_lat: maxLat,
          min_lon: minLon,
          max_lon: maxLon,
          n_rows: nRows,
          n_cols: nCols,
          total_cells: m,
          tail_len: tailLen,
          lcg_a: a,
          lcg_b: b,
          lcg_a_inv: aInv,
        };
        this.byId.set(spec.id, spec);
        this.byCode.set(spec.muni_code, spec);
      }
    }

    encode(lat, lon, localBodyId) {
      if (localBodyId == null || !this.byId.has(localBodyId)) {
        return {
          valid: false,
          code: null,
          reason: "Outside Nepal local body boundaries (777 municipalities)",
        };
      }
      const spec = this.byId.get(localBodyId);
      const row = Math.min(spec.n_rows - 1, Math.max(0, Math.floor((lat - spec.min_lat) * CELLS_PER_DEG)));
      const col = Math.min(spec.n_cols - 1, Math.max(0, Math.floor((lon - spec.min_lon) * CELLS_PER_DEG)));
      const cellId = BigInt(row) * BigInt(spec.n_cols) + BigInt(col);
      const hashed = (cellId * spec.lcg_a + spec.lcg_b) % spec.total_cells;
      const tail = encodeBase32(hashed, spec.tail_len);
      const code = `${spec.muni_code}-${tail}`;

      const cMinLat = spec.min_lat + row / CELLS_PER_DEG;
      const cMaxLat = cMinLat + 1.0 / CELLS_PER_DEG;
      const cMinLon = spec.min_lon + col / CELLS_PER_DEG;
      const cMaxLon = cMinLon + 1.0 / CELLS_PER_DEG;

      return {
        valid: true,
        code,
        prefix: spec.muni_code,
        province_code: spec.muni_code[0],
        district_idx: spec.muni_code.slice(1, 3),
        muni_short: spec.muni_code.slice(4),
        tail,
        total_capacity: 32 ** spec.tail_len,
        muni_cells: Number(spec.total_cells),
        local_body_id: spec.id,
        center: [(cMinLat + cMaxLat) / 2.0, (cMinLon + cMaxLon) / 2.0],
        bounds: [cMinLat, cMinLon, cMaxLat, cMaxLon],
        cell_meters: cellSizeMeters(cMinLat, cMaxLat, cMinLon, cMaxLon),
        trace: {
          grid_dims: `${spec.n_rows} × ${spec.n_cols}`,
          row,
          col,
          cell_id: Number(cellId),
          hashed_id: Number(hashed),
          tail_len: spec.tail_len,
        },
      };
    }

    decode(code) {
      const cleaned = code.trim().toUpperCase().replace(/\s+/g, "");
      const m = cleaned.match(/^([A-Z]\d{2})-?([A-Z0-9]{2})-?([23456789A-HJ-NP-Z]{5,6})$/);
      if (!m) {
        throw new Error("MuniPin must match '<P><DD>-<MM>-<5..6 alphanumeric>', e.g. 'B07-KT-85TY7'");
      }
      const prefix = `${m[1]}-${m[2]}`;
      const tail = m[3];
      if (!this.byCode.has(prefix)) {
        throw new Error(`Unknown municipality prefix '${prefix}'`);
      }
      const spec = this.byCode.get(prefix);
      if (tail.length !== spec.tail_len) {
        throw new Error(`Municipality ${prefix} uses a ${spec.tail_len}-char tail, got ${tail.length}`);
      }
      const hashed = decodeBase32(tail);
      if (hashed >= spec.total_cells) {
        throw new Error(`Tail '${tail}' exceeds cell space for ${prefix}`);
      }
      const mTotal = spec.total_cells;
      const cellId = (((hashed - spec.lcg_b) * spec.lcg_a_inv) % mTotal + mTotal) % mTotal;
      const nColsBig = BigInt(spec.n_cols);
      const row = Number(cellId / nColsBig);
      const col = Number(cellId % nColsBig);

      const cMinLat = spec.min_lat + row / CELLS_PER_DEG;
      const cMaxLat = cMinLat + 1.0 / CELLS_PER_DEG;
      const cMinLon = spec.min_lon + col / CELLS_PER_DEG;
      const cMaxLon = cMinLon + 1.0 / CELLS_PER_DEG;

      return this.encode((cMinLat + cMaxLat) / 2.0, (cMinLon + cMaxLon) / 2.0, spec.id);
    }
  }

  // ---------------------------------------------------------------------------
  // 5. Point-in-Polygon & Unified GeoGridEngine
  // ---------------------------------------------------------------------------
  function pointInRing(x, y, ring) {
    let inside = false;
    for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
      const xi = ring[i][0], yi = ring[i][1];
      const xj = ring[j][0], yj = ring[j][1];
      const intersect = yi > y !== yj > y && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi;
      if (intersect) inside = !inside;
    }
    return inside;
  }

  function pointInPolygonCoords(x, y, rings) {
    if (!rings.length || !pointInRing(x, y, rings[0])) return false;
    for (let i = 1; i < rings.length; i++) {
      if (pointInRing(x, y, rings[i])) return false;
    }
    return true;
  }

  function pointInGeometry(lon, lat, geom) {
    if (!geom) return false;
    if (geom.type === "Polygon") {
      return pointInPolygonCoords(lon, lat, geom.coordinates);
    }
    if (geom.type === "MultiPolygon") {
      for (const poly of geom.coordinates) {
        if (pointInPolygonCoords(lon, lat, poly)) return true;
      }
    }
    return false;
  }

  function parseLatLonQuery(q) {
    const m = q.trim().match(/(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)/);
    if (m) {
      const lat = parseFloat(m[1]);
      const lon = parseFloat(m[2]);
      if (lat >= -90 && lat <= 90 && lon >= -180 && lon <= 180) {
        return [lat, lon];
      }
    }
    return null;
  }

  class GeoGridEngine {
    constructor(vocabItems, geojsonFC) {
      this.kataCodec = new KataPinCodec(vocabItems);
      this.localBodies = geojsonFC.features.map((feat) => {
        const p = feat.properties;
        const [minLat, maxLat, minLon, maxLon] = p.orig_bounds;
        return {
          id: p.id,
          muni_code: p.muni_code,
          state_c: p.state_c,
          state_n: p.state_n,
          dcode: p.dcode,
          district: p.district,
          district_n: p.district_n,
          gn_code: p.gn_code,
          name_en: p.name_en,
          name_np: p.name_np,
          type_en: p.type_en,
          type_np: p.type_np,
          min_lat: minLat,
          max_lat: maxLat,
          min_lon: minLon,
          max_lon: maxLon,
          centroid: p.centroid || [(minLat + maxLat) / 2.0, (minLon + maxLon) / 2.0],
          geojson: feat.geometry,
        };
      });
      this.byId = new Map(this.localBodies.map((lb) => [lb.id, lb]));
      this.muniCodec = new MuniPinCodec(this.localBodies);
      this.sortedHierarchy = [...this.localBodies]
        .sort((a, b) => a.state_c - b.state_c || a.dcode - b.dcode || a.name_en.localeCompare(b.name_en))
        .map((lb) => ({
          id: lb.id,
          muni_code: lb.muni_code,
          state_c: lb.state_c,
          state_n: lb.state_n,
          dcode: lb.dcode,
          district: lb.district,
          district_n: lb.district_n,
          name_en: lb.name_en,
          name_np: lb.name_np,
          type_np: lb.type_np,
          lat: lb.centroid[0],
          lng: lb.centroid[1],
        }));
    }

    lookupLocalBody(lat, lon) {
      for (const lb of this.localBodies) {
        if (lat < lb.min_lat || lat > lb.max_lat || lon < lb.min_lon || lon > lb.max_lon) continue;
        if (pointInGeometry(lon, lat, lb.geojson)) return lb;
      }
      return null;
    }

    geocode(lat, lon, localBodyOverrideId = null) {
      const digipin = encodeDigipin(lat, lon);
      const google_maps = formatGoogleMaps(lat, lon);
      const katapin = this.kataCodec.encode(lat, lon);
      let lb = this.lookupLocalBody(lat, lon);
      if (localBodyOverrideId != null && (!lb || lb.id !== localBodyOverrideId)) {
        lb = this.byId.get(localBodyOverrideId) || lb;
      }
      const munipin = this.muniCodec.encode(lat, lon, lb ? lb.id : null);
      const admin_text = lb
        ? `${lb.state_n} · ${lb.district_n} (${lb.district}) · ${lb.name_np} (${lb.name_en})`
        : null;

      return {
        input: { lat: Number(lat.toFixed(6)), lng: Number(lon.toFixed(6)) },
        digipin,
        google_maps,
        katapin,
        munipin,
        local_body: lb,
        admin_text,
      };
    }

    decodeQuery(q) {
      const query = q.trim();
      const coords = parseLatLonQuery(query);
      if (coords) {
        return { ...this.geocode(coords[0], coords[1]), detected_type: "coordinates" };
      }

      if (query.includes("+")) {
        const decoded = decodePlusCode(query);
        return { ...this.geocode(decoded.center[0], decoded.center[1]), detected_type: "plus_code" };
      }

      const mpClean = query.toUpperCase().replace(/\s+/g, "");
      if (/^[KMBGLRS]\d{2}-?[A-Z0-9]{2}-?[23456789A-HJ-NP-Z]{5,6}$/.test(mpClean)) {
        const decoded = this.muniCodec.decode(mpClean);
        return {
          ...this.geocode(decoded.center[0], decoded.center[1], decoded.local_body_id),
          detected_type: "munipin",
        };
      }

      const dpClean = query.toUpperCase().replace(/[\s-]+/g, "");
      if (dpClean.length === 10 && /^[23456789CFJKLMPT]{10}$/.test(dpClean)) {
        const decoded = decodeDigipin(query);
        return { ...this.geocode(decoded.center[0], decoded.center[1]), detected_type: "digipin" };
      }

      const parts = query.split(/[\s-]+/);
      if (parts.length === 4) {
        const decoded = this.kataCodec.decode(query);
        return { ...this.geocode(decoded.center[0], decoded.center[1]), detected_type: "katapin" };
      }

      const ql = query.toLowerCase();
      for (const lb of this.localBodies) {
        const hay = `${lb.muni_code} ${lb.name_en} ${lb.name_np} ${lb.district} ${lb.district_n}`.toLowerCase();
        if (hay.includes(ql)) {
          return {
            ...this.geocode(lb.centroid[0], lb.centroid[1]),
            detected_type: "local_body_match",
          };
        }
      }

      throw new Error("Could not parse as lat,lng, MuniPin, DIGIPIN, Plus Code, KataPin, or Nepal municipality.");
    }

    search(q = "", limit = 15) {
      const ql = q.trim().toLowerCase();
      const results = [];
      for (const lb of this.localBodies) {
        const hay = `${lb.muni_code} ${lb.name_en} ${lb.name_np} ${lb.district} ${lb.district_n} ${lb.state_n}`.toLowerCase();
        if (!ql || hay.includes(ql)) {
          results.push({
            kind: "local_body",
            muni_code: lb.muni_code,
            title: `[${lb.muni_code}] ${lb.name_np} (${lb.name_en})`,
            subtitle: `${lb.district_n} (${lb.district}) · ${lb.state_n}`,
            lat: lb.centroid[0],
            lng: lb.centroid[1],
          });
          if (results.length >= limit) break;
        }
      }
      return results;
    }

    getGrid(lat, lng, mode = "katapin") {
      const cells = [];
      if (mode === "digipin") {
        const dp = encodeDigipin(lat, lng);
        if (!dp.valid) return { mode, cells: [], parent_bounds: null };
        let minLat = 2.5, maxLat = 38.5, minLon = 63.5, maxLon = 99.5;
        for (let i = 0; i < 9; i++) {
          const [r, c] = DIGIPIN_SYMBOL_POS[dp.raw[i]];
          const latDiv = (maxLat - minLat) / 4.0;
          const lonDiv = (maxLon - minLon) / 4.0;
          maxLat = minLat + latDiv * (4 - r);
          minLat = minLat + latDiv * (3 - r);
          minLon = minLon + lonDiv * c;
          maxLon = minLon + lonDiv;
        }
        const latDiv = (maxLat - minLat) / 4.0;
        const lonDiv = (maxLon - minLon) / 4.0;
        for (let r = 0; r < 4; r++) {
          for (let c = 0; c < 4; c++) {
            const sym = DIGIPIN_GRID[r][c];
            cells.push({
              label: sym,
              bounds: [minLat + latDiv * (3 - r), minLon + lonDiv * c, minLat + latDiv * (4 - r), minLon + lonDiv * (c + 1)],
              active: sym === dp.raw[9],
            });
          }
        }
        return { mode, cells, parent_bounds: [minLat, minLon, maxLat, maxLon] };
      }

      if (mode === "pluscode") {
        const gm = formatGoogleMaps(lat, lng);
        const p10 = decodePlusCode(gm.plus_code_10);
        const [minLat, minLon, maxLat, maxLon] = p10.bounds;
        const latStep = (maxLat - minLat) / OLC_GRID_ROWS;
        const lonStep = (maxLon - minLon) / OLC_GRID_COLS;
        const activeCh = gm.plus_code[gm.plus_code.length - 1];
        for (let r = 0; r < OLC_GRID_ROWS; r++) {
          for (let c = 0; c < OLC_GRID_COLS; c++) {
            const ch = OLC_ALPHABET[r * OLC_GRID_COLS + c];
            cells.push({
              label: ch,
              bounds: [minLat + r * latStep, minLon + c * lonStep, minLat + (r + 1) * latStep, minLon + (c + 1) * lonStep],
              active: ch === activeCh,
            });
          }
        }
        return { mode, cells, parent_bounds: [minLat, minLon, maxLat, maxLon] };
      }

      if (mode === "munipin") {
        const lb = this.lookupLocalBody(lat, lng);
        if (!lb) return { mode, cells: [], parent_bounds: null };
        const spec = this.muniCodec.byId.get(lb.id);
        const mp = this.muniCodec.encode(lat, lng, lb.id);
        const centerR = mp.trace.row;
        const centerC = mp.trace.col;
        const nColsBig = BigInt(spec.n_cols);
        for (let dr = -4; dr <= 4; dr++) {
          for (let dc = -4; dc <= 4; dc++) {
            const rr = centerR + dr;
            const cc = centerC + dc;
            if (rr < 0 || rr >= spec.n_rows || cc < 0 || cc >= spec.n_cols) continue;
            const cellId = BigInt(rr) * nColsBig + BigInt(cc);
            const hashed = (cellId * spec.lcg_a + spec.lcg_b) % spec.total_cells;
            const tail = encodeBase32(hashed, spec.tail_len);
            const cMinLat = spec.min_lat + rr / CELLS_PER_DEG;
            const cMinLon = spec.min_lon + cc / CELLS_PER_DEG;
            cells.push({
              label: tail,
              bounds: [cMinLat, cMinLon, cMinLat + 1.0 / CELLS_PER_DEG, cMinLon + 1.0 / CELLS_PER_DEG],
              active: dr === 0 && dc === 0,
            });
          }
        }
        return { mode, cells, parent_bounds: [spec.min_lat, spec.min_lon, spec.max_lat, spec.max_lon] };
      }

      // Default: katapin 9x9
      const kp = this.kataCodec.encode(lat, lng);
      const t = kp.math_trace;
      const zLatMin = -90.0 + t.zone_lat * ZONE_SIZE_DEG;
      const zLonMin = -180.0 + t.zone_lon * ZONE_SIZE_DEG;
      const centerCy = t.block_y * SUB_PER_AXIS + t.sub_y;
      const centerCx = t.block_x * SUB_PER_AXIS + t.sub_x;
      const maxCell = BLOCKS_PER_AXIS * SUB_PER_AXIS - 1;

      for (let dy = -4; dy <= 4; dy++) {
        for (let dx = -4; dx <= 4; dx++) {
          const cy = Math.max(0, Math.min(maxCell, centerCy + dy));
          const cx = Math.max(0, Math.min(maxCell, centerCx + dx));
          const subY = cy % SUB_PER_AXIS;
          const subX = cx % SUB_PER_AXIS;
          const cMinLat = zLatMin + cy / CELLS_PER_DEG;
          const cMinLon = zLonMin + cx / CELLS_PER_DEG;
          cells.push({
            label: String(subY).padStart(2, "0") + String(subX).padStart(2, "0"),
            bounds: [cMinLat, cMinLon, cMinLat + 1.0 / CELLS_PER_DEG, cMinLon + 1.0 / CELLS_PER_DEG],
            active: dy === 0 && dx === 0,
          });
        }
      }
      return { mode: "katapin", cells, parent_bounds: kp.block_bounds };
    }
  }

  const exported = {
    DIGIPIN_GRID,
    encodeDigipin,
    decodeDigipin,
    encodePlusCode,
    decodePlusCode,
    formatGoogleMaps,
    KataPinCodec,
    MuniPinCodec,
    GeoGridEngine,
  };

  if (typeof module !== "undefined" && module.exports) {
    module.exports = exported;
  } else {
    root.GeoGrid = exported;
  }
})(typeof globalThis !== "undefined" ? globalThis : this);
