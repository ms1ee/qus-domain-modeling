"""Data loading, column matching, preprocessing and export for COVID-19 data."""

import difflib
import logging
import re
from pathlib import Path
from typing import Dict, Optional

import numpy as np
import pandas as pd

from utils import ensure_dir, write_text
from validation import check_raw_frame, log_issues

LOGGER = logging.getLogger("epidemic")

REQUIRED_FIELDS = ("date", "cumulative_confirmed", "cumulative_deaths",
                   "cumulative_recovered")
CUMULATIVE_FIELDS = REQUIRED_FIELDS[1:]

FIELD_SYNONYMS = {
    "date": ["date", "日期", "time", "report_date", "datetime", "day"],
    "cumulative_confirmed": ["cumulative_confirmed", "total_confirmed",
                             "confirmed_cumulative", "cum_confirmed", "confirmed",
                             "累计确诊", "累计确诊病例", "确诊病例", "确诊"],
    "cumulative_deaths": ["cumulative_deaths", "total_deaths", "deaths_cumulative",
                          "cum_deaths", "deaths", "death", "累计死亡", "死亡", "死亡人数"],
    "cumulative_recovered": ["cumulative_recovered", "total_recovered",
                             "recovered_cumulative", "cum_recovered", "recovered",
                             "discharged", "cured", "累计治愈", "累计出院", "治愈", "出院"],
}

# Column names containing these tokens are daily increments, not cumulative values
EXCLUDED_TOKENS = ("new", "daily", "increase", "新增")


def _normalize(name) -> str:
    """Normalise a column name for matching (case, spaces and punctuation ignored)."""
    return re.sub(r"[\s_\-\.\(\)/:]+", "", str(name).strip().lower())


