"""Load, clean and standardise the Hubei COVID-19 dataset (PRD 2.2)."""

from __future__ import annotations

import logging
from pathlib import Path

import numpy as np
import pandas as pd

from validation import check_raw_table

logger = logging.getLogger(__name__)

REQUIRED_COLUMNS = (
    "date",
    "cumulative_confirmed",
    "cumulative_deaths",
    "cumulative_recovered",
)

# target column -> (keywords identifying it, keywords that prefer a cumulative column)
_COLUMN_KEYWORDS = {
    "date": (("date", "日期", "time"), ()),
    "cumulative_confirmed": (("confirm", "确诊"), ("cumul", "累计", "累积", "total")),
    "cumulative_deaths": (("death", "died", "死亡"), ("cumul", "累计", "累积", "total")),
    "cumulative_recovered": (
        ("recover", "discharg", "cure", "出院", "治愈"),
        ("cumul", "累计", "累积", "total"),
    ),
}


def match_columns(columns) -> tuple:
    """Map raw Excel headers to the standard column names.

    Returns:
        (mapping, missing): mapping of standard name -> original header and a list
        of standard names that could not be matched.
    """
    mapping = {}
    used = set()
    missing = []
    for target in REQUIRED_COLUMNS:
        keywords, preferred = _COLUMN_KEYWORDS[target]
        best_column, best_score = None, -1
        for column in columns:
            if column in used:
                continue
            name = str(column).strip().lower()
            if not any(keyword in name for keyword in keywords):
                continue
            score = 1 + (1 if any(word in name for word in preferred) else 0)
            if score > best_score:
                best_column, best_score = column, score
        if best_column is None:
            missing.append(target)
        else:
            mapping[target] = best_column
            used.add(best_column)
    return mapping, missing


def clean_table(table: pd.DataFrame) -> pd.DataFrame:
    """Sort by date, drop invalid rows, fill gaps and enforce monotone cumulative counts."""
    df = table.copy()
    df["date"] = pd.to_datetime(df["date"], errors="coerce")
    df = (
        df.dropna(subset=["date"])
        .drop_duplicates(subset=["date"])
        .sort_values("date")
        .reset_index(drop=True)
    )
    for column in REQUIRED_COLUMNS[1:]:
        values = pd.to_numeric(df[column], errors="coerce").ffill().bfill().fillna(0.0)
        values = np.maximum(values.clip(lower=0.0).to_numpy(dtype=float), 0.0)
        # Cumulative counts cannot decrease; abnormal drops are corrected here.
        df[column] = np.maximum.accumulate(values).round().astype(np.int64)
    return df


class DataProcessor:
    """Loads the raw Excel workbook and derives standardised S, E, I, R series."""

    def __init__(self) -> None:
        self.raw_data = None
        self.source_path = None

    def load_raw_data(self, path) -> bool:
        """Load and clean the Excel file.

        Returns:
            True on success; False (with ``raw_data`` left as None) if the file
            cannot be read or the key fields cannot be identified.
        """
        self.raw_data = None
        file_path = Path(path)
        if not file_path.is_file():
            logger.error("Data file not found: %s", file_path)
            return False
        try:
            frame = pd.read_excel(file_path, engine="openpyxl")
        except Exception as exc:  # any read failure is reported, not raised
            logger.error("Cannot read %s: %s", file_path, exc)
            return False

        logger.info("Loaded %d rows x %d columns from %s", frame.shape[0], frame.shape[1], file_path)
        mapping, missing = match_columns(list(frame.columns))
        if missing:
            logger.error("Key columns not found in %s: %s", file_path, ", ".join(missing))
            return False

        table = frame[[mapping[name] for name in REQUIRED_COLUMNS]].copy()
        table.columns = list(REQUIRED_COLUMNS)
        for issue in check_raw_table(table, REQUIRED_COLUMNS):
            logger.warning("Data integrity: %s", issue)

        try:
            cleaned = clean_table(table)
        except Exception as exc:
            logger.error("Data cleaning failed: %s", exc)
            return False
        if cleaned.empty:
            logger.error("No valid rows remain after cleaning %s", file_path)
            return False

        self.raw_data = cleaned
        self.source_path = file_path
        return True

    def compute_seir_series(self, population: float) -> dict:
        """Compute daily S, E, I, R values.

        Definitions (cumulative counts C, deaths D, recoveries Rc):
            S = N - C                  (susceptible = population not yet confirmed)
            I = C - (D + Rc)           (active infectious cases)
            R = D + Rc                 (removed: deaths and discharges)
            E = daily new confirmed    (exposed proxy: new cases in the day)

        Raises:
            ValueError: if no data is loaded or the population is invalid.
        """
        if self.raw_data is None:
            raise ValueError("No data loaded; call load_raw_data first")
        population = float(population)
        if not np.isfinite(population) or population <= 0:
            raise ValueError(f"population must be positive, got {population}")

        df = self.raw_data
        confirmed = df["cumulative_confirmed"].to_numpy(dtype=float)
        deaths = df["cumulative_deaths"].to_numpy(dtype=float)
        recovered = df["cumulative_recovered"].to_numpy(dtype=float)
        if confirmed.max() > population:
            raise ValueError("cumulative confirmed cases exceed the population")

        removed = deaths + recovered
        infectious = np.maximum(confirmed - removed, 0.0)
        susceptible = population - confirmed
        exposed = np.maximum(np.diff(confirmed, prepend=0.0), 0.0)
        return {
            "date": [timestamp.strftime("%Y-%m-%d") for timestamp in df["date"]],
            "S": susceptible,
            "E": exposed,
            "I": infectious,
            "R": removed,
        }

    def write_standard_files(self, output_dir, series: dict) -> dict:
        """Write s.txt, i.txt, r.txt and e.txt (one 'date value' row per day).

        Returns:
            Mapping of compartment name to written file path.
        """
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        paths = {}
        for key, filename in (("S", "s.txt"), ("I", "i.txt"), ("R", "r.txt"), ("E", "e.txt")):
            target = out / filename
            with open(target, "w", encoding="utf-8") as handle:
                handle.write(f"# date\t{key}\n")
                for date, value in zip(series["date"], series[key]):
                    handle.write(f"{date}\t{float(value):.4f}\n")
            paths[key] = str(target)
        return paths
