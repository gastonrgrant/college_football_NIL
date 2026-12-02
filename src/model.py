"""Join FBS results to reported football expenses and fit the line."""

from __future__ import annotations

import csv
import re
import unicodedata
from pathlib import Path

import numpy as np

from src.ratings import (
    MIN_GAMES,
    average_top25_rating,
    reference_game_probabilities,
    solve_ratings,
    strength_of_record,
)

POWER_ABBREVS = {"sec", "big10", "big12", "acc"}
# The six FBS leagues outside the Power 4 in 2026.
GROUP6_ABBREVS = {"american", "belt", "midam", "usa", "mwest", "pac12"}
NOTRE_DAME_ID = "87"


def load_spend_rows(path: Path) -> list[dict]:
    if not path.exists():
        return []
    rows = []
    with path.open(newline="") as handle:
        for row in csv.DictReader(handle):
            rows.append(
                {
                    "espn_id": str(row["espn_id"]),
                    "school": row["school"],
                    "nil_spend": float(row["nil_spend"]),
                    "as_of": row["as_of"],
                    "source": row["source"],
                }
            )
    return rows


# Sideline's school string and ESPN's short name differ for a few programs.
NAME_ALIASES = {
    "appalachianstate": "appstate",
}

# Legal EADA name, after campus-suffix cleanup, to the ESPN label key.
# Only schools whose simplified name is not already the ESPN name or location.
EADA_ALIASES = {
    "louisiana state university and agricultural and mechanical college": "lsu",
    "university of mississippi": "olemiss",
    "university of alabama at birmingham": "uab",
    "university of southern mississippi": "southernmiss",
    "university of southern california": "usc",
    "pennsylvania state university": "pennstate",
    "the pennsylvania state university": "pennstate",
    "university of california-berkeley": "california",
    "university of california-los angeles": "ucla",
    "university of colorado boulder": "colorado",
    "university of connecticut": "uconn",
    "university of texas at austin": "texas",
    "the university of texas at austin": "texas",
    "university of texas at el paso": "utep",
    "the university of texas at el paso": "utep",
    "university of texas at san antonio": "utsa",
    "the university of texas at san antonio": "utsa",
    "miami university-oxford": "miamioh",
    "tulane university of louisiana": "tulane",
    "university of louisiana at lafayette": "louisiana",
    "university of louisiana at monroe": "ulmonroe",
    "university of nevada-las vegas": "unlv",
    "brigham young university": "byu",
    "southern methodist university": "smu",
    "texas christian university": "tcu",
    "university of central florida": "ucf",
    "university of massachusetts-amherst": "umass",
    "appalachian state university": "appstate",
    "bowling green state university": "bowlinggreen",
    "middle tennessee state university": "middletennessee",
    "georgia institute of technology": "georgiatech",
    "virginia polytechnic institute and state university": "virginiatech",
    "north carolina state university at raleigh": "ncstate",
    "university of north carolina at charlotte": "charlotte",
    "california state university-fresno": "fresnostate",
    "california state university-sacramento": "sacramentostate",
    "university of hawaii at manoa": "hawaii",
    "university at buffalo": "buffalo",
    "kent state university at kent": "kentstate",
    "arizona state university campus immersion": "arizonastate",
    "sam houston state university": "samhouston",
    "kennesaw state university": "kennesawstate",
    "jacksonville state university": "jacksonvillestate",
    "north dakota state university": "northdakotastate",
    "north dakota state university-main campus": "northdakotastate",
    "missouri state university-springfield": "missouristate",
    "florida international university": "floridainternational",
    "james madison university": "jamesmadison",
    "university of delaware": "delaware",
}

# The survey sometimes labels a current FBS program as FCS or Independent.
EADA_EXTRA_SCHOOLS = {
    "florida international university",
    "james madison university",
    "kennesaw state university",
    "university of delaware",
    "missouri state university-springfield",
    "north dakota state university",
    "north dakota state university-main campus",
    "california state university-sacramento",
    "jacksonville state university",
    "sam houston state university",
}

# Shared words that are too common to prove two names are the same school.
GENERIC_TOKENS = {
    "state",
    "university",
    "college",
    "tech",
    "southern",
    "northern",
    "eastern",
    "western",
    "central",
}


def _plain(value: str) -> str:
    value = unicodedata.normalize("NFKD", value)
    value = "".join(char for char in value if not unicodedata.combining(char))
    value = re.sub(r"\(.*?\)", " ", value)
    return value.lower().replace("&", " and ")


