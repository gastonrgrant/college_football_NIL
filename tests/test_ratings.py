"""Checks for the strength-of-record math."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.ratings import reference_game_probabilities, solve_ratings, strength_of_record, win_probability


def test_win_probability_is_even_for_equal_teams():
    assert abs(win_probability(0.0) - 0.5) < 1e-9


def test_strength_of_record_rewards_wins_a_top_team_would_not_get():
    easy = strength_of_record(2, [0.9, 0.9])
    hard = strength_of_record(2, [0.2, 0.2])
    assert hard["sor_wins"] > easy["sor_wins"]
    assert hard["match_or_better"] < easy["match_or_better"]
    assert abs(easy["expected_top25_wins"] - 1.8) < 1e-9


def test_two_even_games_match_the_binomial():
    record = strength_of_record(2, [0.5, 0.5])
    assert abs(record["match_or_better"] - 0.25) < 1e-9
    assert abs(record["sor_wins"] - 1.0) < 1e-9


def test_ratings_order_a_clear_top_team_first():
    games = [
        {"home_id": "A", "away_id": "B", "home_score": 35, "away_score": 7, "neutral": True},
        {"home_id": "B", "away_id": "C", "home_score": 28, "away_score": 10, "neutral": True},
        {"home_id": "A", "away_id": "C", "home_score": 42, "away_score": 3, "neutral": True},
    ]
    ratings = solve_ratings(games, {"A", "B", "C"})
    assert ratings["A"] > ratings["B"] > ratings["C"]
    assert abs(ratings["A"] + ratings["B"] + ratings["C"]) < 0.05


def test_home_game_is_easier_for_the_reference_team_than_the_road():
    ratings = {"OPP": 0.0}
    home = reference_game_probabilities(
        [{"opponent_id": "OPP", "is_home": True, "neutral": False}],
        ratings,
        0.0,
    )
    road = reference_game_probabilities(
        [{"opponent_id": "OPP", "is_home": False, "neutral": False}],
        ratings,
        0.0,
    )
    assert home[0] > road[0]


if __name__ == "__main__":
    test_win_probability_is_even_for_equal_teams()
    test_strength_of_record_rewards_wins_a_top_team_would_not_get()
    test_two_even_games_match_the_binomial()
    test_ratings_order_a_clear_top_team_first()
    test_home_game_is_easier_for_the_reference_team_than_the_road()
    print("ok")
