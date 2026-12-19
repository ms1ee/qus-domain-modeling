"""Data loading, automatic column matching, preprocessing and export for epidemic data."""
from __future__ import annotations

import difflib
import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Sequence

import numpy as np
import pandas as pd

from config import INCUBATION_DAYS

logger = logging.getLogger(__name__)

# Standard field -> accepted synonyms (mixed Chinese/English, underscores, spaces, case).
STANDARD_FIELDS: Dict[str, List[str]] = {
    "date": ["date", "日期", "时间", "report date", "report_date", "day",
             "stat date", "统计日期"],
    "cumulative_confirmed": ["cumulative confirmed", "cumulative_confirmed",
                             "total confirmed", "confirmed", "confirmed cases",
                             "累计确诊", "累计确诊病例", "确诊"],
    "cumulative_deaths": ["cumulative deaths", "total deaths", "deaths", "death",
                          "累计死亡", "死亡"],
    "cumulative_recovered": ["cumulative recovered", "cumulative discharges",
                             "recovered", "discharges", "discharged", "discharge",
                             "累计出院", "出院", "累计治愈", "治愈"],
}
REQUIRED_FIELDS = ("date", "cumulative_confirmed")
NUMERIC_FIELDS = ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
OUTPUT_FIELDS = ("date",) + NUMERIC_FIELDS
MATCH_THRESHOLD = 0.75
CONTAINMENT_SCORE = 0.85


@dataclass
class ColumnMapping:
    """Mapping of a source column to a standard field with its match score."""

    sourceColumn: str
    standardField: str
    matchScore: float


def normalize_name(name) -> str:
    """Lower-case, strip and unify underscores, hyphens and whitespace."""
    text = str(name).strip().lower()
    text = re.sub(r"[_\-\s]+", " ", text)
    return text.strip()


def _is_increment_column(norm: str) -> bool:
    tokens = set(norm.split())
    return bool(tokens & {"new", "daily", "increment"}) or any(
        word in norm for word in ("新增", "每日", "当日"))


def score_column(column, synonyms: Sequence[str]) -> float:
    """Similarity score in [0, 1] between a column name and a list of synonyms."""
    norm = normalize_name(column)
    best = 0.0
    for synonym in synonyms:
        target = normalize_name(synonym)
        if not target or not norm:
            continue
        if norm == target:
            return 1.0
        if len(target) >= 2 and (target in norm or norm in target):
            best = max(best, CONTAINMENT_SCORE)
        best = max(best, difflib.SequenceMatcher(None, norm, target).ratio())
    if _is_increment_column(norm):
        best *= 0.5  # daily increments are not cumulative columns
    return best


def match_columns(columns: Sequence) -> List[ColumnMapping]:
    """Greedy one-to-one matching of source columns to standard fields with logging."""
    candidates = []
    for column in columns:
        for field, synonyms in STANDARD_FIELDS.items():
            score = score_column(column, synonyms)
            if score >= MATCH_THRESHOLD:
                candidates.append((score, column, field))
    candidates.sort(key=lambda item: -item[0])
    used_columns, used_fields, mappings = set(), set(), []
    for score, column, field in candidates:
        if column in used_columns or field in used_fields:
            continue
        used_columns.add(column)
        used_fields.add(field)
        mappings.append(ColumnMapping(str(column), field, round(score, 4)))
        logger.info("Column match: '%s' -> '%s' (score %.2f)", column, field, score)
    for field in STANDARD_FIELDS:
        if field not in used_fields:
            logger.warning("No source column matched standard field '%s'", field)
    unmapped = [str(c) for c in columns if c not in used_columns]
    if unmapped:
        logger.info("Unmapped source columns: %s", ", ".join(unmapped))
    return mappings


