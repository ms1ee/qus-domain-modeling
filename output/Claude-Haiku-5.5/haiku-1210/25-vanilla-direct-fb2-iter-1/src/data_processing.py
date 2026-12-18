"""Loading, validating and preprocessing of Hubei COVID-19 data.

Column names are matched to standard fields after normalisation (case,
spaces, underscores and hyphens are ignored), with Chinese and English
aliases. The daily compartments are reconstructed as:

    R = cumulative deaths + cumulative recovered (removed)
    I = cumulative confirmed - R (active infections)
    E = confirmed cases expected within `latent_days` days (exposed approximation)
    S = population - E - I - R
"""

from __future__ import annotations

import logging
import re
import unicodedata
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

LOGGER = logging.getLogger(__name__)

STANDARD_FIELDS = ("date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
NUMERIC_FIELDS = STANDARD_FIELDS[1:]
REQUIRED_FIELDS = ("date", "cumulative_confirmed")
EXPECTED_ROWS = 77

FIELD_ALIASES: Dict[str, List[str]] = {
    "date": ["date", "日期", "time", "report_date", "报告日期", "统计日期", "datetime"],
    "cumulative_confirmed": [
        "cumulative_confirmed", "cumulative confirmed", "累计确诊", "累计确诊病例",
        "total_confirmed", "confirmed_cumulative", "确诊", "累计确诊人数", "confirmed",
    ],
    "cumulative_deaths": [
        "cumulative_deaths", "cumulative deaths", "累计死亡", "累计死亡病例",
        "total_deaths", "deaths", "death", "死亡",
    ],
    "cumulative_recovered": [
        "cumulative_recovered", "cumulative recovered", "累计治愈", "累计治愈病例",
        "累计出院", "出院", "治愈", "cured", "recovered", "discharged",
        "cumulative_discharged", "cumulative_cured",
    ],
}

_SEPARATOR_PATTERN = re.compile(r"[\s_\-\.]+")
_NEW_CASE_PATTERN = re.compile(r"new|daily|新增|每日")


def normalize_column_name(name) -> str:
    """Return a comparison key: NFKC, lower case, separators removed."""
    text = unicodedata.normalize("NFKC", str(name)).strip().lower()
    return _SEPARATOR_PATTERN.sub("", text)


def match_columns(columns, log: Optional[List[str]] = None) -> Dict[str, str]:
    """Map standard field names to the actual column names of a table.

    Exact matches on normalised names are preferred; partial matches are used
    only when no exact match exists and never for daily ("new") columns.
    Every decision is appended to ``log`` when provided.
    """
    keys = {str(col): normalize_column_name(col) for col in columns}
    mapping: Dict[str, str] = {}
    for standard, aliases in FIELD_ALIASES.items():
        alias_keys = [normalize_column_name(alias) for alias in aliases]
        candidates = [col for col in keys if col not in mapping.values()]
        chosen, method = None, ""
        for col in candidates:
            if keys[col] == normalize_column_name(standard) or keys[col] in alias_keys:
                chosen, method = col, "exact"
                break
        if chosen is None:
            for col in candidates:
                if _NEW_CASE_PATTERN.search(keys[col]):
                    continue
                if any(len(alias) >= 2 and alias in keys[col] for alias in alias_keys):
                    chosen, method = col, "partial"
                    break
        if chosen is not None:
            mapping[standard] = chosen
            message = f"matched '{standard}' <- column '{chosen}' ({method})"
        else:
            message = f"no column matched standard field '{standard}'"
        LOGGER.info(message)
        if log is not None:
            log.append(message)
    return mapping


def clean_table(frame: pd.DataFrame) -> Tuple[pd.DataFrame, List[str]]:
    """Clean the standard-field table and return it with a list of issues found.

    Fixes applied: unparseable dates dropped, duplicate dates removed, missing
    numbers interpolated, negative values clipped, and decreasing cumulative
    series corrected with a running maximum.
    """
    issues: List[str] = []
    data = frame.copy()
    data["date"] = pd.to_datetime(data["date"], errors="coerce")
    bad_dates = int(data["date"].isna().sum())
    if bad_dates:
        issues.append(f"dropped {bad_dates} rows with missing or unparseable dates")
    data = data.loc[data["date"].notna()].copy()
    before = len(data)
    data = data.drop_duplicates(subset="date").sort_values("date")
    if len(data) < before:
        issues.append(f"removed {before - len(data)} duplicated dates")
    data = data.reset_index(drop=True)

    for field in NUMERIC_FIELDS:
        values = pd.to_numeric(data[field], errors="coerce").astype(float)
        invalid = int(values.isna().sum())
        if invalid:
            issues.append(f"{field}: {invalid} missing/invalid values filled by interpolation")
        values = values.interpolate(limit_direction="both").fillna(0.0)
        negative = int((values < 0).sum())
        if negative:
            issues.append(f"{field}: {negative} negative values clipped to 0")
            values = values.clip(lower=0.0)
        decreases = int((values.diff() < 0).sum())
        if decreases:
            issues.append(
                f"{field}: {decreases} decreases in a cumulative series corrected with a running maximum"
            )
            values = values.cummax()
        data[field] = values.to_numpy()

    if len(data) != EXPECTED_ROWS:
        issues.append(f"expected {EXPECTED_ROWS} daily records, found {len(data)}")
    return data, issues


def check_consistency(states: pd.DataFrame, population: float) -> List[str]:
    """Check that S + E + I + R reproduces the population and no value is negative."""
    issues: List[str] = []
    total = states[["S", "E", "I", "R"]].sum(axis=1).to_numpy(float)
    deviation = np.abs(total - population)
    bad_days = int(np.count_nonzero(deviation > 1e-6 * population))
    if bad_days:
        issues.append(f"{bad_days} days where S+E+I+R differs from N (clipping occurred)")
    for column in ("S", "E", "I", "R"):
        if (states[column] < 0).any():
            issues.append(f"negative values found in {column}")
    return issues


class DataProcessor:
    """Load raw epidemic data and derive daily S, E, I, R series."""

    def __init__(self, population: float = 58500000, latent_days: int = 7) -> None:
        self.population = float(population)
        self.latent_days = int(latent_days)
        self.raw_data: Optional[pd.DataFrame] = None
        self.column_mapping: Dict[str, str] = {}
        self.mapping_accuracy: float = 0.0
        self.match_log: List[str] = []
        self.validation_issues: List[str] = []
        self.states: Optional[pd.DataFrame] = None

    def load_raw_data(self, path) -> bool:
        """Load and clean the Excel file. Returns False if it cannot be loaded."""
        self.raw_data = None
        self.match_log = []
        self.validation_issues = []
        file_path = Path(path)
        if not file_path.is_file():
            LOGGER.error("raw data file not found: %s", file_path)
            return False
        try:
            table = pd.read_excel(file_path, engine="openpyxl")
        except Exception as exc:  # pandas raises several exception types
            LOGGER.error("cannot read Excel file %s: %s", file_path, exc)
            return False
        if table.empty:
            LOGGER.error("raw data file %s contains no rows", file_path)
            return False

        self.column_mapping = match_columns(table.columns, self.match_log)
        self.mapping_accuracy = len(self.column_mapping) / len(STANDARD_FIELDS)
        LOGGER.info("column mapping accuracy: %.0f%%", self.mapping_accuracy * 100)
        missing_required = [f for f in REQUIRED_FIELDS if f not in self.column_mapping]
        if missing_required:
            LOGGER.error("required fields missing from raw data: %s", ", ".join(missing_required))
            return False

        frame = pd.DataFrame(index=table.index)
        for standard in STANDARD_FIELDS:
            if standard in self.column_mapping:
                frame[standard] = table[self.column_mapping[standard]]
            else:
                frame[standard] = np.nan
                LOGGER.warning("optional field %s not found; treated as zero", standard)
        cleaned, issues = clean_table(frame)
        self.validation_issues = issues
        for issue in issues:
            LOGGER.warning("data issue: %s", issue)
        if cleaned.empty:
            LOGGER.error("no valid rows remain after cleaning")
            return False
        self.raw_data = cleaned
        return True

    def compute_daily_states(self) -> pd.DataFrame:
        """Compute daily S, E, I, R and new cases from the cumulative series."""
        if self.raw_data is None:
            raise ValueError("no raw data loaded; call load_raw_data first")
        data = self.raw_data
        confirmed = data["cumulative_confirmed"].to_numpy(float)
        deaths = data["cumulative_deaths"].to_numpy(float)
        recovered = data["cumulative_recovered"].to_numpy(float)
        n_days = confirmed.size

        removed = deaths + recovered
        infected = np.clip(confirmed - removed, 0.0, None)
        new_cases = np.diff(confirmed, prepend=confirmed[0])
        window = max(1, int(self.latent_days))
        exposed = np.array(
            [new_cases[t + 1: t + 1 + window].sum() for t in range(n_days)], dtype=float
        )
        susceptible = np.clip(self.population - exposed - infected - removed, 0.0, None)

        self.states = pd.DataFrame({
            "date": data["date"].to_numpy(),
            "S": susceptible,
            "E": exposed,
            "I": infected,
            "R": removed,
            "new_cases": new_cases,
        })
        return self.states

    def write_state_files(self, out_dir) -> List[Path]:
        """Write s.txt, i.txt, r.txt and e.txt (tab-separated date and value)."""
        if self.states is None:
            raise ValueError("daily states not computed; call compute_daily_states first")
        directory = Path(out_dir)
        directory.mkdir(parents=True, exist_ok=True)
        written = []
        for column, filename in (("S", "s.txt"), ("I", "i.txt"), ("R", "r.txt"), ("E", "e.txt")):
            path = directory / filename
            with path.open("w", encoding="utf-8") as handle:
                handle.write("# date\tvalue\n")
                for date, value in zip(self.states["date"], self.states[column]):
                    handle.write(f"{pd.Timestamp(date):%Y-%m-%d}\t{value:.2f}\n")
            written.append(path)
        return written
