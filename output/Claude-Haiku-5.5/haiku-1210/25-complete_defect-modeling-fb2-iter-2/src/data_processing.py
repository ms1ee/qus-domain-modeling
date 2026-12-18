"""Loading, validation and preprocessing of the Hubei COVID-19 data (PRD 2.2).

Raw Excel fields are mapped to standard names:
    date, cumulative_confirmed, cumulative_deaths, cumulative_recovered

Compartments are derived as follows (documented assumptions):
    R = cumulative_deaths + cumulative_recovered           (removed)
    I = cumulative_confirmed - R                           (active confirmed)
    E = confirmed cases in the next ``incubation_window`` days (exposed, not
        yet confirmed)
    S = N - E - I - R
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

COLUMN_PATTERNS: Dict[str, Tuple[Tuple[str, ...], Tuple[str, ...]]] = {
    "date": (("date", "日期"), ()),
    "cumulative_confirmed": (
        ("cumulative_confirmed", "confirm", "确诊"),
        ("new", "daily", "新增", "每日", "suspect", "疑似"),
    ),
    "cumulative_deaths": (("death", "死亡"), ("new", "daily", "新增", "每日")),
    "cumulative_recovered": (
        ("recover", "discharg", "出院", "治愈"),
        ("new", "daily", "新增", "每日"),
    ),
}


def _find_column(
    columns: Sequence[object],
    patterns: Sequence[str],
    excludes: Sequence[str],
) -> Optional[object]:
    """Return the first column whose lower-cased name matches a pattern."""
    for column in columns:
        name = str(column).strip().lower()
        if any(token in name for token in excludes):
            continue
        if any(token in name for token in patterns):
            return column
    return None


class DataProcessor:
    """Loads the raw epidemic table and produces daily S, E, I, R series."""

    def __init__(self, population: int = 58_500_000, incubation_window: int = 7) -> None:
        if population <= 0:
            raise ValueError(f"population must be > 0, got {population}")
        if incubation_window < 1:
            raise ValueError(f"incubation_window must be >= 1, got {incubation_window}")
        self.population = int(population)
        self.incubation_window = int(incubation_window)
        self.raw_data: Optional[pd.DataFrame] = None
        self.processed: Optional[pd.DataFrame] = None
        self.source_path: Optional[str] = None
        self.row_count = 0
        self.column_count = 0
        self.cleaning_notes: List[str] = []

    def load_raw_data(self, path) -> bool:
        """Load the Excel file and standardise the key fields.

        Returns:
            True on success. False if the file cannot be loaded or the required
            fields cannot be found; in that case ``raw_data`` stays None.
        """
        self.raw_data = None
        file_path = Path(path)
        if not file_path.is_file():
            logger.error("raw data file not found: %s", file_path)
            return False
        try:
            frame = pd.read_excel(file_path, engine="openpyxl")
        except Exception as exc:  # broad: pandas/openpyxl raise many types
            logger.error("cannot read %s: %s", file_path, exc)
            return False
        self.source_path = str(file_path)
        self.row_count = int(frame.shape[0])
        self.column_count = int(frame.shape[1])
        standardized = self._standardize(frame)
        if standardized is None:
            return False
        self.raw_data = standardized
        return True

    def _standardize(self, frame: pd.DataFrame) -> Optional[pd.DataFrame]:
        """Map source columns to the standard field names."""
        if frame.empty:
            logger.error("raw data table is empty")
            return None
        columns = list(frame.columns)
        mapping = {}
        for field, (patterns, excludes) in COLUMN_PATTERNS.items():
            found = _find_column(columns, patterns, excludes)
            if found is None:
                logger.error("required field '%s' not found in columns %s", field, columns)
                return None
            mapping[field] = found
        return pd.DataFrame(
            {
                "date": pd.to_datetime(frame[mapping["date"]], errors="coerce"),
                "cumulative_confirmed": pd.to_numeric(
                    frame[mapping["cumulative_confirmed"]], errors="coerce"
                ),
                "cumulative_deaths": pd.to_numeric(
                    frame[mapping["cumulative_deaths"]], errors="coerce"
                ),
                "cumulative_recovered": pd.to_numeric(
                    frame[mapping["cumulative_recovered"]], errors="coerce"
                ),
            }
        ).reset_index(drop=True)

    def preprocess(self) -> pd.DataFrame:
        """Clean the raw table and compute daily S, E, I and R values.

        Returns:
            DataFrame with columns day, date, cumulative_confirmed,
            cumulative_deaths, cumulative_recovered, daily_new_cases, S, E, I, R.

        Raises:
            ValueError: if no usable data is available.
        """
        if self.raw_data is None:
            raise ValueError("no raw data loaded; call load_raw_data() first")
        df = self.raw_data.copy()
        df = df.dropna(subset=["date"]).sort_values("date")
        df = df.drop_duplicates("date").reset_index(drop=True)
        if df.empty:
            raise ValueError("no rows with valid dates")

        notes: List[str] = []
        numeric_fields = (
            "cumulative_confirmed",
            "cumulative_deaths",
            "cumulative_recovered",
        )
        for field in numeric_fields:
            missing = int(df[field].isna().sum())
            if missing:
                notes.append(f"{field}: {missing} missing values interpolated")
            values = (
                df[field]
                .interpolate(limit_direction="both")
                .fillna(0.0)
                .clip(lower=0.0)
                .to_numpy(dtype=float)
            )
            cumulative = np.maximum.accumulate(values)
            if np.any(cumulative != values):
                notes.append(f"{field}: non-monotonic values corrected")
            df[field] = np.round(cumulative)

        confirmed = df["cumulative_confirmed"].to_numpy(dtype=float)
        deaths = df["cumulative_deaths"].to_numpy(dtype=float)
        recovered = df["cumulative_recovered"].to_numpy(dtype=float)
        n_days = len(df)

        removed = deaths + recovered
        infectious = np.maximum(confirmed - removed, 0.0)
        daily_new = np.maximum(np.diff(confirmed, prepend=0.0), 0.0)
        future_new = np.append(daily_new[1:], 0.0)
        window = self.incubation_window
        exposed = np.array(
            [future_new[t : t + window].sum() for t in range(n_days)], dtype=float
        )
        susceptible = self.population - exposed - infectious - removed
        if np.any(susceptible < 0):
            notes.append("susceptible count below zero clipped to 0")
            susceptible = np.maximum(susceptible, 0.0)

        df["daily_new_cases"] = daily_new.astype(int)
        df["S"] = susceptible
        df["E"] = exposed
        df["I"] = infectious
        df["R"] = removed
        df.insert(0, "day", np.arange(n_days))
        self.cleaning_notes = notes
        self.processed = df
        return df

    def save_processed(self, output_dir) -> Dict[str, Path]:
        """Write s.txt, i.txt, r.txt and e.txt (one value per line).

        Returns:
            mapping from file name to written path.
        """
        if self.processed is None:
            raise ValueError("nothing to save; call preprocess() first")
        directory = Path(output_dir)
        directory.mkdir(parents=True, exist_ok=True)
        written: Dict[str, Path] = {}
        for file_name, column in (("s.txt", "S"), ("i.txt", "I"), ("r.txt", "R"), ("e.txt", "E")):
            path = directory / file_name
            header = (
                f"Daily {column} values for Hubei Province, N={self.population}, "
                f"source={self.source_path}"
            )
            np.savetxt(
                path,
                self.processed[column].to_numpy(dtype=float),
                fmt="%.6f",
                header=header,
            )
            written[file_name] = path
        return written
