"""Hubei COVID-19 data access: loading Excel/CSV files, automatic column matching,
integrity checks, daily S/E/I/R derivation and standardized text output."""

import difflib
import logging
import os
import re
from dataclasses import dataclass
from datetime import datetime

import numpy as np
import pandas as pd

from config import HUBEI_POPULATION, write_text_lines

LOGGER = logging.getLogger(__name__)

# Standard field name -> accepted aliases (mixed Chinese/English, underscores, spaces, case)
STANDARD_FIELDS = {
    "date": ["date", "日期", "report_date", "report date", "dt", "day"],
    "cumulative_confirmed": [
        "cumulative_confirmed",
        "cumulative confirmed",
        "累计确诊",
        "累计确诊病例",
        "total_confirmed",
        "confirmed_total",
    ],
    "cumulative_deaths": [
        "cumulative_deaths",
        "cumulative death",
        "累计死亡",
        "累计死亡病例",
        "total_deaths",
        "deaths_total",
        "deaths",
    ],
    "cumulative_recovered": [
        "cumulative_recovered",
        "cumulative recovered",
        "累计治愈",
        "累计治愈病例",
        "累计出院",
        "cumulative_discharged",
        "discharges",
        "recovered",
    ],
}
REQUIRED_FIELDS = tuple(STANDARD_FIELDS.keys())
FUZZY_THRESHOLD = 0.8
CONTAINMENT_SCORE = 0.85
MIN_CONTAINMENT_LENGTH = 4
NEW_CASE_MARKERS = ("new", "daily", "新增", "当日", "每日")
EXPECTED_ROW_COUNT = 77
MIN_MAPPING_ACCURACY = 0.9


@dataclass
class ColumnMapping:
    """A matched pair of source column and standard field."""

    source_column_name: str
    standard_field_name: str
    match_accuracy: float


@dataclass
class MatchLog:
    """A timestamped log message produced during loading and column matching."""

    timestamp: datetime
    message: str


def _compact(name):
    """Lower-case a name and remove separators (underscores, spaces, hyphens, dots, slashes)."""
    return re.sub(r"[\s_\-./]+", "", str(name).strip().lower())


def _similarity(a, b):
    """Similarity score in [0, 1] between two compacted names."""
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    shorter = min(len(a), len(b))
    if shorter >= MIN_CONTAINMENT_LENGTH and (a in b or b in a):
        return CONTAINMENT_SCORE
    return difflib.SequenceMatcher(None, a, b).ratio()


