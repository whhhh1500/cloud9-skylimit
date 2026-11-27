"""Load Oracle's Elixir match CSVs into the history shape estimate() already uses.

Oracle's Elixir publishes free, daily-updated professional LoL match data
(https://oracleselixir.com/tools/downloads). GRID Open Access is the
hackathon's official live feed, but a key is not always on hand; this adapter
lets a coach point the same estimator at a local OE CSV and get pools,
threats and synergies from real (or fixture) games.

The parser is deliberately tolerant of column-name drift (team vs teamname,
jng vs jungle, player rows vs team rows for bans). It does not download the
annual file itself: OE asks that the file be fetched at most once per day,
so the CLI takes a path you already saved.
"""
from __future__ import annotations

import csv
import io
from collections import defaultdict
from pathlib import Path
from typing import Iterable

from .grid_estimates import _norm_champ, _norm_role


TEAM_KEYS = ("teamname", "team", "team_name", "teamname_oe")
CHAMP_KEYS = ("champion", "championname", "character", "hero")
POS_KEYS = ("position", "role", "pos")
SIDE_KEYS = ("side",)
RESULT_KEYS = ("result", "win", "winner", "won")
GAME_KEYS = ("gameid", "game_id", "gameid_riot", "game")
# "game" is also the series-game number in OE; prefer explicit gameid.
GAMEID_KEYS = ("gameid", "game_id", "gameid_riot")
DATE_KEYS = ("date", "datetime", "starttime")
LEAGUE_KEYS = ("league", "league_name")
SPLIT_KEYS = ("split",)
YEAR_KEYS = ("year",)
PATCH_KEYS = ("patch",)
PLAYER_KEYS = ("player", "playername", "player_name")
GAMENO_KEYS = ("game", "gamenumber", "game_no")
PART_KEYS = ("participantid", "participant_id", "participant")
BAN_KEYS = tuple(f"ban{i}" for i in range(1, 6))


def _lower_map(fieldnames: Iterable[str]) -> dict[str, str]:
    return {((n or "").strip().lower()): n for n in fieldnames if n}


def _get(row: dict, keys: Iterable[str], fmap: dict[str, str], default=""):
    for k in keys:
        src = fmap.get(k)
        if src is not None:
            v = row.get(src)
            if v is not None and str(v).strip() != "":
                return str(v).strip()
    return default


def _is_team_row(position: str, participant: str) -> bool:
    pos = (position or "").strip().lower()
    if pos in {"team", "teams", ""}:
        if pos in {"team", "teams"}:
            return True
        # empty position + participant 100/200 is a team summary row
        try:
            return int(float(participant)) in (100, 200)
        except (TypeError, ValueError):
            return False
    return False


def _as_win(val: str) -> bool | None:
    s = (val or "").strip().lower()
    if s in {"1", "true", "win", "won", "yes", "w"}:
        return True
    if s in {"0", "false", "loss", "lose", "lost", "no", "l"}:
        return False
    return None


def _parse_rows(text: str) -> list[dict]:
    # utf-8-sig strips a BOM if a spreadsheet added one
    sample = text.lstrip("﻿")
    reader = csv.DictReader(io.StringIO(sample))
    if not reader.fieldnames:
        raise ValueError("Oracle's Elixir CSV has no header row")
    fmap = _lower_map(reader.fieldnames)
    if not any(k in fmap for k in GAMEID_KEYS):
        raise ValueError(
            "Oracle's Elixir CSV is missing a gameid column "
            f"(saw: {', '.join(reader.fieldnames[:12])})"
        )
    if not any(k in fmap for k in TEAM_KEYS):
        raise ValueError("Oracle's Elixir CSV is missing a team / teamname column")
    rows = []
    for raw in reader:
        rec = {
            "gameid": _get(raw, GAMEID_KEYS, fmap),
            "team": _get(raw, TEAM_KEYS, fmap),
            "side": (_get(raw, SIDE_KEYS, fmap) or "").lower(),
            "position": _get(raw, POS_KEYS, fmap),
            "player": _get(raw, PLAYER_KEYS, fmap),
            "champion": _get(raw, CHAMP_KEYS, fmap),
            "result": _get(raw, RESULT_KEYS, fmap),
            "participant": _get(raw, PART_KEYS, fmap),
            "date": _get(raw, DATE_KEYS, fmap),
            "league": _get(raw, LEAGUE_KEYS, fmap),
            "split": _get(raw, SPLIT_KEYS, fmap),
            "year": _get(raw, YEAR_KEYS, fmap),
            "patch": _get(raw, PATCH_KEYS, fmap),
            "game_no": _get(raw, GAMENO_KEYS, fmap),
            "bans": [_get(raw, (k,), fmap) for k in BAN_KEYS],
            "completeness": _get(raw, ("datacompleteness","data_completeness","complete"), fmap),
        }
        if rec["gameid"] and rec["team"]:
            rows.append(rec)
    return rows


def date_ok(value: str, since: str | None = None, until: str | None = None) -> bool:
    """Compare ISO-like date prefixes (YYYY-MM-DD...). Empty dates fail a bound."""
    if not since and not until:
        return True
    day = (value or "").strip()[:10]
    if len(day) < 10:
        return False
    if since and day < since.strip()[:10]:
        return False
    if until and day > until.strip()[:10]:
        return False
    return True


