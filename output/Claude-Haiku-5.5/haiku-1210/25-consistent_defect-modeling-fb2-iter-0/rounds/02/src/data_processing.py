"""Data loading, column matching, and preprocessing for Hubei COVID-19 data.

The loader accepts Excel (.xlsx/.xlsm) and CSV files whose column names may be
in Chinese or English, separated by underscores or spaces, and in any case.
Each standard field is matched by exact normalized name, then by token-aware
substring, then by fuzzy similarity. Every decision is logged.
"""

import logging
import os
import re
from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

DEFAULT_POPULATION = 58500000  # approximate population of Hubei Province
INCUBATION_WINDOW_DAYS = 5
FUZZY_CUTOFF = 0.8

STANDARD_FIELDS: Dict[str, List[str]] = {
    "date": ["date", "日期", "报告日期", "time", "report_date", "reportdate", "datetime"],
    "cumulative_confirmed": ["cumulative_confirmed", "累计确诊", "累计确诊病例",
                             "confirmed", "total_confirmed", "confirmed_cases",
                             "cumulative confirmed", "确诊累计"],
    "cumulative_deaths": ["cumulative_deaths", "累计死亡", "累计死亡病例", "deaths",
                          "total_deaths", "death", "cumulative death"],
    "cumulative_recovered": ["cumulative_recovered", "累计治愈", "累计出院", "recovered",
                             "discharged", "cured", "total_recovered",
                             "cumulative_discharged"],
}

NUMERIC_FIELDS = ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")


@dataclass
class DataColumnMapping:
    """Mapping from a source column to a standard field."""
    sourceColumnName: str
    standardField: str
    matchAccuracy: float


def normalize_column_name(name) -> str:
    """Lower-case a column name and unify separators (spaces, '-', '.', brackets) to '_'."""
    text = str(name).strip().lower()
    text = re.sub(r"[\s\-\./\\()\[\]（）【】:：]+", "_", text)
    return re.sub(r"_+", "_", text).strip("_")


def _match_score(method: str, column_key: str, alias_key: str) -> float:
    """Score how well a normalized column name matches a normalized alias."""
    if not alias_key:
        return 0.0
    if method == "exact":
        return 1.0 if column_key == alias_key else 0.0
    if method == "substring":
        if alias_key.isascii():
            return 0.95 if f"_{alias_key}_" in f"_{column_key}_" else 0.0
        return 0.95 if alias_key in column_key else 0.0
    ratio = SequenceMatcher(None, column_key, alias_key).ratio()
    return ratio if ratio >= FUZZY_CUTOFF else 0.0


def match_columns(columns: List[str]) -> List[DataColumnMapping]:
    """Match raw column names to standard fields, logging every decision."""
    normalized = {col: normalize_column_name(col) for col in columns}
    aliases = {field: [normalize_column_name(a) for a in names]
               for field, names in STANDARD_FIELDS.items()}
    mappings: List[DataColumnMapping] = []
    used = set()
    for method in ("exact", "substring", "fuzzy"):
        for field in STANDARD_FIELDS:
            if any(m.standardField == field for m in mappings):
                continue
            best_col, best_score = None, 0.0
            for col in columns:
                if col in used:
                    continue
                score = max(_match_score(method, normalized[col], alias)
                            for alias in aliases[field])
                if score > best_score:
                    best_col, best_score = col, score
            if best_col is not None:
                used.add(best_col)
                mappings.append(DataColumnMapping(best_col, field, best_score))
                logger.info("column match [%s]: '%s' -> %s (accuracy %.2f)",
                            method, best_col, field, best_score)
    matched = {m.standardField for m in mappings}
    for field in STANDARD_FIELDS:
        if field not in matched:
            logger.warning("no column matched standard field '%s'", field)
    return mappings