def _core_name(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", _plain(value))


def _tokens(value: str) -> set[str]:
    return {token for token in re.findall(r"[a-z0-9]+", _plain(value)) if token not in {"of", "the", "and", "at"}}


def _name_keys(team: dict) -> set[str]:
    keys = {_core_name(team.get("name") or ""), _core_name(team.get("display_name") or "")}
    location = _core_name(team.get("location") or "")
    if location:
        keys.add(location)
    return {key for key in keys if key}


def _same_school(school: str, team: dict) -> bool:
    if _core_name(school) in _name_keys(team):
        return True
    school_tokens = _tokens(school)
    team_tokens: set[str] = set()
    for field in ("name", "display_name", "location"):
        team_tokens.update(_tokens(team.get(field) or ""))
    if school_tokens and school_tokens <= team_tokens:
        return True
    shared = {
        token
        for token in school_tokens & team_tokens
        if len(token) >= 5 and token not in GENERIC_TOKENS
    }
    return bool(shared)


_CAMPUS_TAIL = re.compile(
    r"\s*-\s*(main campus|norman campus|pittsburgh campus|seattle campus|"
    r"college station|fort collins|knoxville|bloomington|twin cities|ann arbor|"
    r"college park|chapel hill|columbia|new brunswick|urbana-champaign|amherst|"
    r"lincoln|reno|madison)$"
)


def _normalize_eada(school: str) -> str:
    text = school.lower().replace("&", " and ")
    text = re.sub(r"\s+", " ", text).strip()
    text = re.sub(r"\s+campus immersion$", "", text)
    text = re.sub(r"\s+at chapel hill$", "", text)
    text = re.sub(r"\s+urbana-champaign$", "", text)
    return _CAMPUS_TAIL.sub("", text)


def _simplify_eada(text: str) -> str:
    text = re.sub(r"\b(the|university|of|at|main|campus)\b", " ", text)
    return re.sub(r"[^a-z0-9]+", "", text)


def _label_key(value: str) -> str:
    value = unicodedata.normalize("NFKD", value)
    value = "".join(char for char in value if not unicodedata.combining(char))
    value = value.lower().replace("&", " and ")
    value = re.sub(r"\(([^)]*)\)", r" \1 ", value)
    return re.sub(r"[^a-z0-9]+", "", value)


def _eada_key(school: str) -> str:
    text = _normalize_eada(school)
    if text in EADA_ALIASES:
        return EADA_ALIASES[text]
    return _simplify_eada(text)


def _expense_row_allowed(row: dict) -> bool:
    classification = row.get("classification") or ""
    if "FBS" in classification:
        return True
    return _normalize_eada(row["school"]) in EADA_EXTRA_SCHOOLS


def align_expenses(rows: list[dict], teams: list[dict]) -> tuple[dict[str, dict], list[str]]:
    """Match a reported football-expense row to one ESPN FBS team.

    A row counts when the filing calls the school FBS, or when it is one of the
    programs the survey still labels FCS or Independent. The name has to hit
    exactly one team. Two filings for the same team keep the FBS-labeled row.
    """
    by_key: dict[str, list[dict]] = {}
    for team in teams:
        keys = set()
        for field in ("name", "display_name", "location"):
            raw = team.get(field) or ""
            if not raw:
                continue
            keys.add(_label_key(raw))
            expanded = re.sub(r"\bSt\b", "State", raw)
            if expanded != raw:
                keys.add(_label_key(expanded))
        for key in keys:
            if key:
                by_key.setdefault(key, []).append(team)
    chosen: dict[str, tuple[dict, dict]] = {}
    missed = []
    for row in rows:
        if not _expense_row_allowed(row):
            continue
        key = _eada_key(row["school"])
        if not key:
            missed.append(row["school"])
            continue
        found = {team["espn_id"]: team for team in by_key.get(key, [])}
        if len(found) != 1:
            missed.append(row["school"])
            continue
        team = next(iter(found.values()))
        current = chosen.get(team["espn_id"])
        if current is not None and "FBS" in (current[0].get("classification") or ""):
            continue
        chosen[team["espn_id"]] = (row, team)
    matched = {
        espn_id: {
            "school": team["name"],
            "nil_spend": row["football_expense"],
            "as_of": row["as_of"],
            "source": row["source"],
        }
        for espn_id, (row, team) in chosen.items()
    }
    return matched, missed


def align_spend(rows: list[dict], teams: list[dict]) -> tuple[dict[str, dict], list[str]]:
    """Attach each spend row to an FBS team only when the school name agrees.

    Some published ids point at a different school. Those rows are rematched
    by name, and schools that are not FBS are left off the chart.
    """
    by_id = {team["espn_id"]: team for team in teams}
    by_name: dict[str, list[dict]] = {}
    for team in teams:
        for key in _name_keys(team):
            by_name.setdefault(key, []).append(team)
    spend = {}
    notes = []
    for row in rows:
        team = by_id.get(row["espn_id"])
        chosen = team if team is not None and _same_school(row["school"], team) else None
        if chosen is None:
            school_key = NAME_ALIASES.get(_core_name(row["school"]), _core_name(row["school"]))
            matches = {match["espn_id"]: match for match in by_name.get(school_key, [])}
            if len(matches) != 1:
                continue
            chosen = next(iter(matches.values()))
            if team is None or chosen["espn_id"] != row["espn_id"]:
                notes.append(f"{row['school']} id {row['espn_id']} -> {chosen['name']}")
        spend[chosen["espn_id"]] = {
            "school": row["school"],
            "nil_spend": row["nil_spend"],
            "as_of": row["as_of"],
            "source": row["source"],
        }
    return spend, notes


def team_schedule(team_id: str, games: list[dict]) -> tuple[int, int, list[dict]]:
    wins = 0
    losses = 0
    played = []
    for game in games:
        if game["home_id"] != team_id and game["away_id"] != team_id:
            continue
        is_home = game["home_id"] == team_id
        team_score = game["home_score"] if is_home else game["away_score"]
        opponent_score = game["away_score"] if is_home else game["home_score"]
        if team_score > opponent_score:
            wins += 1
            result = "win"
        elif team_score < opponent_score:
            losses += 1
            result = "loss"
        else:
            result = "tie"
        played.append(
            {
                "opponent_id": game["away_id"] if is_home else game["home_id"],
                "is_home": is_home,
                "neutral": game["neutral"],
                "result": result,
            }
        )
    return wins, losses, played


def fit_line(points: list[dict]) -> dict[str, float]:
    """Fit wins above a top-25 team on log NIL spend. Higher is a better résumé."""
    spend = np.array([point["nil_spend"] for point in points], dtype=float)
    sor = np.array([point["sor_wins"] for point in points], dtype=float)
    slope, intercept = np.polyfit(np.log(spend), sor, 1)
    predicted = intercept + slope * np.log(spend)
    total = float(np.sum((sor - sor.mean()) ** 2))
    r_squared = 1.0 - float(np.sum((sor - predicted) ** 2)) / total if total else 0.0
    return {
        "intercept": float(intercept),
        "slope": float(slope),
        "r2": r_squared,
    }


def build_season(
    year: int,
    teams: list[dict],
    games: list[dict],
    spend: dict[str, dict],
) -> dict:
    """Wins above what an average top-25 team would win on the same schedule.

    An extra game adds a full win to both the team and the benchmark only when
    the benchmark would also have won it. Beating a team the benchmark would
    beat 70 percent of the time is worth 0.3 wins.
    """
    fbs_ids = {team["espn_id"] for team in teams}
    ratings = solve_ratings(games, fbs_ids)
    game_counts = {team_id: 0 for team_id in fbs_ids}
    for game in games:
        for team_id in (game["home_id"], game["away_id"]):
            if team_id in game_counts:
                game_counts[team_id] += 1
    reference = average_top25_rating(
        {team_id: ratings[team_id] for team_id in fbs_ids if team_id in ratings},
        game_counts,
    )
    rows = []
    missing_spend = []
    for team in teams:
        team_id = team["espn_id"]
        wins, losses, played = team_schedule(team_id, games)
        if len(played) < MIN_GAMES or team_id not in ratings:
            continue
        known = [game for game in played if game["opponent_id"] in ratings]
        if len(known) < MIN_GAMES:
            continue
        wins = sum(1 for game in known if game["result"] == "win")
        losses = sum(1 for game in known if game["result"] == "loss")
        probabilities = reference_game_probabilities(known, ratings, reference)
        record = strength_of_record(wins, probabilities)
        money = spend.get(team_id)
        if money is None:
            missing_spend.append(team["name"])
        abbrev = team["conference_abbrev"]
        power = abbrev in POWER_ABBREVS or team_id == NOTRE_DAME_ID
        group6 = (not power) and (abbrev in GROUP6_ABBREVS or abbrev == "ind")
        rows.append(
            {
                "espn_id": team_id,
                "name": money["school"] if money else team["name"],
                "conference": team["conference"],
                "conference_abbrev": abbrev,
                "logo": team["logo"],
                "power": power,
                "group6": group6,
                "wins": wins,
                "losses": losses,
                "games": len(known),
                "nil_spend": money["nil_spend"] if money else None,
                "as_of": money["as_of"] if money else None,
                "sor_wins": record["sor_wins"],
                "expected_top25_wins": record["expected_top25_wins"],
            }
        )
    with_spend = [row for row in rows if row["nil_spend"]]
    power_rows = [row for row in with_spend if row["power"]]
    group_rows = [row for row in with_spend if row["group6"]]
    dates = sorted({row["as_of"] for row in with_spend if row["as_of"]})
    return {
        "year": year,
        "teams": rows,
        "missing_spend": sorted(missing_spend),
        "fit_all": fit_line(with_spend) if len(with_spend) >= 8 else None,
        "fit_power": fit_line(power_rows) if len(power_rows) >= 8 else None,
        "fit_group6": fit_line(group_rows) if len(group_rows) >= 8 else None,
        "spend_as_of": [dates[0], dates[-1]] if dates else None,
        "games_played": len(games),
        "postseason_games": sum(1 for game in games if game["season_type"] == "postseason"),
    }
