"""Loading, column-name matching, integrity checks and preprocessing of COVID-19 data."""

from __future__ import annotations

import difflib
import logging
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

# Standard field -> accepted column-name variants (mixed Chinese/English, separators, case).
STANDARD_FIELDS: Dict[str, List[str]] = {
    "date": ["date", "日期", "report_date", "stat_date", "dt", "day", "datetime", "time"],
    "cumulative_confirmed": [
        "cumulative_confirmed",
        "累计确诊",
        "累计确诊病例",
        "confirmed_cumulative",
        "total_confirmed",
        "cum_confirmed",
        "ConfirmedCases",
        "confirmed_cases",
    ],
    "cumulative_deaths": [
        "cumulative_deaths",
        "累计死亡",
        "累计死亡病例",
        "deaths",
        "death",
        "total_deaths",
        "cum_deaths",
    ],
    "cumulative_recovered": [
        "cumulative_recovered",
        "累计治愈",
        "累计出院",
        "治愈",
        "出院",
        "cumulative_discharged",
        "recovered",
        "discharged",
        "cured",
        "cum_recovered",
    ],
}

FUZZY_THRESHOLD = 0.8
NORMALIZED_SCORE = 0.95
CUMULATIVE_FIELDS = ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
CSV_ENCODINGS = ("utf-8", "utf-8-sig", "gbk", "latin-1")


@dataclass
class ColumnMapping:
    """Mapping from a source column to a standard field."""

    source_column: str
    standard_field: str
    match_method: str
    match_accuracy: float


def compact_key(name) -> str:
    """Lower-case key with separators removed, e.g. 'Cumulative_Confirmed' -> 'cumulativeconfirmed'."""
    text = str(name).strip().lower()
    return re.sub(r"[^0-9a-z\u4e00-\u9fff]", "", text)


def observed_series(processed: pd.DataFrame) -> Dict[str, np.ndarray]:
    """Return the S, E, I, R series of a processed table as float arrays."""
    return {key: processed[key].to_numpy(dtype=float) for key in ("S", "E", "I", "R")}


