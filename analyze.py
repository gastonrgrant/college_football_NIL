"""Build the roster-cost vs strength-of-record chart.

Usage:
    python analyze.py
    python analyze.py --serve
"""

from __future__ import annotations

import argparse
import json
import math
import time
from datetime import date, datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from src.chart import chart_payload, write_chart, write_residuals
from src.expenses import load_football_expenses
from src.fetch import fetch_fbs_teams, fetch_games
from src.model import align_expenses, align_spend, build_season, load_spend_rows
from src.predict import build_prediction
from src.sp_plus import sp_by_espn_id

ROOT = Path(__file__).resolve().parent
CHART_PATH = ROOT / "outputs" / "nil_vs_results.html"
PAGES_PATH = ROOT / "docs" / "index.html"
CACHE_SECONDS = 120
_cache = {"at": 0.0, "seasons": None, "prediction": None, "pulled_on": ""}


ROSTER_YEARS = (2025, 2026)
HISTORY_YEARS = (2021, 2022, 2023, 2024)


def _history(refresh_standings: bool) -> list[dict]:
    by_year: dict[int, list[dict]] = {}
    for row in load_football_expenses():
        by_year.setdefault(row["season"], []).append(row)
    seasons = []
    for year in HISTORY_YEARS:
        teams = fetch_fbs_teams(year, refresh=refresh_standings)
        games = fetch_games(year, refresh=refresh_standings)
        spend, _missed = align_expenses(by_year.get(year, []), teams)
        season = build_season(year, teams, games, spend)
        _attach_sp(season, teams, refresh_standings)
        seasons.append(season)
    return seasons


def _attach_sp(season: dict, teams: list[dict], refresh: bool) -> None:
    ratings = sp_by_espn_id(season["year"], teams, refresh=refresh)
    matched = 0
    for team in season["teams"]:
        team["sp_plus"] = ratings.get(team["espn_id"])
        if team["sp_plus"] is not None:
            matched += 1
    if season["year"] in (2025, 2026):
        print(f"  {season['year']}: ESPN SP+ on {matched} of {len(season['teams'])} teams")


def collect(refresh_standings: bool = False) -> tuple[list[dict], dict]:
    spend_rows = {
        year: load_spend_rows(ROOT / "data" / f"spend_{year}.csv") for year in ROSTER_YEARS
    }
    seasons = []
    for year in ROSTER_YEARS:
        teams = fetch_fbs_teams(year, refresh=refresh_standings)
        games = fetch_games(year, refresh=refresh_standings)
        spend, notes = align_spend(spend_rows[year], teams)
        if notes:
            print(f"  rematched {len(notes)} roster rows whose published id pointed at another school")
        season = build_season(year, teams, games, spend)
        _attach_sp(season, teams, refresh_standings)
        seasons.append(season)
    history = _history(refresh_standings)
    current = next(season for season in seasons if season["year"] == 2026)
    return seasons, build_prediction(history, current)


def seasons_now(force: bool = False) -> tuple[list[dict], dict, str]:
    now = time.time()
    if not force and _cache["seasons"] and now - _cache["at"] < CACHE_SECONDS:
        return _cache["seasons"], _cache["prediction"], _cache["pulled_on"]
    print("Fetching results and joining roster cost...")
    seasons, prediction = collect(refresh_standings=force)
    pulled_on = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    _cache["at"] = time.time()
    _cache["seasons"] = seasons
    _cache["prediction"] = prediction
    _cache["pulled_on"] = pulled_on
    return seasons, prediction, pulled_on


def report(seasons: list[dict], prediction: dict, pulled_on: str) -> None:
    for season in seasons:
        year = season["year"]
        with_spend = sum(1 for team in season["teams"] if team["nil_spend"])
        print(
            f"  {year}: {len(season['teams'])} FBS teams, "
            f"{with_spend} with roster cost, {season['postseason_games']} postseason games"
        )
        if season["missing_spend"]:
            missing = season["missing_spend"]
            shown = ", ".join(missing[:12])
            extra = f" and {len(missing) - 12} more" if len(missing) > 12 else ""
            print(f"  no roster cost ({len(missing)}): {shown}{extra}")
        if not season["fit_all"]:
            write_residuals(ROOT / "outputs" / f"residuals_{year}.csv", season)
            continue
        fit = season["fit_all"]
        print(f"  all-FBS line R² {fit['r2']:.3f}, slope {fit['slope']:.3f} per log dollar")
        ranked = []
        for team in season["teams"]:
            if not team["nil_spend"]:
                continue
            team = dict(team)
            team["vs_line"] = team["sor_wins"] - (
                fit["intercept"] + fit["slope"] * math.log(team["nil_spend"])
            )
            ranked.append(team)
        ranked.sort(key=lambda team: team["vs_line"], reverse=True)
        print("  furthest above the line:")
        for team in ranked[:8]:
            print(
                f"    {team['name']:22} {team['wins']}-{team['losses']:2}  "
                f"${team['nil_spend']/1e6:5.1f}M  {team['sor_wins']:+5.2f} vs top-25  "
                f"vs line {team['vs_line']:+5.2f}"
            )
        print("  furthest below the line:")
        for team in ranked[-8:]:
            print(
                f"    {team['name']:22} {team['wins']}-{team['losses']:2}  "
                f"${team['nil_spend']/1e6:5.1f}M  {team['sor_wins']:+5.2f} vs top-25  "
                f"vs line {team['vs_line']:+5.2f}"
            )
        write_residuals(ROOT / "outputs" / f"residuals_{year}.csv", season)
    rate = prediction["rate"]
    print(
        f"  spending growth {rate:.1%} a year, roster map R² {prediction['mapR2']:.3f} "
        f"on {prediction['mapN']} schools, slope {prediction['mapSlope']:.3f}"
    )
    print(f"  prediction sample: {len(prediction['points'])} team-seasons")
    save_chart(seasons, pulled_on, prediction)
    print(f"Wrote {CHART_PATH}")


def save_chart(seasons: list[dict], pulled_on: str, prediction: dict) -> None:
    write_chart(CHART_PATH, seasons, pulled_on, prediction)
    write_chart(PAGES_PATH, seasons, pulled_on, prediction)


def serve(port: int) -> None:
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            if parsed.path == "/api/chart":
                force = "refresh=1" in (parsed.query or "")
                seasons, prediction, pulled_on = seasons_now(force=force)
                if force:
                    save_chart(seasons, pulled_on, prediction)
                body = json.dumps(chart_payload(seasons, pulled_on, prediction)).encode()
                self._send(200, "application/json", body)
                return
            if parsed.path in ("/", "/index.html", "/outputs/nil_vs_results.html"):
                self._send(200, "text/html; charset=utf-8", CHART_PATH.read_bytes())
                return
            self.send_error(404)

        def _send(self, status: int, content_type: str, body: bytes) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, fmt: str, *args) -> None:
            print(f"  {self.address_string()} {fmt % args}")

    class ReuseServer(ThreadingHTTPServer):
        allow_reuse_address = True

    server = ReuseServer(("127.0.0.1", port), Handler)
    print(f"Open http://127.0.0.1:{port}/")
    print("The page reloads scores and recomputes wins above a top-25 team. Roster dollars stay the saved Sideline snapshot.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--serve",
        action="store_true",
        help="Serve the chart and recompute from the latest scores when the page asks",
    )
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    seasons, prediction, pulled_on = seasons_now(force=False)
    report(seasons, prediction, pulled_on or date.today().isoformat())
    if args.serve:
        serve(args.port)


if __name__ == "__main__":
    main()
