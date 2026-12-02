# Roster cost vs strength of record

Each FBS team's estimated football roster cost against the résumé that roster cost usually buys. A logo above the line had a better résumé than that roster cost usually produces. A logo below it had a worse one.

The chart is 2025 and 2026. Horizontal position is estimated football roster cost only. The 2026 figures are [The Sideline's football roster index](https://thesideline.co/nil-tracker/football). They are market estimates, not audited payroll. A complete public roster-cost table for 2025 is not available, so that season has results and no scatter until `data/spend_2025.csv` exists in the same format as `data/spend_2026.csv`.

Vertical position is wins above what an average top-25 team would be expected to win on that same schedule. Higher is a better résumé. A playoff game counts only the part a top-25 team would have lost. A 3-point win and a 30-point win over the same opponent count the same.

The line on Actual rosters uses every season that has a real roster-cost table. That is 2026. It is refit to whichever teams are on screen.

Predicted from past seasons keeps the 2026 dots on their real roster estimates and draws the line from 2021–2024. Each of those football budgets is inflated by the measured growth in FBS football spending, about 9% a year, through 2026, then converted to a 2026 roster cost by a log-linear map fit on this year's departments and rosters. 2026 results are not used to draw that line.

## Run

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python analyze.py --serve
```

Open `http://127.0.0.1:8765/`. The page reloads scores from ESPN. Roster dollars stay the saved snapshot. `python analyze.py` writes `outputs/nil_vs_results.html`.
