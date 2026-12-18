"""Loading, column matching, preprocessing and export of Hubei COVID-19 data.

The Excel file is expected to contain daily records with a date column and
cumulative counts of confirmed cases, deaths and discharges.  Column names may
vary (English or Chinese, different case or separators); the matching is
logged in ``DataProcessor.mapping_log``.
"""

from __future__ import annotations

import logging
import re
from pathlib import Path

import numpy as np
import pandas as pd

from config import HUBEI_POPULATION, PROCESSED_DATA_DIR
from validation import check_dataframe_integrity, has_errors, log_issues

logger = logging.getLogger(__name__)

# Candidate column names for each standard field, in order of preference.
STANDARD_FIELDS = {
    "date": ("date", "日期", "report_date", "datetime", "time", "时间"),
    "cumulative_confirmed": (
        "cumulative_confirmed", "confirmed", "confirmed_cases", "total_confirmed",
        "cumulative_cases", "累计确诊", "确诊",
    ),
    "cumulative_deaths": (
        "cumulative_deaths", "deaths", "death", "total_deaths", "累计死亡", "死亡",
    ),
    "cumulative_recovered": (
        "cumulative_recovered", "recovered", "discharges", "discharged", "cured",
        "total_recovered", "累计出院", "出院", "累计治愈", "治愈",
    ),
}
REQUIRED_FIELDS = ("date", "cumulative_confirmed")
OPTIONAL_FIELDS = ("cumulative_deaths", "cumulative_recovered")
COUNT_FIELDS = ("cumulative_confirmed",) + OPTIONAL_FIELDS
# Column names containing these tokens describe daily increments, not cumulative totals.
EXCLUDED_TOKENS = ("new", "daily", "increase", "新增")


def normalize_column_name(name) -> str:
    """Lower-case a column name and replace separators with underscores."""
    text = str(name).strip().lower()
    return re.sub(r"[\s\-\./]+", "_", text)


