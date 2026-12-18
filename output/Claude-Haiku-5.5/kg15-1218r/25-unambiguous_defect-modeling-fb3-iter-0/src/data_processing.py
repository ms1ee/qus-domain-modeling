"""Loading, column matching, preprocessing and export of Hubei COVID-19 data.

The raw Excel table is matched to four key fields (date, cumulative confirmed,
cumulative deaths, cumulative recovered/discharged) using normalised column
names and a list of aliases (English and Chinese). Every match is logged.
Daily compartments are then derived:
    R_t = deaths_t + recovered_t
    I_t = confirmed_t - R_t                       (active cases)
    E_t = confirmed_{t+L} - confirmed_t           (cases confirmed within the
                                                    incubation window L, used as
                                                    a proxy for exposed people)
    S_t = N - confirmed_t - E_t
"""

import logging
import os
import re
from dataclasses import dataclass
from datetime import datetime

import numpy as np
import pandas as pd

from models._numerics import check_positive_int

logger = logging.getLogger(__name__)

KEY_FIELDS = ("date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
REQUIRED_FIELDS = ("date", "cumulative_confirmed")
NUMERIC_FIELDS = ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
CUMULATIVE_FIELDS = NUMERIC_FIELDS

FIELD_ALIASES = {
    "date": ("date", "day", "time", "日期"),
    "cumulative_confirmed": (
        "cumulative_confirmed", "cumulativeconfirmed", "confirmed", "total_confirmed",
        "cumulative_cases", "累计确诊", "确诊",
    ),
    "cumulative_deaths": ("cumulative_deaths", "deaths", "death", "累计死亡", "死亡"),
    "cumulative_recovered": (
        "cumulative_recovered", "discharges", "discharged", "recovered", "cured",
        "累计出院", "出院", "治愈",
    ),
}

# Columns describing daily increments (not cumulative totals) are never matched.
NEGATIVE_HINTS = ("new", "daily", "新增", "每日", "当日")

PROCESSED_FILES = (("s", "S"), ("e", "E"), ("i", "I"), ("r", "R"))


@dataclass
class MatchingLog:
    """Record of one column-to-field match."""

    original_column: str
    matched_field: str
    timestamp: datetime


def normalize_name(name):
    """Normalise a column name: lower case, without spaces and separators."""
    return re.sub(r"[\s_\-./()（）]+", "", str(name)).lower()


class DataProcessor:
    """Load and preprocess the epidemic Excel table."""

    def __init__(self):
        self.raw_data = None
        self.original_data = None
        self.processed = None
        self.matching_logs = []
        self.unmatched_fields = []
        self.anomalies = []

    # ------------------------------------------------------------------ loading
    def load_raw_data(self, path):
        """Load the Excel file and map its columns to the key fields.

        Returns True on success. On failure returns False and leaves raw_data None.
        """
        self.raw_data = None
        if not isinstance(path, (str, os.PathLike)) or not os.path.isfile(path):
            logger.error("Raw data file not found: %s", path)
            return False
        try:
            frame = pd.read_excel(path, engine="openpyxl")
        except Exception as exc:  # pandas/openpyxl raise many exception types
            logger.error("Could not read Excel file %s: %s", path, exc)
            return False
        if frame.empty:
            logger.error("Excel file %s contains no rows", path)
            return False
        self.original_data = frame
        mapping = self.match_columns(list(frame.columns))
        missing_required = [f for f in REQUIRED_FIELDS if f not in mapping]
        if missing_required:
            logger.error("Required fields not found in %s: %s", path, missing_required)
            return False
        self.unmatched_fields = [f for f in KEY_FIELDS if f not in mapping]
        for field in self.unmatched_fields:
            logger.warning("Field %s not found; it will be filled with zeros", field)

        table = pd.DataFrame(index=frame.index)
        for field in KEY_FIELDS:
            table[field] = frame[mapping[field]] if field in mapping else np.nan
        try:
            self.raw_data = self._clean(table)
        except ValueError as exc:
            logger.error("Data cleaning failed: %s", exc)
            self.raw_data = None
            return False
        logger.info("Loaded %d rows from %s", len(self.raw_data), path)
        return True

    def match_columns(self, columns):
        """Map original column names to key fields. Returns {field: column}.

        Pass 1 uses exact normalised matches; pass 2 uses substring matches
        (skipping columns that describe daily increments).
        """
        normalized = {col: normalize_name(col) for col in columns}
        mapping = {}
        used = set()

        def _record(field, column, how):
            mapping[field] = column
            used.add(column)
            self.matching_logs.append(MatchingLog(str(column), field, datetime.now()))
            logger.info("Matched column %r -> %s (%s)", column, field, how)

        for field in KEY_FIELDS:
            for alias in FIELD_ALIASES[field]:
                target = normalize_name(alias)
                hits = [c for c in columns if c not in used and normalized[c] == target]
                if hits:
                    _record(field, hits[0], "exact")
                    break

        for field in KEY_FIELDS:
            if field in mapping:
                continue
            for alias in FIELD_ALIASES[field]:
                target = normalize_name(alias)
                hits = [
                    c for c in columns
                    if c not in used
                    and target in normalized[c]
                    and not any(hint in normalized[c] for hint in NEGATIVE_HINTS)
                ]
                if hits:
                    _record(field, hits[0], "substring")
                    break
        return mapping

    def _clean(self, table):
        """Parse dates, coerce numbers, handle missing and negative values."""
        table = table.copy()
        table["date"] = pd.to_datetime(table["date"], errors="coerce")
        bad_dates = table["date"].isna()
        if bad_dates.any():
            message = f"dropped {int(bad_dates.sum())} rows with invalid dates"
            logger.warning(message)
            self.anomalies.append(message)
            table = table[~bad_dates]
        if table.empty:
            raise ValueError("no rows with valid dates")

        for field in NUMERIC_FIELDS:
            values = pd.to_numeric(table[field], errors="coerce").astype(float)
            n_missing = int(values.isna().sum())
            if n_missing:
                message = f"{field}: {n_missing} missing values filled by forward fill / 0"
                logger.warning(message)
                self.anomalies.append(message)
                values = values.ffill().fillna(0.0)
            n_negative = int((values < 0).sum())
            if n_negative:
                message = f"{field}: {n_negative} negative values set to 0"
                logger.warning(message)
                self.anomalies.append(message)
                values = values.mask(values < 0, 0.0)
            table[field] = values

        table = table.sort_values("date").drop_duplicates("date", keep="last")
        table = table.reset_index(drop=True)
        for field in CUMULATIVE_FIELDS:
            raw = table[field].to_numpy(dtype=float)
            fixed = np.maximum.accumulate(raw)
            changes = int(np.sum(fixed != raw))
            if changes:
                message = f"{field}: {changes} non-monotone values corrected"
                logger.warning(message)
                self.anomalies.append(message)
            table[field] = fixed
        return table

    # ------------------------------------------------------------ preprocessing
    def preprocess(self, population_n, incubation_days=5):
        """Compute daily S, E, I, R. Returns and stores the DataFrame in ``processed``."""
        if self.raw_data is None:
            raise ValueError("no raw data loaded; call load_raw_data() successfully first")
        population = check_positive_int("population_n", population_n)
        incubation = check_positive_int("incubation_days", incubation_days)

        confirmed = self.raw_data["cumulative_confirmed"].to_numpy(dtype=float)
        removed = (
            self.raw_data["cumulative_deaths"].to_numpy(dtype=float)
            + self.raw_data["cumulative_recovered"].to_numpy(dtype=float)
        )
        n = len(confirmed)
        infected = np.clip(confirmed - removed, 0.0, None)
        future_index = np.minimum(np.arange(n) + incubation, n - 1)
        exposed = np.clip(confirmed[future_index] - confirmed, 0.0, None)
        exposed = np.minimum(exposed, np.clip(population - confirmed, 0.0, None))
        susceptible = np.clip(population - confirmed - exposed, 0.0, None)

        self.processed = pd.DataFrame({
            "day": np.arange(n),
            "date": self.raw_data["date"].to_numpy(),
            "S": susceptible,
            "E": exposed,
            "I": infected,
            "R": removed,
        })
        return self.processed

    # ------------------------------------------------------------------ export
    def save_processed(self, data_dir):
        """Write s.txt, e.txt, i.txt, r.txt into ``data_dir``. Returns {name: path}."""
        if self.processed is None:
            raise ValueError("preprocess() must be called before save_processed()")
        os.makedirs(data_dir, exist_ok=True)
        written = {}
        for name, column in PROCESSED_FILES:
            path = os.path.join(data_dir, f"{name}.txt")
            values = self.processed[column].to_numpy(dtype=float)
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("day\tdate\tvalue\n")
                for day, date, value in zip(self.processed["day"], self.processed["date"], values):
                    handle.write(f"{int(day)}\t{pd.Timestamp(date).date()}\t{value:.4f}\n")
            written[name] = path
        return written

    def write_matching_log(self, path):
        """Write the column matching log as text."""
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("original_column\tmatched_field\ttimestamp\n")
            for log in self.matching_logs:
                handle.write(f"{log.original_column}\t{log.matched_field}\t{log.timestamp:%Y-%m-%d %H:%M:%S}\n")
            for field in self.unmatched_fields:
                handle.write(f"<none>\t{field}\tunmatched\n")
        return path
