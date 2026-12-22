#!/usr/bin/env python3
# GoldenNote - Build and verify the static website into website/dist.
# Copyright (C) 2026 GoldenNote contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Builds site/ into dist/ and checks links, sizes, CSP, HTML, and content rules."""

from __future__ import annotations

import argparse
from html import escape as html_escape
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import shutil
import sys
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
FIRST_VIEW_BUDGET_BYTES = 500 * 1024
WHOLE_PAGE_BUDGET_BYTES = 2 * 1024 * 1024

RELEASES_BEGIN = "<!-- releases:start -->"
RELEASES_END = "<!-- releases:end -->"

VOID_TAGS = frozenset({
    "area", "base", "br", "col", "embed", "hr", "img", "input",
    "link", "meta", "param", "source", "track", "wbr",
})

# Forbidden words/patterns that must never appear on the website.
FORBIDDEN_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("AllKaraoke reference", re.compile(r"\ballkaraoke\b", re.IGNORECASE)),
    ("Old working name", re.compile(r"\bps[45]" + r"karoke\b", re.IGNORECASE)),
    ("Sony module filename", re.compile(r"libSce(?:Piglet|Shacc)", re.IGNORECASE)),
    ("Windows user path", re.compile(r"C:\\Users\\", re.IGNORECASE)),
    ("Linux home path", re.compile(r"/home/[a-zA-Z0-9._-]+/")),
    ("WSL Windows user path", re.compile(r"/mnt/c/Users/", re.IGNORECASE)),
    ("Private LAN IPv4 address", re.compile(r"\b(?:192\.168|10\.\d{1,3}|172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}\b")),
    ("Email address", re.compile(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}")),
]

OUTSIDE_URL_RE = re.compile(r"(?:https?:)?//[^\s\"'<>)]+", re.IGNORECASE)
# The only outside addresses the site may name: links to the project page, and the site's own
# address, which social previews need in og:image.
PROJECT_URL = "https://github.com/exploitizm/GoldenNote"
SITE_URL = "https://exploitizm.github.io/GoldenNote-Web/"
ALLOWED_SVG_XMLNS = "http://www.w3.org/2000/svg"
ALLOWED_FONT_LICENCE_FILES = frozenset({
    "GoogleSansFlex-LICENSE.txt",
    "DejaVu-LICENSE.txt",
})