class DataProcessor:
    """Loads epidemic data, matches columns, and derives S, E, I, R series."""

    def __init__(self) -> None:
        self.raw_data: Optional[pd.DataFrame] = None
        self.column_mappings: List[DataColumnMapping] = []
        self.match_log: List[str] = []
        self.mapping_accuracy: float = 0.0
        self.integrity_issues: List[str] = []
        self.population_n: int = DEFAULT_POPULATION

    def load_raw_data(self, path) -> bool:
        """Load an Excel or CSV file. Returns False (raw_data stays None) on failure."""
        self.raw_data = None
        self.column_mappings = []
        self.match_log = []
        self.mapping_accuracy = 0.0
        if not path or not os.path.isfile(str(path)):
            logger.error("data file not found: %s", path)
            return False
        ext = os.path.splitext(str(path))[1].lower()
        try:
            if ext in (".xlsx", ".xlsm"):
                df = pd.read_excel(path, engine="openpyxl")
            elif ext == ".csv":
                df = pd.read_csv(path)
            else:
                logger.error("unsupported data file format: %s", ext)
                return False
        except Exception as exc:  # noqa: BLE001 - report any loader failure
            logger.error("failed to read %s: %s", path, exc)
            return False
        if df.empty:
            logger.error("data file %s contains no rows", path)
            return False

        df.columns = [str(c).strip() for c in df.columns]
        self.column_mappings = match_columns(list(df.columns))
        self.mapping_accuracy = len(self.column_mappings) / len(STANDARD_FIELDS)
        self.match_log = [f"{m.sourceColumnName} -> {m.standardField} "
                          f"(accuracy {m.matchAccuracy:.2f})" for m in self.column_mappings]
        logger.info("column mapping accuracy: %.1f%%", self.mapping_accuracy * 100)

        matched = {m.standardField: m.sourceColumnName for m in self.column_mappings}
        if "date" not in matched or "cumulative_confirmed" not in matched:
            logger.error("required fields 'date' and 'cumulative_confirmed' are missing")
            return False

        df = df.rename(columns={src: std for std, src in matched.items()})
        df["date"] = pd.to_datetime(df["date"], errors="coerce")
        bad_dates = int(df["date"].isna().sum())
        if bad_dates:
            logger.warning("dropping %d rows with unparseable dates", bad_dates)
            df = df[df["date"].notna()].copy()

        for field in NUMERIC_FIELDS:
            if field not in df.columns:
                logger.warning("field '%s' missing; assuming zero", field)
                df[field] = 0.0
            df[field] = pd.to_numeric(df[field], errors="coerce")
            missing = int(df[field].isna().sum())
            if missing:
                logger.warning("field '%s' has %d invalid entries; forward-filled", field, missing)
                df[field] = df[field].ffill().fillna(0.0)

        df = df.sort_values("date").reset_index(drop=True)
        self.integrity_issues = self.check_integrity(df)
        self.raw_data = df
        return True

    @staticmethod
    def check_integrity(df: pd.DataFrame) -> List[str]:
        """Input data integrity checks; returns a list of issue descriptions."""
        issues = []
        if df["date"].duplicated().any():
            issues.append("duplicate dates found")
        for field in NUMERIC_FIELDS:
            values = df[field].to_numpy(dtype=float)
            if np.any(values < 0):
                issues.append(f"negative values in {field}")
            if np.any(np.diff(values) < 0):
                issues.append(f"{field} is not monotonically non-decreasing")
        for issue in issues:
            logger.warning("integrity check: %s", issue)
        return issues

    def save_raw_csv(self, path: str) -> None:
        """Save the loaded (standardized) raw table as CSV."""
        if self.raw_data is None:
            raise ValueError("no raw data loaded")
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        self.raw_data.to_csv(path, index=False)

    def compute_daily_states(self, population_n=None, incubation_days=INCUBATION_WINDOW_DAYS):
        """Derive daily S, E, I, R counts.

        R = cumulative deaths + cumulative recovered.
        Active cases = cumulative confirmed - R.
        E = new cases over the last ``incubation_days`` days (capped at active cases).
        I = active cases - E. S = N - E - I - R (clipped at zero).
        """
        if self.raw_data is None:
            raise ValueError("no data loaded; call load_raw_data first")
        n_pop = float(population_n if population_n is not None else self.population_n)
        if n_pop <= 0:
            raise ValueError("population must be positive")
        df = self.raw_data
        confirmed = np.maximum.accumulate(df["cumulative_confirmed"].to_numpy(dtype=float))
        deaths = np.maximum.accumulate(df["cumulative_deaths"].to_numpy(dtype=float))
        recovered = np.maximum.accumulate(df["cumulative_recovered"].to_numpy(dtype=float))
        removed = deaths + recovered
        active = np.clip(confirmed - removed, 0.0, None)
        new_cases = np.diff(confirmed, prepend=0.0)
        n_days = len(df)
        exposed = np.zeros(n_days)
        for k in range(n_days):
            start = max(0, k - incubation_days + 1)
            exposed[k] = min(float(new_cases[start:k + 1].sum()), active[k])
        infectious = active - exposed
        susceptible = np.clip(n_pop - exposed - infectious - removed, 0.0, None)
        daily = pd.DataFrame({
            "date": df["date"].dt.date,
            "cumulative_confirmed": confirmed.astype(np.int64),
            "deaths": deaths.astype(np.int64),
            "discharged": recovered.astype(np.int64),
            "s": np.rint(susceptible).astype(np.int64),
            "e": np.rint(exposed).astype(np.int64),
            "i": np.rint(infectious).astype(np.int64),
            "r": np.rint(removed).astype(np.int64),
        })
        return daily

    def write_state_files(self, daily: pd.DataFrame, output_dir: str) -> Dict[str, str]:
        """Write s.txt, i.txt, r.txt, e.txt as tab-separated 'date value' tables."""
        os.makedirs(output_dir, exist_ok=True)
        paths = {}
        for key in ("s", "i", "r", "e"):
            path = os.path.join(output_dir, f"{key}.txt")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("date\tvalue\n")
                for date_value, value in zip(daily["date"], daily[key]):
                    handle.write(f"{date_value}\t{int(value)}\n")
            paths[key] = path
        logger.info("state files written to %s", output_dir)
        return paths
