"""Loading, validation and preprocessing of Hubei COVID-19 data.

The Excel table is matched to four standard fields (date, cumulative
confirmed cases, cumulative deaths, cumulative recovered/discharged). Column
names are compared after normalisation (case, spaces and punctuation ignored),
first by exact alias match and then by partial match. Every decision is
recorded in ``DataProcessor.match_log`` and written to the logger.
"""

from __future__ import annotations

import logging
import re
import shutil
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

from validation import check_number, check_positive_int

logger = logging.getLogger(__name__)

REQUIRED_FIELDS = ("date", "cumulative_confirmed", "cumulative_deaths",
                   "cumulative_recovered")

FIELD_ALIASES = {
    "date": ["date", "datetime", "day", "time", "日期", "时间"],
    "cumulative_confirmed": [
        "cumulative_confirmed", "cumulativeconfirmed", "cumconfirmed",
        "totalconfirmed", "confirmed", "累计确诊", "累计确诊病例"],
    "cumulative_deaths": [
        "cumulative_deaths", "cumulativedeaths", "cumdeaths", "totaldeaths",
        "deaths", "death", "累计死亡", "累计死亡病例"],
    "cumulative_recovered": [
        "cumulative_recovered", "cumulativerecovered", "cumrecovered",
        "cumulative_discharged", "cumulativedischarged", "totalrecovered",
        "recovered", "discharged", "cured", "累计治愈", "累计出院",
        "累计治愈出院"],
}

# Column names containing these tokens are daily figures, not cumulative.
_EXCLUDE_TOKENS = ("new", "daily", "新增", "当日", "每日")


def normalize_column_name(name):
    """Lower-case a column name and strip spaces and punctuation."""
    text = str(name).strip().lower()
    return re.sub(r"[\s_\-\(\)（）\[\]/\.]+", "", text)


def series_to_arrays(series):
    """Return the S, E, I, R columns of a series DataFrame as float arrays."""
    return {key: series[key].to_numpy(dtype=float)
            for key in ("S", "E", "I", "R")}