class PageInspector(HTMLParser):
    """Validates basic HTML structure and collects local asset/link references."""

    def __init__(self, filename: str) -> None:
        super().__init__(convert_charrefs=True)
        self.filename = filename
        self.errors: list[str] = []
        self.stack: list[str] = []
        self.ids: set[str] = set()
        self.links: list[tuple[str, str]] = []
        self.imgs: list[dict[str, str | None]] = []
        self.stylesheets: list[str] = []
        self.scripts: list[str] = []
        self.sources: list[tuple[str, str]] = []
        self.has_doctype = False
        self.html_lang: str | None = None
        self.has_title = False
        self.has_description = False
        self.has_og_image = False
        self.has_csp_meta = False
        self._in_title = False
        self._title_text: list[str] = []

    def handle_decl(self, decl: str) -> None:
        if decl.strip().lower() == "doctype html":
            self.has_doctype = True

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = tag.lower()
        attr_map = {k.lower(): v for k, v in attrs}

        if tag not in VOID_TAGS:
            self.stack.append(tag)

        if tag == "html":
            self.html_lang = attr_map.get("lang")
        elif tag == "title":
            self._in_title = True

        elem_id = attr_map.get("id")
        if elem_id:
            if elem_id in self.ids:
                self.errors.append(f"{self.filename}: duplicate id '{elem_id}'")
            self.ids.add(elem_id)

        for key in attr_map:
            if key == "style":
                self.errors.append(f"{self.filename}: inline style attribute on <{tag}>")
            elif key.startswith("on"):
                self.errors.append(f"{self.filename}: inline event handler '{key}' on <{tag}>")

        if tag == "a" and "href" in attr_map and attr_map["href"] is not None:
            self.links.append(("a", attr_map["href"]))
        elif tag == "link" and attr_map.get("href"):
            href = attr_map["href"] or ""
            rel = (attr_map.get("rel") or "").lower().split()
            self.links.append(("link", href))
            if "stylesheet" in rel:
                self.stylesheets.append(href)
        elif tag == "script":
            src = attr_map.get("src")
            if not src:
                self.errors.append(f"{self.filename}: inline <script> is forbidden under strict CSP")
            else:
                self.scripts.append(src)
                self.links.append(("script", src))
        elif tag == "img":
            if "alt" not in attr_map or attr_map["alt"] is None:
                self.errors.append(f"{self.filename}: <img> missing alt attribute")
            src = attr_map.get("src") or ""
            self.imgs.append(attr_map)
            if src:
                self.links.append(("img", src))
        elif tag == "source":
            srcset = attr_map.get("srcset") or ""
            mime = attr_map.get("type") or ""
            if srcset:
                first_url = srcset.split(",")[0].strip().split()[0]
                self.sources.append((first_url, mime))
                self.links.append(("source", first_url))
        elif tag == "meta":
            name = (attr_map.get("name") or "").lower()
            prop = (attr_map.get("property") or "").lower()
            http_equiv = (attr_map.get("http-equiv") or "").lower()
            content = attr_map.get("content") or ""
            if name == "description" and content.strip():
                self.has_description = True
            if prop == "og:image" and content.strip():
                self.has_og_image = True
                self.links.append(("og:image", content.strip()))
            if http_equiv == "content-security-policy" and "default-src 'none'" in content:
                self.has_csp_meta = True

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag in VOID_TAGS:
            return
        if tag == "title":
            self._in_title = False
            if "".join(self._title_text).strip():
                self.has_title = True
        if not self.stack:
            self.errors.append(f"{self.filename}: unexpected closing </{tag}>")
            return
        if self.stack[-1] == tag:
            self.stack.pop()
        elif tag in self.stack:
            unclosed = self.stack.pop()
            self.errors.append(f"{self.filename}: unclosed <{unclosed}> before </{tag}>")
            while self.stack and self.stack[-1] != tag:
                self.stack.pop()
            if self.stack and self.stack[-1] == tag:
                self.stack.pop()
        else:
            self.errors.append(f"{self.filename}: mismatched closing </{tag}>")

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self._title_text.append(data)

    def finalize(self) -> None:
        if self.stack:
            self.errors.append(f"{self.filename}: unclosed tag(s): {', '.join(self.stack)}")
        if not self.has_doctype:
            self.errors.append(f"{self.filename}: missing <!doctype html>")
        if not self.html_lang:
            self.errors.append(f"{self.filename}: <html> missing lang attribute")
        if not self.has_title:
            self.errors.append(f"{self.filename}: missing non-empty <title>")
        if not self.has_description:
            self.errors.append(f"{self.filename}: missing <meta name='description'>")
        if not self.has_og_image:
            self.errors.append(f"{self.filename}: missing <meta property='og:image'>")
        if not self.has_csp_meta:
            self.errors.append(f"{self.filename}: missing strict Content-Security-Policy meta tag")


def is_project_url(url: str) -> bool:
    return url == PROJECT_URL or url.startswith(PROJECT_URL + "/")


def render_releases_html(manifest: dict) -> str:
    """Renders the download rows from site/releases.json."""
    rows: list[str] = []
    for item in manifest.get("platforms", []):
        name = html_escape(str(item.get("name", "")))
        req = html_escape(str(item.get("requirement", "")))
        note = html_escape(str(item.get("note", "")))
        available = bool(item.get("available", False))
        url = str(item.get("url", "")).strip()
        source_url = str(item.get("source_url", "")).strip()
        version = html_escape(str(item.get("version", "")).strip())
        status = html_escape(str(item.get("status", "Coming soon")))
        if available and url:
            label = f"Download {version}".strip() if version else status
            action = f'<a class="btn btn-primary" href="{html_escape(url)}">{label}</a>'
            if source_url:
                action += f'<a class="download-source" href="{html_escape(source_url)}">Source code</a>'
        else:
            action = f'<span class="badge badge--soon">{status}</span>'
        rows.append(
            '                    <div class="download-row">\n'
            f'                        <div class="download-name">{name}'
            f'<span class="download-req">{req}</span></div>\n'
            f'                        <p class="download-note">{note}</p>\n'
            f'                        <div class="download-status">{action}</div>\n'
            '                    </div>'
        )
    return "\n".join(rows)


