#!/usr/bin/env python3
"""
Weekday scraper & pie-chart percentage extractor for:
  (全日) 收陽燭定陰燭  —  陽燭 (%) vs 陰燭 (%)
from a public Google Drive folder containing *2.jpg files.

Designed to run:
  1. Automatically in GitHub Actions every weekday morning in Hong Kong (skipping HK public holidays)
  2. Locally on macOS / Linux (even with zero pip dependencies installed)
"""

from __future__ import annotations

import argparse
import base64
import csv
import datetime as dt
import html
import io
import json
import math
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
import zlib
from pathlib import Path
from zoneinfo import ZoneInfo

HKT = ZoneInfo("Asia/Hong_Kong")
DEFAULT_FOLDER_ID = "1AXu3G0Hc91tkDGqyn0pszylhd9VRd7cs"
GOVHK_HOLIDAYS_URL = "https://www.1823.gov.hk/common/ical/en.json"
WEEKDAY_NAMES_EN = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
WEEKDAY_NAMES_ZH = ["星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日"]

ROOT_DIR = Path(__file__).resolve().parent.parent
TEMPLATES_PATH = Path(__file__).resolve().parent / "arial_templates.json"
DEFAULT_JSON_OUT = ROOT_DIR / "docs" / "data" / "history.json"
DEFAULT_CSV_OUT = ROOT_DIR / "docs" / "data" / "history.csv"


def http_get_bytes(url: str, timeout: int = 25) -> bytes:
    """Fetch bytes via requests (if installed) or stdlib urllib."""
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
        )
    }
    try:
        import requests  # type: ignore

        resp = requests.get(url, headers=headers, timeout=timeout)
        resp.raise_for_status()
        return resp.content
    except ImportError:
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read()


def get_hk_holiday_name(target_date: dt.date) -> str | None:
    """
    Return the Hong Kong public holiday name if target_date is an official HK public holiday,
    otherwise None. Checks GovHK 1823 JSON feed first, then python `holidays` package fallback.
    """
    ymd = target_date.strftime("%Y%m%d")

    # Layer 1: Official Hong Kong Government 1823 iCal JSON feed
    try:
        raw = http_get_bytes(GOVHK_HOLIDAYS_URL, timeout=10)
        payload = json.loads(raw.decode("utf-8-sig"))
        calendars = payload.get("vcalendar") or []
        for cal in calendars:
            for ev in cal.get("vevent") or []:
                dtstart = ev.get("dtstart")
                start_val = dtstart[0] if isinstance(dtstart, list) and dtstart else dtstart
                dtend = ev.get("dtend")
                end_val = dtend[0] if isinstance(dtend, list) and dtend else None
                if isinstance(start_val, str):
                    if start_val == ymd:
                        return str(ev.get("summary") or "Hong Kong Public Holiday")
                    if end_val and isinstance(end_val, str) and start_val <= ymd < end_val:
                        return str(ev.get("summary") or "Hong Kong Public Holiday")
    except Exception:
        pass

    # Layer 2: Python `holidays` library offline fallback
    try:
        import holidays  # type: ignore

        hk_holidays = holidays.country_holidays("HK", years=[target_date.year])
        if target_date in hk_holidays:
            return str(hk_holidays.get(target_date))
    except Exception:
        pass

    return None


def parse_embedded_folder_html(folder_html: str) -> list[dict[str, str]]:
    """Parse Google Drive embeddedfolderview HTML into file dicts."""
    entries: list[dict[str, str]] = []
    pattern = re.compile(
        r'id="entry-([A-Za-z0-9_-]+)".*?'
        r'class="flip-entry-title">(.*?)</div>.*?'
        r'class="flip-entry-last-modified"><div>(.*?)</div>',
        re.S,
    )
    for match in pattern.finditer(folder_html):
        file_id = match.group(1).strip()
        title = html.unescape(re.sub(r"<[^>]+>", "", match.group(2)).strip())
        modified = html.unescape(re.sub(r"<[^>]+>", "", match.group(3)).strip())
        entries.append(
            {
                "file_id": file_id,
                "filename": title,
                "modified_label": modified,
                "view_url": f"https://drive.google.com/file/d/{file_id}/view",
            }
        )
    return entries


def is_target_suffix_2_image(filename: str) -> bool:
    """Match files ending with 2.jpg / 2.jpeg / 2.png (case-insensitive)."""
    lower = filename.strip().lower()
    return lower.endswith(("2.jpg", "2.jpeg", "2.png"))


