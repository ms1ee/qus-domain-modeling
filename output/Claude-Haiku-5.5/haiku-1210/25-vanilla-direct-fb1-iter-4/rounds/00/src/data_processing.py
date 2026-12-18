"""Loading, column matching, cleaning and preprocessing of COVID-19 data.

The raw Excel table is matched to four canonical fields:
    date, cumulative_confirmed, cumulative_deaths, cumulative_recovered
using normalised exact matching first and fuzzy matching as fallback.
Compartments S, E, I, R are then derived per day.
"""

from __future__ import annotations

import difflib
import logging
import re
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

REQUIRED_FIELDS = ("date", "cumulative_confirmed")
NUMERIC_FIELDS = ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")

FIELD_ALIASES = {
    "date": ["日期", "报告日期", "时间", "date", "time", "report_date", "day", "数据日期"],
    "cumulative_confirmed": ["累计确诊", "累计确诊病例", "确诊累计", "总确诊",
                             "confirmed", "total_confirmed", "cum_confirmed",
                             "confirmed_cumulative", "累计病例数"],
    "cumulative_deaths": ["累计死亡", "死亡", "累计死亡病例", "deaths", "death",
                          "total_deaths", "cum_deaths"],
    "cumulative_recovered": ["累计治愈", "治愈", "累计出院", "出院", "recovered",
                             "cured", "discharged", "cumulative_discharged",
                             "累计治愈出院", "cum_recovered"],
}

STANDARD_FILES = {"S": "s.txt", "I": "i.txt", "R": "r.txt", "E": "e.txt"}


def normalize_column_name(name) -> str:
    """Lower-case a column name and remove spaces, underscores, hyphens and punctuation."""
    text = str(name).strip().lower()
    return re.sub(r"[\s_\-\./()（）]+", "", text)


def match_columns(columns, log: Optional[List[str]] = None,
                  fuzzy_cutoff: float = 0.8) -> Dict[str, object]:
    """Map raw column names to canonical field names.

    Returns a dict {canonical_name: original_column}. Every decision is
    appended to ``log`` (if given) as a human-readable line.
    """
    log = [] if log is None else log
    mapping: Dict[str, object] = {}
    used = set()
    columns = list(columns)
    for canonical, aliases in FIELD_ALIASES.items():
        alias_keys = {normalize_column_name(a): a for a in aliases}
        alias_keys[normalize_column_name(canonical)] = canonical
        chosen, method = None, None
        for col in columns:
            if col in used:
                continue
            if normalize_column_name(col) in alias_keys:
                chosen, method = col, "exact"
                break
        if chosen is None:
            remaining = {normalize_column_name(c): c for c in columns if c not in used}
            close = difflib.get_close_matches(
                normalize_column_name(canonical), list(remaining), n=1,
                cutoff=fuzzy_cutoff)
            if close:
                chosen, method = remaining[close[0]], "fuzzy"
        if chosen is None:
            log.append(f"[MISS] {canonical}: no matching column found")
        else:
            mapping[canonical] = chosen
            used.add(chosen)
            log.append(f"[{method.upper()}] {canonical} <- '{chosen}'")
    return mapping


