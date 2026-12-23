#!/usr/bin/env python3
"""Fetch and parse 2026-27 NBA player stats from Basketball-Reference.

Outputs:
  data/players.json    every player with per-game + advanced stats, team record, age, position
  data/standings.json  team records
  data/meta.json       season, source, retrieval date, league averages

Usage:
  python3 scripts/fetch_data.py            # download fresh pages into data/raw, then parse
  python3 scripts/fetch_data.py --offline  # parse the HTML already in data/raw
"""
from __future__ import annotations

import argparse
import html
import json
import re
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
DATA = ROOT / "data"
SEASON = "2026-27"
SEASON_YEAR = 2027
BASE = f"https://www.basketball-reference.com/leagues/NBA_{SEASON_YEAR}"
PAGES = {
    "per_game": f"{BASE}_per_game.html",
    "advanced": f"{BASE}_advanced.html",
    "standings": f"{BASE}_standings.html",
}
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"


def download():
    RAW.mkdir(parents=True, exist_ok=True)
    for key, url in PAGES.items():
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=60) as resp:
            (RAW / f"{key}.html").write_bytes(resp.read())
        print("downloaded", url)


def table_rows(page_html: str, table_id: str, keep_links: bool = False) -> list[dict]:
    m = re.search(r'<table[^>]*id="%s"[^>]*>(.*?)</table>' % re.escape(table_id), page_html, flags=re.S)
    if not m:
        return []
    rows = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", m.group(1), flags=re.S):
        cells: dict[str, str] = {}
        for cm in re.finditer(r'<(th|td)[^>]*data-stat="([^"]+)"[^>]*>(.*?)</\1>', tr, flags=re.S):
            cells[cm.group(2)] = html.unescape(re.sub(r"<[^>]+>", "", cm.group(3))).strip()
        idm = re.search(r'data-append-csv="([^"]+)"', tr)
        if idm:
            cells["_id"] = idm.group(1)
        if keep_links:
            lm = re.search(r'href="/teams/([A-Z]{3})/%d\.html"' % SEASON_YEAR, tr)
            if lm:
                cells["_abbr"] = lm.group(1)
        if cells:
            rows.append(cells)
    return rows


def num(value: str) -> float:
    if value in ("", None):
        return 0.0
    try:
        return float(value)
    except ValueError:
        return 0.0


def num_or_none(value: str):
    if value in ("", None):
        return None
    try:
        return float(value)
    except ValueError:
        return None


