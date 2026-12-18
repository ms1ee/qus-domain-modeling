"""Loading, column-name matching, preprocessing and export of Hubei COVID-19 data."""
from __future__ import annotations

import difflib
import logging
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

LOGGER = logging.getLogger(__name__)

# Accepted column-name variants (Chinese, English, underscores, spaces, mixed case).
STANDARD_FIELDS: Dict[str, List[str]] = {
    "date": ["date", "日期", "报告日期", "统计日期", "report_date", "report date", "day", "time"],
    "cumulative_confirmed": ["cumulative_confirmed", "累计确诊", "累计确诊病例",
                             "confirmed_cumulative", "total_confirmed", "cumulative_cases",
                             "confirmed"],
    "cumulative_deaths": ["cumulative_deaths", "累计死亡", "累计死亡病例", "deaths",
                          "death", "total_deaths", "cumulative death"],
    "cumulative_recovered": ["cumulative_recovered", "累计治愈", "累计出院", "recovered",
                             "discharges", "discharged", "cured", "治愈", "出院"],
}

# Keywords used when no alias matches: a column containing one of these is a candidate.
KEYWORDS: Dict[str, List[str]] = {
    "date": ["日期", "date", "时间"],
    "cumulative_confirmed": ["确诊", "confirm"],
    "cumulative_deaths": ["死亡", "death"],
    "cumulative_recovered": ["治愈", "出院", "recover", "discharg", "cure"],
}

# Columns describing daily/new counts are never used as cumulative fields.
EXCLUDED_KEYWORDS = ("new", "新增", "daily", "每日", "日新增")

REQUIRED_FIELDS: Tuple[str, ...] = tuple(STANDARD_FIELDS)
CUMULATIVE_FIELDS: Tuple[str, ...] = REQUIRED_FIELDS[1:]
MATCH_CONFIDENCE = {"exact": 1.0, "partial": 0.8, "keyword": 0.7, "fuzzy": 0.6}
MIN_MAPPING_ACCURACY = 0.9


@dataclass
class ColumnMapping:
    """Mapping from a source column to a standard field."""

    source_column_name: str
    standard_field_name: str
    match_type: str
    match_confidence: float


@dataclass
class MappingLog:
    """A single entry of the column matching / processing log."""

    timestamp: datetime
    message: str
    level: str


def normalize_name(name: object) -> str:
    """Lower-case a column name and strip spaces, underscores, hyphens and punctuation."""
    text = str(name).strip().lower()
    return re.sub(r"[\s_\-./()（）]+", "", text)


