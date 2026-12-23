#!/usr/bin/env python3
"""Score every player for the MVP race.

The model is deliberately small and transparent:

    MVP Score = 100 x (0.34*Scoring + 0.20*Creation + 0.16*Defense
                       + 0.10*Rebounding + 0.20*Team success) x Availability

Every component is a percentile rank (0..1) among qualified players, so the
weights read as shares of the vote. Availability is sqrt(games / team games)
so a missed game costs something without erasing a season.

Qualified: at least MIN_GAMES games and MIN_MPG minutes per game.

Reads data/players.json, writes data/model.json and adds an "mvp" object to
each player in data/players.json.
"""
from __future__ import annotations

import bisect
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"

MODEL = {
    "name": "MVP Score",
    "weights": {
        "scoring": 0.34,
        "creation": 0.20,
        "defense": 0.16,
        "rebounding": 0.10,
        "team": 0.20,
    },
    "minGames": 20,
    "minMpg": 20,
    "availabilityExponent": 0.5,
    "scale": 100,
}


def percentile_fn(values: list[float]):
    ordered = sorted(values)

    def pct(value: float) -> float:
        lo = bisect.bisect_left(ordered, value)
        hi = bisect.bisect_right(ordered, value)
        return ((lo + hi) / 2) / len(ordered)

    return pct


def score():
    payload = json.loads((DATA / "players.json").read_text(encoding="utf-8"))
    meta, players = payload["meta"], payload["players"]
    league_ts = meta["leagueTsPct"]

    for p in players:
        p["qualified"] = p["g"] >= MODEL["minGames"] and p["mp"] >= MODEL["minMpg"]
        p["scoringValue"] = p["pts"] * (p["ts"] / league_ts) if p["ts"] else 0.0
        p["stocks"] = p["stl"] + p["blk"]

    qualified = [p for p in players if p["qualified"]]
    pct = {
        "scoring": percentile_fn([p["scoringValue"] for p in qualified]),
        "ast": percentile_fn([p["ast"] for p in qualified]),
        "astTo": percentile_fn([p["astTo"] for p in qualified]),
        "dbpm": percentile_fn([p["dbpm"] for p in qualified]),
        "stocks": percentile_fn([p["stocks"] for p in qualified]),
        "reb": percentile_fn([p["reb"] for p in qualified]),
        "team": percentile_fn([p["teamWinPct"] for p in qualified]),
    }

    rows = []
    for p in qualified:
        scoring = pct["scoring"](p["scoringValue"])
        ast_p, ast_to_p = pct["ast"](p["ast"]), pct["astTo"](p["astTo"])
        creation = 0.7 * ast_p + 0.3 * ast_to_p
        dbpm_p, stocks_p = pct["dbpm"](p["dbpm"]), pct["stocks"](p["stocks"])
        defense = 0.6 * dbpm_p + 0.4 * stocks_p
        rebounding = pct["reb"](p["reb"])
        team = pct["team"](p["teamWinPct"])
        availability = math.sqrt(min(1.0, p["g"] / p["teamGames"])) if p["teamGames"] else 0.0

        parts = {
            "scoring": scoring,
            "creation": creation,
            "defense": defense,
            "rebounding": rebounding,
            "team": team,
        }
        raw_total = sum(MODEL["weights"][k] * v for k, v in parts.items())
        total = MODEL["scale"] * raw_total * availability
        p["mvp"] = {
            "score": round(total, 1),
            "components": {
                "scoring": {"pct": round(scoring, 3), "raw": round(p["scoringValue"], 1), "weight": MODEL["weights"]["scoring"]},
                "creation": {
                    "pct": round(creation, 3),
                    "weight": MODEL["weights"]["creation"],
                    "astPct": round(ast_p, 3),
                    "astToPct": round(ast_to_p, 3),
                    "rawAst": p["ast"],
                    "rawAstTo": p["astTo"],
                },
                "defense": {
                    "pct": round(defense, 3),
                    "weight": MODEL["weights"]["defense"],
                    "dbpmPct": round(dbpm_p, 3),
                    "stocksPct": round(stocks_p, 3),
                    "rawDbpm": p["dbpm"],
                    "rawStocks": round(p["stocks"], 1),
                },
                "rebounding": {"pct": round(rebounding, 3), "raw": p["reb"], "weight": MODEL["weights"]["rebounding"]},
                "team": {"pct": round(team, 3), "raw": p["teamWinPct"], "weight": MODEL["weights"]["team"]},
            },
            "availability": {"factor": round(availability, 3), "games": p["g"], "teamGames": p["teamGames"]},
            "weightedTotal": round(MODEL["scale"] * raw_total, 1),
        }
        rows.append(p)

    rows.sort(key=lambda x: (-x["mvp"]["score"], -x["pts"]))
    for i, p in enumerate(rows, 1):
        p["mvp"]["rank"] = i

    for p in players:
        if not p["qualified"]:
            p["mvp"] = None

    payload["meta"]["qualifiedCount"] = len(rows)
    payload["model"] = MODEL
    (DATA / "players.json").write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    (DATA / "model.json").write_text(json.dumps({"meta": payload["meta"], "model": MODEL}, ensure_ascii=False, indent=1), encoding="utf-8")

    print(f"scored {len(rows)} qualified players out of {len(players)}")
    for p in rows[:15]:
        print(f'{p["mvp"]["rank"]:>2} {p["mvp"]["score"]:>5} {p["name"]:<24} {p["team"]:<4} {p["pts"]:>5} pts {p["reb"]:>4} reb {p["ast"]:>4} ast  TS {p["ts"]:.3f}')


if __name__ == "__main__":
    score()