class DataProcessor:
    """Load Hubei COVID-19 data, match its columns, check it and derive S/E/I/R."""

    def __init__(self) -> None:
        self.raw_data: Optional[pd.DataFrame] = None
        self.source_path: Optional[Path] = None
        self.column_mappings: List[ColumnMapping] = []
        self.mapping_log: List[str] = []
        self.validation_issues: List[str] = []
        self.mapping_accuracy: float = 0.0
        self.processed_data: Optional[pd.DataFrame] = None

    # ------------------------------------------------------------------ logging
    def _log(self, level: str, message: str) -> None:
        """Record a message in the mapping log and in the module logger."""
        stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        self.mapping_log.append(f"{stamp} [{level}] {message}")
        logger.log(getattr(logging, level, logging.INFO), message)

    # --------------------------------------------------------- column matching
    @staticmethod
    def _score_column(column: str, aliases: Sequence[str]) -> Optional[Tuple[float, str]]:
        """Best (score, method) for one source column against a list of aliases."""
        key = compact_key(column)
        best: Optional[Tuple[float, str]] = None
        for alias in aliases:
            if column.strip() == alias:
                return 1.0, "exact"
            if key == compact_key(alias):
                candidate: Optional[Tuple[float, str]] = (NORMALIZED_SCORE, "normalized")
            else:
                ratio = difflib.SequenceMatcher(None, key, compact_key(alias)).ratio()
                candidate = (ratio, "fuzzy") if ratio >= FUZZY_THRESHOLD else None
            if candidate and (best is None or candidate[0] > best[0]):
                best = candidate
        return best

    def match_columns(self, columns: Sequence) -> Dict[str, ColumnMapping]:
        """Match source columns to standard fields and log every decision."""
        names = [str(column) for column in columns]
        used = set()
        result: Dict[str, ColumnMapping] = {}
        for standard, aliases in STANDARD_FIELDS.items():
            best: Optional[Tuple[float, str, str]] = None
            for column in names:
                if column in used:
                    continue
                scored = self._score_column(column, aliases)
                if scored and (best is None or scored[0] > best[0]):
                    best = (scored[0], column, scored[1])
            if best is None:
                self._log("WARNING", f"no source column matched standard field '{standard}'")
                continue
            score, column, method = best
            used.add(column)
            result[standard] = ColumnMapping(column, standard, method, round(score, 4))
            self._log(
                "INFO",
                f"matched column '{column}' -> '{standard}' via {method} (accuracy {score:.2f})",
            )
        self.mapping_accuracy = len(result) / len(STANDARD_FIELDS)
        self.column_mappings = list(result.values())
        self._log("INFO", f"column mapping accuracy: {self.mapping_accuracy:.0%}")
        return result

    # ------------------------------------------------------------- loading
    @staticmethod
    def _read_csv(file_path: Path) -> pd.DataFrame:
        """Read a CSV trying several common encodings (UTF-8, UTF-8 with BOM, GBK)."""
        last_error: Optional[Exception] = None
        for encoding in CSV_ENCODINGS:
            try:
                return pd.read_csv(file_path, encoding=encoding)
            except UnicodeDecodeError as exc:
                last_error = exc
        raise ValueError(f"unable to decode CSV file: {last_error}")

    def load_raw_data(self, path) -> bool:
        """Load an Excel or CSV file; return False (and keep raw_data None) on failure."""
        self.raw_data = None
        self.column_mappings = []
        self.mapping_log = []
        self.validation_issues = []
        file_path = Path(path)
        if not file_path.exists():
            self._log("ERROR", f"data file not found: {file_path}")
            return False
        try:
            suffix = file_path.suffix.lower()
            if suffix in (".xlsx", ".xlsm", ".xls"):
                raw = pd.read_excel(file_path)
            elif suffix == ".csv":
                raw = self._read_csv(file_path)
            else:
                self._log("ERROR", f"unsupported file type: {suffix}")
                return False
        except Exception as exc:  # any read failure means the data cannot be used
            self._log("ERROR", f"failed to read {file_path}: {exc}")
            return False
        if raw is None or raw.empty:
            self._log("ERROR", f"data file {file_path} contains no rows")
            return False

        self.source_path = file_path
        mapping = self.match_columns(raw.columns)
        if "date" not in mapping or "cumulative_confirmed" not in mapping:
            self._log(
                "ERROR",
                "required fields 'date' and 'cumulative_confirmed' could not be matched",
            )
            return False

        table = pd.DataFrame(index=raw.index)
        for standard in STANDARD_FIELDS:
            if standard in mapping:
                table[standard] = raw[mapping[standard].source_column]
            else:
                table[standard] = np.nan
                self._log("WARNING", f"field '{standard}' missing, filled with NaN")
        table["date"] = pd.to_datetime(table["date"], errors="coerce")
        for standard in STANDARD_FIELDS:
            if standard != "date":
                table[standard] = pd.to_numeric(table[standard], errors="coerce")
        table = table.sort_values("date", kind="mergesort").reset_index(drop=True)
        self.raw_data = table

        self.validation_issues = self.check_integrity()
        for issue in self.validation_issues:
            self._log("WARNING", issue)
        return True

    # ------------------------------------------------------------ validation
    def check_integrity(self) -> List[str]:
        """Input data integrity checks; returns a list of issue descriptions."""
        if self.raw_data is None:
            return ["no data loaded"]
        table = self.raw_data
        issues: List[str] = []
        total = len(table)
        bad_dates = int(table["date"].isna().sum())
        if bad_dates:
            issues.append(f"{bad_dates} rows have missing or unparseable dates")
        duplicates = int(table["date"].dropna().duplicated().sum())
        if duplicates:
            issues.append(f"{duplicates} duplicated dates found")
        for column in CUMULATIVE_FIELDS:
            values = table[column]
            missing = int(values.isna().sum())
            if missing == total:
                issues.append(f"column '{column}' is entirely missing")
                continue
            if missing:
                issues.append(f"{missing} missing values in '{column}'")
            negative = int((values.dropna() < 0).sum())
            if negative:
                issues.append(f"{negative} negative values in '{column}'")
            decreasing = int((values.diff().dropna() < 0).sum())
            if decreasing:
                issues.append(f"'{column}' is not monotonic ({decreasing} decreases)")
        return issues

    def clean_data(self) -> pd.DataFrame:
        """Return a cleaned copy: valid dates, unique dates, interpolated and monotone cumulatives."""
        if self.raw_data is None:
            raise ValueError("no data loaded; call load_raw_data first")
        table = self.raw_data.dropna(subset=["date"]).drop_duplicates("date").copy()
        table = table.sort_values("date").reset_index(drop=True)
        if table.empty:
            raise ValueError("no usable rows remain after cleaning")
        for column in CUMULATIVE_FIELDS:
            values = table[column].interpolate(limit_direction="both")
            values = values.fillna(0.0).clip(lower=0.0)
            table[column] = values.cummax()
        return table

    # ------------------------------------------------------------- preprocessing
    def compute_compartments(
        self, population: float, incubation_days: int = 5
    ) -> pd.DataFrame:
        """Derive daily S, E, I, R series.

        * I (active infections) = confirmed - deaths - recovered
        * R (removed) = deaths + recovered
        * E (exposed) = confirmed cases over the next ``incubation_days`` days
        * S = population - E - I - R (non-negative)
        """
        if population <= 0:
            raise ValueError("population must be positive")
        if incubation_days < 1:
            raise ValueError("incubation_days must be at least 1")
        table = self.clean_data()
        confirmed = table["cumulative_confirmed"].to_numpy(dtype=float)
        deaths = table["cumulative_deaths"].to_numpy(dtype=float)
        recovered = table["cumulative_recovered"].to_numpy(dtype=float)
        new_confirmed = np.clip(np.diff(confirmed, prepend=0.0), 0.0, None)

        active = np.clip(confirmed - deaths - recovered, 0.0, None)
        removed = deaths + recovered
        n_days = confirmed.size
        exposed = np.zeros(n_days)
        for day in range(n_days):
            exposed[day] = new_confirmed[day + 1: day + 1 + incubation_days].sum()
        susceptible = np.clip(population - exposed - active - removed, 0.0, None)

        processed = pd.DataFrame(
            {
                "date": table["date"].to_numpy(),
                "S": susceptible,
                "E": exposed,
                "I": active,
                "R": removed,
                "new_confirmed": new_confirmed,
            }
        )
        self.processed_data = processed
        return processed

    # ------------------------------------------------------------- outputs
    def write_standard_files(self, processed: pd.DataFrame, out_dir) -> Dict[str, Path]:
        """Write s.txt, e.txt, i.txt, r.txt as tab-separated date/value text files."""
        directory = Path(out_dir)
        directory.mkdir(parents=True, exist_ok=True)
        paths: Dict[str, Path] = {}
        for key, filename in (("S", "s.txt"), ("E", "e.txt"), ("I", "i.txt"), ("R", "r.txt")):
            path = directory / filename
            with path.open("w", encoding="utf-8") as handle:
                handle.write("date\tvalue\n")
                for date_value, value in zip(processed["date"], processed[key]):
                    date_text = pd.Timestamp(date_value).strftime("%Y-%m-%d")
                    handle.write(f"{date_text}\t{float(value):.4f}\n")
            paths[key] = path
        return paths

    def save_raw_csv(self, path) -> bool:
        """Store the raw standardized table as CSV; returns False when nothing is loaded."""
        if self.raw_data is None:
            return False
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        self.raw_data.to_csv(target, index=False)
        return True

    def write_mapping_log(self, path) -> Path:
        """Write the column matching log to a text file."""
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("w", encoding="utf-8") as handle:
            handle.write("\n".join(self.mapping_log) + "\n")
        return target
