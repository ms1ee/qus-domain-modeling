"""Data loading, column matching, preprocessing and export for Hubei COVID-19 data."""

import logging
import os
import re
from datetime import datetime

import numpy as np
import pandas as pd

from validation import require_positive, require_non_negative_int

logger = logging.getLogger(__name__)

STANDARD_FIELDS = ("date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
REQUIRED_FIELDS = ("date", "cumulative_confirmed")
CUMULATIVE_FIELDS = ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")

# field -> (keywords, exclusion keywords)
FIELD_KEYWORDS = {
    "date": (["date", "日期", "time", "day"], []),
    "cumulative_confirmed": (
        ["cumulativeconfirmed", "累计确诊", "confirmedcumulative", "totalconfirmed",
         "cumconfirmed", "confirmed", "确诊"],
        ["新增", "new", "daily", "疑似", "suspected", "death", "死亡", "recover", "cure",
         "治愈", "出院", "discharg"]),
    "cumulative_deaths": (
        ["cumulativedeath", "累计死亡", "death", "decease", "死亡", "deaths"],
        ["新增", "new", "daily"]),
    "cumulative_recovered": (
        ["cumulativerecover", "累计治愈", "累计出院", "recover", "discharg", "cured",
         "cure", "治愈", "出院"],
        ["新增", "new", "daily"]),
}


def _normalize(name):
    """Lower-case a column name and strip everything except letters, digits and CJK."""
    return re.sub(r"[^0-9a-z\u4e00-\u9fff]", "", str(name).strip().lower())


class DataProcessor:
    """Loads the raw epidemic table and derives daily S, E, I, R series.

    Attributes:
        raw_data: pandas.DataFrame with columns date, cumulative_confirmed,
            cumulative_deaths, cumulative_recovered, or None if loading failed.
        match_logs: list of dicts (sourceColumn, matchedField, matchedAt).
        integrity_issues: list of strings describing data problems that were corrected.
        daily_states: DataFrame with date, S, E, I, R, new_confirmed after preprocessing.
    """

    def __init__(self, population=58500000, incubation_days=5):
        self.population = require_positive("population", population)
        self.incubation_days = require_non_negative_int("incubation_days", incubation_days)
        self.raw_data = None
        self.source_shape = None
        self.daily_states = None
        self.match_logs = []
        self.integrity_issues = []

    def match_columns(self, columns):
        """Map standard field names to source column names by keyword matching.

        An exact normalized-name match is preferred; otherwise a keyword substring match
        without exclusion keywords is used. Every match is logged.
        """
        mapping = {}
        used = set()
        for field in STANDARD_FIELDS:
            keywords, exclusions = FIELD_KEYWORDS[field]
            norm_keywords = [_normalize(k) for k in keywords]
            norm_exclusions = [_normalize(e) for e in exclusions]
            chosen = None
            for column in columns:
                if column not in used and _normalize(column) in norm_keywords:
                    chosen = column
                    break
            if chosen is None:
                for column in columns:
                    if column in used:
                        continue
                    norm = _normalize(column)
                    if any(k in norm for k in norm_keywords) and \
                            not any(e in norm for e in norm_exclusions):
                        chosen = column
                        break
            if chosen is None:
                logger.warning("No source column matched field '%s'", field)
                continue
            used.add(chosen)
            mapping[field] = chosen
            self.match_logs.append({"sourceColumn": str(chosen), "matchedField": field,
                                    "matchedAt": datetime.now()})
            logger.info("Matched column '%s' -> field '%s'", chosen, field)
        return mapping

    def load_raw_data(self, path):
        """Load the Excel file. Returns False (and leaves raw_data None) on failure."""
        self.raw_data = None
        if not path or not os.path.isfile(path):
            logger.error("Raw data file not found: %s", path)
            return False
        try:
            frame = pd.read_excel(path, engine="openpyxl")
        except Exception as exc:  # pandas/openpyxl raise a variety of exception types
            logger.error("Could not read Excel file %s: %s", path, exc)
            return False
        if frame.empty:
            logger.error("Excel file %s contains no rows", path)
            return False
        self.source_shape = frame.shape
        mapping = self.match_columns(list(frame.columns))
        missing = [field for field in REQUIRED_FIELDS if field not in mapping]
        if missing:
            logger.error("Required fields missing from data: %s", missing)
            return False
        for field in STANDARD_FIELDS:
            if field not in mapping:
                logger.warning("Field '%s' not found; it is filled with zeros", field)
        selected = pd.DataFrame({
            field: frame[mapping[field]] if field in mapping else 0
            for field in STANDARD_FIELDS
        })
        cleaned = self._clean(selected)
        if cleaned is None or cleaned.empty:
            logger.error("No valid records remain after cleaning")
            return False
        self.raw_data = cleaned
        return True

    def _clean(self, frame):
        """Parse dates and numbers, repair gaps and enforce non-decreasing cumulative counts."""
        frame = frame.copy()
        frame["date"] = pd.to_datetime(frame["date"], errors="coerce")
        invalid_dates = int(frame["date"].isna().sum())
        if invalid_dates:
            self.integrity_issues.append(f"{invalid_dates} row(s) with invalid dates removed")
        frame = frame.dropna(subset=["date"])
        for field in CUMULATIVE_FIELDS:
            frame[field] = pd.to_numeric(frame[field], errors="coerce")
            missing = int(frame[field].isna().sum())
            if missing:
                self.integrity_issues.append(f"{missing} missing value(s) in '{field}' filled")
            frame[field] = frame[field].ffill().fillna(0.0)
            negatives = int((frame[field] < 0).sum())
            if negatives:
                self.integrity_issues.append(f"{negatives} negative value(s) in '{field}' clipped")
                frame[field] = frame[field].clip(lower=0.0)
        frame = frame.sort_values("date").drop_duplicates("date", keep="last")
        frame = frame.reset_index(drop=True)
        for field in CUMULATIVE_FIELDS:
            values = frame[field].to_numpy(dtype=float)
            if np.any(np.diff(values) < 0):
                self.integrity_issues.append(
                    f"'{field}' was not monotonic; corrected with a running maximum")
                frame[field] = np.maximum.accumulate(values)
        for field in CUMULATIVE_FIELDS:
            frame[field] = frame[field].astype(float)
        return frame

    def check_integrity(self):
        """Return the list of integrity issues found so far plus structural checks."""
        issues = list(self.integrity_issues)
        if self.raw_data is None:
            issues.append("raw data not loaded")
            return issues
        if len(self.raw_data) < 2:
            issues.append("fewer than two records available")
        gaps = int((self.raw_data["date"].diff().dt.days.fillna(1) > 1).sum())
        if gaps:
            issues.append(f"{gaps} gap(s) larger than one day in the date column")
        for issue in issues:
            logger.warning("Data integrity: %s", issue)
        return issues

    def compute_daily_states(self):
        """Compute daily S, E, I, R series and store them in ``daily_states``.

        I = cumulative confirmed - deaths - recovered (active cases).
        R = deaths + recovered.
        E = new confirmed cases over the next ``incubation_days`` days (proxy for exposed).
        S = N - E - I - R (clipped at zero).
        """
        if self.raw_data is None:
            raise ValueError("no raw data loaded")
        frame = self.raw_data
        confirmed = frame["cumulative_confirmed"].to_numpy(dtype=float)
        removed = (frame["cumulative_deaths"].to_numpy(dtype=float)
                   + frame["cumulative_recovered"].to_numpy(dtype=float))
        infected = np.clip(confirmed - removed, 0.0, None)
        recovered = removed
        new_cases = np.clip(np.diff(confirmed, prepend=confirmed[0]), 0.0, None)
        cumulative_new = np.concatenate([[0.0], np.cumsum(new_cases)])
        n = len(confirmed)
        days = np.arange(n)
        start = np.minimum(days + 1, n)
        end = np.minimum(days + 1 + self.incubation_days, n)
        exposed = cumulative_new[end] - cumulative_new[start]
        susceptible = np.clip(self.population - exposed - infected - recovered, 0.0, None)
        self.daily_states = pd.DataFrame({
            "date": frame["date"].to_numpy(),
            "S": susceptible,
            "E": exposed,
            "I": infected,
            "R": recovered,
            "new_confirmed": new_cases,
        })
        return self.daily_states

    def save_processed(self, data_dir):
        """Write s.txt, i.txt, r.txt and e.txt into ``data_dir``.

        Returns a list of dicts (fileName, format, path) describing the files.
        """
        if self.daily_states is None:
            raise ValueError("daily states have not been computed")
        os.makedirs(data_dir, exist_ok=True)
        dates = self.daily_states["date"]
        span = f"{pd.Timestamp(dates.iloc[0]).date()} to {pd.Timestamp(dates.iloc[-1]).date()}"
        files = []
        for column, file_name in (("S", "s.txt"), ("I", "i.txt"), ("R", "r.txt"), ("E", "e.txt")):
            path = os.path.join(data_dir, file_name)
            header = (f"Daily {column} values (one value per line, day order)\n"
                      f"Population N={self.population:.0f}; period {span}; "
                      f"incubation window={self.incubation_days} days")
            np.savetxt(path, self.daily_states[column].to_numpy(dtype=float),
                       fmt="%.6f", header=header)
            files.append({"fileName": file_name, "format": "text", "path": path})
        return files
