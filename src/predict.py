"""Restate 2021–2024 football budgets as 2026 roster dollars, then learn the résumé.

The price index is the paired growth in reported FBS football spending. A past
budget is scaled forward by that rate so it is in 2026 department dollars.
A log-linear model, fit on the 2026 cross-section, turns those department
dollars into the roster cost a department of that size fields today. The
outcome line is fit later, on the restated seasons only, so this year's
results do not train it.
"""

from __future__ import annotations

import math

import numpy as np

# Through 2023 the Pac-12 was a power conference. The 2024 remainder is not.
POWER_THROUGH = 2023


def _spend_by_year(seasons: list[dict]) -> dict[int, dict[str, float]]:
    tables = {}
    for season in seasons:
        tables[season["year"]] = {
            team["espn_id"]: team["nil_spend"]
            for team in season["teams"]
            if team["nil_spend"]
        }
    return tables


def annual_spend_growth(history: list[dict]) -> float:
    """Geometric annual growth in football spending for schools in both end years."""
    tables = _spend_by_year(history)
    start, end = min(tables), max(tables)
    ratios = []
    for team_id, early in tables[start].items():
        late = tables[end].get(team_id)
        if early and late:
            ratios.append(late / early)
    if len(ratios) < 8 or end <= start:
        return 0.0
    span = math.exp(sum(math.log(ratio) for ratio in ratios) / len(ratios))
    return span ** (1 / (end - start)) - 1


def _fit_log_log(x_values: list[float], y_values: list[float]) -> tuple[float, float, float]:
    slope, intercept = np.polyfit(np.log(x_values), np.log(y_values), 1)
    predicted = intercept + slope * np.log(x_values)
    actual = np.log(y_values)
    total = float(np.sum((actual - actual.mean()) ** 2))
    r_squared = 1.0 - float(np.sum((actual - predicted) ** 2)) / total if total else 0.0
    return float(slope), float(intercept), r_squared


def build_prediction(history: list[dict], current: dict, rate: float | None = None) -> dict:
    """Historical team-seasons with roster cost expressed in current-year dollars.

    `history` carries reported football expenses in nil_spend. `current` is the
    season whose real roster costs set the scale. Wins from `current` are not
    used.
    """
    if rate is None:
        rate = annual_spend_growth(history)
    target_year = current["year"]
    tables = _spend_by_year(history)
    latest_budget_year = max(tables)
    current_roster = {
        team["espn_id"]: team["nil_spend"]
        for team in current["teams"]
        if team["nil_spend"]
    }
    scale = (1 + rate) ** (target_year - latest_budget_year)
    budget_x = []
    roster_y = []
    for team_id, budget in tables[latest_budget_year].items():
        roster = current_roster.get(team_id)
        if roster:
            budget_x.append(budget * scale)
            roster_y.append(roster)
    slope, intercept, map_r2 = _fit_log_log(budget_x, roster_y)

    def roster_equivalent(budget: float, year: int) -> float:
        department_today = budget * (1 + rate) ** (target_year - year)
        return math.exp(intercept + slope * math.log(department_today))

    points = []
    for season in history:
        for team in season["teams"]:
            budget = team["nil_spend"]
            if not budget:
                continue
            power = team["power"]
            group6 = team["group6"]
            if season["year"] <= POWER_THROUGH and team["conference_abbrev"] == "pac12":
                power = True
                group6 = False
            points.append(
                {
                    "year": season["year"],
                    "name": team["name"],
                    "abbrev": team["conference_abbrev"],
                    "power": power,
                    "group6": group6,
                    "wins": team["wins"],
                    "losses": team["losses"],
                    "games": team["games"],
                    "nil": roster_equivalent(budget, season["year"]),
                    "sor": team["sor_wins"],
                    "expected": team["expected_top25_wins"],
                    "sp": team.get("sp_plus"),
                }
            )
    return {
        "targetYear": target_year,
        "rate": rate,
        "budgetYear": latest_budget_year,
        "mapSlope": slope,
        "mapIntercept": intercept,
        "mapR2": map_r2,
        "mapN": len(budget_x),
        "sampleSeasons": sorted({point["year"] for point in points}),
        "points": points,
    }
