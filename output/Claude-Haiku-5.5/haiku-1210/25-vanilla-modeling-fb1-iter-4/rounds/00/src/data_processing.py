"""Hubei COVID-19 data: loading, flexible column matching, preprocessing and export."""
from __future__ import annotations

import difflib
import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Optional

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

HUBEI_POPULATION = 57_800_000
EXPECTED_ROW_COUNT = 77
EXPECTED_COLUMN_COUNT = 10
MATCH_THRESHOLD = 0.8
REQUIRED_FIELDS = ("date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
TREND_WORDS = ("new", "daily", "increase", "increment", "新增")

STANDARD_FIELDS: Dict[str, List[str]] = {
    "date": ["date", "日期", "time", "datetime", "report_date", "report date", "day"],
    "cumulative_confirmed": [
        "cumulative_confirmed", "cumulative confirmed", "累计确诊", "累计确诊病例",
        "total_confirmed", "confirmed_cumulative", "confirmed", "确诊", "cum_confirmed",
        "cumulative_cases",
    ],
    "cumulative_deaths": [
        "cumulative_deaths", "cumulative deaths", "累计死亡", "死亡", "deaths",
        "total_deaths", "death", "cum_deaths", "death_cumulative",
    ],
    "cumulative_recovered": [
        "cumulative_recovered", "累计治愈", "治愈", "累计出院", "出院", "recovered",
        "discharged", "cumulative_discharged", "cured", "cum_recovered", "discharge",
    ],
}


@dataclass
class ColumnMapping:
    """A source column matched to a standard field."""

    sourceColumnName: str
    standardField: str
    matchConfidence: float


def normalize_name(name) -> str:
    """Normalise a column name: lower case, separators -> '_', drop punctuation.
    Chinese characters are preserved."""
    text = str(name).strip().lower()
    text = re.sub(r"[\s\-\./\\]+", "_", text)
    text = re.sub(r"[^0-9a-z_\u4e00-\u9fff]", "", text)
    text = re.sub(r"_+", "_", text).strip("_")
    return text


def _alias_score(column_norm: str, alias_norm: str) -> float:
    """Similarity in [0, 1] between a normalised column name and a normalised alias."""
    if not column_norm or not alias_norm:
        return 0.0
    if column_norm == alias_norm:
        score = 1.0
    elif column_norm.replace("_", "") == alias_norm.replace("_", ""):
        score = 0.98
    elif min(len(column_norm), len(alias_norm)) >= 4 and (
        alias_norm in column_norm or column_norm in alias_norm
    ):
        score = 0.9
    else:
        score = difflib.SequenceMatcher(None, column_norm, alias_norm).ratio()
    # Daily-increment columns (e.g. "new_confirmed") must not match cumulative fields.
    if any(word in column_norm for word in TREND_WORDS) and not any(word in alias_norm for word in TREND_WORDS):
        score *= 0.5
    return score


class DataProcessor:
    """Loads the Hubei epidemic Excel file and derives S, E, I, R compartments."""

    def __init__(self) -> None:
        self.raw_data: Optional[pd.DataFrame] = None
        self.source_path: Optional[Path] = None
        self.column_mappings: List[ColumnMapping] = []
        self.match_log: List[str] = []
        self.cleaning_log: List[str] = []

    # ------------------------------------------------------------------ loading
    def load_raw_data(self, path) -> bool:
        """Load the Excel table, match its columns and clean it.

        Returns False (with raw_data left as None) if the file cannot be loaded.
        """
        self.raw_data = None
        file_path = Path(path)
        try:
            if not file_path.is_file():
                raise FileNotFoundError(f"file not found: {file_path}")
            table = pd.read_excel(file_path, engine="openpyxl")
        except Exception as exc:  # any read failure is reported, never raised
            logger.error("Cannot load raw data from %s: %s", file_path, exc)
            return False
        if table.empty:
            logger.error("Raw data file %s contains no rows", file_path)
            return False

        table.columns = [str(c).strip() for c in table.columns]
        if table.shape[0] != EXPECTED_ROW_COUNT or table.shape[1] != EXPECTED_COLUMN_COUNT:
            logger.warning(
                "Input shape %s differs from the expected %d rows x %d columns",
                table.shape, EXPECTED_ROW_COUNT, EXPECTED_COLUMN_COUNT,
            )

        mappings = self.match_columns(table.columns)
        if "date" not in {m.standardField for m in mappings}:
            fallback = self._find_date_fallback(table, {m.sourceColumnName for m in mappings})
            if fallback is not None:
                mappings.append(ColumnMapping(fallback, "date", 0.5))
                self.column_mappings = mappings
                self.match_log.append(f"fallback: column '{fallback}' treated as date (values parse as dates)")
                logger.info(self.match_log[-1])

        rename = {m.sourceColumnName: m.standardField for m in mappings}
        table = table.rename(columns=rename)
        self.raw_data = self._clean(table)
        self.source_path = file_path
        return True

    def match_columns(self, columns: Iterable) -> List[ColumnMapping]:
        """Match source column names to standard fields.

        Handles mixed Chinese/English names, underscores vs spaces, and case
        differences. Each column and each field is used at most once; matches
        below MATCH_THRESHOLD are rejected. Every decision is logged.
        """
        names = [str(c) for c in columns]
        candidates = []
        for name in names:
            column_norm = normalize_name(name)
            for field, aliases in STANDARD_FIELDS.items():
                score = max(_alias_score(column_norm, normalize_name(a)) for a in aliases)
                if score > 0:
                    candidates.append((score, name, field))
        candidates.sort(key=lambda item: item[0], reverse=True)

        used_columns, used_fields = set(), set()
        mappings: List[ColumnMapping] = []
        self.match_log = []
        for score, name, field in candidates:
            if score < MATCH_THRESHOLD:
                break
            if name in used_columns or field in used_fields:
                continue
            used_columns.add(name)
            used_fields.add(field)
            mappings.append(ColumnMapping(name, field, round(score, 4)))
            self.match_log.append(f"matched '{name}' -> {field} (confidence {score:.3f})")
        for name in names:
            if name not in used_columns:
                self.match_log.append(f"unmatched column '{name}' kept unchanged")
        for field in REQUIRED_FIELDS:
            if field not in used_fields:
                self.match_log.append(f"WARNING: no column matched required field '{field}'")
        for line in self.match_log:
            logger.info(line)
        self.column_mappings = mappings
        return mappings

    def mapping_accuracy(self) -> float:
        """Fraction of required standard fields that received a matched column."""
        mapped = {m.standardField for m in self.column_mappings}
        return len([f for f in REQUIRED_FIELDS if f in mapped]) / len(REQUIRED_FIELDS)

    @staticmethod
    def _find_date_fallback(table: pd.DataFrame, used: set) -> Optional[str]:
        """Find an unused text/date column whose values mostly parse as dates."""
        for column in table.columns:
            if column in used:
                continue
            series = table[column]
            if not (pd.api.types.is_datetime64_any_dtype(series) or series.dtype == object):
                continue
            parsed = pd.to_datetime(series, errors="coerce")
            if parsed.notna().mean() >= 0.9:
                return column
        return None

    def _clean(self, table: pd.DataFrame) -> pd.DataFrame:
        """Parse dates, coerce numbers, interpolate gaps and clip negatives."""
        self.cleaning_log = []
        if "date" in table.columns:
            parsed = pd.to_datetime(table["date"], errors="coerce")
            bad = int(parsed.isna().sum())
            if bad:
                self.cleaning_log.append(f"dropped {bad} rows with unparseable dates")
            table = table.assign(date=parsed).dropna(subset=["date"])
            table = table.sort_values("date").drop_duplicates("date", keep="last")
        for field in REQUIRED_FIELDS[1:]:
            if field not in table.columns:
                continue
            numeric = pd.to_numeric(table[field], errors="coerce")
            missing = int(numeric.isna().sum())
            if missing:
                self.cleaning_log.append(f"{field}: {missing} missing values interpolated")
            numeric = numeric.interpolate(limit_direction="both").fillna(0.0)
            negatives = int((numeric < 0).sum())
            if negatives:
                self.cleaning_log.append(f"{field}: {negatives} negative values clipped to 0")
            table = table.assign(**{field: numeric.clip(lower=0.0)})
        for line in self.cleaning_log:
            logger.warning(line)
        return table.reset_index(drop=True)

    # ------------------------------------------------------------ validation
    def check_integrity(self) -> List[str]:
        """Return a list of data-integrity issues (empty list when everything is fine)."""
        if self.raw_data is None:
            return ["no data loaded"]
        issues: List[str] = []
        for field in REQUIRED_FIELDS:
            if field not in self.raw_data.columns:
                issues.append(f"missing required field '{field}' (no column matched)")
        if len(self.raw_data) != EXPECTED_ROW_COUNT:
            issues.append(f"expected {EXPECTED_ROW_COUNT} rows, found {len(self.raw_data)}")
        for field in REQUIRED_FIELDS[1:]:
            if field in self.raw_data.columns:
                values = self.raw_data[field].to_numpy(float)
                if np.any(np.diff(values) < 0):
                    issues.append(f"'{field}' is not monotonically non-decreasing")
        issues.extend(self.cleaning_log)
        for issue in issues:
            logger.warning("Integrity issue: %s", issue)
        return issues

    # ---------------------------------------------------------- preprocessing
    def compute_compartments(self, latent_days: int = 5, population: float = HUBEI_POPULATION) -> pd.DataFrame:
        """Derive daily S, E, I, R counts from cumulative data.

        I = cumulative confirmed - deaths - recovered (active infectious cases)
        R = deaths + recovered (removed)
        E = confirmed cases expected within ``latent_days`` days (cases in the latent stage)
        S = N - cumulative confirmed - E
        """
        if self.raw_data is None:
            raise ValueError("no data loaded; call load_raw_data first")
        missing = [f for f in REQUIRED_FIELDS if f not in self.raw_data.columns]
        if missing:
            raise ValueError(f"required fields missing: {missing}")
        if latent_days < 0:
            raise ValueError(f"latent_days must be >= 0, got {latent_days}")
        table = self.raw_data
        confirmed = self._monotonic(table["cumulative_confirmed"].to_numpy(float), "confirmed")
        deaths = self._monotonic(table["cumulative_deaths"].to_numpy(float), "deaths")
        recovered = self._monotonic(table["cumulative_recovered"].to_numpy(float), "recovered")
        n = len(confirmed)
        future = np.minimum(np.arange(n) + int(latent_days), n - 1)
        exposed = np.maximum(confirmed[future] - confirmed, 0.0)
        infectious = np.maximum(confirmed - deaths - recovered, 0.0)
        removed = deaths + recovered
        susceptible = np.maximum(float(population) - confirmed - exposed, 0.0)
        if "date" in table.columns:
            dates = table["date"].to_numpy()
        else:
            dates = np.arange(n)
        return pd.DataFrame({"date": dates, "S": susceptible, "E": exposed, "I": infectious, "R": removed})

    @staticmethod
    def _monotonic(values: np.ndarray, label: str) -> np.ndarray:
        """Enforce non-decreasing cumulative counts, logging any correction."""
        fixed = np.maximum.accumulate(values)
        corrections = int(np.sum(fixed != values))
        if corrections:
            logger.warning("%s: %d cumulative values corrected to be non-decreasing", label, corrections)
        return fixed

    def save_standard_files(self, frame: pd.DataFrame, output_dir) -> List[str]:
        """Write s.txt, i.txt, r.txt and e.txt (tab separated: date, value)."""
        data_dir = Path(output_dir)
        data_dir.mkdir(parents=True, exist_ok=True)
        written = []
        for column, filename in (("S", "s.txt"), ("I", "i.txt"), ("R", "r.txt"), ("E", "e.txt")):
            path = data_dir / filename
            with path.open("w", encoding="utf-8") as handle:
                handle.write(f"date\t{column}\n")
                for date_value, value in zip(frame["date"], frame[column]):
                    handle.write(f"{_format_date(date_value)}\t{float(value):.4f}\n")
            written.append(str(path))
        return written


def _format_date(value) -> str:
    """Format a date-like value as YYYY-MM-DD, falling back to str()."""
    try:
        return pd.Timestamp(value).strftime("%Y-%m-%d")
    except (TypeError, ValueError):
        return str(value)
