#!/usr/bin/env python3
"""
Local preview HTTP server for hk-candle-tracker (http://127.0.0.1:8080).
Serves static files from `docs/` AND provides:
  - POST /api/extract       (decodes PNG/JPEG/WebP and iOS HEIC `.JPG` files via macOS sips/Pillow)
  - GET  /api/extract-drive (fetches & extracts directly from a Google Drive file/folder link)
"""

from __future__ import annotations

import argparse
import base64
import http.server
import json
import re
import struct
import sys
import urllib.parse
import zlib
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT_DIR = SCRIPT_DIR.parent
DOCS_DIR = ROOT_DIR / "docs"

sys.path.insert(0, str(SCRIPT_DIR))
import fetch_and_extract as fe  # noqa: E402


def _encode_rgb_png(width: int, height: int, rgb_rows: list[bytes]) -> bytes:
    def chunk(tag: bytes, body: bytes) -> bytes:
        crc = zlib.crc32(tag + body) & 0xFFFFFFFF
        return struct.pack(">I", len(body)) + tag + body + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    raw = b"".join(b"\x00" + row for row in rgb_rows)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(raw, 6))
        + chunk(b"IEND", b"")
    )


def _build_pie_preview_data_url(image_bytes: bytes) -> str:
    w, h, rows = fe.load_image_rgb_rows(image_bytes)
    bbox = fe._find_top_pie_circle_bbox(w, h, rows)
    if bbox is None:
        crop_rows = [r[: min(w, 480) * 3] for r in rows[: min(h, 360)]]
        png = _encode_rgb_png(min(w, 480), len(crop_rows), crop_rows)
    else:
        x0, y0, x1, y1 = bbox
        rad = ((x1 - x0) + (y1 - y0)) // 4
        pad = int(rad * 0.35)
        sx0 = max(0, x0 - pad)
        sy0 = max(0, y0 - pad)
        sx1 = min(w, x1 + int(rad * 1.15))
        sy1 = min(h, y1 + pad)
        crop_rows = [rows[y][sx0 * 3 : sx1 * 3] for y in range(sy0, sy1)]
        png = _encode_rgb_png(sx1 - sx0, sy1 - sy0, crop_rows)
    return "data:image/png;base64," + base64.b64encode(png).decode("ascii")


def _resolve_drive_target(url_or_id: str) -> tuple[str, str]:
    """Return (file_id, display_name) from a Google Drive file URL, folder URL, or bare ID."""
    s = url_or_id.strip()
    if not s:
        s = fe.DEFAULT_FOLDER_ID

    m_file = re.search(r"/file/d/([A-Za-z0-9_-]{15,})", s)
    if m_file:
        fid = m_file.group(1)
        return fid, f"Drive_{fid[:8]}.JPG"

    m_folder = re.search(r"/folders/([A-Za-z0-9_-]{15,})", s)
    folder_id = m_folder.group(1) if m_folder else None

    if not folder_id:
        parsed = urllib.parse.urlparse(s)
        qs = urllib.parse.parse_qs(parsed.query)
        if "id" in qs and qs["id"]:
            cand = qs["id"][0]
            return cand, f"Drive_{cand[:8]}.JPG"
        if re.match(r"^[A-Za-z0-9_-]{18,}$", s):
            if s == fe.DEFAULT_FOLDER_ID:
                folder_id = s
            else:
                return s, f"Drive_{s[:8]}.JPG"

    if folder_id:
        folder_html = fe.http_get_bytes(
            f"https://drive.google.com/embeddedfolderview?id={folder_id}"
        ).decode("utf-8", errors="replace")
        entries = [
            e for e in fe.parse_embedded_folder_html(folder_html) if fe.is_target_suffix_2_image(e["filename"])
        ]
        if not entries:
            raise ValueError("該 Google Drive 資料夾內找不到 *2.jpg 檔案。")
        latest = entries[-1]
        return latest["file_id"], latest["filename"]

    raise ValueError("無法識別此 Google Drive 連結，請貼上檔案或資料夾連結。")


class PreviewHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(DOCS_DIR), **kwargs)

    def _send_json(self, status: int, payload: dict) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/api/extract-drive":
            qs = urllib.parse.parse_qs(parsed.query)
            target = (qs.get("url") or [""])[0]
            try:
                fid, fname = _resolve_drive_target(target)
                img_bytes = fe.download_drive_image(fid)
                res = fe.extract_candle_pie_percentages(img_bytes)
                preview_url = _build_pie_preview_data_url(img_bytes)
                self._send_json(
                    200,
                    {
                        "ok": True,
                        "filename": fname,
                        "file_id": fid,
                        "yang_pct": res["yang_pct"],
                        "yin_pct": res["yin_pct"],
                        "method": res["method"],
                        "preview_data_url": preview_url,
                    },
                )
            except Exception as exc:
                self._send_json(400, {"ok": False, "error": str(exc)})
            return
        super().do_GET()

    def do_POST(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/api/extract":
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if length <= 0 or length > 35 * 1024 * 1024:
                    raise ValueError("圖片大小無效（上限 35MB）。")
                img_bytes = self.rfile.read(length)
                res = fe.extract_candle_pie_percentages(img_bytes)
                preview_url = _build_pie_preview_data_url(img_bytes)
                self._send_json(
                    200,
                    {
                        "ok": True,
                        "yang_pct": res["yang_pct"],
                        "yin_pct": res["yin_pct"],
                        "method": res["method"],
                        "preview_data_url": preview_url,
                    },
                )
            except Exception as exc:
                self._send_json(400, {"ok": False, "error": str(exc)})
            return
        self._send_json(404, {"ok": False, "error": "Not found"})


def main() -> None:
    parser = argparse.ArgumentParser(description="Serve hk-candle-tracker preview locally")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8080)
    args = parser.parse_args()

    server = http.server.ThreadingHTTPServer((args.host, args.port), PreviewHandler)
    print(f"Serving hk-candle-tracker on http://{args.host}:{args.port}/ ...", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
