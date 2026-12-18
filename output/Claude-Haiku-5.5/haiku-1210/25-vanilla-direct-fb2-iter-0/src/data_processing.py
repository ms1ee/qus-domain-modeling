"""Real-data loading, column matching, preprocessing and standardised output files."""

from __future__ import annotations

import os
import re

import numpy as np
import pandas as pd

from common_utils import ensure_dir, get_logger, save_text
from settings import DATA_SETTINGS

logger = get_logger()

REQUIRED_FIELDS = ("date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")

# Accepted column-name variants (Chinese / English, underscores, spaces, case differences).
FIELD_ALIASES = {
    "date": ["date", "日期", "time", "report_date", "报告日期", "统计日期", "day"],
    "cumulative_confirmed": [
        "cumulative_confirmed", "cumulative_confirmed_cases", "累计确诊", "累计确诊病例",
        "total_confirmed", "confirmed_cumulative", "confirmed", "确诊", "累计确诊人数",
    ],
    "cumulative_deaths": [
        "cumulative_deaths", "累计死亡", "累计死亡病例", "total_deaths", "deaths", "death", "死亡",
    ],
    "cumulative_recovered": [
        "cumulative_recovered", "cumulative_discharged", "累计治愈", "累计出院",
        "total_recovered", "recovered", "discharged", "治愈", "出院", "cured",
    ],
}


