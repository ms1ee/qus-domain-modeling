"""Real-data loading, automatic column matching and preprocessing.

The Hubei COVID-19 workbook (data/epidemic_data.xlsx) may use Chinese or
English headers, underscores or spaces, and mixed case. :class:`ColumnMatcher`
maps each source column to one of the four standard fields and records every
decision in a matching log. The header row is searched among the first few
rows so that title or notes rows above the table do not prevent matching.
"""

from __future__ import annotations

import datetime as _dt
import difflib
import logging
import os
import re
from dataclasses import dataclass
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

LOGGER = logging.getLogger(__name__)

STANDARD_FIELDS = ("date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
NUMERIC_FIELDS = STANDARD_FIELDS[1:]

FIELD_ALIASES: Dict[str, List[str]] = {
    "date": ["date", "日期", "统计日期", "time", "report_date", "reportdate", "day"],
    "cumulative_confirmed": ["cumulative_confirmed", "cum_confirmed", "total_confirmed",
                             "confirmed", "confirmed_cases", "累计确诊", "累计确诊病例",
                             "确诊", "累计确诊人数"],
    "cumulative_deaths": ["cumulative_deaths", "cum_deaths", "total_deaths", "deaths",
                          "death", "累计死亡", "死亡", "累计死亡人数"],
    "cumulative_recovered": ["cumulative_recovered", "cum_recovered", "recovered",
                             "discharges", "discharged", "cumulative_discharges", "cured",
                             "累计治愈", "治愈", "累计出院", "出院"],
}

FUZZY_THRESHOLD = 0.6
ACCURACY_THRESHOLD = 0.9
MAX_HEADER_ROW = 5


def normalize_column_name(name: object) -> str:
    """Lower-case a name and remove spaces, underscores and punctuation."""
    return re.sub(r"[\W_]+", "", str(name).strip().lower())


def column_match_score(column: object, alias: str) -> float:
    """Similarity in [0, 1] between a source column name and a known alias."""
    col = normalize_column_name(column)
    ali = normalize_column_name(alias)
    if not col or not ali:
        return 0.0
    if col == ali:
        return 1.0
    if (ali in col or col in ali) and min(len(col), len(ali)) >= 3:
        return 0.9
    return difflib.SequenceMatcher(None, col, ali).ratio()


@dataclass
class ColumnMapping:
    """A source column matched to a standard field."""

    source_column_name: str
    standard_field: str
    match_score: float


@dataclass
class MatchingLog:
    """One timestamped log message produced during processing."""

    timestamp: _dt.datetime
    message: str


class ColumnMatcher:
    """Matches source column names to standard fields and reports mapping accuracy."""

    def __init__(self, accuracy_threshold: float = ACCURACY_THRESHOLD):
        self.accuracy_threshold = accuracy_threshold
        self.achieved_accuracy = 0.0
        self.logs: List[MatchingLog] = []

    def log(self, message: str, level: int = logging.INFO) -> None:
        """Store a message and forward it to the module logger."""
        self.logs.append(MatchingLog(_dt.datetime.now(), message))
        LOGGER.log(level, message)

    def match(self, columns: List[str], verbose: bool = True) -> List[ColumnMapping]:
        """Greedy one-to-one matching of columns to standard fields (best scores first)."""
        candidates = []
        for column in columns:
            for field, aliases in FIELD_ALIASES.items():
                best = max(column_match_score(column, alias) for alias in aliases)
                if best >= FUZZY_THRESHOLD:
                    candidates.append((best, str(column), field))
        candidates.sort(key=lambda item: item[0], reverse=True)

        used_columns, used_fields, mappings = set(), set(), []
        for score, column, field in candidates:
            if column in used_columns or field in used_fields:
                continue
            mappings.append(ColumnMapping(column, field, round(score, 4)))
            used_columns.add(column)
            used_fields.add(field)
            if verbose:
                self.log(f"matched column '{column}' -> '{field}' (score {score:.2f})")

        self.achieved_accuracy = len(used_fields) / len(STANDARD_FIELDS)
        if verbose:
            for field in STANDARD_FIELDS:
                if field not in used_fields:
                    self.log(f"no source column matched standard field '{field}'", logging.WARNING)
            self.log(f"column mapping accuracy {self.achieved_accuracy:.0%} "
                     f"(threshold {self.accuracy_threshold:.0%})")
            if self.achieved_accuracy < self.accuracy_threshold:
                self.log("mapping accuracy is below the threshold", logging.WARNING)
        return mappings


class DataProcessor:
    """Loads the Hubei COVID-19 workbook and derives daily S, E, I, R series."""

    def __init__(self, population: int = 58500000):
        self.population = population
        self.raw_data: Optional[pd.DataFrame] = None
        self.column_matcher = ColumnMatcher()
        self.column_mappings: List[ColumnMapping] = []
        self.daily_states: Optional[pd.DataFrame] = None
        self.source_path: Optional[str] = None

    @property
    def matching_logs(self) -> List[str]:
        """Messages of the matching and loading log, in order."""
        return [entry.message for entry in self.column_matcher.logs]

    def _read_table(self, path: str):
        """Return (frame, mappings) for the first header row that matches all fields.

        Header rows 0 to MAX_HEADER_ROW are tried in order. If none matches,
        the mappings of the first attempt are returned.
        """
        first_frame = None
        first_mappings = None
        for header_row in range(MAX_HEADER_ROW + 1):
            frame = pd.read_excel(path, engine="openpyxl", header=header_row)
            if frame.empty:
                continue
            mappings = self.column_matcher.match([str(c) for c in frame.columns], verbose=False)
            if first_frame is None:
                first_frame, first_mappings = frame, mappings
            if {m.standard_field for m in mappings} == set(STANDARD_FIELDS):
                self.column_matcher.log(f"header found at row {header_row + 1}")
                return frame, mappings
        if first_frame is None:
            return None, []
        return first_frame, first_mappings

    def load_raw_data(self, path: str) -> bool:
        """Load and standardize the workbook.

        Returns False (with ``raw_data`` left as None) when the file cannot be
        read or required fields cannot be matched.
        """
        self.raw_data = None
        self.source_path = path
        if not path or not os.path.isfile(path):
            self.column_matcher.log(f"raw data file not found: {path}", logging.ERROR)
            return False
        try:
            frame, mappings = self._read_table(path)
        except Exception as exc:  # pandas/openpyxl raise many exception types for bad files
            self.column_matcher.log(f"cannot read Excel file '{path}': {exc}", logging.ERROR)
            return False
        if frame is None:
            self.column_matcher.log("the Excel file contains no data rows", logging.ERROR)
            return False
        self.column_matcher.log(f"loaded {len(frame)} rows x {frame.shape[1]} columns from {path}")

        # Re-run the matcher with logging so that the final mapping decisions are recorded.
        mappings = self.column_matcher.match([str(c) for c in frame.columns])
        self.column_mappings = mappings
        matched = {m.standard_field for m in mappings}
        missing = [f for f in STANDARD_FIELDS if f not in matched]
        if missing:
            self.column_matcher.log(f"missing required fields: {missing}", logging.ERROR)
            return False

        original = {str(c): c for c in frame.columns}
        source = {m.standard_field: original[m.source_column_name] for m in mappings}
        table = pd.DataFrame({field: frame[source[field]] for field in STANDARD_FIELDS})

        table["date"] = pd.to_datetime(table["date"], errors="coerce")
        invalid_dates = int(table["date"].isna().sum())
        if invalid_dates:
            self.column_matcher.log(f"dropped {invalid_dates} rows with invalid dates", logging.WARNING)
        table = (table.dropna(subset=["date"]).sort_values("date")
                 .drop_duplicates("date").reset_index(drop=True))

        for field in NUMERIC_FIELDS:
            values = pd.to_numeric(table[field], errors="coerce")
            missing_values = int(values.isna().sum())
            if missing_values:
                self.column_matcher.log(f"'{field}' has {missing_values} missing/non-numeric values; "
                                        "interpolated", logging.WARNING)
            values = values.interpolate(limit_direction="both").fillna(0.0)
            negatives = int((values < 0).sum())
            if negatives:
                self.column_matcher.log(f"'{field}' has {negatives} negative values; clipped to 0",
                                        logging.WARNING)
                values = values.clip(lower=0.0)
            decreasing = int((values.diff() < 0).sum())
            if decreasing:
                self.column_matcher.log(f"cumulative series '{field}' decreases {decreasing} times; "
                                        "enforced as non-decreasing", logging.WARNING)
            table[field] = np.maximum.accumulate(values.to_numpy(dtype=float)).round().astype(np.int64)

        inconsistent = int((table["cumulative_confirmed"]
                            < table["cumulative_deaths"] + table["cumulative_recovered"]).sum())
        if inconsistent:
            self.column_matcher.log(f"{inconsistent} rows have deaths+recovered > confirmed", logging.WARNING)
        if table.empty:
            self.column_matcher.log("no valid records after cleaning", logging.ERROR)
            return False
        self.raw_data = table
        return True

    def compute_daily_states(self, population: Optional[int] = None) -> pd.DataFrame:
        """Derive daily S, E, I, R from the cumulative series.

        S = N - cumulative confirmed; I = confirmed - deaths - recovered (active cases);
        R = deaths + recovered; E = daily new confirmed cases (incidence proxy).
        """
        if self.raw_data is None:
            raise RuntimeError("no data loaded; call load_raw_data() successfully first")
        N = float(population if population is not None else self.population)
        data = self.raw_data
        confirmed = data["cumulative_confirmed"].to_numpy(dtype=float)
        removed = (data["cumulative_deaths"] + data["cumulative_recovered"]).to_numpy(dtype=float)
        states = pd.DataFrame({
            "date": data["date"],
            "S": np.clip(N - confirmed, 0.0, None),
            "E": np.clip(np.diff(confirmed, prepend=confirmed[0]), 0.0, None),
            "I": np.clip(confirmed - removed, 0.0, None),
            "R": removed,
        })
        self.daily_states = states
        return states

    def save_state_files(self, output_dir: str) -> Dict[str, str]:
        """Write s.txt, i.txt, r.txt and e.txt (one value per day) into ``output_dir``."""
        if self.daily_states is None:
            self.compute_daily_states()
        os.makedirs(output_dir, exist_ok=True)
        first = self.daily_states["date"].iloc[0]
        last = self.daily_states["date"].iloc[-1]
        written = {}
        for file_stem, column in (("s", "S"), ("i", "I"), ("r", "R"), ("e", "E")):
            path = os.path.join(output_dir, f"{file_stem}.txt")
            np.savetxt(path, self.daily_states[column].to_numpy(dtype=float), fmt="%.6f",
                       header=f"Daily {column} for Hubei Province, one value per day "
                              f"({first.date()} to {last.date()})")
            written[column] = path
        return written
