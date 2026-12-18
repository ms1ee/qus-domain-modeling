"""Real-data loading, automatic column matching, integrity checks and
preprocessing of the Hubei Province COVID-19 data set.

Preprocessing derives daily compartments:
  * R = cumulative deaths + cumulative discharges
  * I = cumulative confirmed - R (active infectious cases)
  * E = new confirmed cases x incubation_days (approximation of latent cases)
  * S = N - E - I - R, so that S + E + I + R = N at every date.
"""

from __future__ import annotations

import datetime as dt
import difflib
import logging
import os
import re
from dataclasses import dataclass

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

STANDARD_FIELDS = {
    "date": ["date", "日期", "报告日期", "report_date", "dates", "time", "时间", "day", "report date"],
    "cumulative_confirmed": ["cumulative_confirmed", "累计确诊", "累计确诊病例",
                             "confirmed_cumulative", "total_confirmed", "ljqz",
                             "confirmed", "确诊", "cum_confirmed", "cumulative confirmed"],
    "cumulative_deaths": ["cumulative_deaths", "累计死亡", "累计死亡病例", "deaths",
                          "death", "total_deaths", "death_cumulative", "死亡",
                          "cum_deaths", "cumulative deaths"],
    "cumulative_recovered": ["cumulative_recovered", "累计出院", "累计治愈", "出院",
                             "discharges", "discharge", "recovered", "cured", "治愈",
                             "cum_recovered", "total_recovered", "cumulative discharges"],
}
REQUIRED_FIELDS = tuple(STANDARD_FIELDS.keys())
CUMULATIVE_FIELDS = REQUIRED_FIELDS[1:]
NEW_CASE_MARKERS = ("new", "daily", "新增", "增加", "当日", "每日")
MATCH_THRESHOLD = 0.75
CONTAINMENT_SCORE = 0.9
MIN_MAPPING_ACCURACY = 0.9
EXPECTED_ROWS = 77


@dataclass
class ColumnMapping:
    """Mapping from a source column to a standard field."""

    source_column_name: str
    standard_field_name: str
    match_accuracy: float


@dataclass
class MatchingLog:
    """One entry of the column matching log."""

    timestamp: dt.datetime
    message: str
    matched_count: int


def normalize_column_name(name) -> str:
    """Lower-case a column name and strip separators, spaces and brackets."""
    text = str(name).strip().lower()
    return re.sub(r"[\s_\-\.\(\)\[\]（）【】/:]+", "", text)