class DataProcessor:
    """Loads epidemic tables, standardises them and derives daily S, E, I, R series."""

    def __init__(self) -> None:
        self.raw_data: Optional[pd.DataFrame] = None
        self.source_file: Optional[str] = None
        self.column_mappings: List[ColumnMapping] = []
        self.match_accuracy: float = 0.0
        self.daily_states: Optional[pd.DataFrame] = None

    def load_raw_data(self, path) -> bool:
        """Load an Excel/CSV file, match its columns and clean it.

        Returns False (raw_data stays None) if the file cannot be loaded or is unusable.
        """
        self.raw_data = None
        self.column_mappings = []
        self.match_accuracy = 0.0
        file_path = Path(path)
        try:
            if not file_path.is_file():
                logger.error("Data file not found: %s", file_path)
                return False
            suffix = file_path.suffix.lower()
            if suffix == ".xlsx":
                frame = pd.read_excel(file_path, engine="openpyxl")
            elif suffix == ".xls":
                frame = pd.read_excel(file_path)
            elif suffix == ".csv":
                frame = pd.read_csv(file_path)
            else:
                logger.error("Unsupported data format: %s", suffix)
                return False
        except Exception as exc:  # any I/O or parsing failure
            logger.error("Could not load %s: %s", file_path, exc)
            return False
        if frame.empty:
            logger.error("Data file %s contains no rows", file_path)
            return False

        frame.columns = [str(c) for c in frame.columns]
        logger.info("Loaded %d rows x %d columns from %s",
                    frame.shape[0], frame.shape[1], file_path)
        mappings = match_columns(frame.columns)
        self.column_mappings = mappings
        self.match_accuracy = len(mappings) / len(STANDARD_FIELDS)
        logger.info("Column mapping accuracy: %.0f%% (%d of %d standard fields)",
                    100 * self.match_accuracy, len(mappings), len(STANDARD_FIELDS))

        mapped = {m.standardField for m in mappings}
        missing = [f for f in REQUIRED_FIELDS if f not in mapped]
        if missing:
            logger.error("Required field(s) not found: %s", ", ".join(missing))
            return False

        rename = {m.sourceColumn: m.standardField for m in mappings}
        table = frame[list(rename)].rename(columns=rename).copy()
        for field in NUMERIC_FIELDS:
            if field not in table.columns:
                logger.warning("%s not found; assuming zero", field)
                table[field] = 0
        cleaned = self._clean(table)
        if cleaned is None:
            logger.error("No usable rows remain after cleaning %s", file_path)
            return False
        self.raw_data = cleaned[list(OUTPUT_FIELDS)]
        self.source_file = str(file_path)
        return True

    def _clean(self, table: pd.DataFrame) -> Optional[pd.DataFrame]:
        """Parse dates, fill gaps, enforce monotone cumulative counts and sort by date."""
        frame = table.copy()
        frame["date"] = pd.to_datetime(frame["date"], errors="coerce")
        invalid = int(frame["date"].isna().sum())
        if invalid:
            logger.warning("Dropping %d rows with unparseable dates", invalid)
        frame = frame.dropna(subset=["date"])
        for field in NUMERIC_FIELDS:
            frame[field] = pd.to_numeric(frame[field], errors="coerce")
            missing = int(frame[field].isna().sum())
            if missing:
                logger.warning("Filling %d missing values in %s", missing, field)
        frame[list(NUMERIC_FIELDS)] = frame[list(NUMERIC_FIELDS)].ffill().bfill().fillna(0.0)
        frame = frame.sort_values("date").drop_duplicates(subset="date", keep="last")
        frame = frame.reset_index(drop=True)
        if frame.empty:
            return None
        for field in NUMERIC_FIELDS:
            decreases = int((frame[field].diff() < 0).sum())
            if decreases:
                logger.warning("%s decreases %d times; enforcing cumulative monotonicity",
                               field, decreases)
            frame[field] = frame[field].cummax().clip(lower=0).round().astype(np.int64)
        return frame

    def mapping_report_lines(self) -> List[str]:
        """Human-readable lines describing the column mapping."""
        lines = [f"Mapping accuracy: {100 * self.match_accuracy:.0f}%"]
        for mapping in self.column_mappings:
            lines.append(f"  '{mapping.sourceColumn}' -> {mapping.standardField} "
                         f"(score {mapping.matchScore:.2f})")
        return lines

    def compute_daily_states(self, population: float,
                             incubation_days: int = INCUBATION_DAYS) -> pd.DataFrame:
        """Derive daily S, E, I, R values.

        R = cumulative recovered + cumulative deaths.
        E = new confirmed cases within the last `incubation_days` days (latent proxy).
        I = active cases (confirmed - removed) minus E, floored at zero.
        S = N - E - I - R, floored at zero.
        """
        if self.raw_data is None:
            raise ValueError("No data loaded; call load_raw_data() first")
        n_pop = float(population)
        if not np.isfinite(n_pop) or n_pop <= 0:
            raise ValueError("population must be a positive number")
        if incubation_days < 1:
            raise ValueError("incubation_days must be at least 1")
        cum_confirmed = self.raw_data["cumulative_confirmed"].to_numpy(dtype=float)
        deaths = self.raw_data["cumulative_deaths"].to_numpy(dtype=float)
        recovered = self.raw_data["cumulative_recovered"].to_numpy(dtype=float)
        new_cases = np.clip(np.diff(cum_confirmed, prepend=0.0), 0.0, None)
        exposed = pd.Series(new_cases).rolling(int(incubation_days),
                                               min_periods=1).sum().to_numpy()
        removed = recovered + deaths
        active = np.clip(cum_confirmed - removed, 0.0, None)
        infectious = np.clip(active - exposed, 0.0, None)
        susceptible = np.clip(n_pop - exposed - infectious - removed, 0.0, None)
        states = pd.DataFrame({
            "date": self.raw_data["date"].to_numpy(),
            "daily_new_cases": new_cases,
            "S": susceptible,
            "E": exposed,
            "I": infectious,
            "R": removed,
        })
        self.daily_states = states
        return states

    def write_standardized_files(self, output_dir, states: Optional[pd.DataFrame] = None) -> dict:
        """Write s.txt, i.txt, r.txt and e.txt (one value per line)."""
        frame = states if states is not None else self.daily_states
        if frame is None:
            raise ValueError("No daily states available; run compute_daily_states() first")
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        written = {}
        for column, filename in (("S", "s.txt"), ("I", "i.txt"),
                                 ("R", "r.txt"), ("E", "e.txt")):
            path = out / filename
            np.savetxt(path, frame[column].to_numpy(dtype=float), fmt="%.4f")
            written[column] = path
            logger.info("Wrote %s", path)
        return written

    def save_raw_csv(self, path) -> Path:
        """Store the cleaned raw table as CSV."""
        if self.raw_data is None:
            raise ValueError("No raw data loaded")
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        self.raw_data.to_csv(target, index=False)
        logger.info("Wrote raw data CSV %s", target)
        return target
