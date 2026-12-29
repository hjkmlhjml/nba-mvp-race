# NBA MVP Race Tracker

A statical site that shows every NBA player's stats from this season (2026-27) and ranks the qualified field in an MVP race. Data: Basketball-Reference (through December 23, 2026).

## Run it

```bash
python3 scripts/fetch_data.py --offline   # parse data/raw/*.html -> data/players.json (drop --offline to download fresh pages)
python3 scripts/score.py                  # add the MVP score, components, ranks to data/players.json
python3 generate_og.py                    # optional: regenerate site/og.png
python3 build.py                          # -> public/
python3 -m http.server 8766 --directory public
```

`python3 build.py --base-url https://<owner>.github.io/<repo>` adds canonical URLs, `og:url`, `og:image` and `sitemap.xml` for a deploy.

## The formula

```
MVP score = 100 x (0.30*Scoring + 0.16*Creation + 0.16*Defense + 0.08*Rebounding + 0.20*Impact + 0.10*Team success) x sqrt(Games / Team games)
```

Every input is a percentile rank (0..1) among qualified players (at least 20 games and 20 minutes per game: 195 of 501 players qualify). The model is built from advanced stats:

- **Scoring**: percentile of `PTS x (TS% / league TS%)`, league TS% = .574.
- **Creation**: 0.6 x percentile(AST%) + 0.4 x percentile(AST/TOV).
- **Defense**: 0.5 x percentile(DBPM) + 0.3 x percentile(STL%) + 0.2 x percentile(BLK%).
- **Rebounding**: percentile(TRB%).
- **Impact**: 0.4 x percentile(BPM) + 0.3 x percentile(WS/48) + 0.3 x percentile(PER).
- **Team success**: percentile(team win percentage).
- **Availability**: square root of games played divided by team games, multiplied onto the weighted total.

The landing page, method page, and each qualified player's page show the full breakdown (raw input, percentile, weight, points earned). Non-qualified players keep their stat pages with the reason they miss the board. The scoring constants live in `scripts/score.py` (`MODEL`) and are written to `data/model.json`.

## Layout

```
data/raw/            downloaded Basketball-Reference pages (per_game, advanced, standings)
data/players.json    parsed stats + MVP scores + component breakdowns (501 players)
scripts/fetch_data.py  download + parse
scripts/score.py       percentile model -> score, rank, breakdown
build.py               static generator: home, players explorer, method, 501 player pages, 404, sitemap, data/players.json
generate_og.py         OG card (Pillow, same fonts/colors)
site/                  tokens.css, site.css, main.js, players.js, locale/en_us.json, fonts/, og.png
assets-src/            CREDITS.md, favicon.svg, source TTFs for the OG card
tests/check_site.py    links, data integrity, contrast, banned-pattern scan
tests/browser-qa.mjs   puppeteer-core + axe-core browser checks
tests/shots.mjs        viewport screenshots for visual review
public/                build output
```

## Pages

- `/` hero, merged top-10 leaderboard (gap-to-leader dots plus W-L, PTS, REB, AST, TS%, BPM, WS/48 and MVP in one row), formula summary, source note.
- `/players.html` all 501 players: search (accent-insensitive), team and position filters, qualified-only toggle, sortable columns, 50 per page. Columns cover per-game stats and the full advanced line (FG%, 3P%, TS%, eFG%, USG%, AST%, TRB%, TOV%, PER, WS, WS/48, OBPM, DBPM, BPM, VORP) plus the MVP score. Skeleton loading, empty, error + retry states.
- `/method.html` formula, each input, availability, eligibility, limitations, worked example for the current leader.
- `/players/<id>.html` per-game and advanced stat grids, MVP score and rank, component breakdown table with percentile bars, neighbours on the board. Unqualified players get their stats plus the reason they are off the board.
- The top-10 leaderboard on `/` plots each gap to the leader (0 at the left edge, ticks at 0-12) beside the stat columns; dots are aria-hidden and the gap is also printed as text.
- `/404.html` noindex.

## Checks

```bash
python3 tests/check_site.py
cd tests && npm install puppeteer-core axe-core
BASE=http://localhost:8766 CHROME_PATH=/path/to/chrome node browser-qa.mjs
```

Last run: static checks pass (7,586 local links across 505 pages, 501 players / 195 qualified with consistent ranks and scores, 19 contrast pairs in both themes, banned-pattern scan clean): browser QA 52/52 with zero serious or critical axe violations across home light/dark, players, player, method and mobile.

## Updating the snapshot

Re-run `fetch_data.py` (online), then `score.py`, then `build.py`. The copy that mentions specifics (e.g. the Anthony Edwards example on the method page) may need a light edit if the data changes materially.
