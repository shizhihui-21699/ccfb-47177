#!/usr/bin/env python3
"""零依赖本地 HTTP 服务：提供静态前端和 /api/plan 拼版计算。

运行：
    python3 server.py --host 127.0.0.1 --port 8765
然后浏览器打开 http://127.0.0.1:8765/
"""

from __future__ import annotations

import argparse
import json
import mimetypes
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent
STATIC_DIR = ROOT / "static"
sys.path.insert(0, str(ROOT))

from imposition.core import plan_job, presets  # noqa: E402


class Handler(BaseHTTPRequestHandler):
    server_version = "BookImposition/1.0"

    def log_message(self, fmt: str, *args) -> None:  # 简洁日志
        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))

    def _send_json(self, payload: dict, status: int = 200) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        if path == "/favicon.ico":
            self.send_response(204)
            self.end_headers()
            return
        if path == "/api/presets":
            self._send_json({"ok": True, "presets": presets()})
            return
        if path in ("/", "/index.html"):
            self._serve_file(STATIC_DIR / "index.html")
            return
        if path.startswith("/static/"):
            self._serve_file(STATIC_DIR / path[len("/static/"):])
            return
        # 允许 /app.js、/styles.css 这种根路径静态资源。
        candidate = STATIC_DIR / path.lstrip("/")
        if candidate.is_file() and candidate.parent == STATIC_DIR:
            self._serve_file(candidate)
            return
        self._send_json({"ok": False, "error": "Not found"}, 404)

    def do_POST(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        if path != "/api/plan":
            self._send_json({"ok": False, "error": "Not found"}, 404)
            return
        try:
            length = int(self.headers.get("Content-Length", "0") or "0")
            raw = self.rfile.read(length) if length > 0 else b"{}"
            try:
                params = json.loads(raw.decode("utf-8") or "{}")
            except json.JSONDecodeError as exc:
                self._send_json({"ok": False, "error": f"JSON 解析失败：{exc}"}, 400)
                return
            if not isinstance(params, dict):
                self._send_json({"ok": False, "error": "请求体必须是 JSON 对象"}, 400)
                return
            result = plan_job(params)
            status = 200 if result.get("ok") else 422
            self._send_json(result, status)
        except Exception as exc:  # 服务端不应因工艺参数崩溃
            self._send_json({"ok": False, "error": f"计算失败：{type(exc).__name__}: {exc}"}, 500)

    def _serve_file(self, file_path: Path) -> None:
        try:
            file_path = file_path.resolve()
            if not str(file_path).startswith(str(STATIC_DIR.resolve())) or not file_path.is_file():
                self._send_json({"ok": False, "error": "文件不存在"}, 404)
                return
            data = file_path.read_bytes()
            ctype = mimetypes.guess_type(str(file_path))[0] or "application/octet-stream"
            if file_path.suffix == ".js":
                ctype = "text/javascript; charset=utf-8"
            elif file_path.suffix == ".css":
                ctype = "text/css; charset=utf-8"
            elif file_path.suffix == ".html":
                ctype = "text/html; charset=utf-8"
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        except Exception as exc:
            self._send_json({"ok": False, "error": str(exc)}, 500)


def main() -> None:
    parser = argparse.ArgumentParser(description="书刊拼版折手系统本地服务")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8791)
    args = parser.parse_args()
    os.chdir(ROOT)
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"书刊拼版折手系统已启动：http://{args.host}:{args.port}/")
    print("按 Ctrl+C 停止。")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止。")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
