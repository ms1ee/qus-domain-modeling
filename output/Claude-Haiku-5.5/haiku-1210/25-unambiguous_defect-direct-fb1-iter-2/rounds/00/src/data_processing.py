"""Loading, validation and preprocessing of Hubei Province COVID-19 data.

The raw Excel file may use varying column names. ``match_columns`` maps them
to the standard fields (date, cumulative_confirmed, cumulative_deaths,
cumulative_recovered) using exact and keyword-based matching, and logs every
decision.
"""

from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Union

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

STANDARD_FIELDS = ("date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
REQUIRED_FIELDS = ("date", "cumulative_confirmed")
VALUE_FIELDS = ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
EXPECTED_ROWS = 77

FIELD_ALIASES: Dict[str, List[str]] = {
    "date": ["date", "日期", "report_date", "datetime", "time", "day"],
    "cumulative_confirmed": [
        "cumulative_confirmed",
        "cumulative confirmed",
        "total_confirmed",
        "confirmed",
        "累计确诊",
        "确诊",
        "cum_confirmed",
        "ljqz",
    ],
    "cumulative_deaths": [
        "cumulative_deaths",
        "total_deaths",
        "deaths",
        "death",
        "累计死亡",
        "死亡",
        "cum_deaths",
    ],
    "cumulative_recovered": [
        "cumulative_recovered",
        "total_recovered",
        "recovered",
        "discharged",
        "cured",
        "累计治愈",
        "治愈",
        "累计出院",
        "出院",
        "cum_recovered",
    ],
}
_CUMULATIVE_HINTS = ("cumulative", "cum", "total", "累计", "ljqz")
_NEW_HINTS = ("new", "daily", "新增", "当日", "每日")


def _normalize(name: object) -> str:
    """Lower-case a column name and strip spaces, underscores, hyphens and dots."""
    return re.sub(r"[\s_\-.]+", "", str(name)).lower()


def match_columns(columns: Sequence[str]) -> Dict[str, str]:
    """Map standard field names to the actual column names found in a table.

    Matching first tries exact (normalised) equality with each alias, then
    keyword containment. Daily/new-case columns are never used for cumulative
    fields. Returns a dict {standard_field: column_name}.
    """
    mapping: Dict[str, str] = {}
    used = set()
    normalized = {col: _normalize(col) for col in columns}
    for field, aliases in FIELD_ALIASES.items():
        found = None
        for alias in aliases:
            target = _normalize(alias)
            for col in columns:
                if col not in used and normalized[col] == target:
                    found = col
                    break
            if found is not None:
                break
        if found is None:
            for alias in aliases:
                target = _normalize(alias)
                candidates = [
                    col
                    for col in columns
                    if col not in used
                    and target in normalized[col]
                    and not any(hint in normalized[col] for hint in _NEW_HINTS)
                ]
                if candidates:
                    candidates.sort(
                        key=lambda c: 0 if any(h in normalized[c] for h in _CUMULATIVE_HINTS) else 1
                    )
                    found = candidates[0]
                    logger.info("Field %s matched by keyword %r -> column %r", field, alias, found)
                    break
        if found is not None:
            mapping[field] = found
            used.add(found)
            logger.info("Matched column %r -> %s", found, field)
        else:
            logger.warning("No column matched field %s (aliases: %s)", field, ", ".join(aliases))
    return mapping


class DataProcessor:
    """Load, check, clean and convert the epidemic data into daily S/E/I/R values.

    Attributes:
        raw_data: standardised raw table with columns date, cumulative_confirmed,
            cumulative_deaths, cumulative_recovered (None until loaded).
        clean_data: preprocessed table (sorted, de-duplicated, interpolated).
        daily_states: DataFrame with columns date, S, E, I, R, new_confirmed.
        column_mapping: standard field -> original column name.
    """

    def __init__(self) -> None:
        self.raw_data: Optional[pd.DataFrame] = None
        self.clean_data: Optional[pd.DataFrame] = None
        self.daily_states: Optional[pd.DataFrame] = None
        self.column_mapping: Dict[str, str] = {}
        self.source_path: Optional[Path] = None

    def load_raw_data(self, path: Union[str, Path]) -> bool:
        """Load an Excel (or CSV) file and standardise its key columns.

        Returns:
            True on success; False (with raw_data left as None) if the file cannot
            be read or required fields cannot be matched.
        """
        self.raw_data = None
        file_path = Path(path)
        if not file_path.exists():
            logger.error("Data file not found: %s", file_path)
            return False
        suffix = file_path.suffix.lower()
        try:
            if suffix in (".xlsx", ".xlsm"):
                table = pd.read_excel(file_path, engine="openpyxl")
            elif suffix == ".csv":
                table = pd.read_csv(file_path)
            else:
                logger.error("Unsupported data file type: %s", suffix)
                return False
        except Exception as exc:  # pandas raises several exception types
            logger.error("Failed to read %s: %s", file_path, exc)
            return False
        if table is None or table.empty:
            logger.error("Data file %s contains no rows", file_path)
            return False

        mapping = match_columns([str(c) for c in table.columns])
        table.columns = [str(c) for c in table.columns]
        missing = [field for field in REQUIRED_FIELDS if field not in mapping]
        if missing:
            logger.error("Required fields missing from %s: %s", file_path, ", ".join(missing))
            return False

        standardized = pd.DataFrame(index=table.index)
        for field in STANDARD_FIELDS:
            if field in mapping:
                standardized[field] = table[mapping[field]]
            else:
                logger.warning("Field %s not found; filled with 0", field)
                standardized[field] = 0.0
        self.raw_data = standardized.reset_index(drop=True)
        self.column_mapping = mapping
        self.source_path = file_path
        logger.info("Loaded %d rows from %s", len(self.raw_data), file_path)
        return True

    def check_integrity(self) -> List[str]:
        """Check the raw data for integrity problems. Returns a list of issue strings."""
        issues: List[str] = []
        if self.raw_data is None:
            issues.append("no raw data loaded")
            logger.error(issues[-1])
            return issues
        table = self.raw_data
        if len(table) != EXPECTED_ROWS:
            issues.append(f"row count {len(table)} differs from expected {EXPECTED_ROWS}")
        for column in STANDARD_FIELDS:
            n_null = int(table[column].isna().sum())
            if n_null:
                issues.append(f"{column}: {n_null} missing values")
        n_dup = int(table["date"].duplicated().sum())
        if n_dup:
            issues.append(f"{n_dup} duplicated dates")
        numeric = table[list(VALUE_FIELDS)].apply(pd.to_numeric, errors="coerce")
        n_negative = int((numeric < 0).sum().sum())
        if n_negative:
            issues.append(f"{n_negative} negative cumulative values")
        for column in VALUE_FIELDS:
            values = numeric[column].dropna().to_numpy()
            if values.size > 1 and np.any(np.diff(values) < 0):
                issues.append(f"{column} is not monotonically non-decreasing")
        for issue in issues:
            logger.warning("Data integrity: %s", issue)
        return issues

    def preprocess(self) -> pd.DataFrame:
        """Clean the raw data: parse dates, sort, remove duplicates, fill gaps.

        Cumulative series are made non-negative and non-decreasing.

        Returns:
            the cleaned DataFrame (also stored in clean_data).
        """
        if self.raw_data is None:
            raise ValueError("no raw data loaded; call load_raw_data first")
        table = self.raw_data.copy()
        table["date"] = pd.to_datetime(table["date"], errors="coerce")
        n_bad = int(table["date"].isna().sum())
        if n_bad:
            logger.warning("Dropping %d rows with unparseable dates", n_bad)
            table = table.dropna(subset=["date"])
        table = table.drop_duplicates(subset=["date"]).sort_values("date").reset_index(drop=True)
        for column in VALUE_FIELDS:
            table[column] = pd.to_numeric(table[column], errors="coerce")
        n_nan = int(table[list(VALUE_FIELDS)].isna().sum().sum())
        if n_nan:
            logger.warning("Interpolating %d missing numeric values", n_nan)
        table[list(VALUE_FIELDS)] = table[list(VALUE_FIELDS)].interpolate(limit_direction="both")
        table[list(VALUE_FIELDS)] = table[list(VALUE_FIELDS)].fillna(0.0)
        for column in VALUE_FIELDS:
            table[column] = table[column].clip(lower=0.0).cummax()
        self.clean_data = table
        logger.info("Preprocessed data: %d rows", len(table))
        return table

    def compute_daily_states(self, population: float, incubation_days: int = 5) -> pd.DataFrame:
        """Derive daily S, E, I and R values from the cumulative series.

        Definitions (documented approximations):
            R = cumulative recovered + cumulative deaths
            I = cumulative confirmed - R (active cases)
            E = cumulative confirmed(t + k) - cumulative confirmed(t), with k the
                incubation shift in days (latent cases that will be confirmed soon)
            S = population - E - I - R
        All values are clipped to be non-negative.

        Returns:
            DataFrame with columns date, S, E, I, R, new_confirmed.
        """
        if population <= 0:
            raise ValueError("population must be positive")
        if incubation_days < 0:
            raise ValueError("incubation_days must be non-negative")
        if self.clean_data is None:
            self.preprocess()
        table = self.clean_data
        confirmed = table["cumulative_confirmed"].to_numpy(dtype=float)
        recovered = table["cumulative_recovered"].to_numpy(dtype=float)
        deaths = table["cumulative_deaths"].to_numpy(dtype=float)
        n = len(confirmed)
        shifted_index = np.minimum(np.arange(n) + int(incubation_days), n - 1)

        removed = recovered + deaths
        infected = np.clip(confirmed - removed, 0.0, None)
        exposed = np.clip(confirmed[shifted_index] - confirmed, 0.0, None)
        susceptible = np.clip(population - exposed - infected - removed, 0.0, None)
        new_confirmed = np.diff(confirmed, prepend=confirmed[0])
        new_confirmed[0] = 0.0

        daily = pd.DataFrame(
            {
                "date": table["date"].to_numpy(),
                "S": susceptible,
                "E": exposed,
                "I": infected,
                "R": removed,
                "new_confirmed": new_confirmed,
            }
        )
        self.daily_states = daily
        logger.info("Computed daily S/E/I/R for %d days", n)
        return daily

    def save_processed_series(self, daily: pd.DataFrame, output_dir: Union[str, Path]) -> List[Path]:
        """Write s.txt, i.txt, r.txt and e.txt (one 'date value' line per day)."""
        directory = Path(output_dir)
        directory.mkdir(parents=True, exist_ok=True)
        written: List[Path] = []
        dates = pd.to_datetime(daily["date"])
        for name in ("S", "E", "I", "R"):
            path = directory / f"{name.lower()}.txt"
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("# date value\n")
                for date, value in zip(dates, daily[name].to_numpy(dtype=float)):
                    handle.write(f"{date:%Y-%m-%d} {value:.4f}\n")
            written.append(path)
        logger.info("Processed series written to %s", directory)
        return written
