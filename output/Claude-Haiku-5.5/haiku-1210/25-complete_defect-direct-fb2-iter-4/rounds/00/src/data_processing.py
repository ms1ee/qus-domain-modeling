"""Loading, validation and preprocessing of Hubei COVID-19 data."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Dict, List, Optional, Sequence

import numpy as np
import pandas as pd

from config import DATA_DIR, HUBEI_POPULATION, INCUBATION_LAG_DAYS, PROCESSED_DIR
from validation import check_conservation, require_positive, require_positive_int

logger = logging.getLogger(__name__)

EXPECTED_ROWS = 77
EXPECTED_COLUMNS = 10

FIELD_KEYWORDS = {
    "date": ("date", "日期", "time"),
    "cumulative_confirmed": ("confirm", "确诊"),
    "cumulative_deaths": ("death", "died", "死亡"),
    "cumulative_recovered": ("recover", "cure", "discharg", "出院", "治愈"),
}
NUMERIC_FIELDS = ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")


class DataProcessor:
    """Loads the raw epidemic table and derives daily S, E, I and R series."""

    def __init__(self, population: float = HUBEI_POPULATION,
                 incubation_lag: int = INCUBATION_LAG_DAYS):
        self.population = require_positive("population", population)
        self.incubation_lag = require_positive_int("incubation_lag", incubation_lag)
        self.raw_data: Optional[pd.DataFrame] = None
        self.processed_data: Optional[pd.DataFrame] = None
        self.last_warnings: List[str] = []

    def load_raw_data(self, path) -> bool:
        """Load the Excel file and standardise the key columns.

        Returns False (with raw_data left as None) if the file cannot be read or
        required fields cannot be identified.
        """
        self.raw_data = None
        try:
            raw = pd.read_excel(Path(path), engine="openpyxl")
        except Exception as exc:  # file missing, corrupt, or openpyxl unavailable
            logger.error("Cannot load raw data from %s: %s", path, exc)
            return False
        try:
            table = self._standardise(raw)
        except ValueError as exc:
            logger.error("Raw data from %s failed validation: %s", path, exc)
            return False
        if raw.shape[1] != EXPECTED_COLUMNS:
            logger.warning("Expected %d columns, found %d", EXPECTED_COLUMNS, raw.shape[1])
        if len(table) != EXPECTED_ROWS:
            logger.warning("Expected %d rows, found %d", EXPECTED_ROWS, len(table))
        self.raw_data = table
        return True

    def _warn(self, message: str) -> None:
        self.last_warnings.append(message)
        logger.warning(message)

    def _standardise(self, raw: pd.DataFrame) -> pd.DataFrame:
        """Rename key fields, parse dates, repair numeric anomalies."""
        if raw is None or raw.empty:
            raise ValueError("the Excel sheet is empty")
        self.last_warnings = []
        df = raw.copy()
        lowered = {col: str(col).strip().lower() for col in df.columns}
        mapping: Dict = {}
        for field, keywords in FIELD_KEYWORDS.items():
            candidates = [
                col for col, text in lowered.items()
                if col not in mapping and any(k in text for k in keywords)
            ]
            if not candidates:
                raise ValueError(f"required field '{field}' not found in columns {list(df.columns)}")
            mapping[candidates[0]] = field
        df = df.rename(columns=mapping)
        df = df.loc[:, ~df.columns.duplicated()]

        df["date"] = pd.to_datetime(df["date"], errors="coerce")
        invalid_dates = int(df["date"].isna().sum())
        if invalid_dates:
            self._warn(f"{invalid_dates} rows with invalid dates were removed")
        df = df.dropna(subset=["date"]).sort_values("date")
        duplicates = int(df.duplicated("date").sum())
        if duplicates:
            self._warn(f"{duplicates} duplicated dates were removed")
        df = df.drop_duplicates("date", keep="last").reset_index(drop=True)

        for field in NUMERIC_FIELDS:
            values = pd.to_numeric(df[field], errors="coerce").astype(float)
            missing = int(values.isna().sum())
            values = values.interpolate(limit_direction="both")
            if values.isna().all():
                raise ValueError(f"field '{field}' has no numeric values")
            negative = int((values < 0).sum())
            values = values.clip(lower=0.0)
            # Cumulative counts must be non-decreasing.
            df[field] = np.maximum.accumulate(values.to_numpy(dtype=float))
            if missing:
                self._warn(f"{missing} missing values in '{field}' were interpolated")
            if negative:
                self._warn(f"{negative} negative values in '{field}' were set to 0")
        if len(df) < 3:
            raise ValueError("too few valid records (need at least 3)")
        return df

    def preprocess(self) -> pd.DataFrame:
        """Compute daily S, E, I and R.

        I  = cumulative confirmed - deaths - recovered (active cases)
        R  = cumulative deaths + recovered
        E  = cases confirmed within the next ``incubation_lag`` days (latent proxy)
        S  = population - E - I - R
        """
        if self.raw_data is None:
            raise ValueError("no raw data loaded; call load_raw_data() first")
        df = self.raw_data
        confirmed = df["cumulative_confirmed"].to_numpy(dtype=float)
        deaths = df["cumulative_deaths"].to_numpy(dtype=float)
        recovered = df["cumulative_recovered"].to_numpy(dtype=float)
        n = confirmed.size
        removed = deaths + recovered
        infectious = np.clip(confirmed - removed, 0.0, None)
        lag = self.incubation_lag
        idx = np.minimum(np.arange(n) + lag, n - 1)
        exposed = np.clip(confirmed[idx] - confirmed, 0.0, None)
        susceptible = self.population - exposed - infectious - removed
        if np.any(susceptible < 0):
            self._warn("susceptible count became negative and was clipped to 0")
            susceptible = np.clip(susceptible, 0.0, None)
        self.processed_data = pd.DataFrame(
            {
                "date": df["date"].to_numpy(),
                "S": susceptible,
                "E": exposed,
                "I": infectious,
                "R": removed,
            }
        )
        return self.processed_data

    def get_series(self) -> Dict[str, np.ndarray]:
        """Return the processed daily series as arrays."""
        if self.processed_data is None:
            raise ValueError("preprocess() has not been run")
        data = self.processed_data
        return {
            "date": data["date"].to_numpy(),
            "S": data["S"].to_numpy(dtype=float),
            "E": data["E"].to_numpy(dtype=float),
            "I": data["I"].to_numpy(dtype=float),
            "R": data["R"].to_numpy(dtype=float),
        }

    def validate_processed(self) -> bool:
        """Check that S + E + I + R equals the population on every day."""
        series = self.get_series()
        ok = check_conservation(self.population, [series["S"], series["E"], series["I"], series["R"]])
        if not ok:
            self._warn("processed compartments do not sum to the population")
        return ok

    def save_processed(self, directories: Optional[Sequence[Path]] = None) -> List[Path]:
        """Write s.txt, e.txt, i.txt and r.txt (one value per line) to each directory."""
        if self.processed_data is None:
            raise ValueError("preprocess() has not been run")
        dirs = [DATA_DIR, PROCESSED_DIR] if directories is None else list(directories)
        written: List[Path] = []
        for directory in dirs:
            target = Path(directory)
            target.mkdir(parents=True, exist_ok=True)
            for name in ("S", "E", "I", "R"):
                path = target / f"{name.lower()}.txt"
                np.savetxt(path, self.processed_data[name].to_numpy(dtype=float), fmt="%.6f")
                written.append(path)
        return written