class DataProcessor:
    """Load, clean and convert cumulative epidemic data into S, E, I, R compartments."""

    def __init__(self, population: int = 58_500_000) -> None:
        if population <= 0:
            raise ValueError("population must be positive")
        self.population = int(population)
        self.raw_data: Optional[pd.DataFrame] = None
        self.clean_frame: Optional[pd.DataFrame] = None
        self.compartments: Optional[pd.DataFrame] = None
        self.column_mappings: Dict[str, ColumnMapping] = {}
        self.mapping_accuracy = 0.0
        self.mapping_logs: List[MappingLog] = []
        self.source_path: Optional[str] = None
        self.source_row_count = 0
        self.source_column_count = 0

    def _log(self, level: str, message: str) -> None:
        """Store a log entry and forward it to the module logger."""
        self.mapping_logs.append(MappingLog(datetime.now(), message, level))
        LOGGER.log(getattr(logging, level, logging.INFO), message)

    @staticmethod
    def _find_match(std_field: str, free_columns: List[str], normalized: Dict[str, str],
                    alias_norms: List[str]) -> Optional[Tuple[str, str]]:
        """Find the best source column: exact alias, partial alias, keyword, then fuzzy."""
        for col in free_columns:
            if normalized[col] in alias_norms:
                return col, "exact"
        for col in free_columns:
            name = normalized[col]
            if len(name) < 2:
                continue
            for alias in alias_norms:
                if len(alias) >= 2 and (alias in name or name in alias):
                    return col, "partial"
        keywords = [normalize_name(k) for k in KEYWORDS.get(std_field, [])]
        for col in free_columns:
            name = normalized[col]
            if any(excl in name for excl in EXCLUDED_KEYWORDS):
                continue
            if any(kw and kw in name for kw in keywords):
                return col, "keyword"
        candidates = {normalized[c]: c for c in free_columns}
        close = difflib.get_close_matches(normalize_name(std_field), list(candidates),
                                          n=1, cutoff=0.6)
        if close:
            return candidates[close[0]], "fuzzy"
        return None

    def match_columns(self, columns) -> Dict[str, ColumnMapping]:
        """Match source column names to the standard fields and log every decision."""
        columns = [str(c) for c in columns]
        normalized = {c: normalize_name(c) for c in columns}
        used: set = set()
        mapping: Dict[str, ColumnMapping] = {}
        for std_field, aliases in STANDARD_FIELDS.items():
            alias_norms = [normalize_name(a) for a in aliases]
            free = [c for c in columns if c not in used]
            match = self._find_match(std_field, free, normalized, alias_norms)
            if match is None:
                self._log("WARNING", f"no source column matched standard field '{std_field}'")
                continue
            col, kind = match
            conf = MATCH_CONFIDENCE[kind]
            mapping[std_field] = ColumnMapping(col, std_field, kind, conf)
            used.add(col)
            self._log("INFO", f"matched column '{col}' -> '{std_field}' "
                              f"({kind} match, confidence {conf:.2f})")
        self.mapping_accuracy = len(mapping) / len(REQUIRED_FIELDS)
        self._log("INFO", f"column mapping accuracy: {self.mapping_accuracy:.0%} "
                          f"({len(mapping)}/{len(REQUIRED_FIELDS)} required fields)")
        return mapping

    @staticmethod
    def _read_table(file_path: Path) -> pd.DataFrame:
        """Read an Excel or CSV table; raises on unsupported or missing files."""
        if not file_path.exists():
            raise FileNotFoundError(f"file not found: {file_path}")
        suffix = file_path.suffix.lower()
        if suffix in (".xlsx", ".xlsm"):
            return pd.read_excel(file_path, engine="openpyxl")
        if suffix == ".xls":
            return pd.read_excel(file_path)
        if suffix == ".csv":
            try:
                return pd.read_csv(file_path, encoding="utf-8-sig")
            except UnicodeDecodeError:
                return pd.read_csv(file_path, encoding="gbk")
        raise ValueError(f"unsupported file extension '{suffix}'")

    def load_raw_data(self, path) -> bool:
        """Load the epidemic table, map its columns, and store the standardized frame.

        Returns False (with raw_data left as None) if the file cannot be loaded or
        required fields cannot be matched.
        """
        self.raw_data = None
        self.clean_frame = None
        self.compartments = None
        self.column_mappings = {}
        self.mapping_logs = []
        file_path = Path(path)
        try:
            frame = self._read_table(file_path)
        except Exception as exc:  # any read failure is reported, never raised
            self._log("ERROR", f"cannot load '{file_path}': {exc}")
            return False
        if frame.empty:
            self._log("ERROR", f"file '{file_path}' contains no rows")
            return False

        self.source_path = str(file_path)
        self.source_row_count, self.source_column_count = frame.shape
        self._log("INFO", f"loaded {self.source_row_count} rows x "
                          f"{self.source_column_count} columns from {file_path}")
        mapping = self.match_columns(frame.columns)
        self.column_mappings = mapping
        missing = [f for f in REQUIRED_FIELDS if f not in mapping]
        if missing:
            self._log("ERROR", f"required fields missing: {', '.join(missing)}")
            return False

        table = pd.DataFrame({std: frame[m.source_column_name].to_numpy()
                              for std, m in mapping.items()})
        table["date"] = pd.to_datetime(table["date"], errors="coerce")
        bad_dates = int(table["date"].isna().sum())
        if bad_dates:
            self._log("WARNING", f"{bad_dates} row(s) with unreadable dates were dropped")
        table = table.dropna(subset=["date"])
        for col in CUMULATIVE_FIELDS:
            table[col] = pd.to_numeric(table[col], errors="coerce")
        table = table.sort_values("date", kind="stable").reset_index(drop=True)
        if table.empty:
            self._log("ERROR", "no valid rows remain after date parsing")
            return False
        self.raw_data = table[list(REQUIRED_FIELDS)]
        return True

    def check_integrity(self) -> List[str]:
        """Check the loaded data for missing values, negatives, decreases and duplicates."""
        issues: List[str] = []
        if self.raw_data is None:
            issues.append("no data loaded")
        else:
            df = self.raw_data
            for col in REQUIRED_FIELDS:
                missing = int(df[col].isna().sum())
                if missing:
                    issues.append(f"{col}: {missing} missing value(s)")
            for col in CUMULATIVE_FIELDS:
                negatives = int((df[col] < 0).sum())
                if negatives:
                    issues.append(f"{col}: {negatives} negative value(s)")
                decreases = int((df[col].diff() < 0).sum())
                if decreases:
                    issues.append(f"{col}: cumulative series decreases {decreases} time(s)")
            if df["date"].duplicated().any():
                issues.append("duplicate dates present")
            if len(df) < 3:
                issues.append("too few rows for model fitting")
        for issue in issues:
            self._log("WARNING", "integrity: " + issue)
        if not issues:
            self._log("INFO", "integrity check passed")
        return issues

    def clean_data(self) -> pd.DataFrame:
        """Interpolate missing values, clip negatives and enforce monotone cumulative counts."""
        if self.raw_data is None:
            raise ValueError("no data loaded")
        df = self.raw_data.copy()
        for col in CUMULATIVE_FIELDS:
            series = df[col].interpolate(limit_direction="both").fillna(0.0).clip(lower=0.0)
            df[col] = np.maximum.accumulate(series.to_numpy(dtype=float))
        self.clean_frame = df
        return df

    def compute_compartments(self, latent_days: int = 5) -> pd.DataFrame:
        """Derive daily S, E, I, R from cumulative data.

        I = confirmed - deaths - recovered (active cases).
        R = deaths + recovered.
        E = cases expected to be confirmed within `latent_days` days (exposed pool).
        S = population - E - I - R (clipped at zero).
        """
        if self.clean_frame is None:
            self.clean_data()
        df = self.clean_frame
        if latent_days < 0:
            raise ValueError("latent_days must be non-negative")
        confirmed = df["cumulative_confirmed"].to_numpy(dtype=float)
        deaths = df["cumulative_deaths"].to_numpy(dtype=float)
        recovered = df["cumulative_recovered"].to_numpy(dtype=float)
        n = len(confirmed)
        ahead = np.minimum(np.arange(n) + latent_days, n - 1)
        exposed = np.maximum(confirmed[ahead] - confirmed, 0.0)
        infectious = np.maximum(confirmed - deaths - recovered, 0.0)
        removed = deaths + recovered
        susceptible = np.maximum(self.population - exposed - infectious - removed, 0.0)
        new_confirmed = np.diff(confirmed, prepend=confirmed[0])
        self.compartments = pd.DataFrame({
            "date": df["date"].to_numpy(),
            "S": susceptible,
            "E": exposed,
            "I": infectious,
            "R": removed,
            "new_confirmed": new_confirmed,
        })
        self._log("INFO", f"computed {n} daily compartment records (latent_days={latent_days})")
        return self.compartments

    def export_standardized(self, data_dir) -> Dict[str, Path]:
        """Write s.txt, i.txt, r.txt and e.txt (one daily value per line)."""
        if self.compartments is None:
            self.compute_compartments()
        directory = Path(data_dir)
        directory.mkdir(parents=True, exist_ok=True)
        outputs: Dict[str, Path] = {}
        for variable in ("S", "I", "R", "E"):
            path = directory / f"{variable.lower()}.txt"
            np.savetxt(path, self.compartments[variable].to_numpy(dtype=float), fmt="%.4f")
            outputs[variable] = path
        self._log("INFO", f"exported standardized files to {directory}")
        return outputs

    def save_raw_csv(self, path) -> Optional[Path]:
        """Save the standardized raw table as CSV; returns None when no data is loaded."""
        if self.raw_data is None:
            return None
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        self.raw_data.to_csv(target, index=False, encoding="utf-8-sig")
        return target

    def write_mapping_log(self, path) -> Path:
        """Write the column matching and processing log to a text file."""
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        lines = [f"{entry.timestamp:%Y-%m-%d %H:%M:%S} [{entry.level}] {entry.message}"
                 for entry in self.mapping_logs]
        target.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return target
