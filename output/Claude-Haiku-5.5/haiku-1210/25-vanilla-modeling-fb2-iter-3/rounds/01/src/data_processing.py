"""Data loading, automatic column matching, integrity checks and preprocessing
for Hubei Province COVID-19 data."""

from __future__ import annotations

import difflib
import logging
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Sequence

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

DEFAULT_POPULATION = 58_500_000
EXPECTED_ROWS = 77
FUZZY_THRESHOLD = 0.6
CONTAINMENT_CONFIDENCE = 0.85
LATENT_DAYS = 10

STANDARD_FIELDS: dict[str, tuple[str, ...]] = {
    "date": ("date", "日期", "报告日期", "report_date", "reportdate", "dt"),
    "cumulative_confirmed": ("cumulative_confirmed", "cumulative confirmed", "累计确诊",
                             "累计确诊病例", "total_confirmed", "confirmed_cumulative",
                             "确诊", "confirmed", "cumulativeConfirmed"),
    "cumulative_deaths": ("cumulative_deaths", "cumulative deaths", "累计死亡",
                          "死亡", "deaths", "total_deaths", "death"),
    "cumulative_recovered": ("cumulative_recovered", "累计出院", "出院", "累计治愈",
                             "治愈", "recovered", "discharged", "cumulative_discharges",
                             "discharges"),
}
REQUIRED_FIELDS = tuple(STANDARD_FIELDS)
NUMERIC_FIELDS = ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")


@dataclass
class ColumnMapping:
    """A source column matched to a standard field."""

    source_column_name: str
    standard_field_name: str
    match_confidence: float


@dataclass
class MatchingLog:
    """One log entry produced while processing a data file."""

    log_timestamp: datetime
    match_accuracy: float
    message: str


def compact_name(name: object) -> str:
    """Normalize a column name: lower case, without spaces, underscores, dashes or dots."""
    return re.sub(r"[\s_\-./()]+", "", str(name).strip().lower())


class ColumnMatcher:
    """Maps arbitrary column names to standard fields.

    Matching strategy per (column, field) pair, best score wins:
      1.0  normalized names are identical (case, spaces, underscores ignored)
      0.85 one normalized name contains the other (length >= 3)
      else a difflib similarity ratio; pairs below the threshold are discarded.
    Assignment is greedy by score, so each column and each field is used once.
    """

    def __init__(self, field_aliases: dict[str, tuple[str, ...]] | None = None,
                 threshold: float = FUZZY_THRESHOLD) -> None:
        self.field_aliases = field_aliases or STANDARD_FIELDS
        self.threshold = threshold

    def _score(self, source_key: str, alias_key: str) -> float:
        if source_key == alias_key:
            return 1.0
        if len(alias_key) >= 3 and len(source_key) >= 3 and (
                alias_key in source_key or source_key in alias_key):
            return CONTAINMENT_CONFIDENCE
        return difflib.SequenceMatcher(None, source_key, alias_key).ratio()

    def match(self, columns: Sequence[object]) -> tuple[list[ColumnMapping], list[str], float]:
        """Return (mappings, log messages, matching accuracy = matched required fields / total)."""
        candidates: list[tuple[float, object, str]] = []
        for column in columns:
            source_key = compact_name(column)
            for field_name, aliases in self.field_aliases.items():
                best = max(self._score(source_key, compact_name(alias)) for alias in aliases)
                if best >= self.threshold:
                    candidates.append((best, column, field_name))
        candidates.sort(key=lambda item: item[0], reverse=True)

        mappings: list[ColumnMapping] = []
        used_columns: set = set()
        used_fields: set[str] = set()
        for score, column, field_name in candidates:
            if column in used_columns or field_name in used_fields:
                continue
            mappings.append(ColumnMapping(str(column), field_name, round(score, 3)))
            used_columns.add(column)
            used_fields.add(field_name)

        messages = [
            f"Matched column '{m.source_column_name}' -> '{m.standard_field_name}' "
            f"(confidence {m.match_confidence:.2f})" for m in mappings
        ]
        messages += [f"Column '{c}' was not mapped to any standard field"
                     for c in columns if c not in used_columns]
        accuracy = len(used_fields & set(REQUIRED_FIELDS)) / len(REQUIRED_FIELDS)
        return mappings, messages, accuracy