class DataProcessor:
    """Loads Hubei COVID-19 Excel data and derives daily S, E, I, R series."""

    def __init__(self):
        self.raw_data: Optional[pd.DataFrame] = None
        self.column_mapping: Dict[str, str] = {}
        self.daily_data: Optional[pd.DataFrame] = None

    def match_columns(self, columns) -> Dict[str, str]:
        """Match the required fields to actual column names, logging every decision."""
        normalized: Dict[str, str] = {}
        for column in columns:
            normalized.setdefault(_normalize(column), column)
        mapping: Dict[str, str] = {}
        for field in REQUIRED_FIELDS:
            found, method = None, None
            for synonym in FIELD_SYNONYMS[field]:
                key = _normalize(synonym)
                if key in normalized:
                    found, method = normalized[key], "exact"
                    break
            if found is None:
                for key, column in normalized.items():
                    if any(token in key for token in EXCLUDED_TOKENS):
                        continue
                    if any(len(_normalize(s)) >= 4 and _normalize(s) in key
                           for s in FIELD_SYNONYMS[field]):
                        found, method = column, "substring"
                        break
            if found is None:
                close = difflib.get_close_matches(_normalize(field), list(normalized),
                                                  n=1, cutoff=0.6)
                if close:
                    found, method = normalized[close[0]], "fuzzy"
            if found is None:
                LOGGER.error("No column matches required field '%s'", field)
            else:
                mapping[field] = found
                LOGGER.info("Field '%s' matched to column '%s' (%s match)",
                            field, found, method)
        return mapping

    def load_raw_data(self, path) -> bool:
        """Load the Excel file. Returns False (raw_data stays None) on failure."""
        self.raw_data = None
        path = Path(path)
        if not path.exists():
            LOGGER.error("Raw data file not found: %s", path)
            return False
        try:
            frame = pd.read_excel(path, engine="openpyxl")
        except Exception as exc:  # pandas/openpyxl raise many exception types
            LOGGER.error("Could not read Excel file %s: %s", path, exc)
            return False
        if frame.empty:
            LOGGER.error("Excel file %s contains no rows", path)
            return False
        LOGGER.info("Loaded %d rows x %d columns from %s", frame.shape[0],
                    frame.shape[1], path)
        mapping = self.match_columns(frame.columns)
        missing = [field for field in REQUIRED_FIELDS if field not in mapping]
        if missing:
            LOGGER.error("Required fields not found: %s", ", ".join(missing))
            return False
        self.column_mapping = mapping
        standard = pd.DataFrame({field: frame[mapping[field]] for field in REQUIRED_FIELDS})
        try:
            self.raw_data = self._clean(standard)
        except (ValueError, TypeError) as exc:
            LOGGER.error("Could not preprocess raw data: %s", exc)
            self.raw_data = None
            return False
        return True

    def _clean(self, frame: pd.DataFrame) -> pd.DataFrame:
        """Integrity checks and cleaning: dates, numeric coercion, monotonicity."""
        df = frame.copy()
        df["date"] = pd.to_datetime(df["date"], errors="coerce")
        bad_dates = int(df["date"].isna().sum())
        if bad_dates:
            LOGGER.warning("Dropping %d rows with unparseable dates", bad_dates)
        df = df[df["date"].notna()].copy()
        for column in CUMULATIVE_FIELDS:
            values = pd.to_numeric(df[column], errors="coerce")
            bad = int(values.isna().sum())
            if bad:
                LOGGER.warning("Column '%s': %d invalid or missing values interpolated",
                               column, bad)
            df[column] = values
        df = df.sort_values("date").drop_duplicates("date", keep="last").reset_index(drop=True)
        for column in CUMULATIVE_FIELDS:
            df[column] = df[column].interpolate(limit_direction="both").fillna(0.0)
            negatives = int((df[column] < 0).sum())
            if negatives:
                LOGGER.warning("Column '%s': %d negative values clipped to 0", column, negatives)
                df[column] = df[column].clip(lower=0.0)
            decreases = int((df[column].diff() < 0).sum())
            if decreases:
                LOGGER.warning("Column '%s' is not cumulative (%d decreases); "
                               "enforcing a running maximum", column, decreases)
                df[column] = np.maximum.accumulate(df[column].to_numpy(dtype=float))
        log_issues("raw data", check_raw_frame(df, REQUIRED_FIELDS))
        LOGGER.info("Preprocessed raw data: %d rows from %s to %s", len(df),
                    df["date"].min().date(), df["date"].max().date())
        return df

    def compute_daily_sei_r(self, population: float, incubation_window: int = 7) -> pd.DataFrame:
        """Compute daily S, E, I, R counts.

        I = cumulative confirmed - deaths - recovered (active cases).
        R = deaths + recovered (removed cases).
        E = new confirmed cases in the next `incubation_window` days, a proxy for
            infections that are incubating but not yet confirmed.
        S = N - E - I - R.
        """
        if self.raw_data is None:
            raise ValueError("no raw data loaded; call load_raw_data() first")
        if population <= 0:
            raise ValueError("population must be positive")
        window = int(incubation_window)
        if window < 1:
            raise ValueError("incubation_window must be at least 1 day")
        df = self.raw_data
        confirmed = df["cumulative_confirmed"].to_numpy(dtype=float)
        removed = (df["cumulative_deaths"].to_numpy(dtype=float)
                   + df["cumulative_recovered"].to_numpy(dtype=float))
        active = np.clip(confirmed - removed, 0.0, None)
        new_confirmed = np.diff(confirmed, prepend=0.0)
        n = len(confirmed)
        exposed = np.zeros(n)
        for t in range(n):
            exposed[t] = new_confirmed[t + 1:min(n, t + window + 1)].sum()
        exposed = np.minimum(exposed, np.clip(population - active - removed, 0.0, None))
        susceptible = population - exposed - active - removed
        daily = pd.DataFrame({
            "date": df["date"].values,
            "S": susceptible,
            "E": exposed,
            "I": active,
            "R": removed,
            "new_confirmed": new_confirmed,
        })
        if (daily[["S", "E", "I", "R"]] < -1e-6).any().any():
            LOGGER.warning("Negative compartment values produced by preprocessing")
        self.daily_data = daily
        LOGGER.info("Computed daily S, E, I, R for %d days (N=%.0f)", n, population)
        return daily

    def save_standard_files(self, daily: pd.DataFrame, data_dir) -> list:
        """Write s.txt, i.txt, r.txt and e.txt as 'YYYY-MM-DD value' lines."""
        directory = ensure_dir(data_dir)
        paths = []
        for name, column in (("s", "S"), ("i", "I"), ("r", "R"), ("e", "E")):
            lines = [f"{pd.Timestamp(d):%Y-%m-%d} {value:.4f}"
                     for d, value in zip(daily["date"], daily[column])]
            paths.append(write_text(directory / f"{name}.txt", "\n".join(lines) + "\n"))
        return paths

    def process(self, path, data_dir, population: float, incubation_window: int = 7):
        """Load, preprocess and export in one call. Returns the daily frame or None."""
        if not self.load_raw_data(path):
            return None
        daily = self.compute_daily_sei_r(population, incubation_window)
        self.save_standard_files(daily, data_dir)
        return daily