def infer_record_date(filename: str, modified_label: str, ref_date: dt.date) -> dt.date:
    """
    Infer YYYY-MM-DD from filenames like `12282.JPG` (MMDD + '2') or `202612282.jpg`,
    falling back to Drive's modified label or ref_date.
    """
    stem = Path(filename).stem.strip()

    # Pattern 1: YYYYMMDD2 (9 digits ending in 2)
    m8 = re.match(r"^(\d{4})(\d{2})(\d{2})2$", stem)
    if m8:
        y, mo, da = int(m8.group(1)), int(m8.group(2)), int(m8.group(3))
        try:
            return dt.date(y, mo, da)
        except ValueError:
            pass

    # Pattern 2: MMDD2 (e.g. 12282.JPG -> month=12, day=28)
    m4 = re.match(r"^(\d{2})(\d{2})2$", stem)
    if m4:
        mo, da = int(m4.group(1)), int(m4.group(2))
        for year_candidate in (ref_date.year, ref_date.year - 1):
            try:
                cand = dt.date(year_candidate, mo, da)
                # Avoid future dates > 45 days ahead (handles Jan check of Dec file)
                if (cand - ref_date).days > 45:
                    continue
                return cand
            except ValueError:
                continue

    # Pattern 3: Drive modified label like "Dec 27"
    m_mod = re.match(r"^([A-Za-z]{3})\s+(\d{1,2})$", modified_label.strip())
    if m_mod:
        try:
            parsed = dt.datetime.strptime(
                f"{ref_date.year} {m_mod.group(1)} {int(m_mod.group(2)):02d}", "%Y %b %d"
            ).date()
            if (parsed - ref_date).days > 45:
                parsed = dt.date(ref_date.year - 1, parsed.month, parsed.day)
            return parsed
        except ValueError:
            pass

    return ref_date


def download_drive_image(file_id: str) -> bytes:
    """
    Download high-resolution rendered image from Google Drive.
    Uses Drive's thumbnail server (`sz=w2000`) first because it reliably transcodes
    iOS HEIC files named `.JPG` into clean standard PNG/JPEG bytes.
    """
    urls = [
        f"https://drive.google.com/thumbnail?id={file_id}&sz=w2000",
        f"https://drive.google.com/uc?export=download&id={file_id}",
    ]
    last_err: Exception | None = None
    for url in urls:
        try:
            data = http_get_bytes(url, timeout=30)
            if len(data) > 1024 and not data.lstrip().startswith(b"<!DOCTYPE html"):
                return data
        except Exception as exc:
            last_err = exc
    raise RuntimeError(f"Failed to download Google Drive file {file_id}: {last_err}")


def _decode_png_pure_python(data: bytes) -> tuple[int, int, list[bytes]]:
    """Pure-Python 8-bit RGB/RGBA/Gray PNG decoder returning (w, h, rgb_rows)."""
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("Not a PNG buffer")
    pos = 8
    chunks: list[bytes] = []
    w = h = bd = ctype = interlace = 0
    while pos < len(data):
        length = struct.unpack(">I", data[pos : pos + 4])[0]
        tag = data[pos + 4 : pos + 8]
        body = data[pos + 8 : pos + 8 + length]
        pos += 12 + length
        if tag == b"IHDR":
            w, h, bd, ctype, _, _, interlace = struct.unpack(">IIBBBBB", body)
        elif tag == b"IDAT":
            chunks.append(body)
    if bd != 8 or interlace != 0 or ctype not in (0, 2, 6):
        raise ValueError(f"Unsupported PNG mode bd={bd} ctype={ctype} interlace={interlace}")
    bpp = {0: 1, 2: 3, 6: 4}[ctype]
    raw = zlib.decompress(b"".join(chunks))
    stride = w * bpp
    rows_rgb: list[bytes] = []
    i = 0
    prev = bytearray(stride)
    for _ in range(h):
        filt = raw[i]
        row = bytearray(raw[i + 1 : i + 1 + stride])
        i += 1 + stride
        if filt == 1:
            for x in range(bpp, stride):
                row[x] = (row[x] + row[x - bpp]) & 0xFF
        elif filt == 2:
            for x in range(stride):
                row[x] = (row[x] + prev[x]) & 0xFF
        elif filt == 3:
            for x in range(stride):
                a = row[x - bpp] if x >= bpp else 0
                row[x] = (row[x] + ((a + prev[x]) >> 1)) & 0xFF
        elif filt == 4:
            for x in range(stride):
                a = row[x - bpp] if x >= bpp else 0
                b = prev[x]
                c = prev[x - bpp] if x >= bpp else 0
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                row[x] = (row[x] + pr) & 0xFF
        prev = row
        if ctype == 2:
            rows_rgb.append(bytes(row))
        elif ctype == 6:
            rgb = bytearray(w * 3)
            for px in range(w):
                a = row[px * 4 + 3] / 255.0
                rgb[px * 3] = int(round(row[px * 4] * a + 255 * (1 - a)))
                rgb[px * 3 + 1] = int(round(row[px * 4 + 1] * a + 255 * (1 - a)))
                rgb[px * 3 + 2] = int(round(row[px * 4 + 2] * a + 255 * (1 - a)))
            rows_rgb.append(bytes(rgb))
        else:
            rgb = bytearray(w * 3)
            for px in range(w):
                v = row[px]
                rgb[px * 3] = rgb[px * 3 + 1] = rgb[px * 3 + 2] = v
            rows_rgb.append(bytes(rgb))
    return w, h, rows_rgb