class DataProcessor:
    """Load, validate, clean and convert epidemic data to compartments."""

    def __init__(self):
        self.raw_data: Optional[pd.DataFrame] = None
        self.cleaned: Optional[pd.DataFrame] = None
        self.compartments: Optional[pd.DataFrame] = None
        self.mapping: Dict[str, object] = {}
        self.match_log: List[str] = []
        self.match_accuracy: float = 0.0
        self.validation_issues: List[str] = []

    def load_raw_data(self, path) -> bool:
        """Load the Excel file and match its columns.

        Returns False (and leaves ``raw_data`` as None) if the file cannot be
        read or the required fields cannot be matched.
        """
        self.raw_data = None
        self.cleaned = None
        self.match_log = []
        path = Path(path)
        if not path.exists():
            msg = f"Data file not found: {path}"
            logger.error(msg)
            self.match_log.append(msg)
            return False
        try:
            df = pd.read_excel(path, engine="openpyxl")
        except Exception as exc:  # any read failure means the file cannot be loaded
            logger.error("Could not read %s: %s", path, exc)
            self.match_log.append(f"Read error: {exc}")
            return False
        if df is None or df.empty:
            logger.error("Data file %s contains no rows", path)
            return False

        self.mapping = match_columns(df.columns, self.match_log)
        self.match_accuracy = len(self.mapping) / len(FIELD_ALIASES)
        logger.info("Column matching accuracy: %.0f%%", 100 * self.match_accuracy)
        for line in self.match_log:
            logger.info(line)
        missing_required = [f for f in REQUIRED_FIELDS if f not in self.mapping]
        if missing_required:
            logger.error("Required fields not found: %s", missing_required)
            return False

        table = pd.DataFrame({
            field: (df[self.mapping[field]] if field in self.mapping else np.nan)
            for field in FIELD_ALIASES
        })
        table["date"] = pd.to_datetime(table["date"], errors="coerce")
        for field in NUMERIC_FIELDS:
            table[field] = pd.to_numeric(table[field], errors="coerce")
        before = len(table)
        table = table.dropna(subset=["date"]).sort_values("date").reset_index(drop=True)
        if len(table) < before:
            logger.warning("Dropped %d rows with invalid dates", before - len(table))
        self.raw_data = table
        self.validation_issues = self.validate_data()
        return True

    def validate_data(self) -> List[str]:
        """Input data integrity checks; returns a list of issue descriptions."""
        issues: List[str] = []
        if self.raw_data is None:
            return ["no data loaded"]
        df = self.raw_data
        if len(df) < 2:
            issues.append("fewer than two data rows")
        duplicates = int(df["date"].duplicated().sum())
        if duplicates:
            issues.append(f"{duplicates} duplicated dates")
        for field in NUMERIC_FIELDS:
            missing = int(df[field].isna().sum())
            if missing:
                issues.append(f"{field}: {missing} missing values")
            negative = int((df[field] < 0).sum())
            if negative:
                issues.append(f"{field}: {negative} negative values")
            decreasing = int((df[field].diff() < 0).sum())
            if decreasing:
                issues.append(f"{field}: {decreasing} decreases in a cumulative series")
        for issue in issues:
            logger.warning("Data validation: %s", issue)
        return issues

    def clean(self) -> pd.DataFrame:
        """Handle abnormal data: drop duplicate dates, interpolate gaps,
        clip negatives and enforce non-decreasing cumulative counts."""
        if self.raw_data is None:
            raise ValueError("no raw data loaded")
        df = self.raw_data.drop_duplicates(subset=["date"], keep="last").copy()
        for field in NUMERIC_FIELDS:
            series = df[field].interpolate(method="linear", limit_direction="both")
            series = series.fillna(0.0).clip(lower=0.0)
            df[field] = np.maximum.accumulate(series.to_numpy(dtype=float))
        self.cleaned = df.reset_index(drop=True)
        return self.cleaned

    def compute_compartments(self, population: float, incubation_days: int = 5) -> pd.DataFrame:
        """Derive daily S, E, I, R from cumulative data.

        R = cumulative recovered + cumulative deaths (removed).
        E = new confirmed cases in the last ``incubation_days`` days (exposed).
        I = active confirmed cases minus E (infectious).
        S = N - E - I - R (clamped at zero).
        """
        if population is None or not np.isfinite(population) or population <= 0:
            raise ValueError(f"population must be a positive number, got {population}")
        if self.cleaned is None:
            self.clean()
        df = self.cleaned
        confirmed = df["cumulative_confirmed"].to_numpy(dtype=float)
        removed = (df["cumulative_deaths"].to_numpy(dtype=float)
                   + df["cumulative_recovered"].to_numpy(dtype=float))
        active = np.maximum(confirmed - removed, 0.0)
        new_cases = np.diff(confirmed, prepend=confirmed[0])
        window = max(1, int(incubation_days))
        n = len(confirmed)
        exposed = np.array([new_cases[max(0, i - window + 1): i + 1].sum()
                            for i in range(n)])
        exposed = np.minimum(exposed, active)
        infectious = active - exposed
        susceptible = np.maximum(population - exposed - infectious - removed, 0.0)
        self.compartments = pd.DataFrame({
            "date": df["date"].to_numpy(),
            "S": susceptible,
            "E": exposed,
            "I": infectious,
            "R": removed,
            "new_confirmed": new_cases,
        })
        return self.compartments

    def save_standard_files(self, out_dir) -> List[Path]:
        """Write s.txt, i.txt, r.txt and e.txt (tab separated: date and value)."""
        if self.compartments is None:
            raise ValueError("compute_compartments must be called first")
        out = Path(out_dir)
        out.mkdir(parents=True, exist_ok=True)
        paths = []
        for key, filename in STANDARD_FILES.items():
            path = out / filename
            lines = ["date\tvalue"]
            for date, value in zip(self.compartments["date"], self.compartments[key]):
                lines.append(f"{pd.Timestamp(date).strftime('%Y-%m-%d')}\t{value:.4f}")
            path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            paths.append(path)
        return paths
