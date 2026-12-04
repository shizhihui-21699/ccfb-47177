#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""拼版折手系统 HTTP 服务:静态页面 + /api/plan 计算接口(仅用标准库)。"""
import json
import os
from http.server import HTTPServer, SimpleHTTPRequestHandler

from imposition import compute_plan

ROOT = os.path.dirname(os.path.abspath(__file__))
PORT = int(os.environ.get('PORT', '8000'))


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=ROOT, **kw)

    def log_message(self, *a):
        pass

    def do_GET(self):
        if self.path in ('/', '/index.html'):
            self.path = '/static/index.html'
        super().do_GET()

    def do_POST(self):
        if self.path != '/api/plan':
            self.send_error(404)
            return
        try:
            n = int(self.headers.get('Content-Length', 0))
            cfg = json.loads(self.rfile.read(n) or b'{}')
            result = compute_plan(cfg)
            self._json(200, result)
        except Exception as e:
            self._json(400, {'error': str(e)})

    def _json(self, code, obj):
        body = json.dumps(obj, ensure_ascii=False).encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == '__main__':
    print('拼版折手系统: http://localhost:%d' % PORT)
    HTTPServer(('127.0.0.1', PORT), Handler).serve_forever()
