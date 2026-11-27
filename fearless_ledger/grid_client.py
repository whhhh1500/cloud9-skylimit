"""Optional GRID Open Access client (Cloud9 x JetBrains hackathon).

Set GRID_API_KEY, then call fetch_team_history(team_name) to pull finished
series into the schema expected by grid_estimates.estimate().

Endpoints (Open Access):
  Central Data  https://api-op.grid.gg/central-data/graphql
  Series State  https://api-op.grid.gg/live-data-feed/series-state/graphql
LoL title id is "3".

Docs:
https://grid.helpjuice.com/en_US/cloud9-x-jetbrains-hackathon/hackathon-data-quickstart
https://grid.helpjuice.com/en_US/cloud9-x-jetbrains-hackathon/what-is-the-series-state-api
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request

CENTRAL = "https://api-op.grid.gg/central-data/graphql"
STATE = "https://api-op.grid.gg/live-data-feed/series-state/graphql"
LOL_TITLE = "3"


def _key():
    key = os.environ.get("GRID_API_KEY") or os.environ.get("GRID_TOKEN")
    if not key:
        raise RuntimeError(
            "GRID_API_KEY is not set. After you get a hackathon Open Access key "
            "from GRID, export it (or put it in ~/.secrets/grid.env) and rerun "
            "python -m fearless_ledger.estimate --from-grid 'Team Name'."
        )
    return key.strip()


def graphql(url: str, query: str, variables=None, timeout=30):
    payload = json.dumps({"query": query, "variables": variables or {}}).encode()
    req = urllib.request.Request(
        url,
        data=payload,
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json",
            "x-api-key": _key(),
            "Authorization": "Bearer " + _key(),
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"GRID HTTP {e.code}: {e.read()[:300]!r}") from e
    if body.get("errors"):
        raise RuntimeError("GRID GraphQL errors: " + json.dumps(body["errors"])[:500])
    return body.get("data")


def list_recent_series(team: str | None = None, first: int = 25):
    """Return recent LoL series nodes from Central Data."""
    data = graphql(CENTRAL, """
      query AllSeries($first: Int!) {
        allSeries(
          filter: { titleId: { equals: "%s" } }
          orderBy: StartTimeScheduled
          first: $first
        ) {
          edges { node { id startTimeScheduled teams { baseInfo { id name } } } }
          pageInfo { endCursor hasNextPage }
        }
      }
    """.replace("%s", LOL_TITLE), {"first": first})
    edges = (((data or {}).get("allSeries") or {}).get("edges")) or []
    nodes = [e.get("node") or {} for e in edges]
    if not team:
        return nodes
    needle = team.strip().lower()
    out = []
    for n in nodes:
        names = [str((t.get("baseInfo") or {}).get("name") or t.get("name") or "")
                 for t in (n.get("teams") or [])]
        if any(needle == x.strip().lower() or needle in x.strip().lower() for x in names):
            out.append(n)
    return out


def series_state(series_id: str):
    """End-of-series state for one series id (hackathon data is finished series)."""
    data = graphql(STATE, """
      query SeriesState($id: String!) {
        seriesState(id: $id) {
          id
          teams { id name }
        }
      }
    """, {"id": str(series_id)})
    return (data or {}).get("seriesState")


def fetch_team_history(team: str, first: int = 25) -> dict:
    """Best-effort history pull. The exact Series State field set varies by
    GRID schema version; this returns whatever the API gives, wrapped so
    estimate() can be pointed at a locally saved, trimmed dump instead if
    the live shape needs a one-line adapter."""
    series = list_recent_series(team, first=first)
    return {"team": team, "series": series, "source": "grid-central"}