def patch_ok(value: str, patch: str | None = None) -> bool:
    """Exact or prefix match ('26.1' keeps 26.1 and 26.14, not 26.2)."""
    if not patch:
        return True
    v = (value or "").strip().lower()
    p = patch.strip().lower().lstrip("v")
    if not v:
        return False
    v = v.lstrip("v")
    return v == p or v.startswith(p + ".")


def load_oe_csv(
    path,
    *,
    team: str | None = None,
    league: str | None = None,
    year: str | None = None,
    split: str | None = None,
    since: str | None = None,
    until: str | None = None,
    patch: str | None = None,
    complete_only: bool = False,
) -> dict:
    """Return a GRID-like {"series":[{"games":[...]}]} blob from an OE CSV."""
    raw = Path(path).read_text(encoding="utf-8-sig")
    return load_oe_text(
        raw,
        team=team,
        league=league,
        year=year,
        split=split,
        since=since,
        until=until,
        patch=patch,
        complete_only=complete_only,
        source=str(path),
    )


def load_oe_text(
    text: str,
    *,
    team: str | None = None,
    league: str | None = None,
    year: str | None = None,
    split: str | None = None,
    since: str | None = None,
    until: str | None = None,
    patch: str | None = None,
    complete_only: bool = False,
    source: str = "memory",
) -> dict:
    rows = _parse_rows(text)
    if complete_only:
        rows = [r for r in rows if (r.get("completeness") or "").strip().lower() in ("", "complete")]
    if league:
        needle = league.strip().lower()
        rows = [r for r in rows if (r["league"] or "").strip().lower() == needle]
    if year:
        needle = str(year).strip()
        rows = [r for r in rows if (r["year"] or "").strip() == needle]
    if split:
        needle = split.strip().lower()
        rows = [r for r in rows if needle in (r["split"] or "").strip().lower()]
    if since or until:
        rows = [r for r in rows if date_ok(r.get("date") or "", since, until)]
    if patch:
        rows = [r for r in rows if patch_ok(r.get("patch") or "", patch)]
    if team:
        needle = team.strip().lower()
        keep = {r["gameid"] for r in rows if (r["team"] or "").strip().lower() == needle}
        rows = [r for r in rows if r["gameid"] in keep]
    games = _rows_to_games(rows)
    return {
        "_note": (
            f"Parsed {len(games)} games from Oracle's Elixir CSV ({source}). "
            "Same estimator as GRID history: comfort / threat / synergy."
        ),
        "source": "oracles-elixir",
        "path": source,
        "series": [{"id": g["id"], "games": [g]} for g in games],
    }


def list_teams(path) -> list[tuple[str, int]]:
    """Return (team, game_count) pairs, most games first."""
    raw = Path(path).read_text(encoding="utf-8-sig")
    rows = _parse_rows(raw)
    games = defaultdict(set)
    for r in rows:
        if r["team"]:
            games[r["team"]].add(r["gameid"])
    return sorted(((t, len(g)) for t, g in games.items()), key=lambda x: (-x[1], x[0]))


def _rows_to_games(rows: list[dict]) -> list[dict]:
    by_game: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        by_game[r["gameid"]].append(r)
    games = []
    for gid, recs in by_game.items():
        sides: dict[str, dict] = {}
        for r in recs:
            side = (r["side"] or "").lower()
            if side not in {"blue", "red"}:
                # derive from participant id when side is missing
                try:
                    pid = int(float(r["participant"]))
                    side = "blue" if pid in (1, 2, 3, 4, 5, 100) else "red" if pid in (6, 7, 8, 9, 10, 200) else ""
                except (TypeError, ValueError):
                    side = ""
            if side not in {"blue", "red"}:
                continue
            slot = sides.setdefault(side, {
                "name": r["team"],
                "side": side,
                "won": False,
                "players": [],
                "bans": [],
                "_seen": set(),
            })
            if r["team"]:
                slot["name"] = r["team"]
            won = _as_win(r["result"])
            if won is not None:
                slot["won"] = won
            bans = [_norm_champ(b) for b in r["bans"] if b]
            if bans and not slot["bans"]:
                slot["bans"] = [b for b in bans if b]
            if _is_team_row(r["position"], r["participant"]):
                continue
            role = _norm_role(r["position"])
            champ = _norm_champ(r["champion"])
            if role and champ and role not in slot["_seen"]:
                slot["players"].append({"role": role, "character": champ})
                slot["_seen"].add(role)
        if len(sides) != 2:
            continue
        # skip games with no player picks (header-only / incomplete)
        if not any(s["players"] for s in sides.values()):
            continue
        meta = recs[0]
        game = {
            "id": gid,
            "date": meta.get("date") or "",
            "league": meta.get("league") or "",
            "patch": meta.get("patch") or "",
            "game_no": meta.get("game_no") or "",
            "teams": [],
        }
        for side in ("blue", "red"):
            s = sides[side]
            s.pop("_seen", None)
            game["teams"].append(s)
        games.append(game)
    # stable: date then game id then series game number
    def sort_key(g):
        return (g.get("date") or "", g.get("game_no") or "", g.get("id") or "")
    games.sort(key=sort_key)
    return games