class DataProcessor:
    """Loads epidemic data, matches columns, cleans data and derives daily S/E/I/R values."""

    def __init__(self) -> None:
        self.raw_data: pd.DataFrame | None = None
        self.source_path: str | None = None
        self.column_mappings: list[ColumnMapping] = []
        self.matching_logs: list[MatchingLog] = []
        self.match_accuracy = 0.0
        self.integrity_issues: list[str] = []
        self.daily_series: pd.DataFrame | None = None
        self._matcher = ColumnMatcher()

    def _log(self, message: str, level: int = logging.INFO) -> None:
        self.matching_logs.append(MatchingLog(datetime.now(), self.match_accuracy, message))
        logger.log(level, message)

    def load_raw_data(self, path) -> bool:
        """Load an Excel (or CSV) file and standardize its key columns.

        Returns False (raw_data stays None) if the file cannot be loaded or required
        fields cannot be matched.
        """
        self.raw_data = None
        file_path = Path(path)
        self.source_path = str(file_path)
        suffix = file_path.suffix.lower()
        try:
            if suffix == ".xlsx":
                frame = pd.read_excel(file_path, engine="openpyxl")
            elif suffix == ".xls":
                frame = pd.read_excel(file_path)
            elif suffix == ".csv":
                frame = pd.read_csv(file_path)
            else:
                self._log(f"Unsupported file type '{suffix}' for {file_path}", logging.ERROR)
                return False
        except FileNotFoundError:
            self._log(f"Data file not found: {file_path}", logging.ERROR)
            return False
        except Exception as exc:  # any read failure is reported, never raised
            self._log(f"Cannot load {file_path}: {exc}", logging.ERROR)
            return False
        if frame.empty:
            self._log(f"Data file {file_path} contains no rows", logging.ERROR)
            return False

        mappings, messages, accuracy = self._matcher.match(list(frame.columns))
        self.column_mappings = mappings
        self.match_accuracy = accuracy
        for message in messages:
            self._log(message)
        self._log(f"Column matching accuracy: {accuracy:.0%} "
                  f"({len(mappings)} of {len(frame.columns)} columns mapped)")
        if accuracy < 0.9:
            self._log("Matching accuracy below the 90% target", logging.WARNING)

        rename = {m.source_column_name: m.standard_field_name for m in mappings}
        missing = [f for f in REQUIRED_FIELDS if f not in rename.values()]
        if missing:
            self._log(f"Required fields could not be matched: {missing}", logging.ERROR)
            return False

        table = frame.rename(columns=rename)[list(REQUIRED_FIELDS)]
        self.raw_data = self._clean(table)
        if len(self.raw_data) != EXPECTED_ROWS:
            self._log(f"Expected {EXPECTED_ROWS} rows, found {len(self.raw_data)}",
                      logging.WARNING)
        return True

    def _clean(self, table: pd.DataFrame) -> pd.DataFrame:
        """Parse dates, coerce numbers, handle missing/negative/non-monotonic values."""
        issues: list[str] = []
        df = table.copy()
        df["date"] = pd.to_datetime(df["date"], errors="coerce")
        bad_dates = int(df["date"].isna().sum())
        if bad_dates:
            issues.append(f"{bad_dates} rows with unreadable dates were dropped")
            df = df.dropna(subset=["date"])
        for col in NUMERIC_FIELDS:
            values = pd.to_numeric(df[col], errors="coerce")
            missing = int(values.isna().sum())
            if missing:
                issues.append(f"{col}: {missing} missing values filled by forward fill")
            values = values.ffill().fillna(0.0)
            negatives = int((values < 0).sum())
            if negatives:
                issues.append(f"{col}: {negatives} negative values clipped to 0")
                values = values.clip(lower=0.0)
            df[col] = values.astype(float)
        df = df.sort_values("date").drop_duplicates("date", keep="last").reset_index(drop=True)
        for col in NUMERIC_FIELDS:
            current = df[col].to_numpy(dtype=float)
            corrected = np.maximum.accumulate(current)
            changed = int(np.sum(corrected != current))
            if changed:
                issues.append(f"{col}: {changed} non-monotonic cumulative values corrected")
            df[col] = corrected
        self.integrity_issues = issues
        for issue in issues:
            self._log(f"Integrity: {issue}", logging.WARNING)
        return df

    def check_integrity(self) -> list[str]:
        """Return integrity findings for the loaded data (empty list when clean)."""
        if self.raw_data is None:
            return ["no data loaded"]
        findings = list(self.integrity_issues)
        if len(self.raw_data) != EXPECTED_ROWS:
            findings.append(f"row count {len(self.raw_data)} differs from expected {EXPECTED_ROWS}")
        for col in NUMERIC_FIELDS:
            if (np.diff(self.raw_data[col].to_numpy()) < 0).any():
                findings.append(f"{col} is not non-decreasing")
        return findings

    def compute_daily_series(self, population: float = DEFAULT_POPULATION,
                             latent_days: int = LATENT_DAYS) -> pd.DataFrame:
        """Derive daily S, E, I, R values.

        R = cumulative deaths + cumulative recovered
        I = cumulative confirmed - R (active infectious cases)
        E = confirmed cases during the next ``latent_days`` days (cases still incubating)
        S = population - E - I - R (clipped at 0)
        """
        if self.raw_data is None:
            raise ValueError("no data loaded; call load_raw_data first")
        if population <= 0:
            raise ValueError("population must be positive")
        if latent_days < 1:
            raise ValueError("latent_days must be at least 1")
        df = self.raw_data
        confirmed = df["cumulative_confirmed"].to_numpy(dtype=float)
        removed = (df["cumulative_deaths"] + df["cumulative_recovered"]).to_numpy(dtype=float)
        infected = np.clip(confirmed - removed, 0.0, None)
        new_cases = np.diff(confirmed, prepend=0.0)
        cumsum = np.concatenate(([0.0], np.cumsum(new_cases)))
        n = confirmed.size
        idx = np.arange(n)
        end = np.minimum(idx + latent_days + 1, n)
        exposed = np.clip(cumsum[end] - cumsum[idx + 1], 0.0, None)
        susceptible = np.clip(population - (exposed + infected + removed), 0.0, None)
        self.daily_series = pd.DataFrame({
            "date": df["date"].to_numpy(),
            "S": susceptible,
            "E": exposed,
            "I": infected,
            "R": removed,
        })
        return self.daily_series

    def export_standard_files(self, output_dir) -> list[str]:
        """Write s.txt, i.txt, r.txt and e.txt (tab separated: date, value)."""
        if self.daily_series is None:
            raise ValueError("call compute_daily_series before exporting")
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        paths: list[str] = []
        for column, filename in (("S", "s.txt"), ("I", "i.txt"), ("R", "r.txt"), ("E", "e.txt")):
            path = out / filename
            with path.open("w", encoding="utf-8") as handle:
                handle.write("# date\tvalue\n")
                for date, value in zip(self.daily_series["date"], self.daily_series[column]):
                    handle.write(f"{pd.Timestamp(date):%Y-%m-%d}\t{float(value):.4f}\n")
            paths.append(str(path))
        return paths
