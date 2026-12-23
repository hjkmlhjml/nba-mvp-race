#!/usr/bin/env python3
"""Score every player for the MVP race.

The model is small and transparent, and it is built from the advanced
box-score line:

    MVP Score = 100 x (0.30*Scoring + 0.16*Creation + 0.16*Defense
                       + 0.08*Rebounding + 0.20*Impact + 0.10*Team success)
                x sqrt(Games / Team games)

Every component is a percentile rank (0..1) among qualified players:

    Scoring    = percentile of PTS x (TS% / league TS%)
    Creation   = 0.6 x percentile(AST%) + 0.4 x percentile(AST / TOV)
    Defense    = 0.5 x percentile(DBPM) + 0.3 x percentile(STL%) + 0.2 x percentile(BLK%)
    Rebounding = percentile(TRB%)
    Impact     = 0.4 x percentile(BPM) + 0.3 x percentile(WS/48) + 0.3 x percentile(PER)
    Team       = percentile(team win percentage)
    Availability = sqrt(games / team games), multiplied onto the total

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
        "scoring": 0.30,
        "creation": 0.16,
        "defense": 0.16,
        "rebounding": 0.08,
        "impact": 0.20,
        "team": 0.10,
    },
    "minGames": 20,
    "minMpg": 20,
    "availabilityExponent": 0.5,
    "scale": 100,
    "inputs": {
        "scoring": ["PTS", "TS%"],
        "creation": ["AST%", "AST/TOV"],
        "defense": ["DBPM", "STL%", "BLK%"],
        "rebounding": ["TRB%"],
        "impact": ["BPM", "WS/48", "PER"],
        "team": ["team win%"],
        "availability": ["games", "team games"],
    },
}


def percentile_fn(values: list[float]):
    ordered = sorted(values)

    def pct(value: float) -> float:
        lo = bisect.bisect_left(ordered, value)
        hi = bisect.bisect_right(ordered, value)
        return ((lo + hi) / 2) / len(ordered)

    return pct


def blend(*parts: tuple[float, float]) -> float:
    return sum(weight * value for weight, value in parts)


def score():
    payload = json.loads((DATA / "players.json").read_text(encoding="utf-8"))
    meta, players = payload["meta"], payload["players"]
    league_ts = meta["leagueTsPct"]

    for p in players:
        p["qualified"] = p["g"] >= MODEL["minGames"] and p["mp"] >= MODEL["minMpg"]
        p["scoringValue"] = p["pts"] * (p["ts"] / league_ts) if p["ts"] else 0.0

    qualified = [p for p in players if p["qualified"]]
    pct = {
        "scoring": percentile_fn([p["scoringValue"] for p in qualified]),
        "astPct": percentile_fn([p["astPct"] for p in qualified]),
        "astTo": percentile_fn([p["astTo"] for p in qualified]),
        "dbpm": percentile_fn([p["dbpm"] for p in qualified]),
        "stlPct": percentile_fn([p["stlPct"] for p in qualified]),
        "blkPct": percentile_fn([p["blkPct"] for p in qualified]),
        "trbPct": percentile_fn([p["trbPct"] for p in qualified]),
        "bpm": percentile_fn([p["bpm"] for p in qualified]),
        "ws48": percentile_fn([p["ws48"] for p in qualified]),
        "per": percentile_fn([p["per"] for p in qualified]),
        "team": percentile_fn([p["teamWinPct"] for p in qualified]),
    }

    rows = []
    for p in qualified:
        scoring = pct["scoring"](p["scoringValue"])

        ast_pct_p, ast_to_p = pct["astPct"](p["astPct"]), pct["astTo"](p["astTo"])
        creation = blend((0.6, ast_pct_p), (0.4, ast_to_p))

        dbpm_p = pct["dbpm"](p["dbpm"])
        stl_pct_p, blk_pct_p = pct["stlPct"](p["stlPct"]), pct["blkPct"](p["blkPct"])
        defense = blend((0.5, dbpm_p), (0.3, stl_pct_p), (0.2, blk_pct_p))

        rebounding = pct["trbPct"](p["trbPct"])

        bpm_p, ws48_p, per_p = pct["bpm"](p["bpm"]), pct["ws48"](p["ws48"]), pct["per"](p["per"])
        impact = blend((0.4, bpm_p), (0.3, ws48_p), (0.3, per_p))

        team = pct["team"](p["teamWinPct"])
        availability = math.sqrt(min(1.0, p["g"] / p["teamGames"])) if p["teamGames"] else 0.0

        parts = {
            "scoring": scoring,
            "creation": creation,
            "defense": defense,
            "rebounding": rebounding,
            "impact": impact,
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
                    "astPctPctile": round(ast_pct_p, 3),
                    "astToPctile": round(ast_to_p, 3),
                    "rawAstPct": p["astPct"],
                    "rawAstTo": p["astTo"],
                },
                "defense": {
                    "pct": round(defense, 3),
                    "weight": MODEL["weights"]["defense"],
                    "dbpmPctile": round(dbpm_p, 3),
                    "stlPctPctile": round(stl_pct_p, 3),
                    "blkPctPctile": round(blk_pct_p, 3),
                    "rawDbpm": p["dbpm"],
                    "rawStlPct": p["stlPct"],
                    "rawBlkPct": p["blkPct"],
                },
                "rebounding": {"pct": round(rebounding, 3), "raw": p["trbPct"], "weight": MODEL["weights"]["rebounding"]},
                "impact": {
                    "pct": round(impact, 3),
                    "weight": MODEL["weights"]["impact"],
                    "bpmPctile": round(bpm_p, 3),
                    "ws48Pctile": round(ws48_p, 3),
                    "perPctile": round(per_p, 3),
                    "rawBpm": p["bpm"],
                    "rawWs48": p["ws48"],
                    "rawPer": p["per"],
                },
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
        print(f'#{p["mvp"]["rank"]:>2} {p["mvp"]["score"]:>5} {p["name"]:<24} {p["team"]:<4} {p["pts"]:>5} pts  TS {p["ts"]:.3f}  BPM {p["bpm"]:>5}  PER {p["per"]:>5}  WS/48 {p["ws48"]:.3f}')


if __name__ == "__main__":
    score()