def build_site(src_dir: Path, out_dir: Path) -> None:
    """Copies site/ into dist/ and renders releases.json into index.html."""
    if not src_dir.is_dir():
        raise FileNotFoundError(f"source directory not found: {src_dir}")
    if out_dir.exists():
        shutil.rmtree(out_dir)
    shutil.copytree(src_dir, out_dir)

    releases_path = src_dir / "releases.json"
    if not releases_path.is_file():
        raise FileNotFoundError(f"missing release manifest: {releases_path}")
    manifest = json.loads(releases_path.read_text(encoding="utf-8"))

    index_path = out_dir / "index.html"
    html = index_path.read_text(encoding="utf-8")
    before, begin, rest = html.partition(RELEASES_BEGIN)
    _, end, after = rest.partition(RELEASES_END)
    if not begin or not end:
        raise ValueError("index.html is missing <!-- releases:start --> / <!-- releases:end --> markers")
    rendered = render_releases_html(manifest)
    index_path.write_text(f"{before}{RELEASES_BEGIN}\n{rendered}\n                    {RELEASES_END}{after}", encoding="utf-8")


def check_headers(out_dir: Path) -> list[str]:
    errors: list[str] = []
    headers_path = out_dir / "_headers"
    if not headers_path.is_file():
        return ["missing _headers file"]
    text = headers_path.read_text(encoding="utf-8")
    if "Content-Security-Policy:" not in text or "default-src 'none'" not in text:
        errors.append("_headers must set a strict Content-Security-Policy with default-src 'none'")
    if "frame-ancestors 'none'" not in text:
        errors.append("_headers CSP must set frame-ancestors 'none'")
    if "http://" in text or "https://" in text:
        errors.append("_headers must not reference external origins")
    return errors


def check_text_file(path: Path, rel: str) -> list[str]:
    errors: list[str] = []
    text = path.read_text(encoding="utf-8")

    # Skip third-party font licence texts for outside-URL/email checks (OFL/Bitstream texts include their own URLs).
    if path.name in ALLOWED_FONT_LICENCE_FILES:
        return errors

    for label, pattern in FORBIDDEN_PATTERNS:
        match = pattern.search(text)
        if match:
            errors.append(f"{rel}: forbidden pattern ({label}): '{match.group(0)}'")

    for match in OUTSIDE_URL_RE.finditer(text):
        url = match.group(0)
        if is_project_url(url) or url.startswith(SITE_URL + "img/"):
            continue
        if path.suffix == ".svg" and url == ALLOWED_SVG_XMLNS:
            continue
        # Ignore JS/CSS comments like // GoldenNote...
        line_start = text.rfind("\n", 0, match.start()) + 1
        prefix = text[line_start:match.start()]
        if path.suffix in {".js", ".css"} and url.startswith("//") and not prefix.strip():
            continue
        errors.append(f"{rel}: outside address not allowed: '{url}'")
    return errors


