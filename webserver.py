"""零依赖 HTTP 服务: 静态前端 + /api/impose 拼版接口 + /api/options 元数据.

运行: python3 -I webserver.py [--port 8000]
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# -I 隔离模式下脚本目录不会自动进 sys.path, 显式加入
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from imposition import ImpositionService, ImposeRequest
from imposition.press import PRESS_SHEETS, TRIM_SIZES
from imposition.presets import RIGHT_ANGLE_SIZES, PARALLEL_SIZES
from imposition.binding import DEFAULTS

ROOT = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(ROOT, "web")

service = ImpositionService()

CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):  # 安静一点
        pass

    def _send_json(self, obj, status=200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/api/options":
            return self._send_json({
                "trim_sizes": list(TRIM_SIZES.keys()),
                "press_sheets": list(PRESS_SHEETS.keys()),
                "right_angle_sizes": list(RIGHT_ANGLE_SIZES),
                "parallel_sizes": list(PARALLEL_SIZES),
                "defaults": DEFAULTS,
            })
        path = "/index.html" if self.path in ("", "/") else self.path
        # 防路径穿越
        rel = os.path.normpath(path.lstrip("/"))
        full = os.path.join(WEB, rel)
        if not full.startswith(WEB) or not os.path.isfile(full):
            self.send_error(404)
            return
        ext = os.path.splitext(full)[1]
        with open(full, "rb") as fh:
            body = fh.read()
        self.send_response(200)
        self.send_header("Content-Type", CONTENT_TYPES.get(ext, "application/octet-stream"))
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        if self.path != "/api/impose":
            self.send_error(404)
            return
        try:
            length = int(self.headers.get("Content-Length", 0))
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
            req = ImposeRequest(
                trim_size=payload["trim_size"],
                content_pages=int(payload["content_pages"]),
                press_sheet=payload["press_sheet"],
                binding=payload["binding"],
                fold_type=payload.get("fold_type", "right_angle"),
                signature_pages=int(payload.get("signature_pages", 16)),
                params=payload.get("params", {}),
            )
            result = service.impose(req)
            self._send_json(result)
        except (ValueError, KeyError, TypeError) as e:
            self._send_json({"error": str(e)}, status=400)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--host", default="127.0.0.1")
    args = ap.parse_args()
    httpd = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"拼版折手系统: http://{args.host}:{args.port}")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        httpd.shutdown()


if __name__ == "__main__":
    main()