def _encode_gray_png(gw: int, gh: int, pixels: list[list[int]]) -> bytes:
    """Encode an 8-bit grayscale grid [0..255] into PNG bytes using stdlib."""

    def chunk(tag: bytes, body: bytes) -> bytes:
        crc = zlib.crc32(tag + body) & 0xFFFFFFFF
        return struct.pack(">I", len(body)) + tag + body + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", gw, gh, 8, 0, 0, 0, 0)
    raw = b"".join(b"\x00" + bytes(row) for row in pixels)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(raw))
        + chunk(b"IEND", b"")
    )


def load_image_rgb_rows(image_bytes: bytes) -> tuple[int, int, list[bytes]]:
    """Decode PNG/JPEG/HEIC bytes into (width, height, list_of_rgb_row_bytes)."""
    # 1. Pillow (supports PNG, JPEG, WebP, and HEIC via pillow-heif)
    try:
        try:
            import pillow_heif  # type: ignore

            pillow_heif.register_heif_opener()
        except ImportError:
            pass
        from PIL import Image  # type: ignore

        img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
        w, h = img.size
        raw = img.tobytes()
        stride = w * 3
        return w, h, [raw[y * stride : (y + 1) * stride] for y in range(h)]
    except ImportError:
        pass

    # 2. Pure-Python PNG decoder
    if image_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
        return _decode_png_pure_python(image_bytes)

    # 3. Local CLI conversion fallback (ImageMagick `magick` or macOS `sips`)
    with tempfile.TemporaryDirectory(dir="/tmp") as tmpdir:
        in_p = Path(tmpdir) / "input_img"
        out_p = Path(tmpdir) / "output.png"
        in_p.write_bytes(image_bytes)
        magick_bin = shutil.which("magick") or ("/opt/homebrew/bin/magick" if Path("/opt/homebrew/bin/magick").exists() else None)
        if magick_bin:
            try:
                subprocess.run([magick_bin, str(in_p), f"PNG24:{out_p}"], check=True, capture_output=True)
                return _decode_png_pure_python(out_p.read_bytes())
            except Exception:
                pass
        if shutil.which("sips"):
            try:
                env = {**os.environ, "TMPDIR": "/tmp"}
                subprocess.run(
                    ["sips", "-s", "format", "png", str(in_p), "--out", str(out_p)],
                    check=True,
                    capture_output=True,
                    env=env,
                )
                return _decode_png_pure_python(out_p.read_bytes())
            except Exception:
                pass

    raise RuntimeError("Pillow is required to decode non-PNG images when sips/magick are absent.")


