#!/usr/bin/env python3
# GoldenNote - Browser check and responsive screenshot capture for website/dist.
# Copyright (C) 2026 GoldenNote contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verifies zero external requests, zero console errors, no overflow, and captures screenshots."""

from __future__ import annotations

import argparse
import importlib.util
from pathlib import Path
import sys
import threading
import time
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
PAGES = ("index", "help", "credits", "privacy")
WIDTHS = (320, 390, 768, 1440, 1920)
VIEWPORT_HEIGHTS = {320: 568, 390: 844, 768: 1024, 1440: 900, 1920: 1080}


def load_serve_module():
    path = ROOT / "tools/serve.py"
    spec = importlib.util.spec_from_file_location("website_serve", path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def wait_for_video(player, predicate: str) -> None:
    deadline = time.monotonic() + 10
    while not player.evaluate(predicate):
        if time.monotonic() >= deadline:
            state = player.evaluate("v => [v.currentTime, v.readyState, v.error?.message]")
            raise AssertionError(f"Video timeout for {predicate}: {state}")
        time.sleep(0.05)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify dist/ in Chromium and capture screenshots.")
    parser.add_argument("--site", type=Path, default=ROOT / "dist")
    parser.add_argument("--out", type=Path, default=ROOT / "build/screenshots")
    args = parser.parse_args(argv)

    from playwright.sync_api import sync_playwright  # type: ignore

    website_serve = load_serve_module()
    args.out.mkdir(parents=True, exist_ok=True)

    server = website_serve.make_server(args.site, port=0)
    host, port = server.server_address
    origin = f"http://{host}:{port}"
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    external_requests: list[str] = []
    bad_responses: list[str] = []
    page_errors: list[str] = []
    overflow_issues: list[str] = []
    total_requests = 0

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)

            def check_page(page_name: str, width: int, *, reduced_motion: bool = False, js_enabled: bool = True, full_page: bool = True, suffix: str = "") -> None:
                nonlocal total_requests
                height = VIEWPORT_HEIGHTS[width]
                context = browser.new_context(
                    viewport={"width": width, "height": height},
                    reduced_motion="reduce" if reduced_motion else "no-preference",
                    java_script_enabled=js_enabled,
                )
                page = context.new_page()

                media_requests = []

                def on_request(req):
                    nonlocal total_requests
                    total_requests += 1
                    if req.resource_type == "media":
                        media_requests.append(req.url)
                    parsed = urlsplit(req.url)
                    req_origin = f"{parsed.scheme}://{parsed.netloc}"
                    if req_origin != origin:
                        external_requests.append(f"{page_name}@{width}: {req.url}")

                def on_response(resp):
                    if resp.status >= 400:
                        bad_responses.append(f"{page_name}@{width}: {resp.status} {resp.url}")

                page.on("request", on_request)
                page.on("response", on_response)
                page.on("pageerror", lambda err: page_errors.append(f"{page_name}@{width}: {err}"))
                page.on("console", lambda msg: page_errors.append(f"{page_name}@{width} console.{msg.type}: {msg.text}") if msg.type == "error" else None)

                url = f"{origin}/{page_name}.html"
                page.goto(url, wait_until="networkidle")
                page.evaluate("() => document.fonts ? document.fonts.ready : Promise.resolve()")

                overflow = page.evaluate("() => document.documentElement.scrollWidth - window.innerWidth")
                if overflow > 1:
                    overflow_issues.append(f"{page_name}@{width}{suffix}: horizontal overflow by {overflow}px")

                if suffix:
                    out_file = args.out / f"{page_name}-{width}{suffix}.png"
                else:
                    out_file = args.out / f"{page_name}-{width}.png"
                broken = page.evaluate("""async () => {
                    const images = Array.from(document.images);
                    images.forEach(image => image.loading = "eager");
                    await Promise.allSettled(images.map(image => image.decode()));
                    return images.filter(image => !image.naturalWidth).map(image => image.src);
                }""")
                for image in broken:
                    page_errors.append(f"{page_name}@{width}: image failed to decode {image}")
                page.screenshot(path=str(out_file), full_page=full_page)
                if page_name == "index":
                    link = page.locator(".watch-trailer")
                    assert link.get_attribute("href").endswith(".mp4")
                    assert not media_requests, "Trailer downloaded before interaction"
                    if js_enabled and width in (320, 390, 1440) and not suffix:
                        link.focus()
                        link.press("Enter")
                        player = page.locator("#trailer video")
                        player.wait_for(state="visible")
                        wait_for_video(player, "v => v.currentTime > 0.1")
                        player.evaluate("v => { v.pause(); v.currentTime = 29; }")
                        wait_for_video(player, "v => !v.seeking")
                        wait_for_video(player, "v => Math.abs(v.currentTime - 29) < 0.1 && Math.abs(v.duration - 64.67) < 0.1")
                        page.screenshot(path=str(args.out / f"trailer-{width}.png"))
                        page.keyboard.press("Escape")
                        wait_for_video(player, "v => v.paused && !v.hasAttribute('src')")
                        assert link.evaluate("el => el === document.activeElement")
                        link.click()
                        page.locator("#trailer a").click()
                        assert page.url.endswith("#download")
                        assert not page.locator("#trailer").is_visible()
                context.close()

            for page_name in PAGES:
                for width in WIDTHS:
                    check_page(page_name, width, full_page=True)

            # First view with reduced motion (and standard first view).
            check_page("index", 1440, reduced_motion=True, full_page=False, suffix="-reduced-motion")
            check_page("index", 390, reduced_motion=True, full_page=False, suffix="-reduced-motion")
            # No-JS check on index.
            check_page("index", 1440, js_enabled=False, full_page=False, suffix="-no-js")

            browser.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)

    print(f"Checked {total_requests} browser requests against origin {origin}.")
    failed = False
    for label, items in (
        ("External requests", external_requests),
        ("HTTP >= 400 responses", bad_responses),
        ("Console / page errors", page_errors),
        ("Horizontal overflow", overflow_issues),
    ):
        if items:
            failed = True
            print(f"FAIL: {label}:", file=sys.stderr)
            for item in items:
                print(f"  - {item}", file=sys.stderr)

    if failed:
        return 1

    print(f"Browser verification passed: 0 external requests, 0 errors, 0 overflow. Screenshots in {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
