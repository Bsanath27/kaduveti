#!/usr/bin/env python3
"""Run local web app server for Kaduveti dashboard."""
from __future__ import annotations

import argparse
import functools
import http.server
import socketserver
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class AppHandler(http.server.SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path in {"/", ""}:
            self.send_response(302)
            self.send_header("Location", "/outputs/dashboard.html")
            self.end_headers()
            return
        return super().do_GET()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8080)
    args = parser.parse_args()

    handler = functools.partial(AppHandler, directory=str(ROOT))
    with socketserver.TCPServer((args.host, args.port), handler) as httpd:
        base = f"http://{args.host}:{args.port}"
        print("=" * 70)
        print("Kaduveti Web App is running")
        print(f"Dashboard: {base}/outputs/dashboard.html")
        print(f"Editor:    {base}/dashboard/editor.html")
        print("Press Ctrl+C to stop")
        print("=" * 70)
        httpd.serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
