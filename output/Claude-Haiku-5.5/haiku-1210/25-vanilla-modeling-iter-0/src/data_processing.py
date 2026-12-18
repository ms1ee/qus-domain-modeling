"""Loading, column matching, preprocessing and export of COVID-19 data.

The loader reads an Excel workbook, maps its column names onto standard fields
(date, cumulative_confirmed, cumulative_deaths, cumulative_recovered) using exact
and partial matching on normalised names (case, underscores, spaces, hyphens,
mixed Chinese/English), and logs every mapping decision.
"""

from __future__ import annotations

import logging
import os
import re
import unicodedata
from dataclasses import dataclass
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

STANDARD_FIELDS: Dict[str, List[str]] = {
    "date": ["date", "日期", "report date", "time"],
    "cumulative_confirmed": ["cumulative_confirmed", "cumulative confirmed", "confirmed",
                             "total_confirmed", "累计确诊", "累计确诊病例", "确诊"],
    "cumulative_deaths": ["cumulative_deaths", "cumulative deaths", "deaths", "death",
                          "total_deaths", "累计死亡", "累计死亡病例", "死亡"],
    "cumulative_recovered": ["cumulative_recovered", "cumulative recovered",
                             "cumulative_discharged", "cumulative discharged",
                             "recovered", "discharged", "cured", "累计治愈", "累计出院",
                             "治愈", "出院"],
}
REQUIRED_FIELDS = ("date", "cumulative_confirmed")
COUNT_FIELDS = ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
EXACT_CONFIDENCE = 1.0
PARTIAL_CONFIDENCE = 0.8
REVERSE_PARTIAL_CONFIDENCE = 0.7
DEFAULT_POPULATION = 58500000   # Hubei Province population (approximate)


@dataclass
class ColumnMapping:
    """Mapping of one source column onto a standard field."""

    source_column: str
    standard_field: str
    match_method: str
    match_confidence: float


def normalize_column_name(name) -> str:
    """Normalise a column name: NFKC, lower case, separators -> single spaces."""
    text = unicodedata.normalize("NFKC", str(name)).strip().lower()
    text = re.sub(r"[\s_\-./]+", " ", text)
    return text.strip()


def _score(norm_col: str, norm_alias: str):
    """Return (confidence, method) for a normalised column/alias pair."""
    if norm_col == norm_alias:
        return EXACT_CONFIDENCE, "exact"
    if norm_alias and norm_alias in norm_col:
        return PARTIAL_CONFIDENCE, "partial"
    if norm_col and len(norm_col) >= 3 and norm_col in norm_alias:
        return REVERSE_PARTIAL_CONFIDENCE, "partial-reverse"
    return 0.0, ""


def match_columns(columns) -> List[ColumnMapping]:
    """Match source column names to standard fields.

    Each standard field and each source column is used at most once; higher
    confidence matches are assigned first.

    Args:
        columns: Iterable of source column names.

    Returns:
        List of ``ColumnMapping`` objects, one per matched standard field.
    """
    candidates = []
    for col in columns:
        norm_col = normalize_column_name(col)
        if not norm_col:
            continue
        for field, aliases in STANDARD_FIELDS.items():
            best_score, best_method = 0.0, ""
            for alias in aliases:
                score, method = _score(norm_col, normalize_column_name(alias))
                if score > best_score:
                    best_score, best_method = score, method
            if best_score > 0:
                candidates.append((best_score, field, col, best_method))

    candidates.sort(key=lambda item: -item[0])
    used_fields, used_cols, mappings = set(), set(), []
    for score, field, col, method in candidates:
        if field in used_fields or col in used_cols:
            continue
        used_fields.add(field)
        used_cols.add(col)
        mappings.append(ColumnMapping(str(col), field, method, score))
        logger.info("Column match: '%s' -> '%s' (%s, confidence %.2f)",
                    col, field, method, score)
    for field in STANDARD_FIELDS:
        if field not in used_fields:
            logger.warning("No source column matched standard field '%s'", field)
    return mappings


def mapping_accuracy(mappings: List[ColumnMapping]) -> float:
    """Mapping accuracy = coverage of standard fields x mean match confidence."""
    if not mappings:
        return 0.0
    coverage = len({m.standard_field for m in mappings}) / len(STANDARD_FIELDS)
    mean_conf = float(np.mean([m.match_confidence for m in mappings]))
    return coverage * mean_conf


