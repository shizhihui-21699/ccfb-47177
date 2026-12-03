# -*- coding: utf-8 -*-
"""
拼版折手系统 Web 服务（仅依赖 Python 标准库，适合车间内网离线运行）。

启动：
    python3 server.py            # 默认 0.0.0.0:8000
    python3 server.py 8080       # 指定端口

接口：
    GET  /                 静态页面 static/index.html
    GET  /api/presets      工艺预设
    POST /api/calculate    拼版计算，body 为 JSON 工艺参数
"""

import json
import sys
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from imposition.service import calculate, presets_payload

ROOT = Path(__file__).resolve().parent
STATIC = ROOT / "static"


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(STATIC), **kwargs)

    def _send_json(self, payload, status=200):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path.split("?")[0] == "/api/presets":
            self._send_json(presets_payload())
            return
        if self.path.split("?")[0] in ("/", "/index.html"):
            self.path = "/index.html"
        super().do_GET()

    def do_POST(self):
        if self.path.split("?")[0] != "/api/calculate":
            self.send_error(404)
            return
        try:
            length = int(self.headers.get("Content-Length", 0))
            raw = self.rfile.read(length) if length else b"{}"
            req = json.loads(raw.decode("utf-8"))
            result = calculate(req)
            self._send_json(result)
        except (ValueError, KeyError) as exc:
            self._send_json({"ok": False, "error": f"参数错误：{exc}"}, status=400)
        except Exception as exc:  # noqa: BLE001 - 车间工具需把错误回显给工艺员
            self._send_json({"ok": False, "error": f"计算失败：{exc}"}, status=500)

    def log_message(self, fmt, *args):
        sys.stderr.write("[%s] %s\n" % (self.log_date_time_string(), fmt % args))


def main():
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
    server = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    print(f"拼版折手系统已启动：http://localhost:{port}")
    print(f"静态目录：{STATIC}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止")


if __name__ == "__main__":
    main()