def parse():
    per_html = (RAW / "per_game.html").read_text(encoding="utf-8", errors="ignore")
    adv_html = (RAW / "advanced.html").read_text(encoding="utf-8", errors="ignore")
    st_html = (RAW / "standings.html").read_text(encoding="utf-8", errors="ignore")

    per = [r for r in table_rows(per_html, "per_game_stats")
           if r.get("name_display") not in ("Player", "League Average") and r.get("games", "").isdigit()]
    adv = [r for r in table_rows(adv_html, "advanced")
           if r.get("name_display") not in ("Player", "League Average") and r.get("games", "").isdigit()]
    stand = [r for r in table_rows(st_html, "confs_standings_E", True) + table_rows(st_html, "confs_standings_W", True)
             if r.get("wins", "").isdigit()]

    teams = {}
    for r in stand:
        abbr = r.get("_abbr")
        if not abbr:
            continue
        w, l = int(r["wins"]), int(r["losses"])
        name = re.sub(r"\s*\(\d+\)\s*$", "", r.get("team_name", abbr)).strip()
        teams[abbr] = {
            "abbr": abbr,
            "name": name,
            "wins": w,
            "losses": l,
            "games": w + l,
            "win_pct": round(w / (w + l), 3),
            "pts_per_g": num_or_none(r.get("pts_per_g", "")),
            "opp_pts_per_g": num_or_none(r.get("opp_pts_per_g", "")),
            "srs": num_or_none(r.get("srs", "")),
        }

    # A traded player appears once per team plus a "2TM" combined row. Keep the
    # combined row for the stat line and the last listed team for the team record.
    per_best: dict[str, dict] = {}
    per_last: dict[str, dict] = {}
    for r in per:
        pid = r["_id"]
        if pid not in per_best or r["team_name_abbr"] == "2TM":
            per_best[pid] = r
        if r["team_name_abbr"] != "2TM":
            per_last[pid] = r
    adv_best: dict[str, dict] = {}
    for r in adv:
        pid = r["_id"]
        if pid not in adv_best or r["team_name_abbr"] == "2TM":
            adv_best[pid] = r

    league_avg_row = next((r for r in table_rows(adv_html, "advanced") if r.get("name_display") == "League Average"), {})

    players = []
    for pid, r in per_best.items():
        a = adv_best.get(pid)
        if not a:
            continue
        multi = r["team_name_abbr"] == "2TM"
        listed_teams = [x["team_name_abbr"] for x in per if x["_id"] == pid and x["team_name_abbr"] != "2TM"]
        team = per_last.get(pid, r)["team_name_abbr"] if multi else r["team_name_abbr"]
        t = teams.get(team, {})
        ast = num(r["ast_per_g"])
        tov = num(r["tov_per_g"])
        players.append({
            "id": pid,
            "name": r["name_display"],
            "team": team,
            "teamName": t.get("name", team),
            "teams": listed_teams if multi else [team],
            "multiTeam": multi,
            "pos": r.get("pos", ""),
            "age": int(num(r.get("age", ""))),
            "g": int(r["games"]),
            "gs": int(num(r.get("games_started", ""))),
            "mp": num(r["mp_per_g"]),
            "fg": num(r["fg_per_g"]),
            "fga": num(r["fga_per_g"]),
            "fgPct": num(r["fg_pct"]),
            "fg3": num(r["fg3_per_g"]),
            "fg3a": num(r["fg3a_per_g"]),
            "fg3Pct": num_or_none(r.get("fg3_pct", "")),
            "ft": num(r["ft_per_g"]),
            "fta": num(r["fta_per_g"]),
            "ftPct": num_or_none(r.get("ft_pct", "")),
            "efg": num_or_none(r.get("efg_pct", "")),
            "orb": num(r["orb_per_g"]),
            "drb": num(r["drb_per_g"]),
            "reb": num(r["trb_per_g"]),
            "ast": ast,
            "stl": num(r["stl_per_g"]),
            "blk": num(r["blk_per_g"]),
            "tov": tov,
            "pf": num(r["pf_per_g"]),
            "pts": num(r["pts_per_g"]),
            "astTo": round(ast / tov, 2) if tov > 0 else 0.0,
            "per": num_or_none(a.get("per", "")),
            "ts": num(a["ts_pct"]),
            "usg": num(a["usg_pct"]),
            "astPct": num(a["ast_pct"]),
            "trbPct": num(a["trb_pct"]),
            "stlPct": num(a["stl_pct"]),
            "blkPct": num(a["blk_pct"]),
            "tovPct": num(a["tov_pct"]),
            "ws": num(a["ws"]),
            "ws48": num(a["ws_per_48"]),
            "obpm": num(a["obpm"]),
            "dbpm": num(a["dbpm"]),
            "bpm": num(a["bpm"]),
            "vorp": num(a["vorp"]),
            "teamW": t.get("wins"),
            "teamL": t.get("losses"),
            "teamGames": t.get("games"),
            "teamWinPct": t.get("win_pct"),
        })

    players.sort(key=lambda p: (-p["pts"], p["name"]))
    meta = {
        "season": SEASON,
        "seasonType": "Regular season",
        "source": "Basketball-Reference",
        "sourceUrls": PAGES,
        "retrieved": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        "leagueTsPct": num(league_avg_row.get("ts_pct", "")) or 0.574,
        "leagueUsgPct": num(league_avg_row.get("usg_pct", "")) or 19.9,
        "leagueAstPct": num(league_avg_row.get("ast_pct", "")) or 16.7,
        "playerCount": len(players),
        "teamCount": len(teams),
    }

    DATA.mkdir(parents=True, exist_ok=True)
    (DATA / "players.json").write_text(json.dumps({"meta": meta, "players": players}, ensure_ascii=False, indent=1), encoding="utf-8")
    (DATA / "standings.json").write_text(json.dumps(sorted(teams.values(), key=lambda t: -t["win_pct"]), ensure_ascii=False, indent=1), encoding="utf-8")
    (DATA / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"parsed {len(players)} players, {len(teams)} teams, league TS% {meta['leagueTsPct']:.3f}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true", help="use the cached HTML in data/raw")
    args = ap.parse_args()
    if not args.offline:
        download()
    parse()
