"""Loading and preprocessing of the Hubei Province COVID-19 Excel data.

The raw table is expected at data/epidemic_data.xlsx (about 77 rows and 10
columns). Key fields are located by keyword matching so that English and
Chinese headers are both accepted. Derived daily compartments are:
    I(t) = cumulative confirmed - cumulative deaths - cumulative recovered
    R(t) = cumulative deaths + cumulative recovered
    E(t) = cumulative confirmed(t + lag) - cumulative confirmed(t)
    S(t) = N - E(t) - I(t) - R(t)
"""

from __future__ import annotations

import logging
import os
from typing import Dict, Optional, Sequence

import numpy as np
import pandas as pd

LOGGER = logging.getLogger(__name__)

HUBEI_POPULATION = 58_500_000
DEFAULT_LATENT_LAG_DAYS = 5
KEY_COLUMNS = ("date", "cumulative_confirmed", "cumulative_deaths",
               "cumulative_recovered")
COMPARTMENT_FILES = {"S": "s.txt", "E": "e.txt", "I": "i.txt", "R": "r.txt"}

_COLUMN_RULES = {
    "date": (("date", "日期"), ()),
    "cumulative_confirmed": (("confirm", "确诊"),
                             ("new", "daily", "新增", "每日", "suspect", "疑似")),
    "cumulative_deaths": (("death", "dead", "死亡"),
                          ("new", "daily", "新增", "每日")),
    "cumulative_recovered": (("recover", "discharg", "cure", "出院", "治愈"),
                             ("new", "daily", "新增", "每日")),
}
_CUMULATIVE_HINTS = ("cumulative", "cum", "total", "累计", "累积", "总")


def _normalize(name) -> str:
    return str(name).strip().lower().replace(" ", "").replace("_", "")


class DataProcessor:
    """Loads the raw epidemic table and derives daily SEIR compartments.

    Attributes:
        raw_data: pandas DataFrame with the key fields as columns "date",
            "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered"
            (other source columns are kept), or None if loading failed.
        column_mapping: mapping from source column names to key names.
    """

    def __init__(self) -> None:
        self.raw_data: Optional[pd.DataFrame] = None
        self.column_mapping: Dict = {}

    def load_raw_data(self, path: str) -> bool:
        """Load the Excel file.

        Returns:
            True on success; False (with raw_data left as None) if the file
            is missing, unreadable, or lacks any key field.
        """
        self.raw_data = None
        self.column_mapping = {}
        if not path or not os.path.isfile(path):
            LOGGER.error("raw data file not found: %s", path)
            return False
        try:
            frame = pd.read_excel(path, engine="openpyxl")
        except Exception as exc:  # pandas/openpyxl raise many exception types
            LOGGER.error("cannot read %s: %s", path, exc)
            return False
        if frame.empty:
            LOGGER.error("raw data file %s is empty", path)
            return False

        mapping = self._map_columns(list(frame.columns))
        missing = [key for key in KEY_COLUMNS if key not in mapping.values()]
        if missing:
            LOGGER.error("raw data lacks key fields: %s", ", ".join(missing))
            return False

        frame = frame.rename(columns=mapping)
        frame["date"] = pd.to_datetime(frame["date"], errors="coerce")
        frame = frame.dropna(subset=["date"]).sort_values(
            "date", kind="mergesort").reset_index(drop=True)
        for column in KEY_COLUMNS[1:]:
            frame[column] = pd.to_numeric(frame[column], errors="coerce")
            frame[column] = frame[column].ffill().fillna(0.0)
        if frame.empty:
            LOGGER.error("no valid dated rows in %s", path)
            return False

        self.raw_data = frame
        self.column_mapping = mapping
        LOGGER.info("loaded %d rows from %s", len(frame), path)
        return True

    @staticmethod
    def _map_columns(columns: Sequence) -> Dict:
        """Match source columns to key field names by keyword."""
        mapping: Dict = {}
        used = set()
        for key, (includes, excludes) in _COLUMN_RULES.items():
            candidates = []
            for position, column in enumerate(columns):
                if column in used:
                    continue
                name = _normalize(column)
                if not any(token in name for token in includes):
                    continue
                if any(token in name for token in excludes):
                    continue
                hint = 0 if any(h in name for h in _CUMULATIVE_HINTS) else 1
                candidates.append((hint, position, column))
            if candidates:
                _, _, chosen = min(candidates, key=lambda c: (c[0], c[1]))
                mapping[chosen] = key
                used.add(chosen)
        return mapping

    @staticmethod
    def _monotonic(values: np.ndarray, label: str) -> np.ndarray:
        """Enforce a non-decreasing, non-negative cumulative series."""
        decreases = int(np.sum(np.diff(values) < 0))
        if decreases:
            LOGGER.warning("%s series decreases %d times; enforcing monotonicity",
                           label, decreases)
        return np.maximum.accumulate(np.clip(values, 0.0, None))

    def compute_compartments(self, population: float,
                             latent_lag_days: int = DEFAULT_LATENT_LAG_DAYS) -> Dict[str, np.ndarray]:
        """Compute daily S, E, I, R arrays.

        Args:
            population: total population N (positive).
            latent_lag_days: look-ahead window used to estimate exposed people.

        Returns:
            dict with keys "S", "E", "I", "R" (numpy arrays, one value per row).
        """
        if self.raw_data is None:
            raise RuntimeError("no raw data loaded; call load_raw_data first")
        if population <= 0:
            raise ValueError("population must be positive")
        if int(latent_lag_days) < 0:
            raise ValueError("latent_lag_days must be non-negative")
        frame = self.raw_data
        confirmed = self._monotonic(
            frame["cumulative_confirmed"].to_numpy(dtype=float), "confirmed")
        deaths = self._monotonic(
            frame["cumulative_deaths"].to_numpy(dtype=float), "deaths")
        recovered = self._monotonic(
            frame["cumulative_recovered"].to_numpy(dtype=float), "recovered")

        infectious = np.clip(confirmed - deaths - recovered, 0.0, None)
        removed = deaths + recovered
        n = confirmed.size
        lead_index = np.minimum(np.arange(n) + int(latent_lag_days), n - 1)
        exposed = np.clip(confirmed[lead_index] - confirmed, 0.0, None)
        susceptible = float(population) - exposed - infectious - removed
        if np.any(susceptible < 0):
            LOGGER.warning("susceptible count is negative on %d days",
                           int(np.sum(susceptible < 0)))
        return {"S": susceptible, "E": exposed, "I": infectious, "R": removed}

    def export_compartments(self, compartments: Dict[str, np.ndarray],
                            output_dir: str) -> Dict[str, str]:
        """Write s.txt, e.txt, i.txt and r.txt (one value per line).

        Returns:
            dict mapping compartment name to the written file path.
        """
        os.makedirs(output_dir, exist_ok=True)
        written: Dict[str, str] = {}
        for key, filename in COMPARTMENT_FILES.items():
            if key not in compartments:
                raise KeyError(f"missing compartment {key}")
            values = np.asarray(compartments[key], dtype=float)
            path = os.path.join(output_dir, filename)
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(f"# daily {key} values, {values.size} days\n")
                for value in values:
                    handle.write(f"{value:.6f}\n")
            written[key] = path
        return written