class DataProcessor:
    """Loads Hubei COVID-19 Excel data and produces S, E, I, R daily series."""

    def __init__(self):
        self.raw_data = None
        self.column_mapping = {}
        self.match_log = []
        self.mapping_accuracy = 0.0
        self.processed = None

    @staticmethod
    def normalize_column_name(name) -> str:
        """Lower-case, strip, and unify separators (spaces, '-', '.', '/') to underscores."""
        text = str(name).strip().lower()
        text = re.sub(r"[\s\-\./]+", "_", text)
        text = re.sub(r"_+", "_", text).strip("_")
        return text

    def match_columns(self, columns) -> dict:
        """Map each required field to a source column; records a detailed match log."""
        normalized = {col: self.normalize_column_name(col) for col in columns}
        mapping = {}
        used = set()
        self.match_log = []
        for field in REQUIRED_FIELDS:
            aliases = [self.normalize_column_name(a) for a in FIELD_ALIASES[field]]
            found, how = None, "no match"
            for col, norm in normalized.items():
                if col not in used and norm in aliases:
                    found, how = col, "exact"
                    break
            if found is None:
                for col, norm in normalized.items():
                    if col not in used and any(a and a in norm for a in aliases):
                        found, how = col, "partial"
                        break
            if found is not None:
                used.add(found)
            mapping[field] = found
            self.match_log.append(
                f"{field:<22} <- {str(found) if found is not None else '<none>':<28} ({how})"
            )
        matched = sum(1 for value in mapping.values() if value is not None)
        self.mapping_accuracy = matched / len(REQUIRED_FIELDS)
        self.match_log.append(f"mapping accuracy: {self.mapping_accuracy:.0%}")
        self.column_mapping = mapping
        return mapping

    def load_raw_data(self, path: str) -> bool:
        """Load the Excel file. Returns False (raw_data stays None) if it cannot be loaded."""
        self.raw_data = None
        if not path or not os.path.isfile(path):
            logger.error("raw data file not found: %s", path)
            return False
        try:
            raw = pd.read_excel(path, engine="openpyxl")
        except Exception as exc:  # noqa: BLE001 - any read failure is reported, not raised
            logger.error("cannot read Excel file %s: %s", path, exc)
            return False
        if raw.empty:
            logger.error("Excel file %s contains no rows", path)
            return False

        mapping = self.match_columns(list(raw.columns))
        for entry in self.match_log:
            logger.info("column matching: %s", entry)
        min_accuracy = DATA_SETTINGS["min_mapping_accuracy"]
        if self.mapping_accuracy < min_accuracy:
            logger.error(
                "column mapping accuracy %.0f%% is below the required %.0f%%",
                self.mapping_accuracy * 100, min_accuracy * 100,
            )
            return False

        table = raw[[mapping[field] for field in REQUIRED_FIELDS]].copy()
        table.columns = list(REQUIRED_FIELDS)
        try:
            cleaned = self._clean_table(table)
        except Exception as exc:  # noqa: BLE001
            logger.error("data cleaning failed: %s", exc)
            return False
        if len(cleaned) < 2:
            logger.error("at least two valid dated rows are required")
            return False
        self.raw_data = cleaned
        logger.info("loaded %d rows from %s", len(cleaned), path)
        return True

    def _clean_table(self, table: pd.DataFrame) -> pd.DataFrame:
        """Parse dates and numbers, sort, de-duplicate, fill gaps and enforce monotone totals."""
        df = table.copy()
        df["date"] = pd.to_datetime(df["date"], errors="coerce")
        for field in REQUIRED_FIELDS[1:]:
            df[field] = pd.to_numeric(df[field], errors="coerce")

        before = len(df)
        df = df.dropna(subset=["date"]).sort_values("date")
        df = df.drop_duplicates(subset="date", keep="last").reset_index(drop=True)
        if len(df) < before:
            logger.warning("dropped %d rows with invalid or duplicate dates", before - len(df))

        for field in REQUIRED_FIELDS[1:]:
            n_missing = int(df[field].isna().sum())
            if n_missing:
                logger.warning("%s: %d missing values interpolated", field, n_missing)
            values = df[field].interpolate(limit_direction="both").fillna(0.0).to_numpy(float)
            if np.any(values < 0):
                logger.warning("%s: negative values clipped to 0", field)
                values = np.clip(values, 0.0, None)
            monotone = np.maximum.accumulate(values)
            if np.any(monotone != values):
                logger.warning("%s: decreasing cumulative values corrected", field)
            df[field] = monotone
        return df

    def compute_seir_series(self, population=None, incubation_days=None) -> pd.DataFrame:
        """Compute daily S, E, I, R.

        I = cumulative confirmed - deaths - recovered (active cases)
        R = deaths + recovered (removed)
        E = new confirmed cases over the next `incubation_days` days (exposed pool approximation)
        S = N - E - I - R
        """
        if self.raw_data is None:
            raise ValueError("no processed data available: load_raw_data() must succeed first")
        n_pop = float(DATA_SETTINGS["population"] if population is None else population)
        if n_pop <= 0:
            raise ValueError(f"abnormal population value: N must be positive, got {n_pop}")
        window = int(DATA_SETTINGS["incubation_days"] if incubation_days is None else incubation_days)
        if window < 1:
            raise ValueError(f"incorrect time parameter: incubation_days must be >= 1, got {window}")

        df = self.raw_data
        cum_confirmed = df["cumulative_confirmed"].to_numpy(float)
        removed = df["cumulative_deaths"].to_numpy(float) + df["cumulative_recovered"].to_numpy(float)
        infectious = np.clip(cum_confirmed - removed, 0.0, None)
        new_cases = np.clip(np.diff(cum_confirmed, prepend=cum_confirmed[0]), 0.0, None)

        n_rows = len(df)
        exposed = np.zeros(n_rows)
        for t in range(n_rows):
            start, end = t + 1, min(t + 1 + window, n_rows)
            if start < n_rows:
                exposed[t] = new_cases[start:end].sum()
        susceptible = np.clip(n_pop - exposed - infectious - removed, 0.0, None)

        self.processed = pd.DataFrame(
            {
                "date": df["date"].to_numpy(),
                "S": susceptible,
                "E": exposed,
                "I": infectious,
                "R": removed,
                "new_confirmed": new_cases,
            }
        )
        return self.processed

    def save_processed_series(self, series: pd.DataFrame, output_dir: str) -> dict:
        """Write s.txt, i.txt, r.txt and e.txt (tab-separated date and value)."""
        ensure_dir(output_dir)
        paths = {}
        for file_key, column in (("s", "S"), ("i", "I"), ("r", "R"), ("e", "E")):
            lines = ["date\tvalue"]
            for date, value in zip(series["date"], series[column]):
                lines.append(f"{pd.Timestamp(date):%Y-%m-%d}\t{float(value):.4f}")
            path = os.path.join(output_dir, f"{file_key}.txt")
            save_text(path, "\n".join(lines) + "\n", backup=True)
            paths[column] = path
        return paths


def describe_series(series: pd.DataFrame, population: float) -> str:
    """Human-readable summary of the processed series (for data/processed_data_summary.txt)."""
    lines = [
        "Processed data summary",
        "=" * 60,
        f"Population N: {population:,.0f}",
        f"Rows: {len(series)}",
        f"Period: {pd.Timestamp(series['date'].iloc[0]):%Y-%m-%d} to "
        f"{pd.Timestamp(series['date'].iloc[-1]):%Y-%m-%d}",
    ]
    for column in ("S", "E", "I", "R"):
        values = series[column].to_numpy(float)
        lines.append(
            f"{column}: first={values[0]:.2f} last={values[-1]:.2f} "
            f"min={values.min():.2f} max={values.max():.2f}"
        )
    return "\n".join(lines) + "\n"
