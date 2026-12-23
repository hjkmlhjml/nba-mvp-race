#!/usr/bin/env python3
"""Build the NBA MVP race site.

Usage:
    python3 build.py [--base-url https://example.org/site] [--out public]

Reads data/players.json (produced by scripts/fetch_data.py and scripts/score.py)
and site/ (css, js, fonts, locale), writes static HTML plus the explorer data file.
"""
from __future__ import annotations

import argparse
import html
import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
SITE = ROOT / "site"
LOCALE = json.loads((SITE / "locale" / "en_us.json").read_text(encoding="utf-8"))
BREF = "https://www.basketball-reference.com/leagues/NBA_2027"


def esc(text) -> str:
    return html.escape(str(text), quote=True)


def title_case(text: str) -> str:
    """Capitalize the first letter of every word; leave words that already carry capitals (NBA, MVP) alone."""
    text = text.strip().rstrip(".")
    words = []
    for word in text.split(" "):
        if not word:
            words.append(word)
            continue
        words.append(word if any(ch.isupper() for ch in word) else word[0].upper() + word[1:])
    return " ".join(words)


def heading(text: str) -> str:
    """Every page heading: Title Case, ending with a semicolon."""
    return esc(title_case(text)) + ";"


def f1(value) -> str:
    return f"{value:.1f}"


def f2(value) -> str:
    return f"{value:.2f}"


def pct1(value) -> str:
    """0.629 -> '62.9'."""
    return f"{value * 100:.1f}"


