"""Loading, cleaning and preprocessing of Hubei COVID-19 data."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from project_config import HUBEI_POPULATION
from validation import (
    REQUIRED_RAW_COLUMNS,
    check_raw_dataframe,
    check_series_consistency,
    ensure_positive,
    ensure_positive_int,
)

logger = logging.getLogger(__name__)

# standardised name -> (keywords that must appear, keywords that disqualify a column)
_COLUMN_KEYWORDS: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    "date": (("date", "日期"), ()),
    "cumulative_confirmed": (("confirm", "确诊"), ("new", "daily", "新增", "suspect", "疑似")),
    "cumulative_deaths": (("death", "died", "dead", "死亡"), ("new", "daily", "新增")),
    "cumulative_recovered": (
        ("recover", "discharg", "cure", "出院", "治愈"),
        ("new", "daily", "新增"),
    ),
}


def _match_columns(columns: list[Any]) -> dict[str, Any]:
    """Map standardised field names to the original column labels."""
    mapping: dict[str, Any] = {}
    used: set[Any] = set()
    for key, (include, exclude) in _COLUMN_KEYWORDS.items():
        for column in columns:
            if column in used:
                continue
            label = str(column).lower()
            if any(word in label for word in exclude):
                continue
            if any(word in label for word in include):
                mapping[key] = column
                used.add(column)
                break
    return mapping


class DataProcessor:
    """Reads the COVID-19 Excel table and derives daily S, E, I, R series."""

    def __init__(self) -> None:
        self.raw_data: pd.DataFrame | None = None
        self.compartments: dict[str, np.ndarray] | None = None
        self.last_error: str = ""

    def load_raw_data(self, path: Path | str) -> bool:
        """Load the Excel file, standardise key columns and clean the values.

        Returns False (and leaves ``raw_data`` as None) if the file cannot be loaded
        or required fields are missing.
        """
        self.raw_data = None
        self.last_error = ""
        source = Path(path)
        if not source.is_file():
            self.last_error = f"file not found: {source}"
            logger.error(self.last_error)
            return False
        try:
            df = pd.read_excel(source, engine="openpyxl")
        except Exception as exc:  # openpyxl and pandas raise several exception types
            self.last_error = f"cannot read Excel file {source}: {exc}"
            logger.error(self.last_error)
            return False
        if df.empty:
            self.last_error = "Excel file contains no rows"
            logger.error(self.last_error)
            return False

        mapping = _match_columns(list(df.columns))
        missing = [key for key in REQUIRED_RAW_COLUMNS if key not in mapping]
        if missing:
            self.last_error = f"missing required fields: {missing}"
            logger.error(self.last_error)
            return False

        df = df.rename(columns={original: key for key, original in mapping.items()})
        df = df[list(REQUIRED_RAW_COLUMNS) + [c for c in df.columns if c not in REQUIRED_RAW_COLUMNS]]
        df = df.copy()
        df["date"] = pd.to_datetime(df["date"], errors="coerce")
        dropped = int(df["date"].isna().sum())
        if dropped:
            logger.warning("dropping %d rows without a valid date", dropped)
        df = df[df["date"].notna()].sort_values("date").reset_index(drop=True)
        for column in REQUIRED_RAW_COLUMNS[1:]:
            df[column] = pd.to_numeric(df[column], errors="coerce")

        for issue in check_raw_dataframe(df):
            logger.warning("data integrity: %s", issue)

        # Abnormal data handling: fill gaps, remove negatives, enforce non-decreasing totals.
        for column in REQUIRED_RAW_COLUMNS[1:]:
            values = df[column].ffill().fillna(0.0).clip(lower=0.0).to_numpy(dtype=float)
            df[column] = np.maximum.accumulate(values)
        if df.empty:
            self.last_error = "no usable rows after cleaning"
            logger.error(self.last_error)
            return False
        self.raw_data = df
        logger.info("loaded %d rows of raw COVID-19 data", len(df))
        return True

    def compute_compartments(
        self,
        population: float = HUBEI_POPULATION,
        incubation_days: int = 5,
    ) -> dict[str, np.ndarray]:
        """Compute daily S, E, I, R arrays from the cumulative counts.

        I = confirmed - deaths - recovered (active cases)
        R = deaths + recovered (removed cases)
        E = confirmed cases within the next ``incubation_days`` (estimated exposed)
        S = population - confirmed - E
        """
        if self.raw_data is None:
            raise RuntimeError("no raw data loaded")
        n_pop = ensure_positive("population", population)
        lag = ensure_positive_int("incubation_days", incubation_days)
        confirmed = self.raw_data["cumulative_confirmed"].to_numpy(dtype=float)
        deaths = self.raw_data["cumulative_deaths"].to_numpy(dtype=float)
        recovered = self.raw_data["cumulative_recovered"].to_numpy(dtype=float)
        n = confirmed.size
        future_index = np.minimum(np.arange(n) + lag, n - 1)
        exposed = np.clip(confirmed[future_index] - confirmed, 0.0, None)
        infected = np.clip(confirmed - deaths - recovered, 0.0, None)
        removed = deaths + recovered
        susceptible = np.clip(n_pop - confirmed - exposed, 0.0, None)
        self.compartments = {"S": susceptible, "E": exposed, "I": infected, "R": removed}
        for issue in check_series_consistency(self.compartments, population=n_pop):
            logger.warning("processed data: %s", issue)
        return self.compartments

    def save_processed(self, output_dir: Path | str) -> dict[str, Path]:
        """Write S, I, R, E daily series as one-value-per-line text files."""
        if self.compartments is None:
            raise RuntimeError("compartments have not been computed")
        target_dir = Path(output_dir)
        target_dir.mkdir(parents=True, exist_ok=True)
        paths: dict[str, Path] = {}
        for key, filename in (("S", "s.txt"), ("I", "i.txt"), ("R", "r.txt"), ("E", "e.txt")):
            path = target_dir / filename
            try:
                np.savetxt(path, self.compartments[key], fmt="%.6f")
            except OSError as exc:
                raise ValueError(f"cannot write processed file {path}: {exc}") from exc
            paths[key] = path
        return paths
