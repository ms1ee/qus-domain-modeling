"""Loading, cleaning and preprocessing of the Hubei COVID-19 Excel data.

The raw table is standardised to the columns "date", "cumulative_confirmed",
"cumulative_deaths" and "cumulative_recovered". Compartment values are then
derived as follows (documented assumptions):

* R(t) = cumulative deaths + cumulative recovered (removed population)
* I(t) = cumulative confirmed - removed (active confirmed cases)
* E(t) = daily new confirmed cases * mean latent period (Little's law)
* S(t) = N - S - E - I - R, clipped at zero
"""

import logging
import os
from typing import Dict, Optional, Tuple

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

NUMERIC_COLUMNS = ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")

COLUMN_KEYWORDS = {
    "date": ("date", "time", "日期"),
    "cumulative_confirmed": ("confirm", "确诊"),
    "cumulative_deaths": ("death", "died", "死亡"),
    "cumulative_recovered": ("recover", "discharg", "cure", "出院", "治愈"),
}

CUMULATIVE_MARKERS = ("cum", "total", "累计")

OUTPUT_FILE_NAMES = {
    "susceptible": "s.txt",
    "exposed": "e.txt",
    "infectious": "i.txt",
    "recovered": "r.txt",
}


class DataProcessor:
    """Load, clean and convert epidemic data into compartment series."""

    def __init__(self):
        self.raw_data: Optional[pd.DataFrame] = None
        self.source_shape: Optional[Tuple[int, int]] = None
        self.processed: Optional[Dict[str, np.ndarray]] = None
        self.warnings = []

    def load_raw_data(self, path) -> bool:
        """Load and standardise the Excel file.

        Returns False (and leaves raw_data as None) if the file cannot be read
        or required fields cannot be identified.
        """
        self.raw_data = None
        self.source_shape = None
        self.warnings = []
        if not os.path.isfile(path):
            logger.error("Raw data file not found: %s", path)
            return False
        try:
            frame = pd.read_excel(path, engine="openpyxl")
        except Exception as exc:  # pandas/openpyxl raise many exception types
            logger.error("Cannot read Excel file %s: %s", path, exc)
            return False
        self.source_shape = frame.shape
        standardized = self._standardize(frame)
        if standardized is None:
            return False
        self.raw_data = standardized
        return True

    @staticmethod
    def _find_column(columns, keywords):
        """Find the best column whose name contains one of the keywords."""
        matches = [c for c in columns if any(k in str(c).lower() for k in keywords)]
        if not matches:
            return None
        for candidate in matches:
            if any(marker in str(candidate).lower() for marker in CUMULATIVE_MARKERS):
                return candidate
        return matches[0]

    def _standardize(self, frame: pd.DataFrame) -> Optional[pd.DataFrame]:
        """Map the raw columns to standard names and clean the values."""
        if frame is None or frame.empty:
            logger.error("Raw data table is empty")
            return None
        columns = list(frame.columns)
        mapping = {}
        for standard_name, keywords in COLUMN_KEYWORDS.items():
            found = self._find_column(columns, keywords)
            if found is None:
                logger.error("Required field '%s' not found in columns %s",
                             standard_name, columns)
                return None
            mapping[standard_name] = found

        data = pd.DataFrame({
            "date": pd.to_datetime(frame[mapping["date"]], errors="coerce"),
            "cumulative_confirmed": pd.to_numeric(
                frame[mapping["cumulative_confirmed"]], errors="coerce"),
            "cumulative_deaths": pd.to_numeric(
                frame[mapping["cumulative_deaths"]], errors="coerce"),
            "cumulative_recovered": pd.to_numeric(
                frame[mapping["cumulative_recovered"]], errors="coerce"),
        })

        missing_dates = int(data["date"].isna().sum())
        if missing_dates:
            self.warnings.append(f"{missing_dates} rows with invalid dates dropped")
        data = data.dropna(subset=["date"]).sort_values("date")
        data = data.drop_duplicates(subset=["date"], keep="last").reset_index(drop=True)
        if data.empty:
            logger.error("No valid rows remain after date cleaning")
            return None

        for column in NUMERIC_COLUMNS:
            values = data[column].astype(float)
            abnormal = int((values < 0).sum() + values.isna().sum())
            if abnormal:
                self.warnings.append(
                    f"{abnormal} missing or negative values in {column} repaired")
            cleaned = values.where(values >= 0).interpolate(limit_direction="both")
            cleaned = cleaned.fillna(0.0)
            # Cumulative counts cannot decrease; enforce monotonicity.
            data[column] = np.maximum.accumulate(cleaned.to_numpy(dtype=float))

        for message in self.warnings:
            logger.warning(message)
        return data

    def compute_compartments(self, population, latent_days=5.0) -> Dict[str, np.ndarray]:
        """Compute daily S, E, I and R values from the loaded data.

        Raises ValueError if no data is loaded or the parameters are invalid.
        """
        if self.raw_data is None:
            raise ValueError("raw data must be loaded before preprocessing")
        population = float(population)
        latent_days = float(latent_days)
        if not np.isfinite(population) or population <= 0:
            raise ValueError("population must be a positive number")
        if not np.isfinite(latent_days) or latent_days <= 0:
            raise ValueError("latent_days must be a positive number")

        confirmed = self.raw_data["cumulative_confirmed"].to_numpy(dtype=float)
        deaths = self.raw_data["cumulative_deaths"].to_numpy(dtype=float)
        recovered = self.raw_data["cumulative_recovered"].to_numpy(dtype=float)

        removed = deaths + recovered
        infectious = np.clip(confirmed - removed, 0.0, None)
        new_cases = np.diff(confirmed, prepend=confirmed[0])
        new_cases = np.clip(new_cases, 0.0, None)
        exposed = new_cases * latent_days
        available = np.clip(population - removed - infectious, 0.0, None)
        exposed = np.minimum(exposed, available)
        susceptible = np.clip(population - removed - infectious - exposed, 0.0, None)

        if np.any(removed + infectious > population):
            logger.warning("Confirmed cases exceed population in some days")

        self.processed = {
            "susceptible": susceptible,
            "exposed": exposed,
            "infectious": infectious,
            "recovered": removed,
        }
        return {name: values.copy() for name, values in self.processed.items()}

    def write_outputs(self, output_dir) -> Dict[str, str]:
        """Write the compartment series as one value per line text files."""
        if self.processed is None:
            raise ValueError("compartments must be computed before writing outputs")
        os.makedirs(output_dir, exist_ok=True)
        written = {}
        for name, file_name in OUTPUT_FILE_NAMES.items():
            path = os.path.join(output_dir, file_name)
            np.savetxt(path, self.processed[name], fmt="%.6f")
            written[name] = path
        return written
