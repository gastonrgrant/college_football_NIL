"""Reported football operating expenses from the federal EADA filings.

The survey year is the academic year that ends in the summer. Football played
in the fall of 2024 is in the 2024-25 filing, published the following spring.
Coaching, travel, aid, and the rest of the football program are in the number.
It is not an NIL roster estimate.
"""

from __future__ import annotations

import csv
import zipfile
from pathlib import Path

from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[1]
EADA_DIR = ROOT / "data" / "eada"
CSV_PATH = ROOT / "data" / "football_expenses.csv"
SOURCE = "https://ope.ed.gov/athletics/"
CSV_FIELDS = (
    "season",
    "unitid",
    "school",
    "state",
    "classification",
    "football_expense",
    "as_of",
    "source",
)

# Academic-year end -> football season (the fall of the previous calendar year).
FILINGS = {
    2022: ("EADA_2021-2022.zip", "InstLevel.xlsx", "Schools.xlsx"),
    2023: ("EADA_2022-2023.zip", "InstLevel.xlsx", "Schools.xlsx"),
    2024: ("EADA_2023-2024.zip", "instLevel.xlsx", "schools.xlsx"),
    2025: ("EADA_2024-2025.zip", "instLevel.xlsx", "schools.xlsx"),
}


def _rows(path: Path):
    book = load_workbook(path, read_only=True, data_only=True)
    sheet = book.active
    records = sheet.iter_rows(values_only=True)
    header = [str(cell) if cell is not None else "" for cell in next(records)]
    index = {name: position for position, name in enumerate(header)}
    for record in records:
        yield index, record
    book.close()


def _cell(index: dict, record: tuple, *names: str):
    for name in names:
        position = index.get(name)
        if position is not None and position < len(record):
            return record[position]
    return None


def _parse_football_expenses() -> list[dict]:
    rows = []
    for filing_year, (archive, institutions, sports) in FILINGS.items():
        zip_path = EADA_DIR / archive
        if not zip_path.exists():
            continue
        folder = EADA_DIR / str(filing_year)
        folder.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(zip_path) as handle:
            handle.extract(institutions, folder)
            handle.extract(sports, folder)
        schools = {}
        for index, record in _rows(folder / institutions):
            unit = str(_cell(index, record, "unitid"))
            schools[unit] = {
                "school": str(_cell(index, record, "institution_name") or ""),
                "state": str(_cell(index, record, "state_cd") or ""),
                "classification": str(_cell(index, record, "classification_name") or "").strip(),
            }
        for index, record in _rows(folder / sports):
            if str(_cell(index, record, "Sports") or "") != "Football":
                continue
            unit = str(_cell(index, record, "unitid"))
            school = schools.get(unit)
            amount = _cell(index, record, "TOTAL_EXPENSE_ALL")
            if school is None or amount in (None, ""):
                continue
            amount = float(amount)
            if amount <= 0:
                continue
            rows.append(
                {
                    "season": filing_year - 1,
                    "unitid": unit,
                    "school": school["school"],
                    "state": school["state"],
                    "classification": school["classification"],
                    "football_expense": amount,
                    "as_of": f"{filing_year - 1}-{filing_year}",
                    "source": SOURCE,
                }
            )
    return rows


def load_football_expenses(refresh: bool = False) -> list[dict]:
    if CSV_PATH.exists() and not refresh:
        with CSV_PATH.open(newline="") as handle:
            rows = list(csv.DictReader(handle))
        for row in rows:
            row["season"] = int(row["season"])
            row["football_expense"] = float(row["football_expense"])
        return rows
    rows = _parse_football_expenses()
    CSV_PATH.parent.mkdir(parents=True, exist_ok=True)
    with CSV_PATH.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    return rows
