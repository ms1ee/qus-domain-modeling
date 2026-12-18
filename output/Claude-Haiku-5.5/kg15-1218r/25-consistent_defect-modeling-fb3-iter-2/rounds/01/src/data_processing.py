"""Loading, automatic column matching, and preprocessing of Hubei COVID-19 data."""

from __future__ import annotations

import difflib
import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Tuple

import numpy as np
import pandas as pd

from config import EXPECTED_DATA_ROWS, HUBEI_POPULATION, INCUBATION_WINDOW_DAYS

logger = logging.getLogger(__name__)

REQUIRED_FIELDS = (
    "date",
    "cumulative_confirmed",
    "cumulative_deaths",
    "cumulative_recovered",
)

FIELD_ALIASES = {
    "date": ["date", "day", "report_date", "stat_date", "time", "日期", "报告日期", "统计日期"],
    "cumulative_confirmed": [
        "cumulative_confirmed", "confirmed", "total_confirmed", "cumulative_cases",
        "confirmed_cases", "累计确诊", "累计确诊病例", "累计确诊人数",
    ],
    "cumulative_deaths": [
        "cumulative_deaths", "deaths", "death", "total_deaths", "cumulative_death",
        "累计死亡", "累计死亡病例", "死亡",
    ],
    "cumulative_recovered": [
        "cumulative_recovered", "recovered", "discharges", "discharge",
        "cumulative_discharges", "cumulative_discharge", "累计出院", "出院",
        "累计治愈", "治愈",
    ],
}

MIN_MATCH_CONFIDENCE = 0.85
MIN_MAPPING_ACCURACY = 0.9


@dataclass
class ColumnMapping:
    """A source column matched to a standard field."""

    source_column: str
    standard_field: str
    match_confidence: float


def normalize_key(text) -> str:
    """Lower-case and keep only letters, digits and CJK characters.

    This makes 'Cumulative Confirmed', 'cumulative_confirmed' and
    'cumulativeConfirmed' compare equal.
    """
    return re.sub(r"[^0-9a-z\u4e00-\u9fff]", "", str(text).strip().lower())


def _score_alias(key: str, alias_key: str) -> float:
    """Confidence that a normalised column key denotes the alias."""
    if not key or not alias_key:
        return 0.0
    if key == alias_key:
        return 1.0
    if len(key) >= 4 and len(alias_key) >= 4 and (alias_key in key or key in alias_key):
        return 0.9
    return difflib.SequenceMatcher(None, key, alias_key).ratio()


def match_columns(columns: List[str], log: Optional[List[str]] = None) -> List[ColumnMapping]:
    """Match source column names to standard fields.

    Each column and each field is used at most once; the highest-confidence
    pairs are chosen first. Every decision is appended to ``log`` when given.
    """
    candidates: List[Tuple[float, str, str]] = []
    for column in columns:
        key = normalize_key(column)
        for field, aliases in FIELD_ALIASES.items():
            best = max(_score_alias(key, normalize_key(alias)) for alias in aliases)
            if best >= MIN_MATCH_CONFIDENCE:
                candidates.append((best, column, field))
    candidates.sort(key=lambda item: -item[0])

    used_columns, used_fields, mappings = set(), set(), []
    for confidence, column, field in candidates:
        if column in used_columns or field in used_fields:
            continue
        used_columns.add(column)
        used_fields.add(field)
        mappings.append(ColumnMapping(column, field, round(confidence, 3)))
        message = f"matched column '{column}' -> '{field}' (confidence {confidence:.3f})"
        logger.info(message)
        if log is not None:
            log.append(message)

    for field in REQUIRED_FIELDS:
        if field not in used_fields:
            message = f"no column matched required field '{field}'"
            logger.warning(message)
            if log is not None:
                log.append(message)
    for column in columns:
        if column not in used_columns:
            message = f"column '{column}' left unmapped (kept under its original name)"
            if log is not None:
                log.append(message)
    return mappings