class DataProcessor:
    """Loads the epidemic table and derives standardized daily compartments."""

    def __init__(self):
        self.raw_data = None
        self.source_path = None
        self.column_mappings = []
        self.match_log = []
        self.mapping_accuracy = 0.0
        self.daily_states = None

    def _log(self, message, level=logging.INFO):
        """Write a message to the logger and keep it in match_log."""
        LOGGER.log(level, message)
        self.match_log.append(MatchLog(datetime.now(), message))

    def match_columns(self, columns):
        """Map source column names onto the standard fields.

        Each source column is scored against every alias of every standard field
        (exact match, containment, or fuzzy ratio).  Assignments are made greedily
        from the highest score, each column and field being used at most once.
        Returns the list of ColumnMapping objects.
        """
        candidates = []
        for source in columns:
            src_key = _compact(source)
            if not src_key:
                continue
            if any(marker in src_key for marker in NEW_CASE_MARKERS):
                self._log(f"column '{source}' looks like a daily (non-cumulative) field; ignored", logging.DEBUG)
                continue
            for standard, aliases in STANDARD_FIELDS.items():
                best_score, best_alias = 0.0, ""
                for alias in aliases:
                    score = _similarity(src_key, _compact(alias))
                    if score > best_score:
                        best_score, best_alias = score, alias
                candidates.append((best_score, str(source), standard, best_alias))

        candidates.sort(key=lambda item: item[0], reverse=True)
        used_sources, used_standards, mappings = set(), set(), []
        for score, source, standard, alias in candidates:
            if score < FUZZY_THRESHOLD:
                break
            if source in used_sources or standard in used_standards:
                continue
            used_sources.add(source)
            used_standards.add(standard)
            mappings.append(ColumnMapping(source, standard, round(score, 3)))
            self._log(f"matched column '{source}' -> '{standard}' (accuracy {score:.2f}, alias '{alias}')")

        for standard in STANDARD_FIELDS:
            if standard not in used_standards:
                self._log(f"no source column matched standard field '{standard}'", logging.WARNING)
        for source in columns:
            if str(source) not in used_sources:
                self._log(f"source column '{source}' is not used", logging.DEBUG)

        self.mapping_accuracy = len(used_standards) / len(STANDARD_FIELDS)
        self._log(f"column mapping accuracy: {self.mapping_accuracy:.0%}")
        if self.mapping_accuracy < MIN_MAPPING_ACCURACY:
            self._log("column mapping accuracy is below the 90% target", logging.WARNING)
        self.column_mappings = mappings
        return mappings

    def load_raw_data(self, path):
        """Load the epidemic table from Excel (or CSV) and standardize the key columns.

        Returns True on success.  Returns False and leaves raw_data as None when the
        file cannot be read or required fields cannot be matched.
        """
        self.raw_data = None
        self.match_log = []
        if not path or not os.path.isfile(path):
            self._log(f"data file not found: {path}", logging.ERROR)
            return False
        try:
            if str(path).lower().endswith(".csv"):
                df = pd.read_csv(path)
            else:
                df = pd.read_excel(path, engine="openpyxl")
        except Exception as exc:  # any read failure means the file cannot be loaded
            self._log(f"failed to read {path}: {exc}", logging.ERROR)
            return False
        if df is None or df.empty:
            self._log("data file contains no rows", logging.ERROR)
            return False

        self.source_path = path
        self._log(f"loaded {len(df)} rows x {df.shape[1]} columns from {path}")
        if len(df) != EXPECTED_ROW_COUNT:
            self._log(f"row count {len(df)} differs from the expected {EXPECTED_ROW_COUNT}", logging.WARNING)

        mappings = self.match_columns([str(c) for c in df.columns])
        df.columns = [str(c) for c in df.columns]
        rename = {m.source_column_name: m.standard_field_name for m in mappings}
        missing = [f for f in REQUIRED_FIELDS if f not in rename.values()]
        if missing:
            self._log(f"required fields missing, cannot load: {missing}", logging.ERROR)
            return False

        df = df.rename(columns=rename)
        df = df.loc[:, ~df.columns.duplicated()]
        df = df[list(rename.values()) + [c for c in df.columns if c not in rename.values()]]

        df["date"] = pd.to_datetime(df["date"], errors="coerce")
        bad_dates = int(df["date"].isna().sum())
        if bad_dates:
            self._log(f"{bad_dates} rows with invalid dates were removed", logging.WARNING)
            df = df.dropna(subset=["date"])

        for field in REQUIRED_FIELDS[1:]:
            df[field] = pd.to_numeric(df[field], errors="coerce")
            missing_values = int(df[field].isna().sum())
            if missing_values:
                self._log(f"{missing_values} missing values in '{field}' filled by interpolation", logging.WARNING)
                df[field] = df[field].interpolate(limit_direction="both").fillna(0.0)

        if df.empty:
            self._log("no valid rows after cleaning", logging.ERROR)
            return False

        df = df.sort_values("date").reset_index(drop=True)
        self.raw_data = df
        for issue in self.check_integrity():
            self._log(issue, logging.WARNING)
        return True

    def check_integrity(self):
        """Return a list of data integrity issues (empty list when the data is clean)."""
        if self.raw_data is None:
            return ["no data loaded"]
        df = self.raw_data
        issues = []
        for field in REQUIRED_FIELDS[1:]:
            negatives = int((df[field] < 0).sum())
            if negatives:
                issues.append(f"integrity: {negatives} negative values in '{field}'")
        for field in REQUIRED_FIELDS[1:]:
            drops = int((np.diff(df[field].to_numpy(dtype=float)) < 0).sum())
            if drops:
                issues.append(f"integrity: cumulative '{field}' decreases on {drops} day(s)")
        removed_over = int(
            (df["cumulative_deaths"] + df["cumulative_recovered"] > df["cumulative_confirmed"]).sum()
        )
        if removed_over:
            issues.append(f"integrity: deaths + recoveries exceed confirmed cases on {removed_over} day(s)")
        if df["date"].duplicated().any():
            issues.append("integrity: duplicated dates found")
        return issues

    def compute_daily_states(self, population=HUBEI_POPULATION, latent_days=5):
        """Derive daily S, E, I, R series from the cumulative counts.

        R = cumulative deaths + cumulative recovered.
        Active cases A = cumulative confirmed - R (non-negative).
        E = min(A, sum of new cases over the last latent_days days)  (estimated latent cases).
        I = A - E.
        S = population - cumulative confirmed.
        Hence S + E + I + R = population on every day.
        Returns a DataFrame with columns date, S, E, I, R, new_cases.
        """
        if self.raw_data is None:
            raise ValueError("no data loaded; call load_raw_data() first")
        if population <= 0 or latent_days <= 0:
            raise ValueError("population and latent_days must be positive")
        df = self.raw_data
        confirmed = df["cumulative_confirmed"].to_numpy(dtype=float)
        removed = df["cumulative_deaths"].to_numpy(dtype=float) + df["cumulative_recovered"].to_numpy(dtype=float)

        active = np.clip(confirmed - removed, 0.0, None)
        new_cases = np.clip(np.diff(confirmed, prepend=confirmed[0]), 0.0, None)
        window = pd.Series(new_cases).rolling(int(latent_days), min_periods=1).sum().to_numpy()
        exposed = np.minimum(active, window)
        infectious = active - exposed
        susceptible = np.clip(float(population) - confirmed, 0.0, None)

        daily = pd.DataFrame(
            {
                "date": df["date"].dt.strftime("%Y-%m-%d").to_numpy(),
                "S": susceptible,
                "E": exposed,
                "I": infectious,
                "R": removed,
                "new_cases": new_cases,
            }
        )
        self.daily_states = daily
        return daily

    def write_processed_files(self, daily, output_dir):
        """Write s.txt, e.txt, i.txt and r.txt (tab separated: date and value).

        Returns a dict mapping compartment name to the written file path.
        """
        if daily is None or daily.empty:
            raise ValueError("no daily states to write")
        os.makedirs(output_dir, exist_ok=True)
        paths = {}
        for column, file_name in (("S", "s.txt"), ("E", "e.txt"), ("I", "i.txt"), ("R", "r.txt")):
            lines = [f"date\t{column}"]
            lines += [f"{d}\t{v:.4f}" for d, v in zip(daily["date"], daily[column])]
            paths[column] = write_text_lines(os.path.join(output_dir, file_name), lines)
        return paths

    def write_match_log(self, path):
        """Write the column matching and data-processing log to a text file."""
        lines = [f"{entry.timestamp:%Y-%m-%d %H:%M:%S}  {entry.message}" for entry in self.match_log]
        return write_text_lines(path, lines or ["(no log entries)"])
