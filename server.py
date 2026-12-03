#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
천안·아산 착한가격업소 · 온누리상품권 지도 — 정적 파일 서버.

  python3 server.py            # http://localhost:8000
  PORT=5000 python3 server.py  # Render 등에서는 PORT 환경변수를 씁니다

정적 호스팅(GitHub Pages / Netlify / Vercel)에서는 이 파일이 필요 없습니다.
"""
import os
import http.server
import socketserver

PORT = int(os.environ.get('PORT', '8000'))
ROOT = os.path.dirname(os.path.abspath(__file__))


class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=ROOT, **kwargs)

    def end_headers(self):
        # 개발 중 새 데이터가 바로 보이도록 캐시를 끕니다.
        self.send_header('Cache-Control', 'no-cache, no-store, must-revalidate')
        super().end_headers()

    def log_message(self, fmt, *args):
        print('%s - %s' % (self.address_string(), fmt % args))


if __name__ == '__main__':
    socketserver.TCPServer.allow_reuse_address = True
    with socketserver.TCPServer(('0.0.0.0', PORT), Handler) as httpd:
        print(f'착한가격 지도 실행 중 → http://localhost:{PORT}  (Ctrl+C 종료)')
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            pass
