"""Loading, cleaning and SEIR compartment preprocessing of the Hubei COVID-19 data."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Dict, List, Optional, Union

import numpy as np
import pandas as pd

from validation import (check_dataframe_integrity, check_integer,
                        check_monotonic, check_series_consistency)

logger = logging.getLogger(__name__)

STANDARD_COLUMNS = ["date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered"]
EXPECTED_ROW_COUNT = 77

# Keywords (English and Chinese) used to locate the key fields in arbitrary spreadsheets.
FIELD_KEYWORDS = {
    "date": ("date", "日期", "时间", "time"),
    "cumulative_confirmed": ("confirm", "确诊"),
    "cumulative_deaths": ("death", "died", "死亡"),
    "cumulative_recovered": ("recover", "discharg", "cured", "出院", "治愈"),
}
# Columns whose names contain these hints are preferred over daily-increment columns.
CUMULATIVE_HINTS = ("cumul", "累计", "累积", "total")


class DataProcessor:
    """Loads the Hubei data table and derives the daily S, E, I and R compartments.

    Definitions used for the compartments (N = population):
      * I(t) = cumulative confirmed - cumulative deaths - cumulative recovered (active cases)
      * R(t) = cumulative deaths + cumulative recovered (removed cases)
      * E(t) = new confirmed cases within the next ``latent_days`` days (latent cases)
      * S(t) = N - cumulative confirmed(t) - E(t)
    so that S + E + I + R = N holds by construction.
    """

    def __init__(self) -> None:
        self.raw_data: Optional[pd.DataFrame] = None
        self.processed: Optional[pd.DataFrame] = None
        self.source_path: Optional[Path] = None
        self.issues: List[str] = []

    def load_raw_data(self, path: Union[str, Path]) -> bool:
        """Load an Excel (or CSV) file and standardise its key columns.

        Returns False and leaves ``raw_data`` as None if the file cannot be loaded.
        """
        self.raw_data = None
        self.issues = []
        file_path = Path(path)
        if not file_path.is_file():
            logger.error("raw data file not found: %s", file_path)
            return False
        suffix = file_path.suffix.lower()
        try:
            if suffix == ".xlsx":
                frame = pd.read_excel(file_path, engine="openpyxl")
            elif suffix == ".csv":
                frame = pd.read_csv(file_path)
            else:
                logger.error("unsupported raw data format: %s", suffix)
                return False
        except Exception as exc:  # pandas raises several exception types
            logger.error("cannot read %s: %s", file_path, exc)
            return False
        try:
            table = self._standardize(frame)
        except ValueError as exc:
            logger.error("invalid data layout in %s: %s", file_path, exc)
            return False

        self.issues = check_dataframe_integrity(
            table, STANDARD_COLUMNS, numeric_columns=STANDARD_COLUMNS[1:],
            expected_rows=EXPECTED_ROW_COUNT)
        for column in STANDARD_COLUMNS[1:]:
            self.issues.extend(check_monotonic(table[column].to_numpy(), column))
        for issue in self.issues:
            logger.warning("data integrity: %s", issue)

        self.raw_data = table
        self.source_path = file_path
        logger.info("loaded %d rows from %s", len(table), file_path)
        return True

    @staticmethod
    def _standardize(frame: Optional[pd.DataFrame]) -> pd.DataFrame:
        """Map the spreadsheet columns onto the standard field names and clean the values."""
        if frame is None or frame.empty:
            raise ValueError("the table is empty")
        lowered = {column: str(column).strip().lower() for column in frame.columns}
        chosen: Dict[str, object] = {}
        used = set()
        for field, keywords in FIELD_KEYWORDS.items():
            candidates = [column for column in frame.columns
                          if column not in used and any(k in lowered[column] for k in keywords)]
            if not candidates:
                raise ValueError(f"no column matches the field '{field}'")
            candidates.sort(key=lambda c: 0 if any(h in lowered[c] for h in CUMULATIVE_HINTS) else 1)
            chosen[field] = candidates[0]
            used.add(candidates[0])

        table = pd.DataFrame(index=frame.index)
        table["date"] = pd.to_datetime(frame[chosen["date"]], errors="coerce")
        for field in STANDARD_COLUMNS[1:]:
            table[field] = pd.to_numeric(frame[chosen[field]], errors="coerce")

        table = table.dropna(subset=["date"]).sort_values("date")
        table = table.drop_duplicates(subset="date", keep="last").reset_index(drop=True)
        if table.empty:
            raise ValueError("no valid dated rows")
        for field in STANDARD_COLUMNS[1:]:
            # Abnormal values: fill gaps by carrying the last valid value, clip negatives.
            table[field] = (table[field].ffill().fillna(0.0)
                            .clip(lower=0.0).round().astype("int64"))
        return table

    def compute_compartments(self, population: int = 58_500_000,
                             latent_days: int = 5) -> pd.DataFrame:
        """Compute the daily S, E, I and R compartments from the cumulative data."""
        if self.raw_data is None:
            raise RuntimeError("no raw data loaded")
        population = check_integer("population", population, minimum=1)
        latent_days = check_integer("latent_days", latent_days, minimum=0)

        confirmed = self.raw_data["cumulative_confirmed"].to_numpy(dtype=float)
        deaths = self.raw_data["cumulative_deaths"].to_numpy(dtype=float)
        recovered = self.raw_data["cumulative_recovered"].to_numpy(dtype=float)
        n = confirmed.size

        removed = deaths + recovered
        infectious = np.clip(confirmed - removed, 0.0, None)
        look_ahead = np.minimum(np.arange(n) + latent_days, n - 1)
        exposed = np.clip(confirmed[look_ahead] - confirmed, 0.0, None)
        susceptible = np.clip(population - confirmed - exposed, 0.0, None)

        table = pd.DataFrame({
            "date": self.raw_data["date"],
            "S": susceptible,
            "E": exposed,
            "I": infectious,
            "R": removed,
        })
        arrays = {key: table[key].to_numpy(dtype=float) for key in ("S", "E", "I", "R")}
        for issue in check_series_consistency(arrays, population):
            logger.warning("compartment check: %s", issue)
        self.processed = table
        return table

    def to_observed_arrays(self) -> Dict[str, np.ndarray]:
        """Return the processed compartments as a dictionary of float arrays."""
        if self.processed is None:
            raise RuntimeError("compartments have not been computed")
        return {key: self.processed[key].to_numpy(dtype=float) for key in ("S", "E", "I", "R")}

    def save_processed(self, output_dir: Union[str, Path]) -> Dict[str, Path]:
        """Write s.txt, i.txt, r.txt and e.txt (one daily value per line)."""
        if self.processed is None:
            raise RuntimeError("compartments have not been computed")
        directory = Path(output_dir)
        directory.mkdir(parents=True, exist_ok=True)
        paths: Dict[str, Path] = {}
        for key, filename in (("S", "s.txt"), ("I", "i.txt"), ("R", "r.txt"), ("E", "e.txt")):
            path = directory / filename
            np.savetxt(path, self.processed[key].to_numpy(dtype=float), fmt="%.4f")
            paths[key] = path
        logger.info("saved processed compartments to %s", directory)
        return paths
