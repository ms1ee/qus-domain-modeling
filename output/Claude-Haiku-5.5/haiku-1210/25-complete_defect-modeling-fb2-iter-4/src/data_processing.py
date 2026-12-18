"""Loading, standardising and converting Hubei COVID-19 data.

Daily compartment definitions used for the real-data study:
    I(t) = cumulative confirmed - deaths - recovered   (active infectious)
    R(t) = deaths + recovered                           (removed)
    E(t) = new confirmed cases in the next ``exposure_window`` days
           (infected people who are not yet confirmed; an approximation)
    S(t) = N - I(t) - E(t) - R(t)
"""

import logging
import os

import numpy as np
import pandas as pd

from models.base import require_positive

logger = logging.getLogger(__name__)

CUMULATIVE_COLUMNS = ("cumulative_confirmed", "cumulative_deaths",
                      "cumulative_recovered")
COLUMN_KEYWORDS = {
    "date": ("date", "日期", "time"),
    "cumulative_confirmed": ("confirm", "确诊"),
    "cumulative_deaths": ("death", "死亡"),
    "cumulative_recovered": ("recover", "discharg", "cure", "出院", "治愈"),
}
EXPOSURE_WINDOW_DAYS = 7


class DataProcessor:
    """Load raw epidemic data and derive daily S, E, I, R series."""

    def __init__(self):
        self.raw_data = None
        self.daily_states = None
        self.source_path = None

    def load_raw_data(self, path):
        """Load the Excel file and standardise its key columns.

        Returns True on success. On failure, logs the reason, leaves
        ``raw_data`` as None and returns False.
        """
        self.raw_data = None
        self.daily_states = None
        if not path or not os.path.isfile(path):
            logger.error("Raw data file not found: %s", path)
            return False
        try:
            frame = pd.read_excel(path, engine="openpyxl")
        except Exception as exc:  # pandas/openpyxl raise several exception types
            logger.error("Cannot read Excel file %s: %s", path, exc)
            return False
        try:
            self.raw_data = self._standardize(frame)
        except ValueError as exc:
            logger.error("Invalid data layout in %s: %s", path, exc)
            self.raw_data = None
            return False
        self.source_path = path
        logger.info("Loaded %d records from %s", len(self.raw_data), path)
        return True

    @staticmethod
    def _find_column(columns, keywords):
        """Return the first column whose name contains one of the keywords."""
        for column in columns:
            text = str(column).strip().lower()
            if any(keyword in text for keyword in keywords):
                return column
        return None

    def _standardize(self, frame):
        """Select, rename and clean the key fields of the raw table."""
        if frame is None or frame.empty:
            raise ValueError("the worksheet is empty")
        selected = {}
        for standard_name, keywords in COLUMN_KEYWORDS.items():
            column = self._find_column(frame.columns, keywords)
            if column is None:
                raise ValueError(f"no column matches '{standard_name}'")
            selected[standard_name] = frame[column]
        table = pd.DataFrame(selected)
        table["date"] = pd.to_datetime(table["date"], errors="coerce")
        table = (table.dropna(subset=["date"])
                 .drop_duplicates(subset="date")
                 .sort_values("date")
                 .reset_index(drop=True))
        if table.empty:
            raise ValueError("no valid dates found")
        for column in CUMULATIVE_COLUMNS:
            values = (pd.to_numeric(table[column], errors="coerce")
                      .interpolate(limit_direction="both")
                      .fillna(0.0)
                      .to_numpy(dtype=float))
            # Cumulative counts must be non-negative and non-decreasing.
            values = np.maximum.accumulate(np.clip(values, 0.0, None))
            table[column] = np.rint(values).astype(np.int64)
        return table

    def compute_daily_states(self, population,
                             exposure_window=EXPOSURE_WINDOW_DAYS):
        """Compute daily S, E, I, R and store them in ``daily_states``."""
        if self.raw_data is None:
            raise ValueError("no raw data loaded")
        pop = require_positive("population", population)
        window = int(require_positive("exposure_window", exposure_window))
        table = self.raw_data
        confirmed = table["cumulative_confirmed"].to_numpy(dtype=float)
        removed = (table["cumulative_deaths"]
                   + table["cumulative_recovered"]).to_numpy(dtype=float)
        n = confirmed.size
        infectious = np.maximum(confirmed - removed, 0.0)
        future_index = np.minimum(np.arange(n) + window, n - 1)
        exposed = np.maximum(confirmed[future_index] - confirmed, 0.0)
        susceptible = pop - infectious - exposed - removed
        if np.any(susceptible < 0):
            raise ValueError("population is smaller than the observed cases")
        self.daily_states = pd.DataFrame({
            "date": table["date"].to_numpy(),
            "S": susceptible,
            "E": exposed,
            "I": infectious,
            "R": removed,
        })
        return self.daily_states

    def get_series(self):
        """Return the daily series as a dict of numpy arrays and date strings."""
        if self.daily_states is None:
            raise ValueError("daily states have not been computed")
        df = self.daily_states
        return {
            "dates": pd.to_datetime(df["date"]).dt.strftime("%Y-%m-%d").tolist(),
            "S": df["S"].to_numpy(dtype=float),
            "E": df["E"].to_numpy(dtype=float),
            "I": df["I"].to_numpy(dtype=float),
            "R": df["R"].to_numpy(dtype=float),
        }

    def save_processed_data(self, output_dir):
        """Write s.txt, i.txt, r.txt and e.txt (tab-separated date/value)."""
        if self.daily_states is None:
            raise ValueError("daily states have not been computed")
        os.makedirs(output_dir, exist_ok=True)
        series = self.get_series()
        paths = {}
        for key, filename in (("S", "s.txt"), ("I", "i.txt"),
                              ("R", "r.txt"), ("E", "e.txt")):
            path = os.path.join(output_dir, filename)
            pd.DataFrame({"date": series["dates"], "value": series[key]}).to_csv(
                path, sep="\t", index=False, float_format="%.4f")
            paths[key] = path
        return paths
