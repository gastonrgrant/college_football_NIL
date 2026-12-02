"""ESPN's published SP+ table.

The full ranking lives in Bill Connelly's public season article. 2021–2024
final tables are on Insider pages and are not read here.
"""

from __future__ import annotations

import json
import re
import unicodedata
import urllib.request
from pathlib import Path

USER_AGENT = "Mozilla/5.0 (compatible; nil-sor/1.0; research chart)"
CACHE = Path(__file__).resolve().parents[1] / "data" / "cache"

ARTICLES = {
    2025: "https://www.espn.com/college-football/story/_/id/46128861/2025-college-football-sp+-rankings-all-136-fbs-teams",
    2026: "https://www.espn.com/college-football/story/_/id/49868647/2026-college-football-sp+-rankings-all-138-fbs-teams",
}

# ESPN's article abbreviates names. Keys and values are both normalized.
ALIASES = {
    "app st": "app state",
    "ball st": "ball state",
    "bgsu": "bowling green",
    "boston coll": "boston college",
    "cmu": "c michigan",
    "coastal caro": "coastal",
    "ecu": "east carolina",
    "emu": "e michigan",
    "ga tech": "georgia tech",
    "iowa st": "iowa state",
    "jax st": "jax state",
    "jmu": "james madison",
    "jville st": "jax state",
    "kennesaw": "kennesaw st",
    "kent st": "kent state",
    "la tech": "louisiana tech",
    "miss st": "mississippi st",
    "n carolina": "north carolina",
    "n texas": "north texas",
    "nmsu": "new mexico st",
    "n mex st": "new mexico st",
    "nc st": "nc state",
    "odu": "old dominion",
    "ohio st": "ohio state",
    "penn st": "penn state",
    "pittsburgh": "pitt",
    "s alabama": "south alabama",
    "s carolina": "south carolina",
    "sac state": "sacramento st",
    "so miss": "southern miss",
    "ulm": "ul monroe",
    "usf": "south florida",
    "utah st": "utah state",
    "va tech": "virginia tech",
    "w virginia": "west virginia",
    "wash st": "washington st",
    "wku": "western ky",
    "wmu": "w michigan",
}


def _norm(name: str) -> str:
    text = unicodedata.normalize("NFKD", name)
    text = "".join(char for char in text if not unicodedata.combining(char))
    text = text.lower().replace("'", "").replace(".", "").replace("-", " ")
    return " ".join(text.split())


def _rating_table(html: str) -> str:
    for table in re.findall(r"<table[\s\S]*?</table>", html, flags=re.I):
        if "Résumé" in table or "Resume SP" in table:
            continue
        if "Rating" in table:
            return table
    return ""


def _parse_ratings(html: str) -> list[dict]:
    table = _rating_table(html)
    rows = []
    seen = set()
    pattern = re.compile(
        r"<td>(\d+)\.\s*([A-Za-z][^<]*)</td>\s*<td>([-+]?\d+(?:\.\d+)?)</td>",
        re.I,
    )
    for _rank, label, rating in pattern.findall(table):
        name = re.sub(r"\s*\([^)]*\)\s*$", "", label).strip()
        key = _norm(name)
        if not key or key in seen:
            continue
        seen.add(key)
        rows.append({"name": name, "sp": float(rating)})
    return rows


def _download(year: int) -> list[dict]:
    url = ARTICLES[year]
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=60) as response:
        html = response.read().decode("utf-8", "replace")
    ratings = _parse_ratings(html)
    if len(ratings) < 100:
        raise RuntimeError(f"ESPN SP+ page for {year} parsed {len(ratings)} teams")
    return ratings


def load_sp_table(year: int, refresh: bool = False) -> list[dict]:
    """Parsed SP+ rows for a season. Empty when ESPN has no public table."""
    if year not in ARTICLES:
        return []
    CACHE.mkdir(parents=True, exist_ok=True)
    path = CACHE / f"sp_{year}.json"
    if path.exists() and not refresh:
        return json.loads(path.read_text())
    try:
        ratings = _download(year)
    except Exception:
        if path.exists():
            return json.loads(path.read_text())
        return []
    path.write_text(json.dumps(ratings))
    return ratings


def sp_by_espn_id(year: int, teams: list[dict], refresh: bool = False) -> dict[str, float]:
    """Map an ESPN team id to that season's SP+ rating."""
    by_key = {}
    for row in load_sp_table(year, refresh=refresh):
        key = ALIASES.get(_norm(row["name"]), _norm(row["name"]))
        by_key[key] = row["sp"]
    matched = {}
    for team in teams:
        key = _norm(team["name"])
        if key in by_key:
            matched[str(team["espn_id"])] = by_key[key]
    return matched