def _ocr_with_tesseract(gray_png_bytes: bytes) -> float | None:
    """Run tesseract CLI if installed on isolated black-on-white percentage crop."""
    tess = shutil.which("tesseract")
    if not tess:
        return None
    with tempfile.TemporaryDirectory() as tmpdir:
        img_p = Path(tmpdir) / "label.png"
        img_p.write_bytes(gray_png_bytes)
        proc = subprocess.run(
            [
                tess,
                str(img_p),
                "stdout",
                "--psm",
                "7",
                "-c",
                "tessedit_char_whitelist=0123456789.%",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        txt = (proc.stdout or "").strip().replace(" ", "").rstrip("%")
        m = re.search(r"\d+(?:\.\d+)?", txt)
        if m:
            val = float(m.group(0))
            if 0.0 <= val <= 100.0:
                return round(val, 1)
    return None


def _ocr_with_arial_templates(ink_grid: list[list[float]], templates: dict[str, list[float]]) -> float | None:
    """
    Resolution-independent template recognizer for Google Charts Arial percentage labels
    (e.g. `54.1%`, `45.9%`, `8.2%`, `100%`).
    """
    if not ink_grid or not ink_grid[0]:
        return None
    gh, gw = len(ink_grid), len(ink_grid[0])
    col_ink = [sum(ink_grid[y][x] for y in range(gh) if ink_grid[y][x] > 0.38) for x in range(gw)]

    raw_segs: list[tuple[int, int]] = []
    in_seg = False
    s0 = 0
    for x, val in enumerate(col_ink):
        if val > 0.45 and not in_seg:
            in_seg = True
            s0 = x
        elif val <= 0.45 and in_seg:
            in_seg = False
            raw_segs.append((s0, x - 1))
    if in_seg:
        raw_segs.append((s0, gw - 1))
    if not raw_segs:
        return None

    # Measure full-height digit height H_d across segments
    seg_heights: list[int] = []
    for x0, x1 in raw_segs:
        ys = [y for y in range(gh) if any(ink_grid[y][x] > 0.38 for x in range(x0, x1 + 1))]
        if ys:
            seg_heights.append(max(ys) - min(ys) + 1)
    if not seg_heights:
        return None
    hd = float(max(seg_heights))
    if hd < 10:
        return None

    # Drop trailing '%' glyph (wider than a single digit: width >= 0.84 * H_d)
    if (raw_segs[-1][1] - raw_segs[-1][0] + 1) >= 0.84 * hd:
        raw_segs = raw_segs[:-1]

    # Split any touching 2-digit pair (width >= 0.90 * H_d) at minimum vertical ink column
    final_segs: list[tuple[int, int]] = []
    for x0, x1 in raw_segs:
        sw = x1 - x0 + 1
        if sw >= 0.90 * hd:
            mid_lo = x0 + sw // 3
            mid_hi = x0 + (2 * sw) // 3
            split_x = min(range(mid_lo, mid_hi + 1), key=lambda x: col_ink[x])
            final_segs.append((x0, split_x - 1))
            final_segs.append((split_x + 1, x1))
        else:
            final_segs.append((x0, x1))

    chars: list[str] = []
    for x0, x1 in final_segs:
        ys = [y for y in range(gh) if any(ink_grid[y][x] > 0.38 for x in range(x0, x1 + 1))]
        if not ys:
            continue
        y0, y1 = min(ys), max(ys)
        bh = y1 - y0 + 1
        bw = x1 - x0 + 1
        if bh < 0.38 * hd and bw < 0.38 * hd:
            chars.append(".")
            continue

        vec: list[float] = []
        for ty in range(16):
            iy = max(y0, min(y1, int(round(y0 + (ty + 0.5) * bh / 16.0 - 0.5))))
            for tx in range(12):
                ix = max(x0, min(x1, int(round(x0 + (tx + 0.5) * bw / 12.0 - 0.5))))
                vec.append(ink_grid[iy][ix])
        mean_v = sum(vec) / len(vec)
        vec = [v - mean_v for v in vec]
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        vec = [v / norm for v in vec]

        aspect = bw / max(1.0, float(bh))
        best_digit = max(
            templates,
            key=lambda d: sum(a * b for a, b in zip(vec, templates[d]))
            - (0.25 if ((d == "1") != (aspect < 0.48)) else 0.0),
        )
        chars.append(best_digit)

    text = "".join(chars)
    if re.match(r"^\d+(?:\.\d+)?$", text):
        val = float(text)
        if 0.0 <= val <= 100.0:
            return round(val, 1)
    return None


def _ocr_with_gemini_fallback(image_bytes: bytes) -> tuple[float, float] | None:
    """Optional Gemini API fallback if GEMINI_API_KEY is configured in environment."""
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        return None
    mime = "image/png" if image_bytes.startswith(b"\x89PNG") else "image/jpeg"
    payload = {
        "contents": [
            {
                "parts": [
                    {
                        "text": (
                            "Extract the exact percentages from the pie chart titled "
                            "'(全日) 收陽燭定陰燭' for 陽燭 and 陰燭. "
                            'Return strict JSON only: {"yang_pct": number, "yin_pct": number}'
                        )
                    },
                    {
                        "inline_data": {
                            "mime_type": mime,
                            "data": base64.b64encode(image_bytes).decode("ascii"),
                        }
                    },
                ]
            }
        ],
        "generationConfig": {"responseMimeType": "application/json", "temperature": 0},
    }
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={api_key}"
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=25) as resp:
            body = json.loads(resp.read().decode("utf-8"))
        txt = body["candidates"][0]["content"]["parts"][0]["text"]
        parsed = json.loads(txt)
        return round(float(parsed["yang_pct"]), 1), round(float(parsed["yin_pct"]), 1)
    except Exception:
        return None


def _find_top_pie_circle_bbox(w: int, h: int, rows: list[bytes]) -> tuple[int, int, int, int] | None:
    """
    Find the topmost circular pie-chart component of saturated pixels in the image.
    Works across full 3-chart images, single-chart crops, and dark Google Drive preview screenshots,
    automatically ignoring small legend dots and UI icons.
    """
    import collections

    step = max(1, min(w, h) // 420)
    gw, gh = w // step, h // step
    if gw < 20 or gh < 20:
        return None

    sat = [[False] * gw for _ in range(gh)]
    for gy in range(gh):
        row = rows[gy * step]
        for gx in range(gw):
            idx = (gx * step) * 3
            r, g, b = row[idx], row[idx + 1], row[idx + 2]
            if max(r, g, b) - min(r, g, b) > 65:
                sat[gy][gx] = True

    visited = [[False] * gw for _ in range(gh)]
    min_cells = max(100, int(gw * gh * 0.0025))
    circles: list[tuple[int, int, int, int]] = []

    for gy in range(gh):
        for gx in range(gw):
            if not sat[gy][gx] or visited[gy][gx]:
                continue
            q = collections.deque([(gx, gy)])
            visited[gy][gx] = True
            cnt = 0
            x0 = x1 = gx
            y0 = y1 = gy
            while q:
                cx_g, cy_g = q.popleft()
                cnt += 1
                if cx_g < x0:
                    x0 = cx_g
                if cx_g > x1:
                    x1 = cx_g
                if cy_g < y0:
                    y0 = cy_g
                if cy_g > y1:
                    y1 = cy_g
                # Bridge up to 2 grid cells so 1-3px white radial slice dividers stay in one component
                for dy in (-2, -1, 0, 1, 2):
                    ny = cy_g + dy
                    if not (0 <= ny < gh):
                        continue
                    for dx in (-2, -1, 0, 1, 2):
                        nx = cx_g + dx
                        if 0 <= nx < gw and sat[ny][nx] and not visited[ny][nx]:
                            visited[ny][nx] = True
                            q.append((nx, ny))

            bw = x1 - x0 + 1
            bh = y1 - y0 + 1
            if cnt < min_cells or bw < 18 or bh < 18:
                continue
            aspect = bw / float(bh)
            fill = cnt / float(bw * bh)
            if 0.78 <= aspect <= 1.28 and 0.45 <= fill <= 0.96:
                circles.append(
                    (
                        y0 * step,
                        x0 * step,
                        min(w - 1, (x1 + 1) * step + step),
                        min(h - 1, (y1 + 1) * step + step),
                    )
                )

    if not circles:
        return None
    circles.sort(key=lambda c: c[0])
    ty0, tx0, tx1, ty1 = circles[0]

    pad = max(6, step * 2)
    fx0, fx1, fy0, fy1 = w, 0, h, 0
    for y in range(max(0, ty0 - pad), min(h, ty1 + pad)):
        row = rows[y]
        for x in range(max(0, tx0 - pad), min(w, tx1 + pad)):
            idx = x * 3
            r, g, b = row[idx], row[idx + 1], row[idx + 2]
            if max(r, g, b) - min(r, g, b) > 70:
                if x < fx0:
                    fx0 = x
                if x > fx1:
                    fx1 = x
                if y < fy0:
                    fy0 = y
                if y > fy1:
                    fy1 = y
    if fx1 <= fx0 or fy1 <= fy0:
        return None
    return fx0, fy0, fx1, fy1


def extract_candle_pie_percentages(image_bytes: bytes) -> dict[str, float | str]:
    """
    Extract `陽燭` (Blue) and `陰燭` (Red) percentages from the top pie chart
    `(全日) 收陽燭定陰燭` in a `*2.jpg` Google Forms image.

    Combines:
      1. Connected-component circular pie detector + 3,600-ray geometric measurement
      2. Alpha-unmixed white-label isolation + Tesseract OCR (when available)
      3. Built-in Arial 12x16 template OCR
      4. Optional Gemini Vision fallback (if GEMINI_API_KEY is set)
    """
    w, h, rows = load_image_rgb_rows(image_bytes)
    templates: dict[str, list[float]] = json.loads(TEMPLATES_PATH.read_text(encoding="utf-8"))

    bbox = _find_top_pie_circle_bbox(w, h, rows)
    if bbox is None:
        gemini_res = _ocr_with_gemini_fallback(image_bytes)
        if gemini_res:
            return {
                "yang_pct": gemini_res[0],
                "yin_pct": gemini_res[1],
                "method": "gemini-vision",
            }
        raise ValueError("Could not locate top pie chart in image.")

    min_x, min_y, max_x, max_y = bbox
    cx = (min_x + max_x) / 2.0
    cy = (min_y + max_y) / 2.0
    radius = ((max_x - min_x) + (max_y - min_y)) / 4.0

    # Sample 3,600 radial angles across text-free inner radii to classify Blue (陽燭) vs Red (陰燭)
    n_rays = 3600
    slice_at: list[int] = []  # 1 = Blue (陽燭), 0 = Red (陰燭)
    sample_radii = (0.30, 0.42, 0.50)
    for i in range(n_rays):
        ang = 2.0 * math.pi * i / n_rays
        ca, sa = math.cos(ang), math.sin(ang)
        blue_diff = 0
        for rf in sample_radii:
            ix = max(0, min(w - 1, int(round(cx + rf * radius * ca))))
            iy = max(0, min(h - 1, int(round(cy + rf * radius * sa))))
            idx = ix * 3
            r, _, b = rows[iy][idx], rows[iy][idx + 1], rows[iy][idx + 2]
            blue_diff += b - r
        slice_at.append(1 if blue_diff > 0 else 0)

    yang_angle_pct = sum(slice_at) / n_rays * 100.0
    yin_angle_pct = 100.0 - yang_angle_pct

    # Handle 100% / 0% unanimous pie chart
    if yang_angle_pct > 99.6:
        return {"yang_pct": 100.0, "yin_pct": 0.0, "method": "geometric-unanimous"}
    if yin_angle_pct > 99.6:
        return {"yang_pct": 0.0, "yin_pct": 100.0, "method": "geometric-unanimous"}

    # Mask +-4.5 degrees around radial slice boundaries to exclude white divider lines
    far_from_border = [True] * n_rays
    for i in range(n_rays):
        if slice_at[i] != slice_at[(i - 1) % n_rays] or slice_at[i] != slice_at[(i + 1) % n_rays]:
            for d in range(-45, 46):
                far_from_border[(i + d) % n_rays] = False

    # Estimate median background RGB inside each slice at r = 0.42*R
    slice_bg: dict[int, tuple[int, int, int]] = {}
    for target, fallback_bg in ((1, (65, 101, 197)), (0, (203, 70, 39))):
        rs, gs, bs = [], [], []
        for i in range(0, n_rays, 10):
            if slice_at[i] == target and far_from_border[i]:
                ang = 2.0 * math.pi * i / n_rays
                ix = int(round(cx + 0.42 * radius * math.cos(ang)))
                iy = int(round(cy + 0.42 * radius * math.sin(ang)))
                idx = ix * 3
                rs.append(rows[iy][idx])
                gs.append(rows[iy][idx + 1])
                bs.append(rows[iy][idx + 2])
        if rs:
            rs.sort()
            gs.sort()
            bs.sort()
            m = len(rs) // 2
            slice_bg[target] = (rs[m], gs[m], bs[m])
        else:
            slice_bg[target] = fallback_bg

    ocr_results: dict[str, float | None] = {"yang": None, "yin": None}
    methods_used: list[str] = []

    for target, key in ((1, "yang"), (0, "yin")):
        white_pts: list[tuple[int, int]] = []
        y_lo = max(0, int(cy - radius * 0.92))
        y_hi = min(h - 1, int(cy + radius * 0.92))
        x_lo = max(0, int(cx - radius * 0.92))
        x_hi = min(w - 1, int(cx + radius * 0.92))

        for y in range(y_lo, y_hi + 1):
            row = rows[y]
            dy = y - cy
            for x in range(x_lo, x_hi + 1):
                dx = x - cx
                rr = math.hypot(dx, dy)
                if not (0.18 * radius <= rr <= 0.91 * radius):
                    continue
                ai = int(round((math.atan2(dy, dx) % (2.0 * math.pi)) / (2.0 * math.pi) * n_rays)) % n_rays
                if slice_at[ai] != target or not far_from_border[ai]:
                    continue
                idx = x * 3
                if min(row[idx], row[idx + 1], row[idx + 2]) > 135:
                    white_pts.append((x, y))

        if len(white_pts) < 12:
            continue

        pad_src = max(6, int(round(radius * 0.045)))
        bx0 = max(0, min(p[0] for p in white_pts) - pad_src)
        bx1 = min(w - 1, max(p[0] for p in white_pts) + pad_src)
        by0 = max(0, min(p[1] for p in white_pts) - pad_src)
        by1 = min(h - 1, max(p[1] for p in white_pts) + pad_src)

        bg = slice_bg[target]
        ink_grid: list[list[float]] = []
        gray_grid: list[list[int]] = []
        for y in range(by0, by1 + 1):
            row = rows[y]
            ink_row: list[float] = []
            gray_row: list[int] = []
            for x in range(bx0, bx1 + 1):
                idx = x * 3
                rgb = (row[idx], row[idx + 1], row[idx + 2])
                alpha = sum((c - bgc) / max(1, 255 - bgc) for c, bgc in zip(rgb, bg)) / 3.0
                alpha = max(0.0, min(1.0, alpha))
                gray = int(round(255.0 * (1.0 - alpha)))
                ink_row.extend([alpha] * 3)
                gray_row.extend([gray] * 3)
            for _ in range(3):
                ink_grid.append(ink_row)
                gray_grid.append([255] * 24 + gray_row + [255] * 24)

        border_rows = [[255] * len(gray_grid[0]) for _ in range(24)]
        full_gray = border_rows + gray_grid + border_rows
        png_crop = _encode_gray_png(len(full_gray[0]), len(full_gray), full_gray)

        val_tess = _ocr_with_tesseract(png_crop)
        val_tmpl = _ocr_with_arial_templates(ink_grid, templates)
        expected_angle = yang_angle_pct if key == "yang" else yin_angle_pct

        # Prefer consensus or whichever engine closely matches the slice angle
        chosen: float | None = None
        if val_tess is not None and val_tmpl is not None:
            if abs(val_tess - val_tmpl) <= 0.15:
                chosen = val_tess
                methods_used.append("tesseract+template")
            elif abs(val_tess - expected_angle) <= abs(val_tmpl - expected_angle):
                chosen = val_tess
                methods_used.append("tesseract")
            else:
                chosen = val_tmpl
                methods_used.append("template")
        elif val_tess is not None and abs(val_tess - expected_angle) <= 3.5:
            chosen = val_tess
            methods_used.append("tesseract")
        elif val_tmpl is not None and abs(val_tmpl - expected_angle) <= 3.5:
            chosen = val_tmpl
            methods_used.append("template")

        ocr_results[key] = chosen

    yang_ocr, yin_ocr = ocr_results["yang"], ocr_results["yin"]

    # Case 1: Both labels read and sum to ~100%
    if yang_ocr is not None and yin_ocr is not None and abs((yang_ocr + yin_ocr) - 100.0) <= 0.25:
        return {
            "yang_pct": round(yang_ocr, 1),
            "yin_pct": round(yin_ocr, 1),
            "method": "+".join(sorted(set(methods_used))) + "+angle-verified",
        }

    # Case 2: Small slice (<6%) has no printed label in Google Charts; infer from the large slice
    if yang_ocr is not None and yin_ocr is None and abs(yang_ocr - yang_angle_pct) <= 2.5:
        return {
            "yang_pct": round(yang_ocr, 1),
            "yin_pct": round(100.0 - yang_ocr, 1),
            "method": "single-label+complement",
        }
    if yin_ocr is not None and yang_ocr is None and abs(yin_ocr - yin_angle_pct) <= 2.5:
        return {
            "yang_pct": round(100.0 - yin_ocr, 1),
            "yin_pct": round(yin_ocr, 1),
            "method": "single-label+complement",
        }

    # Case 3: Optional Gemini Vision fallback
    gemini_res = _ocr_with_gemini_fallback(image_bytes)
    if gemini_res and abs((gemini_res[0] + gemini_res[1]) - 100.0) <= 0.25:
        return {
            "yang_pct": gemini_res[0],
            "yin_pct": gemini_res[1],
            "method": "gemini-vision",
        }

    # Case 4: Geometric radial slice angle fallback
    yang_fallback = round(yang_angle_pct, 1)
    return {
        "yang_pct": yang_fallback,
        "yin_pct": round(100.0 - yang_fallback, 1),
        "method": "geometric-angle",
    }


def load_existing_history(json_path: Path) -> dict:
    if json_path.exists():
        try:
            return json.loads(json_path.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"folder_id": DEFAULT_FOLDER_ID, "records": []}


def save_history(json_path: Path, csv_path: Path, folder_id: str, records: list[dict], now_hkt: dt.datetime) -> None:
    json_path.parent.mkdir(parents=True, exist_ok=True)
    csv_path.parent.mkdir(parents=True, exist_ok=True)

    # Sort newest date first, then filename descending
    records_sorted = sorted(records, key=lambda r: (r["date"], r["filename"]), reverse=True)

    payload = {
        "title": "(全日) 收陽燭定陰燭 — 每日統計",
        "folder_id": folder_id,
        "folder_url": f"https://drive.google.com/drive/folders/{folder_id}",
        "updated_at_hkt": now_hkt.strftime("%Y-%m-%d %H:%M:%S HKT"),
        "total_records": len(records_sorted),
        "records": records_sorted,
    }
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    fieldnames = [
        "date",
        "weekday",
        "weekday_zh",
        "filename",
        "yang_pct",
        "yin_pct",
        "majority",
        "file_id",
        "view_url",
        "method",
        "extracted_at_hkt",
    ]
    with csv_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for rec in records_sorted:
            writer.writerow({k: rec.get(k, "") for k in fieldnames})


def main() -> int:
    parser = argparse.ArgumentParser(description="Extract (全日) 收陽燭定陰燭 percentages from Google Drive *2.jpg")
    parser.add_argument(
        "--folder-id",
        default=os.environ.get("DRIVE_FOLDER_ID", DEFAULT_FOLDER_ID),
        help="Google Drive public folder ID",
    )
    parser.add_argument("--json-out", type=Path, default=DEFAULT_JSON_OUT, help="Output JSON path")
    parser.add_argument("--csv-out", type=Path, default=DEFAULT_CSV_OUT, help="Output CSV path")
    parser.add_argument(
        "--force",
        action="store_true",
        help="Run even on weekends or Hong Kong public holidays",
    )
    parser.add_argument(
        "--reprocess",
        action="store_true",
        help="Re-download and re-extract files even if file_id is already in history.json",
    )
    parser.add_argument("--local-folder-html", type=Path, help="Optional local Drive folder HTML for offline testing")
    parser.add_argument("--local-image", type=Path, help="Optional local *2.jpg image file for offline testing")
    parser.add_argument("--local-filename", default="12282.JPG", help="Filename metadata when using --local-image")
    args = parser.parse_args()

    now_hkt = dt.datetime.now(HKT)
    today_hkt = now_hkt.date()
    print(f"[INFO] Current Hong Kong Time: {now_hkt.strftime('%Y-%m-%d %H:%M:%S %Z')} ({WEEKDAY_NAMES_EN[today_hkt.weekday()]})")

    if not args.force and args.local_image is None:
        if today_hkt.weekday() >= 5:
            print(f"[SKIP] {today_hkt.isoformat()} is a weekend in Hong Kong. Pass --force to override.")
            return 0
        holiday_name = get_hk_holiday_name(today_hkt)
        if holiday_name:
            print(f"[SKIP] {today_hkt.isoformat()} is a Hong Kong public holiday ({holiday_name}). Pass --force to override.")
            return 0

    existing = load_existing_history(args.json_out)
    records_by_key: dict[str, dict] = {}
    known_file_ids: set[str] = set()
    for rec in existing.get("records", []):
        key = f"{rec.get('date')}|{rec.get('filename', '').upper()}"
        records_by_key[key] = rec
        if rec.get("file_id"):
            known_file_ids.add(rec["file_id"])

    # Offline single-image test mode
    if args.local_image is not None:
        img_bytes = args.local_image.read_bytes()
        extracted = extract_candle_pie_percentages(img_bytes)
        rec_date = infer_record_date(args.local_filename, "", today_hkt)
        yang_pct = float(extracted["yang_pct"])
        yin_pct = float(extracted["yin_pct"])
        majority = "陽燭" if yang_pct > yin_pct else ("陰燭" if yin_pct > yang_pct else "持平")
        file_id = "10c0pfp_jabiShxggR19pGQzxGVIsGMQH" if args.local_filename.upper() == "12282.JPG" else "local"
        record = {
            "date": rec_date.isoformat(),
            "weekday": WEEKDAY_NAMES_EN[rec_date.weekday()],
            "weekday_zh": WEEKDAY_NAMES_ZH[rec_date.weekday()],
            "filename": args.local_filename,
            "yang_pct": yang_pct,
            "yin_pct": yin_pct,
            "majority": majority,
            "file_id": file_id,
            "view_url": f"https://drive.google.com/file/d/{file_id}/view" if file_id != "local" else "",
            "method": str(extracted["method"]),
            "extracted_at_hkt": now_hkt.strftime("%Y-%m-%d %H:%M:%S HKT"),
        }
        records_by_key[f"{record['date']}|{record['filename'].upper()}"] = record
        save_history(args.json_out, args.csv_out, args.folder_id, list(records_by_key.values()), now_hkt)
        print(
            f"[OK] {record['date']} ({record['filename']}): "
            f"陽燭={yang_pct:.1f}%, 陰燭={yin_pct:.1f}% [{record['method']}]"
        )
        return 0

    # Fetch Google Drive folder listing
    if args.local_folder_html is not None:
        folder_html = args.local_folder_html.read_text(encoding="utf-8")
    else:
        embed_url = f"https://drive.google.com/embeddedfolderview?id={args.folder_id}"
        print(f"[INFO] Fetching Google Drive folder: {embed_url}")
        folder_html = http_get_bytes(embed_url).decode("utf-8", errors="replace")

    all_entries = parse_embedded_folder_html(folder_html)
    target_entries = [e for e in all_entries if is_target_suffix_2_image(e["filename"])]
    print(f"[INFO] Found {len(all_entries)} total file(s) in folder; {len(target_entries)} matching *2.jpg.")

    if not target_entries:
        print("[WARN] No *2.jpg files currently found in the Drive folder.")
        return 0

    updated_count = 0
    for entry in target_entries:
        fid = entry["file_id"]
        fname = entry["filename"]
        if not args.reprocess and fid in known_file_ids:
            print(f"[SKIP] Already processed {fname} (file_id={fid}).")
            continue

        print(f"[INFO] Downloading and analyzing {fname} (file_id={fid})...")
        img_bytes = download_drive_image(fid)
        extracted = extract_candle_pie_percentages(img_bytes)
        rec_date = infer_record_date(fname, entry.get("modified_label", ""), today_hkt)

        yang_pct = float(extracted["yang_pct"])
        yin_pct = float(extracted["yin_pct"])
        majority = "陽燭" if yang_pct > yin_pct else ("陰燭" if yin_pct > yang_pct else "持平")

        record = {
            "date": rec_date.isoformat(),
            "weekday": WEEKDAY_NAMES_EN[rec_date.weekday()],
            "weekday_zh": WEEKDAY_NAMES_ZH[rec_date.weekday()],
            "filename": fname,
            "yang_pct": yang_pct,
            "yin_pct": yin_pct,
            "majority": majority,
            "file_id": fid,
            "view_url": entry["view_url"],
            "method": str(extracted["method"]),
            "extracted_at_hkt": now_hkt.strftime("%Y-%m-%d %H:%M:%S HKT"),
        }
        records_by_key[f"{record['date']}|{fname.upper()}"] = record
        updated_count += 1
        print(
            f"[OK] {record['date']} ({fname}): "
            f"陽燭={yang_pct:.1f}%, 陰燭={yin_pct:.1f}% [{record['method']}]"
        )

    if updated_count > 0 or not args.json_out.exists():
        save_history(args.json_out, args.csv_out, args.folder_id, list(records_by_key.values()), now_hkt)
        print(f"[DONE] Saved {len(records_by_key)} record(s) to {args.json_out} and {args.csv_out}.")
    else:
        print("[DONE] History is already up to date; no file changes needed.")

    return 0


if __name__ == "__main__":
    sys.exit(main())