class DataProcessor:
    """Load, match, validate and preprocess the epidemic data set."""

    def __init__(self, population: float = 58500000, incubation_days: float = 5.0):
        if population <= 0:
            raise ValueError("population must be positive")
        if incubation_days <= 0:
            raise ValueError("incubation_days must be positive")
        self.population = float(population)
        self.incubation_days = float(incubation_days)
        self.raw_data: pd.DataFrame | None = None
        self.column_mappings: list[ColumnMapping] = []
        self.matching_logs: list[MatchingLog] = []
        self.integrity_issues: list[str] = []
        self.mapping_accuracy = 0.0
        self.processed: pd.DataFrame | None = None

    def _log(self, message: str, matched_count: int) -> None:
        self.matching_logs.append(MatchingLog(dt.datetime.now(), message, matched_count))
        logger.info(message)

    @staticmethod
    def _score(norm: str, alias: str) -> float:
        """Similarity between a normalised column name and a normalised alias."""
        if norm == alias:
            return 1.0
        if any(marker in norm for marker in NEW_CASE_MARKERS):
            return 0.0  # daily-increment columns must not match cumulative fields
        if len(alias) >= 4 and alias in norm:
            return CONTAINMENT_SCORE
        return difflib.SequenceMatcher(None, norm, alias).ratio()

    def match_columns(self, columns) -> list[ColumnMapping]:
        """Match source column names to standard fields (greedy by score)."""
        candidates = []
        for column in columns:
            norm = normalize_column_name(column)
            if not norm:
                continue
            for field_name, aliases in STANDARD_FIELDS.items():
                for alias in aliases:
                    score = self._score(norm, normalize_column_name(alias))
                    if score >= MATCH_THRESHOLD:
                        candidates.append((score, str(column), field_name))
        candidates.sort(key=lambda item: -item[0])
        used_columns, used_fields, mappings = set(), set(), []
        for score, column, field_name in candidates:
            if column in used_columns or field_name in used_fields:
                continue
            used_columns.add(column)
            used_fields.add(field_name)
            mappings.append(ColumnMapping(column, field_name, round(score, 3)))
            self._log(f"Matched column '{column}' -> '{field_name}' (accuracy {score:.2f})",
                      len(mappings))
        for field_name in REQUIRED_FIELDS:
            if field_name not in used_fields:
                self._log(f"No source column matched standard field '{field_name}'", len(mappings))
        self.column_mappings = mappings
        self.mapping_accuracy = len(mappings) / len(REQUIRED_FIELDS)
        if self.mapping_accuracy < MIN_MAPPING_ACCURACY:
            logger.warning("Column mapping accuracy %.0f%% is below %.0f%%",
                           100 * self.mapping_accuracy, 100 * MIN_MAPPING_ACCURACY)
        return mappings

    def standardize(self, frame: pd.DataFrame) -> pd.DataFrame:
        """Rename matched columns to the standard field names and coerce types."""
        frame = frame.copy()
        frame.columns = [str(c) for c in frame.columns]
        mappings = self.match_columns(list(frame.columns))
        out = pd.DataFrame(index=frame.index)
        for field_name in REQUIRED_FIELDS:
            sources = [m.source_column_name for m in mappings
                       if m.standard_field_name == field_name]
            if sources:
                out[field_name] = frame[sources[0]]
            elif field_name == "date":
                out[field_name] = pd.date_range("2020-01-10", periods=len(frame))
                logger.warning("No date column found; using a synthetic daily index")
            else:
                out[field_name] = np.nan
        out["date"] = pd.to_datetime(out["date"], errors="coerce")
        for field_name in CUMULATIVE_FIELDS:
            out[field_name] = pd.to_numeric(out[field_name], errors="coerce")
        out = out.sort_values("date", kind="stable", na_position="last").reset_index(drop=True)
        return out[list(REQUIRED_FIELDS)]

    def load_raw_data(self, path: str) -> bool:
        """Load an Excel or CSV file. Returns False (raw_data stays None) on failure."""
        self.raw_data = None
        if not path or not os.path.exists(path):
            logger.error("Data file not found: %s", path)
            return False
        try:
            if path.lower().endswith(".csv"):
                frame = pd.read_csv(path)
            else:
                frame = pd.read_excel(path, engine="openpyxl")
        except Exception as exc:  # pandas raises many exception types
            logger.error("Could not load data file %s: %s", path, exc)
            return False
        if frame is None or frame.empty:
            logger.error("Data file %s contains no rows", path)
            return False
        self.raw_data = self.standardize(frame)
        logger.info("Loaded %d rows from %s", len(self.raw_data), path)
        return True

    def validate_integrity(self) -> list:
        """Check the loaded table for missing, negative and decreasing values."""
        issues = []
        if self.raw_data is None:
            self.integrity_issues = ["no data loaded"]
            return list(self.integrity_issues)
        df = self.raw_data
        if len(df) != EXPECTED_ROWS:
            issues.append(f"expected {EXPECTED_ROWS} rows, found {len(df)}")
        if df["date"].isna().any():
            issues.append(f"date: {int(df['date'].isna().sum())} unparseable values")
        for field_name in CUMULATIVE_FIELDS:
            column = df[field_name]
            if column.isna().any():
                issues.append(f"{field_name}: {int(column.isna().sum())} missing values")
            if (column < 0).any():
                issues.append(f"{field_name}: {int((column < 0).sum())} negative values")
            if (column.diff() < 0).any():
                issues.append(f"{field_name}: cumulative series decreases "
                              f"{int((column.diff() < 0).sum())} times")
        self.integrity_issues = issues
        for issue in issues:
            logger.warning("Data integrity issue: %s", issue)
        return list(issues)

    def preprocess(self) -> pd.DataFrame:
        """Compute daily S, E, I, R from the cumulative series."""
        if self.raw_data is None:
            raise ValueError("No raw data loaded; call load_raw_data() first")
        self.validate_integrity()
        df = self.raw_data.copy()
        for field_name in CUMULATIVE_FIELDS:
            series = df[field_name].interpolate(limit_direction="both").fillna(0.0)
            df[field_name] = series.clip(lower=0.0).cummax()
        population = self.population
        confirmed = df["cumulative_confirmed"].to_numpy(float)
        deaths = df["cumulative_deaths"].to_numpy(float)
        recovered = df["cumulative_recovered"].to_numpy(float)
        new_cases = np.maximum(np.diff(confirmed, prepend=0.0), 0.0)
        exposed = np.minimum(new_cases * self.incubation_days,
                             np.maximum(population - confirmed, 0.0))
        removed = deaths + recovered
        infectious = np.clip(confirmed - removed, 0.0, None)
        susceptible = np.maximum(population - exposed - infectious - removed, 0.0)
        self.processed = pd.DataFrame({
            "date": df["date"].to_numpy(),
            "cumulative_confirmed": confirmed,
            "cumulative_deaths": deaths,
            "cumulative_recovered": recovered,
            "dailyS": susceptible,
            "dailyE": exposed,
            "dailyI": infectious,
            "dailyR": removed,
        })
        return self.processed

    def check_consistency(self) -> float:
        """Maximum deviation of S+E+I+R from the population (should be ~0)."""
        if self.processed is None:
            raise ValueError("preprocess() has not been run")
        total = self.processed[["dailyS", "dailyE", "dailyI", "dailyR"]].sum(axis=1)
        return float(np.max(np.abs(total - self.population)))

    def save_outputs(self, data_dir: str, raw_csv_path: str | None = None) -> dict:
        """Write s.txt, i.txt, r.txt, e.txt, processed CSV and raw CSV."""
        if self.processed is None:
            raise ValueError("preprocess() has not been run")
        os.makedirs(data_dir, exist_ok=True)
        paths = {}
        for name, column in (("s.txt", "dailyS"), ("i.txt", "dailyI"),
                             ("r.txt", "dailyR"), ("e.txt", "dailyE")):
            path = os.path.join(data_dir, name)
            np.savetxt(path, self.processed[column].to_numpy(float), fmt="%.4f")
            paths[name] = path
        processed_path = os.path.join(data_dir, "processed_data.csv")
        self.processed.to_csv(processed_path, index=False)
        paths["processed_data.csv"] = processed_path
        if raw_csv_path and self.raw_data is not None:
            self.raw_data.to_csv(raw_csv_path, index=False)
            paths["raw_data.csv"] = raw_csv_path
        return paths

    def write_matching_log(self, path: str) -> str:
        """Write the column matching log and mapping accuracy to a text file."""
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("Column matching log\n")
            for entry in self.matching_logs:
                handle.write(f"{entry.timestamp.isoformat()} | matched={entry.matched_count} "
                             f"| {entry.message}\n")
            handle.write(f"\nMapping accuracy: {self.mapping_accuracy:.2%}\n")
            for mapping in self.column_mappings:
                handle.write(f"  {mapping.source_column_name} -> {mapping.standard_field_name} "
                             f"(accuracy {mapping.match_accuracy:.2f})\n")
        return path