def backup_raw_data(path, backup_dir):
    """Copy the raw data file into ``backup_dir`` with a time stamp.

    Returns the backup path, or None if the source file does not exist.
    """
    source = Path(path)
    if not source.is_file():
        logger.warning("cannot back up missing file %s", source)
        return None
    target_dir = Path(backup_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    target = target_dir / f"{source.stem}_{stamp}{source.suffix}"
    shutil.copy2(source, target)
    logger.info("backed up raw data to %s", target)
    return target


class DataProcessor:
    """Load, check, clean and transform the epidemic data."""

    def __init__(self):
        self.raw_data = None
        self.clean = None
        self.series = None
        self.issues = []
        self.match_log = []

    def _log(self, message, level=logging.INFO):
        self.match_log.append(message)
        logger.log(level, message)

    @staticmethod
    def _find_column(normalized, aliases, taken):
        """Return (column, method) for the first column matching an alias."""
        candidates = [col for col in normalized if col not in taken]
        for alias in aliases:
            for col in candidates:
                if normalized[col] == alias:
                    return col, "exact"
        for col in candidates:
            norm = normalized[col]
            if any(token in norm for token in _EXCLUDE_TOKENS):
                continue
            if any(len(alias) >= 4 and alias in norm for alias in aliases):
                return col, "partial"
        return None, None

    def _match_columns(self, columns):
        """Map standard field names to the actual column labels."""
        normalized = {col: normalize_column_name(col) for col in columns}
        mapping = {}
        for field in REQUIRED_FIELDS:
            aliases = [normalize_column_name(a) for a in FIELD_ALIASES[field]]
            column, method = self._find_column(normalized, aliases,
                                               set(mapping.values()))
            if column is None:
                self._log(f"no column matches required field '{field}'",
                          logging.WARNING)
            else:
                mapping[field] = column
                self._log(f"field '{field}' <- column '{column}' "
                          f"({method} match)")
        return mapping

    def load_raw_data(self, path):
        """Load the Excel file. Returns True on success, False otherwise.

        On failure ``raw_data`` stays None.
        """
        self.raw_data = None
        self.clean = None
        self.match_log = []
        try:
            file_path = Path(path)
            if not file_path.is_file():
                raise FileNotFoundError(f"file not found: {file_path}")
            table = pd.read_excel(file_path, engine="openpyxl")
        except Exception as exc:  # any read problem means "cannot load"
            logger.error("could not load raw data from %s: %s", path, exc)
            return False
        if table is None or table.empty:
            logger.error("raw data file %s contains no rows", path)
            return False

        mapping = self._match_columns(table.columns)
        missing = [f for f in REQUIRED_FIELDS if f not in mapping]
        if missing:
            logger.error("missing required fields: %s", ", ".join(missing))
            return False

        data = table[[mapping[f] for f in REQUIRED_FIELDS]].copy()
        data.columns = list(REQUIRED_FIELDS)
        data["date"] = pd.to_datetime(data["date"], errors="coerce")
        for field in REQUIRED_FIELDS[1:]:
            data[field] = pd.to_numeric(data[field], errors="coerce")
        before = len(data)
        data = (data.dropna(subset=["date"])
                .sort_values("date")
                .drop_duplicates("date", keep="last")
                .reset_index(drop=True))
        if len(data) < before:
            logger.warning("dropped %d row(s) with invalid or duplicate dates",
                           before - len(data))
        if data.empty:
            logger.error("no usable rows after date validation")
            return False
        self.raw_data = data
        self.issues = self.check_integrity()
        return True

    def check_integrity(self):
        """Check the loaded data; returns a list of issue descriptions."""
        if self.raw_data is None:
            return ["no raw data loaded"]
        issues = []
        for field in REQUIRED_FIELDS[1:]:
            values = self.raw_data[field]
            n_missing = int(values.isna().sum())
            if n_missing:
                issues.append(f"{field}: {n_missing} missing value(s)")
            n_negative = int((values < 0).sum())
            if n_negative:
                issues.append(f"{field}: {n_negative} negative value(s)")
            decreases = int((values.diff().dropna() < 0).sum())
            if decreases:
                issues.append(f"{field}: cumulative series decreases on "
                              f"{decreases} day(s)")
        if len(self.raw_data) < 2:
            issues.append("fewer than two observations")
        for issue in issues:
            logger.warning("data integrity: %s", issue)
        return issues

    def clean_data(self):
        """Fill gaps, remove negatives and enforce monotone cumulative counts.

        The result is stored in ``clean`` and also returned.
        """
        if self.raw_data is None:
            raise ValueError("no raw data loaded; call load_raw_data first")
        df = self.raw_data.copy()
        for field in REQUIRED_FIELDS[1:]:
            df[field] = df[field].interpolate(limit_direction="both")
            df[field] = df[field].fillna(0.0).clip(lower=0.0).cummax()
        removed = df["cumulative_deaths"] + df["cumulative_recovered"]
        inconsistent = int((removed > df["cumulative_confirmed"]).sum())
        if inconsistent:
            logger.warning("%d day(s) had deaths+recovered above confirmed; "
                           "confirmed raised to match", inconsistent)
            df["cumulative_confirmed"] = np.maximum(
                df["cumulative_confirmed"], removed)
        self.clean = df
        return df

    def compute_seir_series(self, population, exposed_lead_days=5):
        """Derive daily S, E, I, R counts from the cleaned data.

        I  = confirmed - deaths - recovered (active cases)
        R  = deaths + recovered (removed)
        E  = new confirmed cases over the next ``exposed_lead_days`` days
             (approximation of the incubation pool)
        S  = population - E - I - R

        Returns a DataFrame with columns date, S, E, I, R and new_cases.
        """
        if self.clean is None:
            self.clean_data()
        total = check_number("population", population, minimum=0,
                             strict_min=True)
        lead = check_positive_int("exposed_lead_days", exposed_lead_days)
        df = self.clean
        confirmed = df["cumulative_confirmed"].to_numpy(dtype=float)
        removed = (df["cumulative_deaths"].to_numpy(dtype=float)
                   + df["cumulative_recovered"].to_numpy(dtype=float))
        infectious = np.clip(confirmed - removed, 0.0, None)
        new_cases = np.diff(confirmed, prepend=confirmed[0])
        n_days = len(confirmed)
        exposed = np.zeros(n_days)
        for t in range(n_days):
            window = new_cases[t + 1: min(t + lead, n_days - 1) + 1]
            exposed[t] = float(window.sum()) if window.size else 0.0
        susceptible = total - exposed - infectious - removed
        if np.any(susceptible < 0):
            logger.warning("susceptible count negative on %d day(s); clipped",
                           int(np.sum(susceptible < 0)))
            susceptible = np.clip(susceptible, 0.0, None)
        self.series = pd.DataFrame({
            "date": df["date"].to_numpy(),
            "S": susceptible,
            "E": exposed,
            "I": infectious,
            "R": removed,
            "new_cases": new_cases,
        })
        return self.series

    def save_standard_series(self, series, out_dir):
        """Write s.txt, i.txt, r.txt and e.txt; returns a dict of paths."""
        if series is None:
            raise ValueError("no series to save")
        out = Path(out_dir)
        out.mkdir(parents=True, exist_ok=True)
        dates = [pd.Timestamp(d).strftime("%Y-%m-%d") for d in series["date"]]
        paths = {}
        for column, filename in (("S", "s.txt"), ("I", "i.txt"),
                                 ("R", "r.txt"), ("E", "e.txt")):
            path = out / filename
            with path.open("w", encoding="utf-8") as handle:
                handle.write("date\tday\tvalue\n")
                for day, (date_str, value) in enumerate(
                        zip(dates, series[column])):
                    handle.write(f"{date_str}\t{day}\t{float(value):.4f}\n")
            paths[column] = path
        logger.info("saved standardized series to %s", out)
        return paths
