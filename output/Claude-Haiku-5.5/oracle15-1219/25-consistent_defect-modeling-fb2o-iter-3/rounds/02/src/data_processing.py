"""Data loading, automatic column matching, cleaning and daily compartment preprocessing."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence

import numpy as np
import pandas as pd

from utils import ensure_dir, get_logger

logger = get_logger()

REQUIRED_FIELDS = (
    "date",
    "cumulative_confirmed",
    "cumulative_deaths",
    "cumulative_recovered",
)
NUMERIC_FIELDS = REQUIRED_FIELDS[1:]
EXPECTED_ROWS = 77

FIELD_ALIASES = {
    "date": [
        "date", "日期", "report_date", "reportdate", "time", "statistic_date",
        "统计日期", "报告日期",
    ],
    "cumulative_confirmed": [
        "cumulative_confirmed", "cumulativeconfirmed", "confirmed_cumulative",
        "total_confirmed", "accumulated_confirmed", "累计确诊", "累计确诊病例", "确诊累计",
    ],
    "cumulative_deaths": [
        "cumulative_deaths", "cumulativedeaths", "cumulative_death", "total_deaths",
        "deaths", "累计死亡", "累计死亡病例", "死亡累计",
    ],
    "cumulative_recovered": [
        "cumulative_recovered", "cumulativerecovered", "total_recovered",
        "cumulative_cured", "cumulative_discharged", "recovered", "cured", "discharges",
        "累计治愈", "累计出院", "治愈累计", "出院累计",
    ],
}

FIELD_KEYWORDS = {
    "date": ("date", "日期", "time"),
    "cumulative_confirmed": ("confirm", "确诊"),
    "cumulative_deaths": ("death", "decease", "死亡"),
    "cumulative_recovered": ("recover", "cure", "discharg", "治愈", "出院"),
}

# Columns describing daily increments must not be matched to cumulative fields.
EXCLUDE_KEYWORDS = ("new", "daily", "increase", "increment", "新增", "每日", "日增")


@dataclass
class ColumnMapping:
    """Mapping from a source column to a standard field."""

    source_column_name: str
    standard_field_name: str
    match_accuracy: float


def normalize_column_name(name) -> str:
    """Lower-case a column name and unify separators to single underscores.

    CamelCase boundaries become underscores, so "CumulativeConfirmed",
    "Cumulative Confirmed" and "cumulative_confirmed" normalise identically.
    """
    text = re.sub(r"(?<=[a-z])(?=[A-Z])", "_", str(name).strip()).lower()
    text = re.sub(r"[\s\-\./\\()（）\[\]{}:：]+", "_", text)
    return text.strip("_")


def compact_key(name) -> str:
    """Comparison key: normalised name without separators."""
    return re.sub(r"[\W_]+", "", normalize_column_name(name))


class DataProcessor:
    """Load epidemic data, match columns, clean it and derive S, E, I, R series."""

    def __init__(self):
        self.raw_data: Optional[pd.DataFrame] = None
        self.source_file: Optional[str] = None
        self.column_mappings: List[ColumnMapping] = []
        self.match_log: List[str] = []
        self.match_accuracy: float = 0.0
        self.integrity_issues: List[str] = []
        self.daily_data: Optional[pd.DataFrame] = None

    # ------------------------------------------------------------------ matching
    def match_columns(self, columns: Sequence) -> Dict[str, str]:
        """Match source columns to standard fields.

        Exact alias matches (after normalisation) score 1.0; keyword matches
        score 0.7 and never use columns that describe daily increments.

        Returns:
            dict mapping standard field name to the source column name.
        """
        mapping: Dict[str, str] = {}
        self.column_mappings = []
        self.match_log = []
        used = set()
        for field in REQUIRED_FIELDS:
            aliases = {compact_key(alias) for alias in FIELD_ALIASES[field]}
            keywords = [compact_key(k) for k in FIELD_KEYWORDS[field]]
            excludes = [compact_key(k) for k in EXCLUDE_KEYWORDS]
            best_col, best_score, method = None, 0.0, ""
            for col in columns:
                if col in used:
                    continue
                key = compact_key(col)
                if not key:
                    continue
                if key in aliases:
                    score, how = 1.0, "exact alias"
                elif any(kw in key for kw in keywords) and not any(
                    ex in key for ex in excludes
                ):
                    score, how = 0.7, "keyword"
                else:
                    continue
                if score > best_score:
                    best_col, best_score, method = col, score, how
            if best_col is None:
                self.match_log.append(f"[MISS] no source column matched '{field}'")
                continue
            used.add(best_col)
            mapping[field] = best_col
            self.column_mappings.append(
                ColumnMapping(str(best_col), field, best_score)
            )
            self.match_log.append(
                f"[MATCH] '{best_col}' -> '{field}' (accuracy {best_score:.2f}, {method})"
            )
        self.match_accuracy = len(mapping) / len(REQUIRED_FIELDS)
        for line in self.match_log:
            logger.info(line)
        logger.info("column mapping accuracy: %.0f%%", 100.0 * self.match_accuracy)
        return mapping

    # ------------------------------------------------------------------ loading
    def load_raw_data(self, path) -> bool:
        """Load a CSV or Excel file and standardise its key fields.

        Returns:
            True on success. False (with raw_data left as None) if the file
            cannot be read or required fields cannot be matched.
        """
        self.raw_data = None
        path = str(path)
        if not os.path.isfile(path):
            logger.error("data file not found: %s", path)
            return False
        ext = os.path.splitext(path)[1].lower()
        try:
            if ext == ".csv":
                frame = pd.read_csv(path)
            elif ext == ".xlsx":
                frame = pd.read_excel(path, engine="openpyxl")
            elif ext == ".xls":
                frame = pd.read_excel(path)
            else:
                logger.error("unsupported data format '%s'", ext)
                return False
        except Exception as exc:  # pragma: no cover - depends on file content
            logger.error("failed to read %s: %s", path, exc)
            return False
        if frame is None or frame.empty:
            logger.error("data file %s contains no rows", path)
            return False

        mapping = self.match_columns(list(frame.columns))
        missing = [f for f in REQUIRED_FIELDS if f not in mapping]
        if missing:
            logger.error("required fields not found in data: %s", ", ".join(missing))
            return False

        standard = pd.DataFrame(
            {field: frame[mapping[field]].values for field in REQUIRED_FIELDS}
        )
        try:
            cleaned = self._clean(standard)
        except Exception as exc:  # pragma: no cover - defensive
            logger.error("data cleaning failed: %s", exc)
            return False
        if len(cleaned) < 2:
            logger.error("at least two valid rows are required, found %d", len(cleaned))
            return False

        self.source_file = path
        self.raw_data = cleaned
        self.integrity_issues = self.validate_integrity()
        return True

    def _clean(self, df: pd.DataFrame) -> pd.DataFrame:
        """Parse types, drop bad rows, fill gaps and enforce cumulative monotonicity."""
        issues: List[str] = []
        df = df.copy()
        df["date"] = pd.to_datetime(df["date"], errors="coerce")
        bad_dates = int(df["date"].isna().sum())
        if bad_dates:
            issues.append(f"{bad_dates} row(s) with unparseable dates were dropped")
        for field in NUMERIC_FIELDS:
            df[field] = pd.to_numeric(df[field], errors="coerce")
            missing = int(df[field].isna().sum())
            if missing:
                issues.append(f"{missing} missing value(s) in '{field}' were filled")
        df = (
            df.dropna(subset=["date"])
            .sort_values("date")
            .drop_duplicates("date", keep="last")
            .reset_index(drop=True)
        )
        df[list(NUMERIC_FIELDS)] = df[list(NUMERIC_FIELDS)].ffill().bfill().fillna(0.0)
        for field in NUMERIC_FIELDS:
            negatives = int((df[field] < 0).sum())
            if negatives:
                issues.append(f"{negatives} negative value(s) in '{field}' set to 0")
                df[field] = df[field].clip(lower=0.0)
            decreases = int((df[field].diff().fillna(0.0) < 0).sum())
            if decreases:
                issues.append(
                    f"'{field}' decreases on {decreases} day(s); cumulative maximum applied"
                )
                df[field] = df[field].cummax()
        self.integrity_issues = issues
        return df

    def validate_integrity(self) -> List[str]:
        """Return the list of integrity findings for the loaded data."""
        if self.raw_data is None:
            return ["no data loaded"]
        issues = list(self.integrity_issues)
        expected_columns = ["date", *NUMERIC_FIELDS]
        missing_cols = [c for c in expected_columns if c not in self.raw_data.columns]
        if missing_cols:
            issues.append(f"missing columns: {', '.join(missing_cols)}")
        if len(self.raw_data) != EXPECTED_ROWS:
            issues.append(
                f"expected {EXPECTED_ROWS} rows, found {len(self.raw_data)}"
            )
        for message in issues:
            logger.warning("data integrity: %s", message)
        return issues

    def save_raw_csv(self, path: str) -> bool:
        """Store the standardised raw table as CSV. Returns False if no data is loaded."""
        if self.raw_data is None:
            return False
        parent = os.path.dirname(path)
        if parent:
            ensure_dir(parent)
        self.raw_data.to_csv(path, index=False)
        return True

    # ------------------------------------------------------------ preprocessing
    def compute_daily_compartments(self, population: float) -> pd.DataFrame:
        """Derive daily S, E, I and R values.

        Definitions (documented approximations):
            R = cumulative deaths + cumulative recovered (removed)
            I = cumulative confirmed - R (active infections)
            E = daily newly confirmed cases (exposed-to-detection proxy)
            S = population - cumulative confirmed
        so that S + I + R equals the population on every day.
        """
        if self.raw_data is None:
            raise ValueError("no data loaded; call load_raw_data() first")
        if population <= 0:
            raise ValueError(f"population must be positive, got {population}")
        df = self.raw_data
        confirmed = df["cumulative_confirmed"].to_numpy(dtype=float)
        removed = (df["cumulative_deaths"] + df["cumulative_recovered"]).to_numpy(dtype=float)
        infectious = np.clip(confirmed - removed, 0.0, None)
        exposed = np.clip(np.diff(confirmed, prepend=confirmed[0]), 0.0, None)
        susceptible = np.clip(float(population) - confirmed, 0.0, None)
        self.daily_data = pd.DataFrame(
            {
                "date": df["date"].dt.strftime("%Y-%m-%d").values,
                "susceptible": susceptible,
                "exposed": exposed,
                "infectious": infectious,
                "recovered": removed,
            }
        )
        return self.daily_data

    def get_observed_series(self) -> Dict[str, np.ndarray]:
        """Return the daily series as arrays keyed by S, E, I, R and time."""
        if self.daily_data is None:
            raise ValueError("daily compartments not computed")
        return {
            "time": np.arange(len(self.daily_data), dtype=float),
            "S": self.daily_data["susceptible"].to_numpy(dtype=float),
            "E": self.daily_data["exposed"].to_numpy(dtype=float),
            "I": self.daily_data["infectious"].to_numpy(dtype=float),
            "R": self.daily_data["recovered"].to_numpy(dtype=float),
        }

    def write_compartment_files(self, out_dir: str) -> Dict[str, str]:
        """Write s.txt, i.txt, r.txt, e.txt (one value per line) and daily CSV."""
        if self.daily_data is None:
            raise ValueError("daily compartments not computed")
        ensure_dir(out_dir)
        paths = {}
        for key, column in (
            ("s", "susceptible"),
            ("i", "infectious"),
            ("r", "recovered"),
            ("e", "exposed"),
        ):
            path = os.path.join(out_dir, f"{key}.txt")
            np.savetxt(path, self.daily_data[column].to_numpy(dtype=float), fmt="%.4f")
            paths[key] = path
        csv_path = os.path.join(out_dir, "daily_compartments.csv")
        self.daily_data.to_csv(csv_path, index=False)
        paths["csv"] = csv_path
        logger.info("compartment files written to %s", out_dir)
        return paths
