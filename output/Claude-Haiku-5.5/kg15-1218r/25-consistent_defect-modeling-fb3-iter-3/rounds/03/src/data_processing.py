"""Real-data loading, automatic column matching, integrity checks and preprocessing.

Input: Hubei Province COVID-19 table (Excel or CSV) with cumulative counts.
Output: daily compartments S, E, I, R (sum equals the population) and the
standardised text files data/s.txt, i.txt, r.txt, e.txt.

Compartment definitions used for the real data:
    R = cumulative recovered + cumulative deaths (removed)
    active = cumulative confirmed - R
    E = min(active, new confirmed cases in the last LATENT_WINDOW_DAYS days)
    I = active - E
    S = N - cumulative confirmed
"""

from __future__ import annotations

import logging
import os
import re
from dataclasses import dataclass
from datetime import datetime
from difflib import SequenceMatcher
from typing import Dict, List, Optional, Sequence

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

HUBEI_POPULATION = 58_500_000
LATENT_WINDOW_DAYS = 5
MATCH_THRESHOLD = 0.80

KEY_FIELDS = ("date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
COUNT_FIELDS = KEY_FIELDS[1:]

# Accepted column-name variants (mixed Chinese/English, underscores, spaces, case).
STANDARD_FIELDS: Dict[str, List[str]] = {
    "date": ["date", "日期", "report_date", "record_date", "datetime", "time", "report date"],
    "cumulative_confirmed": [
        "cumulative_confirmed",
        "cumulative confirmed",
        "累计确诊",
        "累计确诊病例",
        "total_confirmed",
        "confirmed_cumulative",
        "cum_confirmed",
        "CumulativeConfirmed",
    ],
    "cumulative_deaths": [
        "cumulative_deaths",
        "累计死亡",
        "累计死亡病例",
        "total_deaths",
        "deaths_cumulative",
        "cum_deaths",
        "deaths",
        "死亡",
    ],
    "cumulative_recovered": [
        "cumulative_recovered",
        "累计治愈",
        "累计出院",
        "累计治愈出院",
        "total_recovered",
        "recovered_cumulative",
        "cum_recovered",
        "cumulative_discharged",
        "discharged",
        "recovered",
        "出院",
        "治愈",
    ],
}


def normalize_name(name: object) -> str:
    """Normalise a column name for matching.

    CamelCase is split, spaces/hyphens/dots/slashes become underscores,
    repeated underscores collapse, and the result is lower-cased.
    """
    text = str(name).strip()
    text = re.sub(r"(?<=[a-z])(?=[A-Z])", "_", text)
    text = re.sub(r"[\s\-\./]+", "_", text)
    text = re.sub(r"_+", "_", text)
    return text.lower().strip("_")


@dataclass
class ColumnMapping:
    """A source column matched to a standard field."""

    source_column: str
    standard_field: str
    match_score: float
    rule: str


def _format_date(value: object) -> str:
    if hasattr(value, "strftime"):
        return value.strftime("%Y-%m-%d")  # type: ignore[union-attr]
    return str(value)


class DataProcessor:
    """Loads, validates and preprocesses the epidemic data table."""

    def __init__(self) -> None:
        self.raw_data: Optional[pd.DataFrame] = None
        self.column_mappings: List[ColumnMapping] = []
        self.matching_log: List[str] = []
        self.mapping_accuracy: float = 0.0
        self.integrity_issues: List[str] = []
        self.processed: Optional[pd.DataFrame] = None
        self.source_path: Optional[str] = None

    # ------------------------------------------------------------------ loading
    def load_raw_data(self, path: str) -> bool:
        """Load an Excel or CSV file. Returns False (raw_data stays None) on failure."""
        self.raw_data = None
        self.source_path = str(path)
        if not os.path.isfile(path):
            logger.error("data file not found: %s", path)
            return False
        ext = os.path.splitext(str(path))[1].lower()
        try:
            if ext in (".xlsx", ".xlsm", ".xls"):
                df = pd.read_excel(path)
            elif ext == ".csv":
                df = pd.read_csv(path)
            else:
                logger.error("unsupported data format: %s", ext)
                return False
        except Exception as exc:  # any read failure means the file cannot be loaded
            logger.error("failed to load %s: %s", path, exc)
            return False
        if df.empty:
            logger.error("data file %s contains no rows", path)
            return False

        df.columns = [str(c).strip() for c in df.columns]
        mappings = self.match_columns(list(df.columns))
        rename = {m.source_column: m.standard_field for m in mappings}
        df = df.rename(columns=rename)
        self.raw_data = df
        for line in self.matching_log:
            logger.info(line)
        self.check_integrity()
        return True

    # ----------------------------------------------------------- column matching
    def match_columns(self, columns: Sequence[object]) -> List[ColumnMapping]:
        """Automatically map source columns to the standard fields.

        Rules, in order of strength: exact normalised match (1.0), alias
        contained in the column name (0.9), and fuzzy similarity (ratio).
        Each field and each column is used at most once.
        """
        columns = [str(c) for c in columns]
        candidates = []
        for col in columns:
            norm_col = normalize_name(col)
            for field, aliases in STANDARD_FIELDS.items():
                best_score, best_rule = 0.0, ""
                for alias in aliases:
                    norm_alias = normalize_name(alias)
                    if not norm_alias or not norm_col:
                        continue
                    if norm_col == norm_alias:
                        score, rule = 1.0, "exact"
                    elif len(norm_alias) >= 4 and norm_alias in norm_col:
                        score, rule = 0.9, "contains-alias"
                    else:
                        score = SequenceMatcher(None, norm_col, norm_alias).ratio()
                        rule = "fuzzy"
                    if score > best_score:
                        best_score, best_rule = score, rule
                if best_score >= MATCH_THRESHOLD:
                    candidates.append((best_score, field, col, best_rule))

        candidates.sort(key=lambda c: -c[0])
        assigned_fields, used_columns = set(), set()
        mappings: List[ColumnMapping] = []
        for score, field, col, rule in candidates:
            if field in assigned_fields or col in used_columns:
                continue
            assigned_fields.add(field)
            used_columns.add(col)
            mappings.append(ColumnMapping(col, field, score, rule))

        log = []
        for m in mappings:
            log.append(
                f"MATCH   '{m.source_column}' -> '{m.standard_field}' "
                f"(score {m.match_score:.2f}, rule {m.rule})"
            )
        for col in columns:
            if col not in used_columns:
                log.append(f"UNUSED  '{col}' (no standard field matched)")
        for field in STANDARD_FIELDS:
            if field not in assigned_fields:
                log.append(f"MISSING '{field}' (no source column matched)")
        key_matched = len([f for f in KEY_FIELDS if f in assigned_fields])
        self.mapping_accuracy = key_matched / len(KEY_FIELDS)
        log.append(f"Mapping accuracy (key fields): {self.mapping_accuracy:.2%}")
        self.column_mappings = mappings
        self.matching_log = log
        return mappings

    def write_matching_log(self, path: str) -> str:
        """Write the column-matching log to a text file."""
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("Column matching log\n")
            fh.write("\n".join(self.matching_log) + "\n")
        return str(path)

    # ------------------------------------------------------------ integrity
    def check_integrity(self) -> List[str]:
        """Check and repair the loaded table; returns the list of issues found."""
        if self.raw_data is None:
            raise ValueError("no data loaded")
        issues: List[str] = []
        df = self.raw_data.copy()
        for field in KEY_FIELDS:
            if field not in df.columns:
                issues.append(f"missing key field '{field}'")
        if "date" in df.columns:
            parsed = pd.to_datetime(df["date"], errors="coerce")
            bad = int(parsed.isna().sum())
            if bad:
                issues.append(f"{bad} rows with unparseable date dropped")
            df = df.assign(date=parsed).dropna(subset=["date"]).copy()
        for field in COUNT_FIELDS:
            if field not in df.columns:
                continue
            values = pd.to_numeric(df[field], errors="coerce")
            bad = int(values.isna().sum())
            if bad:
                issues.append(f"{bad} missing or non-numeric values in '{field}' interpolated")
            values = values.interpolate(limit_direction="both").fillna(0.0)
            neg = int((values < 0).sum())
            if neg:
                issues.append(f"{neg} negative values in '{field}' set to 0")
                values = values.clip(lower=0)
            df[field] = values
        if "date" in df.columns:
            df = df.sort_values("date").drop_duplicates(subset="date", keep="last")
        for field in COUNT_FIELDS:
            if field in df.columns:
                decreasing = int((df[field].diff() < 0).sum())
                if decreasing:
                    issues.append(f"{decreasing} decreases in cumulative '{field}' corrected by running maximum")
                    df[field] = df[field].cummax()
        self.raw_data = df.reset_index(drop=True)
        self.integrity_issues = issues
        for issue in issues:
            logger.warning("integrity: %s", issue)
        return issues

    # ------------------------------------------------------------- preprocessing
    def preprocess(self, population: int = HUBEI_POPULATION, latent_window: int = LATENT_WINDOW_DAYS) -> pd.DataFrame:
        """Compute daily S, E, I, R (sum equals population) from cumulative data."""
        if self.raw_data is None:
            raise ValueError("no data loaded; call load_raw_data first")
        missing = [f for f in KEY_FIELDS if f not in self.raw_data.columns]
        if missing:
            raise ValueError(f"cannot preprocess; missing fields {missing}")
        if population <= 0:
            raise ValueError("population must be positive")
        if latent_window <= 0:
            raise ValueError("latent_window must be positive")

        df = self.raw_data
        cum_confirmed = df["cumulative_confirmed"].to_numpy(dtype=float)
        removed_raw = df["cumulative_deaths"].to_numpy(dtype=float) + df["cumulative_recovered"].to_numpy(dtype=float)
        removed = np.minimum(removed_raw, cum_confirmed)
        if np.any(removed_raw > cum_confirmed):
            logger.warning("removed cases exceed confirmed cases on some days; clipped")
        active = cum_confirmed - removed
        new_cases = np.maximum(np.diff(cum_confirmed, prepend=0.0), 0.0)
        window_sum = pd.Series(new_cases).rolling(latent_window, min_periods=1).sum().to_numpy()
        exposed = np.minimum(active, window_sum)
        infectious = active - exposed
        susceptible = population - cum_confirmed
        if np.any(susceptible < 0):
            logger.warning("cumulative cases exceed population on some days; clipped at zero")
            susceptible = np.maximum(susceptible, 0.0)

        if "date" in df.columns:
            dates = df["date"].to_numpy()
        else:
            dates = np.arange(len(df))
        self.processed = pd.DataFrame(
            {
                "date": dates,
                "S": susceptible,
                "E": exposed,
                "I": infectious,
                "R": removed,
                "new_confirmed": new_cases,
            }
        )
        return self.processed

    # ------------------------------------------------------------------ output
    def save_raw_csv(self, path: str) -> str:
        """Save the standardised raw table as CSV."""
        if self.raw_data is None:
            raise ValueError("no data loaded")
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        self.raw_data.to_csv(path, index=False)
        return str(path)

    def save_standardized_files(self, output_dir: str) -> Dict[str, str]:
        """Write s.txt, i.txt, r.txt and e.txt (date and daily value per line)."""
        if self.processed is None:
            raise ValueError("call preprocess() before saving standardised files")
        os.makedirs(output_dir, exist_ok=True)
        dates = [_format_date(d) for d in self.processed["date"]]
        paths = {}
        for name, column in (("s", "S"), ("i", "I"), ("r", "R"), ("e", "E")):
            path = os.path.join(output_dir, f"{name}.txt")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(f"# date\t{column}\n")
                for date, value in zip(dates, self.processed[column].to_numpy()):
                    fh.write(f"{date}\t{value:.4f}\n")
            paths[column] = path
        return paths
