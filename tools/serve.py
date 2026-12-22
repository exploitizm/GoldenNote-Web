#!/usr/bin/env python3
# GoldenNote - Localhost-only HTTP server for previewing website/dist.
# Copyright (C) 2026 GoldenNote contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Serves dist/ on http://127.0.0.1 with the security headers from _headers."""

from __future__ import annotations

import argparse
import re
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def parse_headers_file(headers_path: Path) -> list[tuple[str, str]]:
    """Parses global (/*) headers from a Cloudflare Pages style _headers file."""
    pairs: list[tuple[str, str]] = []
    if not headers_path.is_file():
        return pairs
    in_global = False
    for raw in headers_path.read_text(encoding="utf-8").splitlines():
        line = raw.rstrip()
        if not line or line.lstrip().startswith("#"):
            continue
        if not raw[0].isspace():
            in_global = line.strip() == "/*"
            continue
        if in_global and ":" in line:
            name, value = line.split(":", 1)
            pairs.append((name.strip(), value.strip()))
    return pairs


class WebsiteHandler(SimpleHTTPRequestHandler):
    """Static file handler that attaches security headers from _headers."""

    def __init__(self, *args, directory: str, extra_headers: list[tuple[str, str]], **kwargs) -> None:
        self._extra_headers = extra_headers
        super().__init__(*args, directory=directory, **kwargs)

    def send_head(self):
        """Support single byte ranges so the trailer can seek during local preview."""
        self._remaining = None
        path = Path(self.translate_path(self.path))
        if path.suffix != ".mp4" or not path.is_file():
            return super().send_head()
        match = re.fullmatch(r"bytes=([0-9]{0,18})-([0-9]{0,18})", self.headers.get("Range", ""))
        if not match or not any(match.groups()):
            return super().send_head()
        size = path.stat().st_size
        first, last = match.groups()
        start = int(first) if first else max(0, size - int(last))
        end = min(size - 1, int(last)) if first and last else size - 1
        if start > end:
            self.send_response(416)
            self.send_header("Content-Range", f"bytes */{size}")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return None
        self._remaining = end - start + 1
        self.send_response(206)
        self.send_header("Content-Type", "video/mp4")
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.send_header("Content-Length", str(self._remaining))
        self.end_headers()
        source = path.open("rb")
        source.seek(start)
        return source

    def copyfile(self, source, outputfile):
        if self._remaining is None:
            return super().copyfile(source, outputfile)
        try:
            while self._remaining:
                block = source.read(min(65536, self._remaining))
                if not block:
                    break
                outputfile.write(block)
                self._remaining -= len(block)
        except (BrokenPipeError, ConnectionResetError):
            pass  # The viewer closed the player or jumped to another time.

    def end_headers(self) -> None:
        for name, value in self._extra_headers:
            self.send_header(name, value)
        self.send_header("Cache-Control", "no-store")
        super().end_headers()


def make_server(site_dir: Path, port: int = 8080) -> ThreadingHTTPServer:
    """Creates a localhost-only (127.0.0.1) HTTP server for site_dir."""
    extra_headers = parse_headers_file(site_dir / "_headers")
    handler = partial(WebsiteHandler, directory=str(site_dir), extra_headers=extra_headers)
    return ThreadingHTTPServer(("127.0.0.1", port), handler)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Serve dist/ on http://127.0.0.1.")
    parser.add_argument("--dir", type=Path, default=ROOT / "dist")
    parser.add_argument("--port", type=int, default=8080)
    args = parser.parse_args(argv)

    if not args.dir.is_dir():
        raise SystemExit(f"Website directory not found: {args.dir}. Run 'make' first.")

    server = make_server(args.dir, args.port)
    host, actual_port = server.server_address
    print(f"Serving {args.dir} at http://{host}:{actual_port}/ (Ctrl+C to stop)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