def check_input_integrity(table: pd.DataFrame) -> List[str]:
    """Return a list of integrity issues found in the standardised table."""
    issues: List[str] = []
    if len(table) != EXPECTED_DATA_ROWS:
        issues.append(f"row count {len(table)} differs from the expected {EXPECTED_DATA_ROWS}")
    for field in REQUIRED_FIELDS:
        if field not in table.columns:
            issues.append(f"required field '{field}' is missing")
            continue
        values = pd.to_numeric(table[field], errors="coerce")
        missing = int(values.isna().sum())
        if missing:
            issues.append(f"field '{field}' has {missing} missing or non-numeric values")
        if (values < 0).any():
            issues.append(f"field '{field}' contains negative values")
        if field != "date" and len(values.dropna()) > 1 and (np.diff(values.dropna().to_numpy()) < 0).any():
            issues.append(f"cumulative field '{field}' decreases on some days")
    if "date" in table.columns and table["date"].isna().any():
        issues.append("some date values could not be parsed")
    return issues


class DataProcessor:
    """Loads the epidemic table and derives S, E, I, R daily series."""

    def __init__(self) -> None:
        self.raw_data: Optional[pd.DataFrame] = None
        self.source_path: Optional[str] = None
        self.column_mappings: List[ColumnMapping] = []
        self.mapping_accuracy: float = 0.0
        self.match_log: List[str] = []
        self.integrity_issues: List[str] = []
        self.compartments: Optional[pd.DataFrame] = None

    # ------------------------------------------------------------ loading
    def load_raw_data(self, path) -> bool:
        """Load an Excel or CSV file. Returns False (raw_data stays None) on failure."""
        self.raw_data = None
        file_path = Path(path)
        if not file_path.exists():
            message = f"data file not found: {file_path}"
            logger.error(message)
            self.match_log.append(message)
            return False
        suffix = file_path.suffix.lower()
        try:
            if suffix in (".xlsx", ".xlsm"):
                frame = pd.read_excel(file_path)
            elif suffix == ".csv":
                frame = pd.read_csv(file_path)
            else:
                logger.error("unsupported data format: %s", suffix)
                return False
        except Exception as exc:  # pragma: no cover - depends on file contents
            logger.error("failed to read %s: %s", file_path, exc)
            return False
        if frame is None or frame.empty:
            logger.error("data file %s contains no rows", file_path)
            return False
        try:
            standardized = self._standardize(frame)
        except Exception as exc:  # pragma: no cover - defensive
            logger.error("failed to standardise columns: %s", exc)
            return False
        self.raw_data = standardized
        self.source_path = str(file_path)
        self.integrity_issues = check_input_integrity(standardized)
        for issue in self.integrity_issues:
            logger.warning("integrity check: %s", issue)
        return True

    def _standardize(self, frame: pd.DataFrame) -> pd.DataFrame:
        frame = frame.copy()
        frame.columns = [str(c).strip() for c in frame.columns]
        mappings = match_columns(list(frame.columns), self.match_log)
        self.column_mappings = mappings
        matched_required = sum(1 for m in mappings if m.standard_field in REQUIRED_FIELDS)
        self.mapping_accuracy = matched_required / len(REQUIRED_FIELDS)
        if self.mapping_accuracy < MIN_MAPPING_ACCURACY:
            logger.warning("column mapping accuracy %.2f is below %.2f",
                           self.mapping_accuracy, MIN_MAPPING_ACCURACY)
        rename = {m.source_column: m.standard_field for m in mappings}
        table = frame.rename(columns=rename)
        for field in REQUIRED_FIELDS:
            if field not in table.columns:
                table[field] = np.nan
        other = [c for c in table.columns if c not in REQUIRED_FIELDS]
        table = table[list(REQUIRED_FIELDS) + other]

        table["date"] = pd.to_datetime(table["date"], errors="coerce")
        for field in REQUIRED_FIELDS[1:]:
            table[field] = pd.to_numeric(table[field], errors="coerce")
        if table["date"].notna().any():
            table = table[table["date"].notna()]
            table = table.sort_values("date", kind="mergesort").drop_duplicates("date")
        for field in REQUIRED_FIELDS[1:]:
            table[field] = table[field].ffill().fillna(0.0)
        return table.reset_index(drop=True)

    # ------------------------------------------------------------ outputs
    def _require_raw(self) -> pd.DataFrame:
        if self.raw_data is None:
            raise ValueError("no data loaded; call load_raw_data() successfully first")
        return self.raw_data

    def export_raw_csv(self, path) -> str:
        """Write the standardised raw table as CSV."""
        table = self._require_raw()
        out = Path(path)
        out.parent.mkdir(parents=True, exist_ok=True)
        table.to_csv(out, index=False)
        return str(out)

    def write_mapping_log(self, path) -> str:
        """Write the column matching log."""
        out = Path(path)
        out.parent.mkdir(parents=True, exist_ok=True)
        lines = ["Column matching log", f"mapping accuracy: {self.mapping_accuracy:.2%}", ""]
        lines.extend(self.match_log)
        lines.append("")
        lines.append("integrity issues:")
        lines.extend(self.integrity_issues or ["none"])
        out.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return str(out)

    # ------------------------------------------------------------ preprocessing
    def build_compartments(
        self,
        population: float = HUBEI_POPULATION,
        incubation_days: int = INCUBATION_WINDOW_DAYS,
    ) -> pd.DataFrame:
        """Compute daily S, E, I, R.

        I = active cases = cumulative confirmed - deaths - recovered.
        R = cumulative deaths + cumulative recovered.
        E = proxy for the exposed population: new confirmed cases over the next
            ``incubation_days`` days (people infected but not yet confirmed).
        S = N - E - I - R.
        """
        table = self._require_raw()
        if population <= 0:
            raise ValueError("population must be positive")
        if incubation_days < 1:
            raise ValueError("incubation_days must be at least 1")
        confirmed = table["cumulative_confirmed"].to_numpy(dtype=float)
        deaths = table["cumulative_deaths"].to_numpy(dtype=float)
        recovered = table["cumulative_recovered"].to_numpy(dtype=float)
        n_days = len(confirmed)

        removed = deaths + recovered
        infectious = np.clip(confirmed - removed, 0.0, None)
        new_cases = np.clip(np.diff(confirmed, prepend=0.0), 0.0, None)
        exposed = np.zeros(n_days)
        for day in range(n_days):
            exposed[day] = new_cases[day + 1: day + 1 + incubation_days].sum()
        exposed = np.minimum(exposed, np.clip(population - infectious - removed, 0.0, None))
        susceptible = np.clip(population - exposed - infectious - removed, 0.0, None)

        dates = table["date"].to_numpy() if "date" in table.columns else np.arange(n_days)
        compartments = pd.DataFrame({
            "date": dates,
            "cumulative_confirmed": confirmed,
            "cumulative_deaths": deaths,
            "cumulative_recovered": recovered,
            "new_confirmed": new_cases,
            "S": susceptible,
            "E": exposed,
            "I": infectious,
            "R": removed,
        })
        self.compartments = compartments
        return compartments

    def export_text_series(self, output_dir) -> List[str]:
        """Write s.txt, i.txt, r.txt and e.txt (one value per day, one per line)."""
        if self.compartments is None:
            raise ValueError("call build_compartments() before exporting")
        out_dir = Path(output_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        population = float(self.compartments["S"].iloc[0] + self.compartments["E"].iloc[0]
                           + self.compartments["I"].iloc[0] + self.compartments["R"].iloc[0])
        specs = {
            "s.txt": ("S", "susceptible"),
            "i.txt": ("I", "infectious (active cases)"),
            "r.txt": ("R", "removed (deaths + recovered)"),
            "e.txt": ("E", "exposed (proxy)"),
        }
        paths = []
        for filename, (column, description) in specs.items():
            header = (
                f"Daily {description} population {column}; N = {population:.0f}; "
                f"source = {self.source_path}; one value per line, first line = first record"
            )
            path = out_dir / filename
            np.savetxt(path, self.compartments[column].to_numpy(dtype=float),
                       fmt="%.4f", header=header, comments="# ")
            paths.append(str(path))
        return paths
