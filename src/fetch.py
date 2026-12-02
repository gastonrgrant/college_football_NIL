"""Public ESPN college-football results. No API key."""

from __future__ import annotations

import json
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path

USER_AGENT = "Mozilla/5.0 (compatible; nil-sor/1.0; research chart)"
CACHE = Path(__file__).resolve().parents[1] / "data" / "cache"


def _get_json(url: str) -> dict:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.loads(response.read().decode())


def _walk_conferences(
    nodes: list[dict],
    conference_name: str | None = None,
    conference_abbrev: str | None = None,
) -> list[dict]:
    teams = []
    for node in nodes:
        name = conference_name or node.get("name") or ""
        abbrev = (conference_abbrev or node.get("abbreviation") or "").lower()
        for entry in (node.get("standings") or {}).get("entries") or []:
            team = entry["team"]
            logos = team.get("logos") or []
            team_id = str(team["id"])
            teams.append(
                {
                    "espn_id": team_id,
                    "name": team.get("shortDisplayName") or team.get("displayName"),
                    "display_name": team.get("displayName"),
                    "location": team.get("location") or "",
                    "nickname": team.get("nickname") or "",
                    "conference": name,
                    "conference_abbrev": abbrev,
                    "logo": (
                        logos[0]["href"]
                        if logos
                        else f"https://a.espncdn.com/i/teamlogos/ncaa/500/{team_id}.png"
                    ),
                }
            )
        children = node.get("children") or []
        if children:
            teams.extend(_walk_conferences(children, name, abbrev))
    return teams


def fetch_fbs_teams(year: int, refresh: bool = False) -> list[dict]:
    CACHE.mkdir(parents=True, exist_ok=True)
    path = CACHE / f"fbs_{year}.json"
    if path.exists() and not refresh:
        return json.loads(path.read_text())
    url = (
        "https://site.api.espn.com/apis/v2/sports/football/college-football/"
        f"standings?season={year}"
    )
    payload = _get_json(url)
    teams = _walk_conferences(payload.get("children") or [])
    path.write_text(json.dumps(teams))
    return teams


def _completed(competition: dict) -> bool:
    status = (competition.get("status") or {}).get("type") or {}
    return bool(status.get("completed"))


def _season_window(year: int) -> tuple[date, date]:
    # Bowls run into January of the following calendar year. The scoreboard's
    # year= parameter ignores the season and returns the current year, so
    # games are pulled by calendar date instead.
    end = date(year + 1, 1, 21)
    today = date.today()
    if end > today:
        end = today
    return date(year, 8, 20), end


def _days(start: date, end: date) -> list[date]:
    days = []
    cursor = start
    while cursor <= end:
        days.append(cursor)
        cursor += timedelta(days=1)
    return days


def _games_on(day: date) -> list[dict]:
    url = (
        "https://site.api.espn.com/apis/site/v2/sports/football/college-football/"
        f"scoreboard?dates={day:%Y%m%d}&groups=80&limit=400"
    )
    try:
        payload = _get_json(url)
    except Exception:
        return []
    games = []
    for event in payload.get("events") or []:
        competitions = event.get("competitions") or []
        if not competitions or not _completed(competitions[0]):
            continue
        competition = competitions[0]
        competitors = competition.get("competitors") or []
        if len(competitors) != 2:
            continue
        by_side = {competitor.get("homeAway"): competitor for competitor in competitors}
        if "home" not in by_side or "away" not in by_side:
            continue
        try:
            home_score = int(by_side["home"].get("score"))
            away_score = int(by_side["away"].get("score"))
        except (TypeError, ValueError):
            continue
        played = date.fromisoformat(str(event.get("date", ""))[:10]) if event.get("date") else day
        postseason = played.month == 1 or (played.month == 12 and played.day >= 13)
        games.append(
            {
                "id": str(event.get("id")),
                "season": played.year if played.month >= 6 else played.year - 1,
                "week": played.toordinal(),
                "season_type": "postseason" if postseason else "regular",
                "neutral": bool(competition.get("neutralSite")),
                "home_id": str(by_side["home"]["team"]["id"]),
                "away_id": str(by_side["away"]["team"]["id"]),
                "home_score": home_score,
                "away_score": away_score,
            }
        )
    return games


def _predictive(item: dict, name: str):
    for block in item.get("predictives") or []:
        if block.get("name") == name:
            return block.get("value")
    return None


def fetch_power_index(year: int) -> list[dict]:
    """ESPN's published strength of record.

    accomplishment is the chance, 0 to 100, that an average top-25 team would
    have this record or better. It is capped at 100, so most of the league
    ties. adjwins is ESPN's schedule-adjusted win total and still separates
    those teams. Higher adjusted wins is a better résumé.
    """
    items = []
    page = 1
    total = None
    while page <= 20:
        url = (
            "https://sports.core.api.espn.com/v2/sports/football/leagues/"
            f"college-football/seasons/{year}/powerindex?limit=200&page={page}"
        )
        payload = _get_json(url)
        batch = payload.get("items") or []
        total = payload.get("count", total)
        items.extend(batch)
        if not batch or (total is not None and len(items) >= total):
            break
        page += 1
    records = []
    seen = set()
    for item in items:
        ref = ((item.get("team") or {}).get("$ref")) or ""
        team_id = ref.split("/teams/")[-1].split("?")[0]
        if not team_id.isdigit() or team_id in seen:
            continue
        seen.add(team_id)
        chance = _predictive(item, "accomplishment")
        rank = _predictive(item, "accomplishmentrank")
        adjusted = _predictive(item, "adjwins")
        wins = _predictive(item, "numwins")
        losses = _predictive(item, "numlosses")
        records.append(
            {
                "espn_id": team_id,
                "espn_sor": None if chance is None else float(chance),
                "sor_rank": None if rank is None else int(rank),
                "adj_wins": None if adjusted is None else float(adjusted),
                "wins": 0 if wins is None else int(wins),
                "losses": 0 if losses is None else int(losses),
                "updated": item.get("lastUpdated"),
            }
        )
    return records


def fetch_games(year: int, refresh: bool = False) -> list[dict]:
    CACHE.mkdir(parents=True, exist_ok=True)
    path = CACHE / f"games_{year}.json"
    if path.exists() and not refresh:
        return json.loads(path.read_text())
    start, end = _season_window(year)
    seen = set()
    games = []
    with ThreadPoolExecutor(max_workers=8) as pool:
        for day_games in pool.map(_games_on, _days(start, end)):
            for game in day_games:
                if game["season"] != year or game["id"] in seen:
                    continue
                seen.add(game["id"])
                games.append(game)
    path.write_text(json.dumps(games))
    return games