class DataProcessor:
    """Loads Hubei COVID-19 data and derives daily S, E, I, R series."""

    def __init__(self):
        """Create an empty processor."""
        self.raw_data: Optional[pd.DataFrame] = None
        self.column_mappings: List[ColumnMapping] = []
        self.matching_log: List[str] = []
        self.mapping_accuracy: float = 0.0
        self.daily_states: Optional[pd.DataFrame] = None

    def _log(self, message: str, level: int = logging.INFO) -> None:
        """Log a message and keep it in the matching log."""
        self.matching_log.append(message)
        logger.log(level, message)

    def load_raw_data(self, path: str) -> bool:
        """Load an Excel file and standardise its columns.

        Args:
            path: Path to the .xlsx file.

        Returns:
            True on success. False (with ``raw_data`` left as None) if the file is
            missing, unreadable, empty, or lacks the required date/confirmed columns.
        """
        self.raw_data = None
        if not path or not os.path.isfile(path):
            self._log(f"Raw data file not found: {path}", logging.ERROR)
            return False
        try:
            frame = pd.read_excel(path, engine="openpyxl")
        except Exception as exc:  # any read failure is reported, not raised
            self._log(f"Cannot read Excel file {path}: {exc}", logging.ERROR)
            return False
        if frame.empty:
            self._log("Excel file contains no rows", logging.ERROR)
            return False

        self._log(f"Loaded {frame.shape[0]} rows x {frame.shape[1]} columns from {path}")
        self.column_mappings = match_columns(list(frame.columns))
        self.mapping_accuracy = mapping_accuracy(self.column_mappings)
        self._log(f"Column mapping accuracy: {self.mapping_accuracy:.2%}")

        found = {m.standard_field: m.source_column for m in self.column_mappings}
        missing = [f for f in REQUIRED_FIELDS if f not in found]
        if missing:
            self._log(f"Required fields missing: {missing}", logging.ERROR)
            return False

        standardized = pd.DataFrame()
        standardized["date"] = frame[found["date"]]
        for field in COUNT_FIELDS:
            if field in found:
                standardized[field] = frame[found[field]]
            else:
                self._log(f"Optional field '{field}' missing; filled with 0", logging.WARNING)
                standardized[field] = 0

        self.raw_data = self._clean(standardized)
        return True

    def _clean(self, df: pd.DataFrame) -> pd.DataFrame:
        """Integrity checks and cleaning: dates, numeric values, monotonicity."""
        df = df.copy()
        df["date"] = pd.to_datetime(df["date"], errors="coerce")
        bad_dates = int(df["date"].isna().sum())
        if bad_dates:
            self._log(f"Dropping {bad_dates} rows with invalid dates", logging.WARNING)
            df = df.dropna(subset=["date"])
        for col in COUNT_FIELDS:
            df[col] = pd.to_numeric(df[col], errors="coerce")
            n_missing = int(df[col].isna().sum())
            if n_missing:
                self._log(f"Column '{col}' has {n_missing} missing values; forward filled",
                          logging.WARNING)
                df[col] = df[col].ffill().fillna(0.0)
            n_negative = int((df[col] < 0).sum())
            if n_negative:
                self._log(f"Column '{col}' has {n_negative} negative values; clipped to 0",
                          logging.WARNING)
                df[col] = df[col].clip(lower=0.0)
        df = df.sort_values("date")
        n_dup = int(df.duplicated("date").sum())
        if n_dup:
            self._log(f"Removing {n_dup} duplicate dates", logging.WARNING)
            df = df.drop_duplicates("date")
        df = df.reset_index(drop=True)
        for col in COUNT_FIELDS:
            if not df[col].is_monotonic_increasing:
                self._log(f"Column '{col}' is not monotonic; applying cumulative maximum",
                          logging.WARNING)
                df[col] = df[col].cummax()
        if df.empty:
            self._log("No valid rows remain after cleaning", logging.ERROR)
        return df

    def compute_daily_states(self, population: float = DEFAULT_POPULATION,
                             latent_days: int = 5) -> pd.DataFrame:
        """Derive daily S, E, I, R series from the cumulative data.

        Definitions (with C = cumulative confirmed, D = deaths, Rc = recovered):
            R = min(D + Rc, C)          removed individuals
            I = C - R                   active infectious individuals
            S = N - C                   never-confirmed susceptibles
            E = C(t + latent_days) - C(t)  cases confirmed within the latent window
        Hence S + I + R = N exactly.

        Args:
            population: Total population N.
            latent_days: Look-ahead window (days) used to estimate E.

        Returns:
            DataFrame with columns date, S, E, I, R.

        Raises:
            ValueError: If no data is loaded or the population is inconsistent.
        """
        if self.raw_data is None:
            raise ValueError("no raw data loaded; call load_raw_data first")
        if population is None or not np.isfinite(population) or population <= 0:
            raise ValueError(f"population must be positive, got {population}")
        df = self.raw_data
        confirmed = df["cumulative_confirmed"].to_numpy(dtype=float)
        if confirmed.size and confirmed.max() > population:
            raise ValueError("population is smaller than the cumulative confirmed cases")
        deaths = df["cumulative_deaths"].to_numpy(dtype=float)
        recovered = df["cumulative_recovered"].to_numpy(dtype=float)
        n = confirmed.size
        removed = np.minimum(deaths + recovered, confirmed)
        infectious = confirmed - removed
        susceptible = np.clip(population - confirmed, 0.0, None)
        idx = np.minimum(np.arange(n) + max(0, int(latent_days)), n - 1)
        exposed = np.clip(confirmed[idx] - confirmed, 0.0, None)
        self.daily_states = pd.DataFrame({
            "date": df["date"].values,
            "S": susceptible,
            "E": exposed,
            "I": infectious,
            "R": removed,
        })
        return self.daily_states

    def export_state_files(self, directory: str) -> List[str]:
        """Write s.txt, i.txt, r.txt, e.txt (one value per line) into ``directory``.

        Returns:
            List of written file paths.
        """
        if self.daily_states is None:
            raise ValueError("daily states not computed; call compute_daily_states first")
        os.makedirs(directory, exist_ok=True)
        written = []
        for column, name in (("S", "s.txt"), ("I", "i.txt"), ("R", "r.txt"), ("E", "e.txt")):
            path = os.path.join(directory, name)
            np.savetxt(path, self.daily_states[column].to_numpy(dtype=float), fmt="%.6f")
            written.append(path)
        logger.info("Exported standardized state files to %s", directory)
        return written
