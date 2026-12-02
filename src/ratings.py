"""Opponent strength and strength of record.

Opponent strength is only an input. The chart uses strength of record: how a
team's wins compare with what an average top-25 team would have done against
the same opponents, in the same places.
"""

from __future__ import annotations

import math

import numpy as np

# A single blowout cannot move an opponent rating by more than this many points.
MARGIN_CAP = 28.0
# Points added for the home team when the game is not at a neutral site.
HOME_FIELD = 2.5
# Typical college-football margin around the rating difference, in points.
MARGIN_SD = 14.0
TOP_N = 25
MIN_GAMES = 6


def normal_cdf(z: float) -> float:
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def win_probability(rating_diff: float, sd: float = MARGIN_SD) -> float:
    probability = normal_cdf(rating_diff / sd)
    return min(1.0 - 1e-6, max(1e-6, probability))


def solve_ratings(
    games: list[dict],
    fbs_ids: set[str],
    margin_cap: float = MARGIN_CAP,
    home_field: float = HOME_FIELD,
) -> dict[str, float]:
    """Least-squares ratings from capped score margins.

    FBS ratings are centered on zero. FCS opponents stay in the system so a
    win or loss against them still has an opponent rating.
    """
    team_ids = sorted({game["home_id"] for game in games} | {game["away_id"] for game in games})
    if not team_ids or not games:
        return {}
    index = {team_id: i for i, team_id in enumerate(team_ids)}
    rows = len(games) + 1
    design = np.zeros((rows, len(team_ids)))
    target = np.zeros(rows)
    for row, game in enumerate(games):
        margin = float(game["home_score"] - game["away_score"])
        margin = max(-margin_cap, min(margin_cap, margin))
        design[row, index[game["home_id"]]] = 1.0
        design[row, index[game["away_id"]]] = -1.0
        target[row] = margin - (0.0 if game["neutral"] else home_field)
    for team_id in fbs_ids:
        if team_id in index:
            design[rows - 1, index[team_id]] = 1.0
    design[rows - 1] *= 50.0
    coefficients, *_ = np.linalg.lstsq(design, target, rcond=None)
    return {team_id: float(coefficients[index[team_id]]) for team_id in team_ids}


def _win_distribution(probabilities: list[float]) -> list[float]:
    distribution = [1.0]
    for probability in probabilities:
        next_distribution = [0.0] * (len(distribution) + 1)
        for wins, mass in enumerate(distribution):
            next_distribution[wins] += mass * (1.0 - probability)
            next_distribution[wins + 1] += mass * probability
        distribution = next_distribution
    return distribution


def reference_game_probabilities(
    games: list[dict],
    ratings: dict[str, float],
    reference_rating: float,
    home_field: float = HOME_FIELD,
) -> list[float]:
    """Chance an average top-25 team wins each game on this schedule."""
    probabilities = []
    for game in games:
        opponent = ratings[game["opponent_id"]]
        if game["neutral"]:
            diff = reference_rating - opponent
        elif game["is_home"]:
            diff = reference_rating - opponent + home_field
        else:
            diff = reference_rating - opponent - home_field
        probabilities.append(win_probability(diff))
    return probabilities


def strength_of_record(wins: int, probabilities: list[float]) -> dict[str, float]:
    """Compare a record with an average top-25 team on the same schedule.

    sor_wins is actual wins minus the wins that top-25 team would be expected
    to collect. Positive means the set of wins was better than that benchmark.
    match_or_better is the chance that team would finish with at least this
    many wins. A smaller chance is a more impressive record.
    """
    distribution = _win_distribution(probabilities)
    match_or_better = float(sum(distribution[wins:]))
    expected_wins = float(sum(probabilities))
    return {
        "sor_wins": wins - expected_wins,
        "expected_top25_wins": expected_wins,
        "match_or_better": match_or_better,
    }


def average_top25_rating(ratings: dict[str, float], game_counts: dict[str, int]) -> float:
    eligible = [
        rating
        for team_id, rating in ratings.items()
        if game_counts.get(team_id, 0) >= MIN_GAMES
    ]
    eligible.sort(reverse=True)
    top = eligible[:TOP_N]
    if not top:
        raise ValueError("No teams had enough games to define an average top-25 team.")
    return float(sum(top) / len(top))