class Site:
    def __init__(self, base_url: str, out: Path):
        self.base_url = base_url.rstrip("/")
        self.out = out
        payload = json.loads((DATA / "players.json").read_text(encoding="utf-8"))
        self.meta = payload["meta"]
        self.players = payload["players"]
        self.model = payload["model"]
        self.board = sorted([p for p in self.players if p.get("mvp")], key=lambda p: p["mvp"]["rank"])
        self.by_id = {p["id"]: p for p in self.players}
        self.date = self.meta["retrieved"]
        self.date_long = self._long_date(self.date)
        self.league_ts = self.meta["leagueTsPct"]

    @staticmethod
    def _long_date(iso: str) -> str:
        from datetime import date
        y, m, d = (int(x) for x in iso.split("-"))
        months = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
        return f"{months[m - 1]} {d}, {y}"

    # ---------- shell ----------
    def rel_root(self, page_url: str) -> str:
        return "../" * page_url.count("/")

    def abs_url(self, page_url: str) -> str:
        return f"{self.base_url}/{page_url}" if self.base_url else ""

    def head(self, *, page_url: str, title: str, description: str, page_type: str = "website",
             jsonld: dict | None = None, noindex: bool = False) -> str:
        root = self.rel_root(page_url)
        url = self.abs_url(page_url)
        site_name = LOCALE["site"]["name"]
        full_title = title if page_url == "index.html" else f"{title} | {site_name}"
        og_image = f"{self.base_url}/{root}assets/og.png" if self.base_url else ""
        tags = [
            '<meta charset="utf-8">',
            '<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">',
            f"<title>{esc(full_title)}</title>",
            f'<meta name="description" content="{esc(description)}">',
            '<meta name="robots" content="noindex,follow">' if noindex else '<meta name="robots" content="index,follow">',
            '<meta name="color-scheme" content="light dark">',
            '<meta name="theme-color" content="#f4f2ec" media="(prefers-color-scheme: light)">',
            '<meta name="theme-color" content="#101010" media="(prefers-color-scheme: dark)">',
        ]
        if url and not noindex:
            tags.append(f'<link rel="canonical" href="{esc(url)}">')
        tags += [
            f'<meta property="og:type" content="{"website" if page_type == "website" else "article"}">',
            f'<meta property="og:site_name" content="{esc(site_name)}">',
            f'<meta property="og:title" content="{esc(full_title)}">',
            f'<meta property="og:description" content="{esc(description)}">',
        ]
        if url and not noindex:
            tags.append(f'<meta property="og:url" content="{esc(url)}">')
        if og_image:
            tags += [
                f'<meta property="og:image" content="{esc(og_image)}">',
                '<meta property="og:image:width" content="1200">',
                '<meta property="og:image:height" content="630">',
                '<meta property="og:image:alt" content="The 2026-27 NBA MVP race, scored.">',
            ]
        tags += [
            '<meta name="twitter:card" content="summary_large_image">',
            f'<meta name="twitter:title" content="{esc(full_title)}">',
            f'<meta name="twitter:description" content="{esc(description)}">',
        ]
        if og_image:
            tags.append(f'<meta name="twitter:image" content="{esc(og_image)}">')
        if jsonld:
            tags.append(f'<script type="application/ld+json">{json.dumps(jsonld, ensure_ascii=False)}</script>')
        tags += [
            f'<link rel="icon" href="{root}assets/favicon.svg" type="image/svg+xml">',
            f'<link rel="preload" href="{root}assets/fonts/public-sans-latin-400-normal.woff2" as="font" type="font/woff2" crossorigin>',
            f'<link rel="preload" href="{root}assets/fonts/public-sans-latin-500-normal.woff2" as="font" type="font/woff2" crossorigin>',
            f'<link rel="stylesheet" href="{root}assets/tokens.css">',
            f'<link rel="stylesheet" href="{root}assets/site.css">',
        ]
        return "\n".join("    " + t for t in tags)

    def header(self, page_url: str, active: str) -> str:
        root = self.rel_root(page_url)
        nav = LOCALE["nav"]
        cur = lambda key: ' aria-current="page"' if active == key else ""
        return f"""    <a class="skip-link" href="#main">{esc(nav["skip"])}</a>
    <header class="site-header">
      <div class="shell site-header__inner">
        <a class="brand" href="{root}index.html">
          <span class="brand__name">{esc(LOCALE["site"]["name"])}</span>
          <span class="brand__meta">{esc(LOCALE["site"]["tagline"])}</span>
        </a>
        <nav class="site-nav" aria-label="{esc(nav["primary"])}">
          <a href="{root}index.html"{cur("home")}>{esc(nav["home"])}</a>
          <a href="{root}players.html"{cur("players")}>{esc(nav["players"])}</a>
          <a href="{root}method.html"{cur("method")}>{esc(nav["method"])}</a>
        </nav>
        <button class="theme-toggle" type="button" data-theme-toggle aria-label="{esc(nav["themeToDark"])}">
          <svg class="icon-sun" viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M8 12a4 4 0 1 0 8 0a4 4 0 1 0 -8 0"/><path d="M3 12h1m16 0h1m-15.4 -6.4l.7 .7m12.1 -.7l-.7 .7m-11.4 12.8l.7 -.7m12.1 .7l-.7 -.7"/></svg>
          <svg class="icon-moon" viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 3c.132 0 .263 0 .393 0a7.5 7.5 0 0 0 7.92 12.446a9 9 0 1 1 -8.313 -12.454z"/></svg>
        </button>
      </div>
    </header>"""

    def footer(self, page_url: str) -> str:
        root = self.rel_root(page_url)
        f = LOCALE["footer"]
        return f"""    <footer class="site-footer">
      <div class="shell site-footer__inner">
        <p>{esc(f["built"])} {esc(f["dataNote"].format(date=self.date_long))} <span aria-hidden="true">&middot;</span> <span data-year></span></p>
        <nav aria-label="Footer">
          <a href="{root}players.html">{esc(f["players"])}</a>
          <a href="{BREF}_per_game.html" rel="noopener noreferrer">{esc(f["source"])}</a>
          <a href="{root}assets/CREDITS.md">{esc(f["credits"])}</a>
        </nav>
      </div>
    </footer>"""

    def shell(self, *, page_url: str, title: str, description: str, active: str, body: str,
              page_type: str = "website", jsonld: dict | None = None, noindex: bool = False,
              inline_i18n: dict | None = None, extra_scripts: list[str] | None = None) -> str:
        root = self.rel_root(page_url)
        theme_script = (
            "(function(){try{var t=localStorage.getItem('as-theme');"
            "if(!t){t=window.matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light'}"
            "document.documentElement.dataset.theme=t}catch(e){}})();"
        )
        scripts = ""
        if inline_i18n is not None:
            scripts += f"    <script>window.__I18N={json.dumps(inline_i18n, ensure_ascii=False)};</script>\n"
        scripts += f'    <script src="{root}assets/main.js" defer></script>\n'
        for name in extra_scripts or []:
            scripts += f'    <script src="{root}assets/{name}" defer></script>\n'
        return f"""<!doctype html>
<html lang="{esc(LOCALE["site"]["language"])}" data-theme="light">
<head>
{self.head(page_url=page_url, title=title, description=description, page_type=page_type, jsonld=jsonld, noindex=noindex)}
    <script>{theme_script}</script>
</head>
<body>
{self.header(page_url, active)}
{body}
{self.footer(page_url)}
{scripts.rstrip()}
  </body>
</html>
"""

    def write(self, path: str, text: str):
        dest = self.out / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(text, encoding="utf-8")

    # ---------- shared bits ----------
    def score_bar(self, score: float) -> str:
        width = max(0.0, min(100.0, score))
        return f'<div class="score-bar" aria-hidden="true"><span style="width:{width:.1f}%"></span></div>'

    def record(self, p: dict) -> str:
        return f'{p["teamW"]}-{p["teamL"]}'

    # ---------- pages ----------
    def build_home(self):
        L = LOCALE
        hero = L["hero"]
        board = L["board"]
        formula = L["formula"]
        top = self.board[:10]
        leader = self.board[0]
        lm = leader["mvp"]

        rows = []
        for p in top:
            rank = p["mvp"]["rank"]
            rows.append(
                f"""          <tr{' class="is-first"' if rank == 1 else ''}>
            <td class="rank">{rank}</td>
            <td class="player-cell"><a href="players/{esc(p["id"])}.html">{esc(p["name"])}</a></td>
            <td>{esc(p["team"])}</td>
            <td class="is-num">{esc(self.record(p))}</td>
            <td class="is-num">{f1(p["pts"])}</td>
            <td class="is-num">{f1(p["reb"])}</td>
            <td class="is-num">{f1(p["ast"])}</td>
            <td class="is-num">{pct1(p["ts"])}</td>
            <td class="is-num">{f1(p["bpm"])}</td>
            <td class="is-num">{p["ws48"]:.3f}</td>
            <td><div class="score-cell"><strong>{f1(p["mvp"]["score"])}</strong>{self.score_bar(p["mvp"]["score"])}</div></td>
          </tr>"""
            )

        weight_items = []
        for name, weight, desc in formula["weights"]:
            weight_items.append(
                f"""          <div><dt>{esc(name)} <span class="w">{esc(weight)}</span></dt><dd>{esc(desc.format(leagueTs=f"{self.league_ts:.3f}"))}</dd></div>"""
            )

        formula_line = (
            '<span class="op">MVP score</span> = 100 × (\n'
            f'  <span class="w">0.30</span>·Scoring + <span class="w">0.16</span>·Creation + <span class="w">0.16</span>·Defense\n'
            f'  + <span class="w">0.08</span>·Rebounding + <span class="w">0.20</span>·Impact + <span class="w">0.10</span>·Team success\n'
            ') × √(Games ÷ Team games)'
        )

        body = f"""  <main id="main">
    <section class="hero" aria-labelledby="hero-title">
      <div class="shell hero__grid">
        <div>
          <p class="kicker">{esc(hero["kicker"])}</p>
          <h1 id="hero-title">{heading(hero["title"])}</h1>
          <p class="lede">{esc(hero["lede"])}</p>
          <div class="hero__actions">
            <a class="button button--primary" href="#board">{esc(hero["primaryCta"])}</a>
            <a class="button button--secondary" href="method.html">{esc(hero["secondaryCta"])}</a>
          </div>
        </div>
        <aside class="leader-card" aria-label="{esc(hero["leaderLabel"])}">
          <p class="leader-card__label">{esc(hero["leaderLabel"])}</p>
          <p class="leader-card__name"><a href="players/{esc(leader["id"])}.html">{esc(leader["name"])}</a></p>
          <p class="leader-card__team">{esc(leader["teamName"])} · {esc(self.record(leader))}</p>
          <p class="leader-card__score"><strong>{f1(lm["score"])}</strong><span>{esc(hero["leaderScoreLabel"])} {esc(hero["leaderOutOf"])}</span></p>
          {self.score_bar(lm["score"])}
          <p class="leader-card__line">{esc(hero["leaderLine"].format(pts=f1(leader["pts"]), reb=f1(leader["reb"]), ast=f1(leader["ast"]), wins=leader["teamW"], losses=leader["teamL"]))}</p>
        </aside>
      </div>
    </section>

    <section class="section" id="board" aria-labelledby="board-title">
      <div class="shell">
        <div class="section__head">
          <p class="kicker">{esc(board["kicker"])}</p>
          <h2 id="board-title">{heading(board["title"])}</h2>
          <p>{esc(board["lede"].format(date=self.date_long))}</p>
        </div>
        <div class="table-wrap" tabindex="0" role="region" aria-label="{esc(board["caption"])}">
          <table class="data board">
            <caption>{esc(board["caption"])}</caption>
            <thead>
              <tr>
                <th scope="col">{esc(board["colRank"])}</th>
                <th scope="col">{esc(board["colPlayer"])}</th>
                <th scope="col">{esc(board["colTeam"])}</th>
                <th scope="col" class="is-num">{esc(board["colRecord"])}</th>
                <th scope="col" class="is-num">{esc(board["colPts"])}</th>
                <th scope="col" class="is-num">{esc(board["colReb"])}</th>
                <th scope="col" class="is-num">{esc(board["colAst"])}</th>
                <th scope="col" class="is-num">{esc(board["colTs"])}</th>
                <th scope="col" class="is-num">{esc(board["colBpm"])}</th>
                <th scope="col" class="is-num">{esc(board["colWs48"])}</th>
                <th scope="col">{esc(board["colScore"])}</th>
              </tr>
            </thead>
            <tbody>
{chr(10).join(rows)}
            </tbody>
          </table>
        </div>
        <div class="hero__actions">
          <a class="button button--secondary" href="players.html">{esc(board["allPlayers"].format(count=self.meta["playerCount"]))}</a>
          <a class="button button--secondary" href="method.html">{esc(board["methodLink"])}</a>
        </div>
      </div>
    </section>

    <section class="section" aria-labelledby="formula-title">
      <div class="shell">
        <div class="section__head">
          <p class="kicker">{esc(formula["kicker"])}</p>
          <h2 id="formula-title">{heading(formula["title"])}</h2>
          <p>{esc(formula["lede"])}</p>
        </div>
        <pre class="formula" aria-label="MVP score formula">{formula_line}</pre>
        <dl class="weights">
{chr(10).join(weight_items)}
        </dl>
        <dl class="defs" style="margin-top: var(--space-6)">
          <div><dt>{esc(formula["availabilityTitle"])}</dt><dd>{esc(formula["availabilityText"])}</dd></div>
          <div><dt>{esc(formula["eligibilityTitle"])}</dt><dd>{esc(formula["eligibilityText"].format(minGames=self.model["minGames"], minMpg=self.model["minMpg"], qualified=self.meta["qualifiedCount"], total=self.meta["playerCount"]))}</dd></div>
          <div><dt>{esc(formula["advancedTitle"])}</dt><dd>{esc(formula["advancedText"])}</dd></div>
        </dl>
        <p class="hero__note">{esc(formula["note"])}</p>
      </div>
    </section>

    <section class="section section--last" aria-labelledby="source-title">
      <div class="shell">
        <div class="section__head">
          <h2 id="source-title">{heading(L["home"]["sourceTitle"])}</h2>
        </div>
        <div class="source-note">
          <p>{esc(L["home"]["sourceBody"].format(date=self.date_long))}</p>
          <p><a href="{BREF}_per_game.html" rel="noopener noreferrer">{esc(L["home"]["sourceLink"])}</a> <span aria-hidden="true">&middot;</span> <a href="assets/CREDITS.md">{esc(L["home"]["creditsLink"])}</a></p>
        </div>
      </div>
    </section>
  </main>"""

        jsonld = {
            "@context": "https://schema.org",
            "@type": "WebSite",
            "name": LOCALE["site"]["title"],
            "description": LOCALE["site"]["description"],
            "inLanguage": LOCALE["site"]["language"],
            "about": {"@type": "SportsEvent", "name": "2026-27 NBA Most Valuable Player race"},
        }
        if self.base_url:
            jsonld["url"] = self.base_url + "/"

        self.write("index.html", self.shell(
            page_url="index.html", title=LOCALE["site"]["title"], description=LOCALE["site"]["description"],
            active="home", body=body, jsonld=jsonld,
        ))

    def build_players_page(self):
        L = LOCALE["players"]
        cols = L["cols"]
        column_defs = [
            ("player", cols["player"], False),
            ("team", cols["team"], False),
            ("pos", cols["pos"], False),
            ("g", cols["g"], True),
            ("mp", cols["mp"], True),
            ("pts", cols["pts"], True),
            ("reb", cols["reb"], True),
            ("ast", cols["ast"], True),
            ("stl", cols["stl"], True),
            ("blk", cols["blk"], True),
            ("tov", cols["tov"], True),
            ("fgPct", cols["fgPct"], True),
            ("fg3Pct", cols["fg3Pct"], True),
            ("ts", cols["ts"], True),
            ("efg", cols["efg"], True),
            ("usg", cols["usg"], True),
            ("astPct", cols["astPct"], True),
            ("trbPct", cols["trbPct"], True),
            ("tovPct", cols["tovPct"], True),
            ("per", cols["per"], True),
            ("ws", cols["ws"], True),
            ("ws48", cols["ws48"], True),
            ("obpm", cols["obpm"], True),
            ("dbpm", cols["dbpm"], True),
            ("bpm", cols["bpm"], True),
            ("vorp", cols["vorp"], True),
            ("rank", cols["rank"], True),
            ("score", cols["score"], True),
        ]
        head_cells = []
        for key, label, is_num in column_defs:
            attrs = f' class="is-num"' if is_num else ""
            sort_attr = ' aria-sort="descending"' if key == "score" else ""
            head_cells.append(
                f'                <th scope="col"{attrs}{sort_attr}><button type="button" class="sort-btn" data-sort="{key}">{esc(label)}</button></th>'
            )

        skeleton_rows = "\n".join(
            """            <div class="skeleton-row" aria-hidden="true">
              <div class="skeleton-block skeleton-block--name"></div>
              <div class="skeleton-block skeleton-block--num"></div>
              <div class="skeleton-block skeleton-block--num"></div>
              <div class="skeleton-block skeleton-block--num"></div>
              <div class="skeleton-block skeleton-block--wide"></div>
            </div>""" for _ in range(8)
        )

        body = f"""  <main id="main">
    <div class="shell">
      <header class="page-head">
        <h1>{heading(L["title"])}</h1>
        <p class="lede">{esc(L["lede"])}</p>
      </header>

      <form class="toolbar" id="players-filters" role="search" novalidate>
        <div class="field">
          <label for="player-search">{esc(L["searchLabel"])}</label>
          <input id="player-search" name="q" type="search" placeholder="{esc(L["searchPlaceholder"])}" autocomplete="off" spellcheck="false">
        </div>
        <div class="field">
          <label for="player-team">{esc(L["teamLabel"])}</label>
          <select id="player-team" name="team">
            <option value="">{esc(L["teamAll"])}</option>
          </select>
        </div>
        <div class="field">
          <label for="player-pos">{esc(L["posLabel"])}</label>
          <select id="player-pos" name="pos">
            <option value="">{esc(L["posAll"])}</option>
          </select>
        </div>
        <div class="check-field">
          <input id="player-qualified" name="qualified" type="checkbox">
          <label for="player-qualified">{esc(L["qualifiedLabel"].format(count=self.meta["qualifiedCount"]))}</label>
        </div>
      </form>

      <p class="list-status" id="players-status" role="status" aria-live="polite" hidden></p>

      <div id="players-region" aria-busy="true">
        <div id="players-skeleton" role="status" aria-label="{esc(L["loading"])}">
{skeleton_rows}
        </div>
        <div class="table-wrap" id="players-table-wrap" tabindex="0" role="region" aria-label="{esc(L["caption"])}" hidden>
          <table class="data explorer">
            <caption>{esc(L["caption"])}</caption>
            <thead>
              <tr>
{chr(10).join(head_cells)}
              </tr>
            </thead>
            <tbody id="players-body"></tbody>
          </table>
        </div>
        <div id="players-state" hidden></div>
        <div class="pager" id="players-pager" hidden>
          <button type="button" class="button button--secondary button--sm" id="page-prev">{esc(L["prev"])}</button>
          <span class="pager__label" id="page-label"></span>
          <button type="button" class="button button--secondary button--sm" id="page-next">{esc(L["next"])}</button>
        </div>
      </div>
    </div>
  </main>"""

        self.write("players.html", self.shell(
            page_url="players.html", title=L["title"], description=L["lede"], active="players", body=body,
            jsonld={
                "@context": "https://schema.org", "@type": "Dataset",
                "name": "2026-27 NBA player stats and MVP score",
                "description": L["lede"],
                "inLanguage": LOCALE["site"]["language"],
                "distribution": {"@type": "DataDownload", "encodingFormat": "application/json", "contentUrl": self.abs_url("data/players.json")},
            },
            inline_i18n={"ui": {"themeToDark": LOCALE["nav"]["themeToDark"], "themeToLight": LOCALE["nav"]["themeToLight"]}, "players": L},
            extra_scripts=["players.js"],
        ))

    def build_method_page(self):
        L = LOCALE["method"]
        leader = self.board[0]
        lm = leader["mvp"]
        f = LOCALE["formula"]
        sections = "\n".join(
            f"        <h2>{heading(title)}</h2>\n        <p>{esc(text)}</p>" for title, text in L["sections"]
        )
        formula_line = (
            '<span class="op">MVP score</span> = 100 × (\n'
            f'  <span class="w">0.30</span>·Scoring + <span class="w">0.16</span>·Creation + <span class="w">0.16</span>·Defense\n'
            f'  + <span class="w">0.08</span>·Rebounding + <span class="w">0.20</span>·Impact + <span class="w">0.10</span>·Team success\n'
            ') × √(Games ÷ Team games)'
        )
        body = f"""  <main id="main">
    <div class="shell">
      <header class="page-head">
        <h1>{heading(L["title"])}</h1>
        <p class="lede">{esc(L["lede"])}</p>
      </header>

      <div class="section">
        <div class="prose">
{formula_line and f'        <pre class="formula" aria-label="MVP score formula">{formula_line}</pre>'}
{sections}
        </div>

        <div class="note" style="margin-top: var(--space-7)">
          <p><strong>{esc(L["workedTitle"].format(name=leader["name"]))}</strong></p>
          <p>{esc(L["workedBody"].format(date=self.date_long, pts=f1(leader["pts"]), reb=f1(leader["reb"]), ast=f1(leader["ast"]), ts=f"{leader['ts']:.3f}", g=leader["g"], teamGames=leader["teamGames"], wins=leader["teamW"], losses=leader["teamL"]))}</p>
          <p>{esc(L["workedNote"].format(weighted=f1(lm["weightedTotal"]), availability=f"{lm['availability']['factor']:.3f}", score=f1(lm["score"])))} <a href="players/{esc(leader["id"])}.html">{esc(LOCALE["player"]["boardLink"])}</a></p>
        </div>
      </div>

      <div class="section section--last">
        <h2 style="font-size: var(--text-2xl); margin-bottom: var(--space-4)">{heading(L["sourceTitle"])}</h2>
        <div class="source-note">
          <p>{esc(L["sourceBody"].format(date=self.date_long))}</p>
          <p><a href="{BREF}_per_game.html" rel="noopener noreferrer">{esc(L["sourceLink"])}</a> <span aria-hidden="true">&middot;</span> <a href="assets/CREDITS.md">{esc(L["creditsLink"])}</a></p>
        </div>
      </div>
    </div>
  </main>"""
        self.write("method.html", self.shell(
            page_url="method.html", title=L["title"], description=L["lede"], active="method", body=body,
            page_type="article",
            jsonld={"@context": "https://schema.org", "@type": "TechArticle", "headline": L["title"], "description": L["lede"], "inLanguage": LOCALE["site"]["language"]},
        ))

    def build_player_pages(self):
        L = LOCALE["player"]
        labels = L["statsLabels"]
        total = self.meta["qualifiedCount"]
        for p in self.players:
            url = f'players/{p["id"]}.html'
            kicker = L["kicker"].format(team=p["teamName"], pos=p["pos"], age=p["age"])
            if p.get("mvp"):
                m = p["mvp"]
                c = m["components"]
                rank_block = f"""        <div class="player-rank">
          <p class="player-rank__label">{esc(L["scoreLabel"])}</p>
          <p class="player-rank__value"><strong>{f1(m["score"])}</strong><span>{esc(L["rankLabel"].format(rank=m["rank"], total=total))}</span></p>
        </div>"""

                def comp_row(name: str, input_text: str, pct: float, weight: float, points: float) -> str:
                    return (
                        "              <tr>"
                        f"<th scope=\"row\">{esc(name)}</th>"
                        f"<td>{esc(input_text)}</td>"
                        f'<td class="pct-cell"><span class="num">{pct1(pct)}</span><div class="percent-bar" aria-hidden="true"><span style="width:{pct1(pct)}%"></span></div></td>'
                        f'<td class="is-num">{weight:.2f}</td>'
                        f'<td class="is-num">{points:.1f}</td>'
                        "</tr>"
                    )

                comps = [
                    comp_row(L["rowScoring"], L["inputScoring"].format(pts=f1(p["pts"]), ts=f"{p['ts']:.3f}", leagueTs=f"{self.league_ts:.3f}"), c["scoring"]["pct"], c["scoring"]["weight"], c["scoring"]["weight"] * c["scoring"]["pct"] * 100),
                    comp_row(L["rowCreation"], L["inputCreation"].format(astPct=f1(p["astPct"]), astTo=f2(p["astTo"])), c["creation"]["pct"], c["creation"]["weight"], c["creation"]["weight"] * c["creation"]["pct"] * 100),
                    comp_row(L["rowDefense"], L["inputDefense"].format(dbpm=f1(p["dbpm"]), stlPct=f1(p["stlPct"]), blkPct=f1(p["blkPct"])), c["defense"]["pct"], c["defense"]["weight"], c["defense"]["weight"] * c["defense"]["pct"] * 100),
                    comp_row(L["rowRebounding"], L["inputRebounding"].format(trbPct=f1(p["trbPct"])), c["rebounding"]["pct"], c["rebounding"]["weight"], c["rebounding"]["weight"] * c["rebounding"]["pct"] * 100),
                    comp_row(L["rowImpact"], L["inputImpact"].format(bpm=f1(p["bpm"]), ws48=f"{p['ws48']:.3f}", per=f1(p["per"])), c["impact"]["pct"], c["impact"]["weight"], c["impact"]["weight"] * c["impact"]["pct"] * 100),
                    comp_row(L["rowTeam"], L["inputTeam"].format(wins=p["teamW"], losses=p["teamL"], winPct=f"{p['teamWinPct']:.3f}"), c["team"]["pct"], c["team"]["weight"], c["team"]["weight"] * c["team"]["pct"] * 100),
                ]
                breakdown = f"""        <div>
          <p class="block-title">{esc(L["breakdownTitle"])}</p>
          <div class="table-wrap" tabindex="0" role="region" aria-label="{esc(L["breakdownCaption"])}">
            <table class="breakdown">
              <caption>{esc(L["breakdownCaption"])}</caption>
              <thead>
                <tr>
                  <th scope="col">{esc(L["colComponent"])}</th>
                  <th scope="col">{esc(L["colInput"])}</th>
                  <th scope="col">{esc(L["colPercentile"])}</th>
                  <th scope="col" class="is-num">{esc(L["colWeight"])}</th>
                  <th scope="col" class="is-num">{esc(L["colPoints"])}</th>
                </tr>
              </thead>
              <tbody>
{chr(10).join(comps)}
              </tbody>
              <tfoot>
                <tr>
                  <th scope="row">{esc(L["rowWeighted"])}</th>
                  <td>{esc(L["inputWeighted"])}</td>
                  <td>—</td>
                  <td class="is-num">1.00</td>
                  <td class="is-num">{f1(m["weightedTotal"])}</td>
                </tr>
                <tr>
                  <th scope="row">{esc(L["rowAvailability"])}</th>
                  <td>{esc(L["inputAvailability"].format(g=m["availability"]["games"], teamGames=m["availability"]["teamGames"], factor=f"{m['availability']['factor']:.3f}"))}</td>
                  <td>—</td>
                  <td class="is-num">—</td>
                  <td class="is-num">× {f"{m['availability']['factor']:.3f}"}</td>
                </tr>
                <tr>
                  <th scope="row">{esc(L["rowFinal"])}</th>
                  <td>{esc(L["inputFinal"].format(weighted=f1(m["weightedTotal"]), factor=f"{m['availability']['factor']:.3f}"))}</td>
                  <td>—</td>
                  <td class="is-num">—</td>
                  <td class="is-num">{f1(m["score"])}</td>
                </tr>
              </tfoot>
            </table>
          </div>
          <div class="note" style="margin-top: var(--space-5)">
            <p><strong>{esc(L["noteLabel"])}</strong></p>
            <p>{esc(L["noteBody"].format(name=p["name"], total=total))}</p>
          </div>
          {self.neighbours(p)}
        </div>"""
            else:
                rank_block = ""
                breakdown = f"""        <div>
          <p class="block-title">{esc(L["notQualifiedTitle"])}</p>
          <div class="note">
            <p>{esc(L["notQualifiedBody"].format(g=p["g"], mp=f1(p["mp"]), minGames=self.model["minGames"], minMpg=self.model["minMpg"]))}</p>
            <p><a href="../players.html?qualified=1">{esc(L["playersLink"])}</a> <span aria-hidden="true">&middot;</span> <a href="../method.html">{esc(LOCALE["nav"]["method"])}</a></p>
          </div>
        </div>"""

            def pct_or_dash(value, digits=1):
                return "—" if value is None else f"{value * 100:.{digits}f}"

            per_game_items = [
                ("mp", f1(p["mp"])), ("pts", f1(p["pts"])), ("reb", f1(p["reb"])), ("ast", f1(p["ast"])),
                ("stl", f1(p["stl"])), ("blk", f1(p["blk"])), ("tov", f1(p["tov"])),
                ("fgPct", pct_or_dash(p["fgPct"])), ("fg3Pct", pct_or_dash(p["fg3Pct"])), ("ftPct", pct_or_dash(p["ftPct"])),
            ]
            advanced_items = [
                ("ts", pct1(p["ts"])), ("efg", pct_or_dash(p["efg"])), ("usg", f1(p["usg"])),
                ("astPct", f1(p["astPct"])), ("trbPct", f1(p["trbPct"])), ("tovPct", f1(p["tovPct"])),
                ("per", f1(p["per"])), ("ws", f1(p["ws"])), ("ws48", f"{p['ws48']:.3f}"),
                ("obpm", f1(p["obpm"])), ("dbpm", f1(p["dbpm"])), ("bpm", f1(p["bpm"])), ("vorp", f1(p["vorp"])),
            ]
            per_game_cells = "\n".join(
                f"            <div><dt>{esc(labels[key])}</dt><dd>{esc(value)}</dd></div>" for key, value in per_game_items
            )
            advanced_cells = "\n".join(
                f"            <div><dt>{esc(labels[key])}</dt><dd>{esc(value)}</dd></div>" for key, value in advanced_items
            )

            body = f"""  <main id="main">
    <div class="shell">
      <header class="page-head player-head">
        <div class="player-head__id">
          <p class="kicker">{esc(kicker)}</p>
          <h1>{heading(p["name"])}</h1>
        </div>
{rank_block}
      </header>

      <div class="player-layout">
        <div>
          <p class="block-title">{esc(L["perGameTitle"])}</p>
          <dl class="facts">
{per_game_cells}
          </dl>
          <p class="block-title" style="margin-top: var(--space-6)">{esc(L["advancedTitle"])}</p>
          <dl class="facts">
{advanced_cells}
          </dl>
        </div>
{breakdown}
      </div>
    </div>
  </main>"""

            self.write(url, self.shell(
                page_url=url, title=p["name"], description=f'{p["name"]}, {p["teamName"]}: 2026-27 stats and MVP score.' if p.get("mvp") else f'{p["name"]}, {p["teamName"]}: 2026-27 per-game stats.',
                active="players", body=body, page_type="article",
                jsonld={
                    "@context": "https://schema.org", "@type": "Person", "name": p["name"],
                    "jobTitle": "Basketball player", "memberOf": {"@type": "SportsTeam", "name": p["teamName"]},
                    "description": f'2026-27 NBA regular-season stats for {p["name"]}.',
                },
            ))

            if p.get("mvp") and p["mvp"]["rank"] == 1:
                pass

    def neighbours(self, p: dict) -> str:
        L = LOCALE["player"]
        rank = p["mvp"]["rank"]
        parts = []
        if rank > 1:
            prev = self.board[rank - 2]
            parts.append(
                f'<a class="neighbour" href="{esc(prev["id"])}.html"><span>{esc(L["prevLabel"])} · #{prev["mvp"]["rank"]}</span><strong>{esc(prev["name"])}</strong></a>'
            )
        if rank < len(self.board):
            nxt = self.board[rank]
            parts.append(
                f'<a class="neighbour" href="{esc(nxt["id"])}.html"><span>{esc(L["nextLabel"])} · #{nxt["mvp"]["rank"]}</span><strong>{esc(nxt["name"])}</strong></a>'
            )
        if not parts:
            return ""
        return '<div class="neighbours">' + "".join(parts) + "</div>"

    def build_404(self):
        L = LOCALE["notFound"]
        base_path = ""
        if self.base_url:
            from urllib.parse import urlparse
            base_path = urlparse(self.base_url).path.rstrip("/")
        body = f"""  <main id="main">
    <div class="shell">
      <header class="page-head">
        <h1>{heading(L["title"])}</h1>
        <p class="lede">{esc(L["body"])}</p>
      </header>
      <div class="hero__actions">
        <a class="button button--primary" href="{base_path}/index.html">{esc(L["home"])}</a>
        <a class="button button--secondary" href="{base_path}/players.html">{esc(L["players"])}</a>
      </div>
    </div>
  </main>"""
        self.write("404.html", self.shell(page_url="404.html", title=L["title"], description=L["body"], active="", body=body, noindex=True))

    def build_assets(self):
        assets = self.out / "assets"
        assets.mkdir(parents=True, exist_ok=True)
        for name in ["tokens.css", "site.css", "main.js", "players.js"]:
            shutil.copy2(SITE / name, assets / name)
        fonts_dst = assets / "fonts"
        fonts_dst.mkdir(exist_ok=True)
        for item in (SITE / "fonts").iterdir():
            shutil.copy2(item, fonts_dst / item.name)
        credits = ROOT / "assets-src" / "CREDITS.md"
        if credits.exists():
            shutil.copy2(credits, assets / "CREDITS.md")
        og = SITE / "og.png"
        if og.exists():
            shutil.copy2(og, assets / "og.png")
        favicon = ROOT / "assets-src" / "favicon.svg"
        if favicon.exists():
            shutil.copy2(favicon, assets / "favicon.svg")

    def build_data(self):
        rows = [{
            "id": p["id"], "name": p["name"], "team": p["team"], "teamName": p["teamName"],
            "pos": p["pos"], "g": p["g"], "mp": round(p["mp"], 1), "pts": round(p["pts"], 1),
            "reb": round(p["reb"], 1), "ast": round(p["ast"], 1), "stl": round(p["stl"], 1),
            "blk": round(p["blk"], 1), "tov": round(p["tov"], 1),
            "fgPct": round(p["fgPct"], 3), "fg3Pct": round(p["fg3Pct"], 3) if p["fg3Pct"] is not None else None,
            "ts": round(p["ts"], 3), "efg": round(p["efg"], 3) if p["efg"] is not None else None,
            "usg": round(p["usg"], 1), "astPct": round(p["astPct"], 1), "trbPct": round(p["trbPct"], 1),
            "tovPct": round(p["tovPct"], 1), "per": round(p["per"], 1), "ws": round(p["ws"], 1),
            "ws48": round(p["ws48"], 3), "obpm": round(p["obpm"], 1), "dbpm": round(p["dbpm"], 1),
            "bpm": round(p["bpm"], 1), "vorp": round(p["vorp"], 1),
            "qualified": p["qualified"],
            "score": round(p["mvp"]["score"], 1) if p.get("mvp") else None,
            "rank": p["mvp"]["rank"] if p.get("mvp") else None,
        } for p in self.players]
        self.write("data/players.json", json.dumps({"meta": {"retrieved": self.date, "season": self.meta["season"], "qualified": self.meta["qualifiedCount"]}, "players": rows}, ensure_ascii=False))

    def build_meta(self):
        lines = ["User-agent: *", "Allow: /", ""]
        if self.base_url:
            lines.append(f"Sitemap: {self.base_url}/sitemap.xml")
        self.write("robots.txt", "\n".join(lines) + "\n")
        if self.base_url:
            urls = ["index.html", "players.html", "method.html"] + [f'players/{p["id"]}.html' for p in self.players]
            entries = "\n".join(f"  <url><loc>{esc(self.base_url + '/' + u)}</loc></url>" for u in urls)
            self.write("sitemap.xml", f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{entries}\n</urlset>\n')

    def build(self):
        if self.out.exists():
            shutil.rmtree(self.out)
        self.out.mkdir(parents=True)
        self.build_home()
        self.build_players_page()
        self.build_method_page()
        self.build_player_pages()
        self.build_404()
        self.build_assets()
        self.build_data()
        self.build_meta()
        print(f"Built home, players, method, {len(self.players)} player pages, {len(self.board)} board entries -> {self.out}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-url", default="")
    ap.add_argument("--out", default=str(ROOT / "public"))
    args = ap.parse_args()
    Site(args.base_url, Path(args.out)).build()


if __name__ == "__main__":
    main()