class DataProcessor:
    """Load, standardise and preprocess epidemic data.

    Attributes:
        raw_data: standardised table (None until a successful load).  Columns:
            "date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered".
        daily_data: DataFrame with columns "date", "S", "E", "I", "R" (daily values).
        mapping_log: list of dicts with keys standard_field, matched_column, match_status.
        issues: list of ValidationIssue from the last load.
    """

    def __init__(self, population: float = HUBEI_POPULATION, incubation_days: int = 5):
        if population is None or float(population) <= 0:
            raise ValueError("population must be positive")
        if int(incubation_days) < 1:
            raise ValueError("incubation_days must be at least 1")
        self.population = float(population)
        self.incubation_days = int(incubation_days)
        self.raw_data = None
        self.daily_data = None
        self.mapping_log: list[dict] = []
        self.issues: list = []
        self.source_path = None
        self.raw_shape = (0, 0)

    # ----------------------------------------------------------- column match
    def match_columns(self, columns) -> dict:
        """Map each standard field to an original column name (or None).

        Exact matches on normalised names are tried first, then partial matches
        (ignoring columns that describe daily increments).  Each decision is
        appended to ``mapping_log`` and logged.
        """
        normalized = {}
        for original in columns:
            normalized.setdefault(normalize_column_name(original), original)

        mapping = {}
        for standard, variants in STANDARD_FIELDS.items():
            matched = None
            status = "missing"
            for variant in variants:
                if variant in normalized:
                    matched, status = normalized[variant], "exact"
                    break
            if matched is None:
                for variant in variants:
                    if len(variant) < 4:
                        continue
                    for norm, original in normalized.items():
                        if variant in norm and not any(tok in norm for tok in EXCLUDED_TOKENS):
                            matched, status = original, "partial"
                            break
                    if matched is not None:
                        break
            mapping[standard] = matched
            self.mapping_log.append(
                {
                    "standard_field": standard,
                    "matched_column": "" if matched is None else str(matched),
                    "match_status": status,
                }
            )
            logger.info("Column match %-22s -> %-20s (%s)", standard, matched, status)
        return mapping

    # --------------------------------------------------------------- loading
    def load_raw_data(self, path) -> bool:
        """Load and standardise the Excel file.

        Returns:
            True on success.  False (with raw_data left as None) if the file
            cannot be read, has no rows, lacks required fields, or fails the
            integrity check.
        """
        self.raw_data = None
        self.daily_data = None
        self.mapping_log = []
        self.issues = []
        self.source_path = str(path)
        try:
            df = pd.read_excel(path, engine="openpyxl")
        except Exception as exc:  # any read failure is reported, never raised
            logger.error("Cannot load %s: %s", path, exc)
            return False
        if df.empty:
            logger.error("Excel file %s contains no rows", path)
            return False

        self.raw_shape = df.shape
        logger.info("Loaded %d rows x %d columns from %s", df.shape[0], df.shape[1], path)
        mapping = self.match_columns(df.columns)
        for field in REQUIRED_FIELDS:
            if mapping[field] is None:
                logger.error("Required field '%s' not found in %s", field, path)
                return False

        table = self._standardise(df, mapping)
        if table is None or table.empty:
            logger.error("No valid records after cleaning")
            return False

        self.issues = check_dataframe_integrity(table, list(STANDARD_FIELDS))
        log_issues(logger, self.issues)
        if has_errors(self.issues):
            return False
        self.raw_data = table
        return True

    def _standardise(self, df: pd.DataFrame, mapping: dict) -> pd.DataFrame | None:
        """Build the standard table, clean dates and counts, enforce monotonic totals."""
        data = {"date": pd.to_datetime(df[mapping["date"]], errors="coerce")}
        for field in COUNT_FIELDS:
            column = mapping[field]
            if column is None:
                logger.warning("No column matched '%s'; assuming zero", field)
                data[field] = pd.Series(0.0, index=df.index)
            else:
                data[field] = pd.to_numeric(df[column], errors="coerce")
        table = pd.DataFrame(data, index=df.index)

        invalid = table["date"].isna() | table["cumulative_confirmed"].isna()
        if invalid.any():
            logger.warning("Dropping %d rows with missing date or case count", int(invalid.sum()))
        table = table.loc[~invalid].copy()
        if table.empty:
            return None
        table[list(OPTIONAL_FIELDS)] = table[list(OPTIONAL_FIELDS)].fillna(0.0)
        table = table.sort_values("date", kind="mergesort").reset_index(drop=True)

        for field in COUNT_FIELDS:
            values = table[field].to_numpy(dtype=float)
            monotone = np.maximum.accumulate(values)
            corrected = int(np.sum(monotone != values))
            if corrected:
                logger.warning("%d non-monotonic values in '%s' were corrected", corrected, field)
            table[field] = monotone
        return table

    # ---------------------------------------------------------- preprocessing
    def compute_daily_values(self) -> pd.DataFrame:
        """Compute daily compartment values S, E, I, R for every date.

        Definitions (N = population):
            I = confirmed - deaths - recovered          (active infectious cases)
            R = deaths + recovered                      (removed cases)
            E = cases confirmed within the next
                ``incubation_days`` days minus current  (exposed cases still in latency)
            S = N - E - I - R                           (remaining susceptibles, >= 0)

        Returns:
            DataFrame with columns date, S, E, I, R.
        """
        if self.raw_data is None:
            raise ValueError("no raw data loaded; call load_raw_data() first")
        df = self.raw_data
        confirmed = df["cumulative_confirmed"].to_numpy(dtype=float)
        deaths = df["cumulative_deaths"].to_numpy(dtype=float)
        recovered = df["cumulative_recovered"].to_numpy(dtype=float)

        lag = self.incubation_days
        future = np.concatenate(
            [confirmed[lag:], np.repeat(confirmed[-1], min(lag, confirmed.size))]
        )
        exposed = np.clip(future - confirmed, 0.0, None)
        infectious = np.clip(confirmed - deaths - recovered, 0.0, None)
        removed = deaths + recovered
        susceptible = np.clip(self.population - exposed - infectious - removed, 0.0, None)

        self.daily_data = pd.DataFrame(
            {
                "date": df["date"].dt.strftime("%Y-%m-%d").to_numpy(),
                "S": susceptible,
                "E": exposed,
                "I": infectious,
                "R": removed,
            }
        )
        over = int(np.sum((exposed + infectious + removed) > self.population))
        if over:
            logger.warning("%d days have E+I+R above the population; S was clipped to 0", over)
        return self.daily_data

    def observed_arrays(self) -> dict:
        """Return the daily S, E, I, R series as float numpy arrays."""
        if self.daily_data is None:
            raise ValueError("daily values not computed; call compute_daily_values() first")
        return {
            key: self.daily_data[key].to_numpy(dtype=float) for key in ("S", "E", "I", "R")
        }

    # ------------------------------------------------------------------ export
    def save_processed_files(self, output_dir=PROCESSED_DATA_DIR) -> list[dict]:
        """Write s.txt, i.txt, r.txt and e.txt (tab-separated: date, value).

        Returns:
            list of dicts describing each ProcessedDataFile (file_name,
            file_format, record_count).
        """
        if self.daily_data is None:
            raise ValueError("daily values not computed; nothing to save")
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        records = []
        for file_name, column in (("s.txt", "S"), ("i.txt", "I"), ("r.txt", "R"), ("e.txt", "E")):
            path = out / file_name
            with open(path, "w", encoding="utf-8") as handle:
                for date, value in zip(self.daily_data["date"], self.daily_data[column]):
                    handle.write(f"{date}\t{value:.6f}\n")
            records.append(
                {"file_name": file_name, "file_format": "txt", "record_count": len(self.daily_data)}
            )
            logger.info("Wrote %s", path)
        return records
