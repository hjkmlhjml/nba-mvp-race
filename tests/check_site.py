#!/usr/bin/env python3
"""Static checks for the built MVP race site: links, data integrity, contrast, banned patterns.

Usage: python3 tests/check_site.py [--public public]
Exit 0 when every check passes.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlparse

ROOT = Path(__file__).resolve().parent.parent
FAILURES: list[str] = []


def fail(message: str) -> None:
    FAILURES.append(message)


class PageParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids: set[str] = set()
        self.links: list[tuple[str, str]] = []
        self.lang = None
        self.h1 = 0
        self.imgs_no_alt = 0
        self.label_for: set[str] = set()
        self.controls = 0
        self.tables_with_caption = 0
        self.tables = 0
        self.th_scope_missing = 0
        self._in_thead = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if "id" in a:
            self.ids.add(a["id"])
        if tag == "html":
            self.lang = a.get("lang")
        if tag == "h1":
            self.h1 += 1
        if tag == "img" and "alt" not in a:
            self.imgs_no_alt += 1
        if tag == "label" and a.get("for"):
            self.label_for.add(a["for"])
        if tag in ("input", "select", "textarea") and a.get("type") not in ("hidden", "submit", "button"):
            self.controls += 1
        if tag == "table":
            self.tables += 1
        if tag == "caption":
            self.tables_with_caption += 1
        if tag == "th" and "scope" not in a:
            self.th_scope_missing += 1
        for key in ("href", "src"):
            if key in a:
                self.links.append((key, a[key]))


def check_links(public: Path) -> None:
    pages: dict[Path, PageParser] = {}
    for html_file in public.rglob("*.html"):
        parser = PageParser()
        parser.feed(html_file.read_text(encoding="utf-8"))
        pages[html_file] = parser

    checked = 0
    for path, parser in pages.items():
        rel_page = path.relative_to(public)
        if parser.lang != "en-US":
            fail(f"{rel_page}: html lang is {parser.lang!r}")
        if parser.h1 != 1:
            fail(f"{rel_page}: expected 1 h1, found {parser.h1}")
        if parser.imgs_no_alt:
            fail(f"{rel_page}: {parser.imgs_no_alt} img without alt")
        if parser.controls - len(parser.label_for) > 0:
            fail(f"{rel_page}: {parser.controls - len(parser.label_for)} form controls without a label")
        if parser.th_scope_missing:
            fail(f"{rel_page}: {parser.th_scope_missing} th without scope")
        for attr, value in parser.links:
            if value.startswith(("http://", "https://", "mailto:", "tel:", "data:", "javascript:")):
                continue
            parsed = urlparse(value)
            if parsed.path.startswith("/"):
                target = (public / unquote(parsed.path).lstrip("/")).resolve()
                if not target.exists():
                    # project Pages build: links carry the /<repo>/ base path prefix
                    trimmed = unquote(parsed.path).lstrip("/").split("/", 1)
                    if len(trimmed) == 2:
                        target = (public / trimmed[1]).resolve()
            elif parsed.path:
                target = (path.parent / unquote(parsed.path)).resolve()
            else:
                target = path
            if parsed.path and not target.exists():
                fail(f"{rel_page}: broken {attr}={value}")
                continue
            if parsed.fragment and target.suffix == ".html":
                target_parser = pages.get(target)
                if target_parser and parsed.fragment not in target_parser.ids:
                    fail(f"{rel_page}: missing anchor #{parsed.fragment} in {target.name}")
            checked += 1
    print(f"links: checked {checked} local references across {len(pages)} pages")


def check_data(public: Path) -> None:
    data = json.loads((public / "data" / "players.json").read_text(encoding="utf-8"))
    players = data["players"]
    if len(players) != 501:
        fail(f"players.json has {len(players)} players, expected 501")
    qualified = [p for p in players if p["qualified"]]
    if len(qualified) != 195:
        fail(f"players.json has {len(qualified)} qualified players, expected 195")
    ranks = sorted(p["rank"] for p in qualified)
    if ranks != list(range(1, len(qualified) + 1)):
        fail("qualified ranks are not 1..N without gaps or duplicates")
    scores = [p["score"] for p in sorted(qualified, key=lambda p: p["rank"])]
    if any(a < b for a, b in zip(scores, scores[1:])):
        fail("scores are not descending in rank order")
    if any(p["score"] is not None for p in players if not p["qualified"]):
        fail("a non-qualified player carries a score")
    advanced = ("ts", "efg", "usg", "astPct", "trbPct", "tovPct", "per", "ws", "ws48", "obpm", "dbpm", "bpm", "vorp")
    for p in players:
        for key in advanced:
            if key not in p:
                fail(f'{p["id"]}: advanced field {key} missing from explorer data')
                break
        else:
            if p["ts"] is not None and not (0 <= p["ts"] <= 1.5):
                fail(f'{p["id"]}: true shooting out of range')
            if p["efg"] is not None and not (0 <= p["efg"] <= 1.5):
                fail(f'{p["id"]}: effective field goal percentage out of range')
    for p in players:
        page = public / "players" / f'{p["id"]}.html'
        if not page.exists():
            fail(f'missing player page for {p["id"]}')
            continue
        if p["qualified"] and f">{p["score"]:.1f}<" not in page.read_text(encoding="utf-8"):
            fail(f'{p["id"]}: score {p["score"]} not found on page')
    # every player page has a matching entry in the explorer file
    ids = {p["id"] for p in players}
    for page in (public / "players").glob("*.html"):
        if page.stem not in ids:
            fail(f"orphan player page {page.name}")
    print(f"data: {len(players)} players, {len(qualified)} qualified, 13 advanced fields present, ranks and scores consistent, player pages match")


def hex_to_rgb(value: str):
    value = value.lstrip("#")
    return tuple(int(value[i : i + 2], 16) / 255 for i in (0, 2, 4))


def luminance(value: str) -> float:
    r, g, b = hex_to_rgb(value)
    f = lambda c: c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = f(r), f(g), f(b)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a: str, b: str) -> float:
    la, lb = luminance(a), luminance(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


TOKEN_RE = re.compile(r"(--[a-z0-9-]+):\s*(#[0-9a-fA-F]{6})")


def parse_tokens(css: str) -> dict[str, dict[str, str]]:
    themes: dict[str, dict[str, str]] = {}
    blocks = re.findall(r"(:root|\[data-theme=\"dark\"\])\s*\{(.*?)\}", css, flags=re.S)
    for selector, body in blocks:
        name = "light" if selector == ":root" else "dark"
        themes.setdefault(name, {}).update(dict(TOKEN_RE.findall(body)))
    return themes


def check_contrast() -> None:
    css = (ROOT / "site" / "tokens.css").read_text(encoding="utf-8")
    themes = parse_tokens(css)
    text_pairs = [
        ("--text-primary", "--surface-canvas"), ("--text-primary", "--surface-raised"),
        ("--text-primary", "--surface-sunken"), ("--text-primary", "--surface-code"),
        ("--text-muted", "--surface-canvas"), ("--text-muted", "--surface-raised"),
        ("--text-muted", "--surface-sunken"), ("--accent", "--surface-canvas"),
        ("--accent", "--surface-raised"), ("--accent", "--surface-sunken"),
        ("--accent-contrast", "--accent"), ("--accent-contrast", "--accent-hover"),
        ("--danger", "--surface-canvas"), ("--success", "--surface-canvas"),
        ("--warning", "--surface-canvas"),
    ]
    ui_pairs = [
        ("--focus-ring", "--surface-canvas"), ("--focus-ring", "--surface-raised"),
        ("--border-strong", "--surface-raised"), ("--border-strong", "--surface-canvas"),
    ]
    for name, tokens in themes.items():
        for fg, bg in text_pairs:
            ratio = contrast(tokens[fg], tokens[bg])
            if ratio < 4.5:
                fail(f"contrast[{name}] {fg} on {bg} = {ratio:.2f} (< 4.5)")
        for fg, bg in ui_pairs:
            ratio = contrast(tokens[fg], tokens[bg])
            if ratio < 3.0:
                fail(f"contrast[{name}] {fg} on {bg} = {ratio:.2f} (< 3.0)")
    print(f"contrast: {len(text_pairs) + len(ui_pairs)} pairs verified in {len(themes)} themes")


BANNED = [
    (r"box-shadow\s*:(?!\s*none)", "box-shadow (UI-04)"),
    (r"backdrop-filter\s*:(?!\s*none)", "backdrop-filter / glass (UI-03)"),
    (r"linear-gradient|radial-gradient|conic-gradient", "gradient"),
    (r"border-left\s*:\s*[1-9]", "coloured left stripe (UI-07)"),
    (r"lucide", "Lucide icons"),
    (r"animate-spin|spinner", "spinner (UI-09)"),
    (r"rounded-full|border-radius:\s*9999", "capsule pills (UI-11)"),
    (r"font-family[^;]*(Inter|Geist|Space Grotesk|JetBrains Mono|IBM Plex Mono)", "banned font family (UI-02)"),
]
EMOJI = ["\u2728", "\U0001f680", "\U0001f389", "\U0001f525", "\U0001f4a1", "\U0001f3af", "\U0001f605"]


def check_policy(public: Path) -> None:
    sources = list((ROOT / "site").glob("*.css")) + list((ROOT / "site").glob("*.js")) + [ROOT / "site" / "locale" / "en_us.json"]
    for path in sources:
        text = path.read_text(encoding="utf-8")
        for pattern, label in BANNED:
            if re.search(pattern, text):
                fail(f"{path.name}: banned pattern found: {label}")
    for html_file in public.rglob("*.html"):
        text = html_file.read_text(encoding="utf-8")
        for pattern, label in BANNED:
            if re.search(pattern, text):
                fail(f"{html_file.relative_to(public)}: banned pattern in markup: {label}")
        for char in EMOJI:
            if char in text:
                fail(f"{html_file.relative_to(public)}: emoji U+{ord(char):04X} in rendered page")
        if re.search(r"<div[^>]*onclick|<span[^>]*onclick", text):
            fail(f"{html_file.relative_to(public)}: inline click handler on a non-control")
    print(f"policy: {len(sources)} source files and {len(list(public.rglob('*.html')))} pages scanned")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--public", default=str(ROOT / "public"))
    args = parser.parse_args()
    public = Path(args.public)
    if not public.exists():
        print("public/ not built yet; run build.py first", file=sys.stderr)
        return 2
    check_links(public)
    check_data(public)
    check_contrast()
    check_policy(public)
    if FAILURES:
        print(f"\n{len(FAILURES)} failure(s):")
        for item in FAILURES:
            print(" -", item)
        return 1
    print("all checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
