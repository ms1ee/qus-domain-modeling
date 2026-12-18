"""Hubei COVID-19 data loading, cleaning and SEIR state derivation."""

import logging
import os
import re

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

STANDARD_FIELDS = ("date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
NUMERIC_FIELDS = ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
REQUIRED_FIELDS = ("date", "cumulative_confirmed")
PROCESSED_FILES = (("S", "s.txt"), ("I", "i.txt"), ("R", "r.txt"), ("E", "e.txt"))

COLUMN_ALIASES = {
    "date": ["date", "report_date", "reportdate", "datetime", "day",
             "日期", "报告日期", "统计日期"],
    "cumulative_confirmed": ["cumulative_confirmed", "cumulative_confirmed_cases",
                             "total_confirmed", "confirmed", "confirmed_cases",
                             "cum_confirmed", "累计确诊", "累计确诊病例", "确诊"],
    "cumulative_deaths": ["cumulative_deaths", "total_deaths", "deaths", "death",
                          "cum_deaths", "累计死亡", "累计死亡病例", "死亡"],
    "cumulative_recovered": ["cumulative_recovered", "total_recovered", "recovered",
                             "cured", "discharged", "discharges", "cum_recovered",
                             "累计治愈", "累计出院", "治愈", "出院"],
}

# Column names containing these tokens describe daily increments, not totals.
EXCLUDED_TOKENS = ("new", "daily", "increase", "新增", "当日", "current", "现有")


def _normalize_name(name):
    """Lower-case a column name and replace separators with underscores."""
    text = str(name).strip().lower()
    return re.sub(r"[\s\-\./]+", "_", text)


class DataProcessor:
    """Load, validate and transform Hubei epidemic data."""

    def __init__(self):
        self.raw_data = None
        self.clean_data = None
        self.match_log = []
        self.source_path = None

    def match_columns(self, columns):
        """Map standard field names to actual column names.

        Exact (normalised) matches are preferred; substring matches are used
        as a fallback, excluding columns that describe daily increments.

        Returns:
            dict mapping standard field -> original column name.
        """
        normalized = {col: _normalize_name(col) for col in columns}
        mapping = {}
        used = set()
        for field in STANDARD_FIELDS:
            aliases = COLUMN_ALIASES[field]
            chosen, how = None, None
            for col, norm in normalized.items():
                if col not in used and norm in aliases:
                    chosen, how = col, "exact"
                    break
            if chosen is None:
                for col, norm in normalized.items():
                    if col in used or any(tok in norm for tok in EXCLUDED_TOKENS):
                        continue
                    if any(len(alias) >= 2 and alias in norm for alias in aliases):
                        chosen, how = col, "substring"
                        break
            if chosen is None:
                message = f"field '{field}' not matched to any column in {list(columns)}"
                logger.warning(message)
                self.match_log.append(message)
            else:
                used.add(chosen)
                mapping[field] = chosen
                message = f"field '{field}' matched column '{chosen}' ({how} match)"
                logger.info(message)
                self.match_log.append(message)
        return mapping

    def load_raw_data(self, path):
        """Load the Excel file and keep the key fields under standard names.

        Returns:
            True on success; False (with raw_data left as None) if the file
            cannot be read or required fields are missing.
        """
        self.raw_data = None
        self.clean_data = None
        self.match_log = []
        self.source_path = path
        if not path or not os.path.isfile(str(path)):
            logger.error("data file not found: %s", path)
            return False
        try:
            table = pd.read_excel(path, engine="openpyxl")
        except Exception as exc:  # noqa: BLE001 - any read failure must not crash
            logger.error("cannot read data file %s: %s", path, exc)
            return False
        if table is None or table.empty:
            logger.error("data file %s contains no rows", path)
            return False
        logger.info("loaded %d rows x %d columns from %s", table.shape[0], table.shape[1], path)

        mapping = self.match_columns(list(table.columns))
        missing = [field for field in REQUIRED_FIELDS if field not in mapping]
        if missing:
            logger.error("required fields missing from data: %s", missing)
            return False

        data = pd.DataFrame(index=table.index)
        for field in STANDARD_FIELDS:
            if field in mapping:
                data[field] = table[mapping[field]].to_numpy()
            else:
                logger.warning("optional field '%s' missing; assuming zero", field)
                data[field] = 0.0
        self.raw_data = data.reset_index(drop=True)
        return True

    def clean_data_frame(self):
        """Validate and clean the raw data.

        Drops rows without a valid date, coerces numbers, interpolates gaps,
        clips negatives to zero and enforces non-decreasing cumulative counts.

        Returns:
            Cleaned DataFrame (also stored in ``clean_data``), or None if no raw data.
        """
        if self.raw_data is None:
            logger.error("no raw data loaded")
            return None
        df = self.raw_data.copy()
        df["date"] = pd.to_datetime(df["date"], errors="coerce")
        bad_dates = int(df["date"].isna().sum())
        if bad_dates:
            logger.warning("dropping %d rows with invalid dates", bad_dates)
        df = df.dropna(subset=["date"])
        for field in NUMERIC_FIELDS:
            df[field] = pd.to_numeric(df[field], errors="coerce")
            missing = int(df[field].isna().sum())
            if missing:
                logger.warning("field '%s' has %d missing/invalid values; interpolating", field, missing)
        df = df.sort_values("date").drop_duplicates("date", keep="last").reset_index(drop=True)
        for field in NUMERIC_FIELDS:
            df[field] = df[field].interpolate(limit_direction="both").fillna(0.0)
            negatives = int((df[field] < 0).sum())
            if negatives:
                logger.warning("field '%s' has %d negative values; clipped to zero", field, negatives)
            df[field] = np.maximum(df[field].to_numpy(dtype=float), 0.0)
            df[field] = np.maximum.accumulate(df[field].to_numpy(dtype=float))
        self.clean_data = df
        logger.info("cleaned data has %d daily records", len(df))
        return df

    def compute_daily_series(self, population, incubation_days=5):
        """Derive daily S, E, I, R values from the cleaned data.

        Definitions:
            I = cumulative confirmed - deaths - recovered (active cases)
            R = deaths + recovered (removed)
            S = population - cumulative confirmed
            E = approximate latent count: confirmations within the next
                ``incubation_days`` days (the last days use the final value).

        Returns:
            dict with keys "date" (strings), "S", "E", "I", "R", "new_confirmed".

        Raises:
            ValueError: If the population is invalid or no usable data exists.
        """
        if not np.isfinite(float(population)) or float(population) <= 0:
            raise ValueError(f"population must be positive, got {population}")
        df = self.clean_data if self.clean_data is not None else self.clean_data_frame()
        if df is None or df.empty:
            raise ValueError("no usable epidemic data available")
        N = float(population)
        confirmed = df["cumulative_confirmed"].to_numpy(dtype=float)
        deaths = df["cumulative_deaths"].to_numpy(dtype=float)
        recovered = df["cumulative_recovered"].to_numpy(dtype=float)
        removed = deaths + recovered
        active = np.clip(confirmed - removed, 0.0, None)
        susceptible = np.clip(N - confirmed, 0.0, None)
        lag = max(1, int(incubation_days))
        n_days = len(confirmed)
        ahead = np.minimum(np.arange(n_days) + lag, n_days - 1)
        exposed = np.clip(confirmed[ahead] - confirmed, 0.0, None)
        new_confirmed = np.diff(confirmed, prepend=confirmed[0])
        dates = df["date"].dt.strftime("%Y-%m-%d").to_numpy()
        return {
            "date": dates,
            "S": susceptible,
            "E": exposed,
            "I": active,
            "R": removed,
            "new_confirmed": new_confirmed,
        }

    def export_clean_data(self, path):
        """Write the cleaned table to an Excel file. Returns True on success."""
        if self.clean_data is None:
            logger.error("no cleaned data to export")
            return False
        try:
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
            self.clean_data.to_excel(path, index=False, engine="openpyxl")
        except Exception as exc:  # noqa: BLE001
            logger.error("cannot export cleaned data to %s: %s", path, exc)
            return False
        return True


def save_processed_series(series, directories):
    """Write S, I, R, E daily values as text files (one value per line).

    Args:
        series: dict returned by ``DataProcessor.compute_daily_series``.
        directories: Iterable of directories to write into.

    Returns:
        List of written file paths.
    """
    written = []
    dates = series.get("date")
    if dates is not None and len(dates) > 0:
        span = f"{dates[0]} to {dates[-1]}"
    else:
        span = "unknown period"
    for key, filename in PROCESSED_FILES:
        values = np.asarray(series[key], dtype=float)
        for directory in directories:
            os.makedirs(directory, exist_ok=True)
            path = os.path.join(directory, filename)
            np.savetxt(
                path,
                values,
                fmt="%.6f",
                header=f"Daily values of {key} ({span}), one per line",
                comments="# ",
            )
            written.append(path)
    return written
