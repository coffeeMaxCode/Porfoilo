"""포트폴리오 정적 결과물(dist/)을 로컬에서 미리보기하는 서버.

Usage:
    python app.py

실행 시 dist/를 새로 빌드한 뒤 http://127.0.0.1:8000 에서 정적 파일만 서빙한다.
운영 서버(Caddy 등)나 Cloudflare Pages도 같은 dist/ 결과물을 서빙하면 된다.
"""

from __future__ import annotations

from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

from scripts.build_static import DIST, build

HOST = "127.0.0.1"
PORT = 8000


class StaticHandler(SimpleHTTPRequestHandler):
    extensions_map = {
        **getattr(SimpleHTTPRequestHandler, "extensions_map", {}),
        ".html": "text/html; charset=utf-8",
        ".css": "text/css; charset=utf-8",
        ".js": "text/javascript; charset=utf-8",
        ".json": "application/json; charset=utf-8",
        ".svg": "image/svg+xml",
    }

    def end_headers(self) -> None:
        self.send_header("Cache-Control", "no-cache")
        super().end_headers()


def main() -> None:
    build()
    handler = partial(StaticHandler, directory=str(DIST))
    server = ThreadingHTTPServer((HOST, PORT), handler)
    print(f"Serving {DIST} at http://{HOST}:{PORT} (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
