"""Load Leaguepedia (lol.fandom.com) Cargo scoreboards into the history shape estimate() uses.

Oracle's Elixir CSVs are the usual public bulk source, but the annual file lives on
Google Drive, is updated once per day, and Drive often refuses cloud IPs with a
quota page. Leaguepedia's Cargo export is a second public path: one team at a time,
no 80 MB download, no API key. Attribute any use to League of Legends Esports Wiki
(https://lol.fandom.com/) and Riot's terms for game statistics.

This module talks to Special:CargoExport only. It does not scrape article HTML.
"""
from __future__ import annotations

import json
import time
import urllib.parse
import urllib.request
from collections import defaultdict
from typing import Iterable

from .grid_estimates import _norm_champ, _norm_role
from .oracles import date_ok, patch_ok

CARGO_URL = "https://lol.fandom.com/wiki/Special:CargoExport"
USER_AGENT = (
    "FearlessLedger/0.1 (Cloud9 x JetBrains Sky's The Limit; "
    "https://github.com/whhhh1500/cloud9-skylimit)"
)
PAGE_SIZE = 500


def _esc(value: str) -> str:
    return (value or "").replace('"', '""')


def _get(params: dict, *, pause: float = 0.6) -> list[dict]:
    """Page through CargoExport. Raises on a non-list / HTML error body."""
    rows: list[dict] = []
    offset = 0
    while True:
        q = dict(params)
        q["format"] = "json"
        q["limit"] = str(PAGE_SIZE)
        q["offset"] = str(offset)
        url = CARGO_URL + "?" + urllib.parse.urlencode(q, safe='()=,"')
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=60) as resp:
            raw = resp.read()
        text = raw.decode("utf-8", "replace")
        if not text.lstrip().startswith(("[", "{")):
            raise RuntimeError("Leaguepedia Cargo returned a non-JSON body: " + text[:240])
        data = json.loads(text)
        if isinstance(data, dict):
            raise RuntimeError("Leaguepedia Cargo error: " + str(data))
        if not isinstance(data, list):
            raise RuntimeError("Unexpected Cargo payload type " + str(type(data)))
        rows.extend(data)
        if len(data) < PAGE_SIZE:
            break
        offset += PAGE_SIZE
        time.sleep(pause)
    return rows


def _cell(row: dict, *keys: str, default=""):
    for k in keys:
        if k in row and row[k] is not None and str(row[k]).strip() != "":
            return row[k]
        alt = k.replace("_", " ")
        if alt in row and row[alt] is not None and str(row[alt]).strip() != "":
            return row[alt]
    return default


def _as_list(val) -> list[str]:
    if val is None or val == "":
        return []
    if isinstance(val, list):
        return [str(x).strip() for x in val if str(x).strip()]
    return [p.strip() for p in str(val).replace(";", ",").split(",") if p.strip()]


def _side_name(val) -> str:
    s = str(val).strip().lower()
    if s in {"1", "blue", "team1"}:
        return "blue"
    if s in {"2", "red", "team2"}:
        return "red"
    return ""


def _where(team: str, since=None, until=None, tournament=None) -> str:
    clause = '(SG.Team1="' + _esc(team) + '" OR SG.Team2="' + _esc(team) + '")'
    if since:
        clause += ' AND SG.DateTime_UTC>="' + _esc(since.strip()) + '"'
    if until:
        day = until.strip()
        if len(day) == 10:
            clause += ' AND SG.DateTime_UTC<="' + _esc(day) + ' 23:59:59"'
        else:
            clause += ' AND SG.DateTime_UTC<="' + _esc(day) + '"'
    if tournament:
        clause += ' AND SG.Tournament LIKE "%' + _esc(tournament) + '%"'
    return clause


def fetch_scoreboard_rows(
    team: str,
    *,
    since: str | None = None,
    until: str | None = None,
    tournament: str | None = None,
    patch: str | None = None,
) -> list[dict]:
    """Live Cargo pull: one row per player, both teams, for games involving *team*."""
    fields = ",".join([
        "SP.GameId", "SP.Team", "SP.Name", "SP.Role", "SP.Champion", "SP.Side",
        "SG.DateTime_UTC", "SG.Tournament", "SG.Team1", "SG.Team2", "SG.Winner",
        "SG.Team1Bans", "SG.Team2Bans", "SG.Patch", "SG.N_GameInMatch", "SG.OverviewPage",
    ])
    rows = _get({
        "tables": "ScoreboardPlayers=SP,ScoreboardGames=SG",
        "join on": "SP.GameId=SG.GameId",
        "fields": fields,
        "where": _where(team, since, until, tournament),
        "order by": "SG.DateTime_UTC,SP.GameId,SP.Side,SP.Role",
    })
    if patch:
        rows = [r for r in rows if patch_ok(str(_cell(r, "Patch", "patch")), patch)]
    if since or until:
        rows = [r for r in rows if date_ok(str(_cell(r, "DateTime_UTC", "DateTime UTC")), since, until)]
    return rows


