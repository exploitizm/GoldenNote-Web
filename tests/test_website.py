#!/usr/bin/env python3
# GoldenNote - Integration tests for the static website build and local server.
# Copyright (C) 2026 GoldenNote contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests tools/build.py and tools/serve.py."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import shutil
import tempfile
import threading
import unittest
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


website_build = load_module("website_build", ROOT / "tools/build.py")
website_serve = load_module("website_serve", ROOT / "tools/serve.py")


class WebsiteTests(unittest.TestCase):
    def test_real_site_builds_and_passes_checks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "website"
            website_build.build_site(SITE, out_dir)
            errors, metrics = website_build.check_site(out_dir)
            self.assertEqual(errors, [])
            self.assertGreaterEqual(metrics["pages"], 4)
            self.assertLessEqual(metrics["first_view_bytes"], website_build.FIRST_VIEW_BUDGET_BYTES)
            self.assertLessEqual(metrics["whole_page_bytes"], website_build.WHOLE_PAGE_BUDGET_BYTES)

    def test_first_view_includes_logo_and_live_phone(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "website"
            website_build.build_site(SITE, out)
            _, before = website_build.check_site(out)
            for image in ("logo.webp", "phone-live.webp", "hero-singing.webp"):
                with (out / "img" / image).open("ab") as file:
                    file.write(b"x" * 100)
            _, after = website_build.check_site(out)
            self.assertEqual(after["first_view_bytes"] - before["first_view_bytes"], 300)
            self.assertEqual(after["whole_page_bytes"] - before["whole_page_bytes"], 300)

    def test_catches_outside_url(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            src_dir = Path(tmp) / "src"
            out_dir = Path(tmp) / "out"
            shutil.copytree(SITE, src_dir)
            help_path = src_dir / "help.html"
            help_path.write_text(
                help_path.read_text(encoding="utf-8").replace(
                    "No songs are included",
                    "See https://example.com/songs for more",
                ),
                encoding="utf-8",
            )
            website_build.build_site(src_dir, out_dir)
            errors, _ = website_build.check_site(out_dir)
            self.assertTrue(any("outside address" in e for e in errors), errors)

    def test_only_links_to_the_project_page_leave_the_site(self) -> None:
        project = website_build.PROJECT_URL
        for text, allowed in (
            (f'<a href="{project}/releases">x</a>', True),
            (f'<a href="{project}-Other">x</a>', False),
            ('<a href="https://github.com/someone/else">x</a>', False),
            (f'<img src="{project}/x.png" alt="">', False),
            (f'<a href="{website_build.SITE_URL}img/og-preview.jpg">x</a>', False),
        ):
            with self.subTest(text), tempfile.TemporaryDirectory() as tmp:
                src_dir, out_dir = Path(tmp) / "src", Path(tmp) / "out"
                shutil.copytree(SITE, src_dir)
                page = src_dir / "help.html"
                page.write_text(page.read_text(encoding="utf-8").replace("No songs are included", text),
                                encoding="utf-8")
                website_build.build_site(src_dir, out_dir)
                errors, _ = website_build.check_site(out_dir)
                self.assertEqual(not errors, allowed, errors)

    def test_available_release_links_download_and_source(self) -> None:
        url = website_build.PROJECT_URL + "/releases/tag/1"
        html = website_build.render_releases_html({"platforms": [
            {"name": "PS5", "available": True, "version": "1.0.0", "url": url, "source_url": url + "#src"}]})
        self.assertIn(f'href="{url}">Download 1.0.0</a>', html)
        self.assertIn(f'href="{url}#src">Source code</a>', html)

    def test_catches_forbidden_words(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            src_dir = Path(tmp) / "src"
            out_dir = Path(tmp) / "out"
            shutil.copytree(SITE, src_dir)
            help_path = src_dir / "help.html"
            help_path.write_text(
                help_path.read_text(encoding="utf-8").replace(
                    "two graphics modules",
                    "libScePigletv2VSH.sprx",
                ),
                encoding="utf-8",
            )
            website_build.build_site(src_dir, out_dir)
            errors, _ = website_build.check_site(out_dir)
            self.assertTrue(any("Sony module filename" in e for e in errors), errors)

    def test_catches_broken_local_link(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            src_dir = Path(tmp) / "src"
            out_dir = Path(tmp) / "out"
            shutil.copytree(SITE, src_dir)
            privacy_path = src_dir / "privacy.html"
            privacy_path.write_text(
                privacy_path.read_text(encoding="utf-8").replace(
                    'href="credits.html"',
                    'href="missing-page.html"',
                ),
                encoding="utf-8",
            )
            website_build.build_site(src_dir, out_dir)
            errors, _ = website_build.check_site(out_dir)
            self.assertTrue(any("broken a link" in e for e in errors), errors)

    def test_releases_manifest_updates_download_section(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            src_dir = Path(tmp) / "src"
            out_dir = Path(tmp) / "out"
            shutil.copytree(SITE, src_dir)
            manifest_path = src_dir / "releases.json"
            data = json.loads(manifest_path.read_text(encoding="utf-8"))
            data["platforms"][0].update(available=False, status="Test release")
            manifest_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
            website_build.build_site(src_dir, out_dir)
            index_html = (out_dir / "index.html").read_text(encoding="utf-8")
            self.assertIn("Test release", index_html)

    def test_local_server_binds_loopback_and_sends_csp(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "website"
            website_build.build_site(SITE, out_dir)
            server = website_serve.make_server(out_dir, port=0)
            host, port = server.server_address
            self.assertEqual(host, "127.0.0.1")
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                with urlopen(f"http://127.0.0.1:{port}/index.html", timeout=5) as resp:
                    self.assertEqual(resp.status, 200)
                    csp = resp.headers.get("Content-Security-Policy", "")
                    self.assertIn("default-src 'none'", csp)
                    self.assertIn("frame-ancestors 'none'", csp)
                    body = resp.read().decode("utf-8")
                    self.assertIn("GoldenNote", body)
                    self.assertIn("media-src 'self'", csp)
                    self.assertIn("media-src 'self'", body)
                media = "media/goldennote-trailer.mp4"
                size = (out_dir / media).stat().st_size
                request = Request(f"http://127.0.0.1:{port}/{media}", headers={"Range": "bytes=4-7"})
                with urlopen(request, timeout=5) as resp:
                    self.assertEqual(resp.status, 206)
                    self.assertEqual(resp.headers["Content-Type"], "video/mp4")
                    self.assertEqual(resp.headers["Content-Range"], f"bytes 4-7/{size}")
                    self.assertEqual(resp.read(), b"ftyp")
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=2)


if __name__ == "__main__":
    unittest.main()
