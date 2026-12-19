"""Loading and preprocessing of the Hubei COVID-19 epidemic data.

Assumptions used to derive compartments from cumulative counts:
  * R (removed) = cumulative deaths + cumulative recovered (discharged).
  * Active cases = cumulative confirmed - R.
  * E (exposed proxy) = sum of new confirmed cases over the last
    ``incubation_days`` days, capped by the active case count.
  * I (infectious) = active cases - E.
  * S = N - E - I - R (clipped at zero, with a logged warning).
"""

from __future__ import annotations

import logging
from pathlib import Path

import numpy as np
import pandas as pd

from models.numerics import require_positive
from validation import clean_cumulative_series

LOGGER = logging.getLogger(__name__)

# Keywords (lower-case, or Chinese labels) used to identify key columns.
KEY_FIELD_KEYWORDS = {
    "date": ("date", "日期", "时间"),
    "cumulative_confirmed": ("confirm", "确诊"),
    "cumulative_deaths": ("death", "死亡"),
    "cumulative_recovered": ("recover", "discharge", "cure", "出院", "治愈"),
}

COMPARTMENT_FILES = {"S": "s.txt", "I": "i.txt", "R": "r.txt", "E": "e.txt"}


class DataProcessor:
    """Load raw Excel data and derive daily S, E, I, R series."""

    def __init__(self):
        self.raw_data = None
        self.processed = None
        self.source_path = None
        self.column_mapping = {}

    def load_raw_data(self, path) -> bool:
        """Load the Excel file. Returns False (raw_data stays None) on failure."""
        source = Path(path)
        self.raw_data = None
        if not source.exists():
            LOGGER.error("raw data file not found: %s", source)
            return False
        try:
            frame = pd.read_excel(source, engine="openpyxl")
        except Exception as exc:  # pandas/openpyxl raise many exception types
            LOGGER.error("cannot read %s: %s", source, exc)
            return False
        try:
            mapping = self._map_columns(frame.columns)
            missing = [field for field in KEY_FIELD_KEYWORDS if field not in mapping]
            if missing:
                LOGGER.error("missing key fields in %s: %s", source, missing)
                return False
            frame = frame.rename(columns={src: field for field, src in mapping.items()})
            frame["date"] = pd.to_datetime(frame["date"], errors="coerce")
            n_bad = int(frame["date"].isna().sum())
            if n_bad:
                LOGGER.warning("dropping %d rows with unreadable dates", n_bad)
                frame = frame.dropna(subset=["date"])
            for field in ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered"):
                frame[field] = pd.to_numeric(frame[field], errors="coerce")
            frame = frame.sort_values("date").reset_index(drop=True)
            if frame.empty:
                LOGGER.error("no usable rows in %s", source)
                return False
        except Exception as exc:
            LOGGER.error("failed to process %s: %s", source, exc)
            return False
        self.raw_data = frame
        self.source_path = source
        self.column_mapping = mapping
        return True

    @staticmethod
    def _map_columns(columns) -> dict:
        """Map each key field to the first unused source column matching it."""
        mapping = {}
        used = set()
        for field, keywords in KEY_FIELD_KEYWORDS.items():
            for column in columns:
                if column in used:
                    continue
                name = str(column).strip().lower()
                if any(keyword in name for keyword in keywords):
                    mapping[field] = column
                    used.add(column)
                    break
        return mapping

    def compute_compartments(self, population, incubation_days=5) -> pd.DataFrame:
        """Derive daily S, E, I, R values from the cumulative counts."""
        if self.raw_data is None:
            raise RuntimeError("no data loaded; call load_raw_data first")
        population = require_positive("population", population)
        window = int(require_positive("incubation_days", incubation_days))
        frame = self.raw_data

        confirmed = clean_cumulative_series(frame["cumulative_confirmed"], "cumulative_confirmed")
        deaths = clean_cumulative_series(frame["cumulative_deaths"], "cumulative_deaths")
        recovered = clean_cumulative_series(frame["cumulative_recovered"], "cumulative_recovered")

        removed = np.minimum(deaths + recovered, confirmed)
        active = confirmed - removed
        new_cases = np.diff(confirmed, prepend=confirmed[0])
        exposed = pd.Series(new_cases).rolling(window, min_periods=1).sum().to_numpy()
        exposed = np.minimum(exposed, active)
        infectious = active - exposed
        susceptible = population - exposed - infectious - removed
        n_negative = int(np.sum(susceptible < 0))
        if n_negative:
            LOGGER.warning("susceptible count negative on %d days; clipped to zero", n_negative)
        susceptible = np.maximum(susceptible, 0.0)

        self.processed = pd.DataFrame({
            "date": frame["date"].to_numpy(),
            "S": susceptible,
            "E": exposed,
            "I": infectious,
            "R": removed,
        })
        return self.processed

    def observed_series(self) -> dict:
        """Return the processed S, E, I, R series as float arrays."""
        if self.processed is None:
            raise RuntimeError("compartments not computed; call compute_compartments")
        return {key: self.processed[key].to_numpy(dtype=float)
                for key in ("S", "E", "I", "R")}

    def write_compartment_files(self, frame: pd.DataFrame, output_dir) -> list:
        """Write one value per line for S, I, R, E into the output directory."""
        if frame is None or frame.empty:
            raise ValueError("no processed data to write")
        target = Path(output_dir)
        target.mkdir(parents=True, exist_ok=True)
        written = []
        for column, filename in COMPARTMENT_FILES.items():
            path = target / filename
            np.savetxt(path, frame[column].to_numpy(dtype=float), fmt="%.6f")
            written.append(path)
        return written