def load_wiki_rows(rows: Iterable[dict], *, source: str = "leaguepedia") -> dict:
    """Turn Cargo player+game rows into the GRID-like history blob."""
    by_game: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        gid = str(_cell(r, "GameId"))
        if gid:
            by_game[gid].append(r)
    games = []
    for gid, recs in by_game.items():
        meta = recs[0]
        team1 = str(_cell(meta, "Team1"))
        team2 = str(_cell(meta, "Team2"))
        try:
            winner = int(float(_cell(meta, "Winner") or 0))
        except (TypeError, ValueError):
            winner = 0
        bans = {
            "blue": [_norm_champ(b) for b in _as_list(_cell(meta, "Team1Bans")) if _norm_champ(b)],
            "red": [_norm_champ(b) for b in _as_list(_cell(meta, "Team2Bans")) if _norm_champ(b)],
        }
        sides: dict[str, dict] = {}
        for r in recs:
            side = _side_name(_cell(r, "Side"))
            if side not in {"blue", "red"}:
                continue
            name = str(_cell(r, "Team")) or (team1 if side == "blue" else team2)
            slot = sides.setdefault(side, {
                "name": name,
                "side": side,
                "won": (winner == 1 and side == "blue") or (winner == 2 and side == "red"),
                "players": [],
                "bans": bans.get(side) or [],
                "_seen": set(),
            })
            if name:
                slot["name"] = name
            role = _norm_role(str(_cell(r, "Role")))
            champ = _norm_champ(str(_cell(r, "Champion")))
            if role and champ and role not in slot["_seen"]:
                slot["players"].append({"role": role, "character": champ})
                slot["_seen"].add(role)
        if len(sides) != 2 or not any(s["players"] for s in sides.values()):
            continue
        game = {
            "id": gid,
            "date": str(_cell(meta, "DateTime_UTC", "DateTime UTC") or ""),
            "league": str(_cell(meta, "Tournament") or ""),
            "patch": str(_cell(meta, "Patch") or ""),
            "game_no": str(_cell(meta, "N_GameInMatch", "N GameInMatch") or ""),
            "teams": [],
        }
        for side in ("blue", "red"):
            s = sides[side]
            s.pop("_seen", None)
            game["teams"].append(s)
        games.append(game)
    games.sort(key=lambda g: (g.get("date") or "", g.get("game_no") or "", g.get("id") or ""))
    return {
        "_note": (
            "Parsed " + str(len(games)) + " games from Leaguepedia Cargo (" + source + "). "
            "Same estimator as GRID / Oracle's Elixir: comfort / threat / synergy."
        ),
        "source": "leaguepedia",
        "path": source,
        "series": [{"id": g["id"], "games": [g]} for g in games],
    }


def load_wiki_team(
    team: str,
    *,
    since: str | None = None,
    until: str | None = None,
    tournament: str | None = None,
    patch: str | None = None,
) -> dict:
    rows = fetch_scoreboard_rows(
        team, since=since, until=until, tournament=tournament, patch=patch,
    )
    blob = load_wiki_rows(rows, source="leaguepedia:" + team)
    blob["team"] = team
    return blob


def list_tournaments(team: str, *, since: str | None = None, until: str | None = None) -> list[tuple[str, int]]:
    """Return (tournament, game_count) pairs for *team*, most games first."""
    rows = _get({
        "tables": "ScoreboardGames=SG",
        "fields": "SG.GameId,SG.Tournament,SG.DateTime_UTC",
        "where": _where(team, since, until, None),
        "order by": "SG.DateTime_UTC",
    })
    if since or until:
        rows = [r for r in rows if date_ok(str(_cell(r, "DateTime_UTC", "DateTime UTC")), since, until)]
    counts: dict[str, set] = defaultdict(set)
    for r in rows:
        counts[str(_cell(r, "Tournament") or "(unknown)")].add(str(_cell(r, "GameId")))
    return sorted(((t, len(g)) for t, g in counts.items()), key=lambda x: (-x[1], x[0]))