def check_site(out_dir: Path) -> tuple[list[str], dict[str, int]]:
    """Checks the built site in out_dir. Returns (errors, metrics)."""
    errors: list[str] = []
    errors.extend(check_headers(out_dir))

    # Check font licences beside fonts.
    fonts_dir = out_dir / "fonts"
    if fonts_dir.is_dir():
        if list(fonts_dir.glob("google-sans-flex-*.woff2")) and not (fonts_dir / "GoogleSansFlex-LICENSE.txt").is_file():
            errors.append("fonts/GoogleSansFlex-LICENSE.txt missing beside Google Sans Flex fonts")
        if list(fonts_dir.glob("dejavu-sans-mono*.woff2")) and not (fonts_dir / "DejaVu-LICENSE.txt").is_file():
            errors.append("fonts/DejaVu-LICENSE.txt missing beside DejaVu Sans Mono font")

    # Parse all HTML pages.
    pages: dict[str, PageInspector] = {}
    for html_path in sorted(out_dir.glob("*.html")):
        rel = html_path.relative_to(out_dir).as_posix()
        inspector = PageInspector(rel)
        inspector.feed(html_path.read_text(encoding="utf-8"))
        inspector.finalize()
        pages[rel] = inspector
        errors.extend(inspector.errors)

    if "index.html" not in pages:
        errors.append("missing index.html")
        return errors, {}

    # Check all local links & fragment anchors across HTML pages.
    for rel, inspector in pages.items():
        for kind, raw_href in inspector.links:
            if kind == "a" and is_project_url(raw_href):
                continue
            if kind == "og:image":
                raw_href = raw_href.removeprefix(SITE_URL)
            parts = urlsplit(raw_href)
            if parts.scheme or parts.netloc:
                errors.append(f"{rel}: external {kind} reference '{raw_href}'")
                continue
            target_rel = parts.path or rel
            target_path = (out_dir / target_rel).resolve()
            try:
                target_path.relative_to(out_dir.resolve())
            except ValueError:
                errors.append(f"{rel}: link escapes site root: '{raw_href}'")
                continue
            if not target_path.is_file():
                errors.append(f"{rel}: broken {kind} link '{raw_href}'")
                continue
            if parts.fragment:
                target_page = pages.get(target_rel)
                if target_page and parts.fragment not in target_page.ids:
                    errors.append(f"{rel}: broken anchor '{raw_href}'")

    # Check all text files for forbidden words and outside URLs.
    for path in sorted(out_dir.rglob("*")):
        if not path.is_file():
            continue
        if path.suffix.lower() in {".html", ".css", ".js", ".json", ".svg", ".txt"} or path.name == "_headers":
            rel = path.relative_to(out_dir).as_posix()
            errors.extend(check_text_file(path, rel))

    # Measure first-view and whole-page transfer sizes for index.html (using WebP where <picture> provides it).
    index = pages["index.html"]
    css_assets: set[Path] = set()
    for href in index.stylesheets:
        css_path = out_dir / href
        if css_path.is_file():
            css_assets.add(css_path)
            css_text = css_path.read_text(encoding="utf-8")
            for match in re.finditer(r"url\((['\"]?)([^)'\"]+)\1\)", css_text):
                asset = (css_path.parent / match.group(2)).resolve()
                if asset.is_file():
                    css_assets.add(asset)

    script_assets = {out_dir / src for src in index.scripts if (out_dir / src).is_file()}
    first_view_files = {out_dir / "index.html", out_dir / "favicon.svg"} | css_assets | script_assets

    # Count every eager image, including the logo and phone, at its WebP size.
    webp_sources = {out_dir / src for src, mime in index.sources if mime == "image/webp" and (out_dir / src).is_file()}
    whole_page_files = first_view_files | webp_sources
    for img in index.imgs:
        src = img.get("src") or ""
        if not src:
            continue
        img_path = out_dir / src
        webp_alt = img_path.with_suffix(".webp")
        asset = webp_alt if webp_alt in webp_sources else img_path
        if asset.is_file():
            whole_page_files.add(asset)
            if img.get("loading") != "lazy":
                first_view_files.add(asset)

    first_view_bytes = sum(p.stat().st_size for p in first_view_files)
    whole_page_bytes = sum(p.stat().st_size for p in whole_page_files)

    if first_view_bytes > FIRST_VIEW_BUDGET_BYTES:
        errors.append(
            f"first view size {first_view_bytes} B exceeds budget {FIRST_VIEW_BUDGET_BYTES} B"
        )
    if whole_page_bytes > WHOLE_PAGE_BUDGET_BYTES:
        errors.append(
            f"whole page size {whole_page_bytes} B exceeds budget {WHOLE_PAGE_BUDGET_BYTES} B"
        )

    metrics = {
        "pages": len(pages),
        "first_view_bytes": first_view_bytes,
        "whole_page_bytes": whole_page_bytes,
    }
    return errors, metrics


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build and check the GoldenNote static website.")
    parser.add_argument("--src", type=Path, default=ROOT / "site")
    parser.add_argument("--out", type=Path, default=ROOT / "dist")
    args = parser.parse_args(argv)

    build_site(args.src, args.out)
    errors, metrics = check_site(args.out)
    if errors:
        for err in errors:
            print(f"ERROR: {err}", file=sys.stderr)
        return 1

    print(
        f"Website OK: {metrics['pages']} pages -> {args.out} "
        f"(first view {metrics['first_view_bytes'] / 1024:.1f} KiB / 500 KiB, "
        f"whole page {metrics['whole_page_bytes'] / 1024:.1f} KiB / 2048 KiB)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
