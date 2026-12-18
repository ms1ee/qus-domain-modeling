"""Loading, preprocessing and export of Hubei COVID-19 data.

The raw Excel table is searched for the key fields (date, cumulative confirmed,
cumulative deaths, cumulative recovered/discharged). Column names may be in
English or Chinese.
"""

import logging
import os

import numpy as np
import pandas as pd

LOGGER = logging.getLogger(__name__)

KEY_FIELDS = ("date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
REQUIRED_FIELDS = ("date", "cumulative_confirmed")

_KEYWORDS = {
    "date": ("date", "日期"),
    "cumulative_confirmed": ("confirm", "确诊"),
    "cumulative_deaths": ("death", "死亡"),
    "cumulative_recovered": ("recover", "discharg", "治愈", "出院"),
}
_EXCLUDE_MARKERS = ("新增", "new", "daily", "每日", "疑似", "suspect")
_CUMULATIVE_MARKERS = ("累计", "cumul", "total")


class DataProcessor:
    """Load raw epidemic data and derive daily S, E, I, R compartments."""

    def __init__(self):
        self.raw_data = None
        self.column_mapping = {}
        self.last_error = ""

    def load_raw_data(self, path):
        """Load the Excel table; return True on success, False otherwise.

        On success ``raw_data`` holds the table with the key fields renamed to
        "date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered".
        """
        self.raw_data = None
        self.column_mapping = {}
        self.last_error = ""
        if not path or not os.path.isfile(path):
            self.last_error = f"file not found: {path}"
            LOGGER.error(self.last_error)
            return False
        try:
            table = pd.read_excel(path, engine="openpyxl")
        except Exception as exc:  # any read failure means the file cannot be loaded
            self.last_error = f"cannot read Excel file: {exc}"
            LOGGER.error(self.last_error)
            return False
        if table.empty:
            self.last_error = "Excel file contains no data rows"
            LOGGER.error(self.last_error)
            return False

        mapping = self.detect_columns(table)
        missing = [f for f in REQUIRED_FIELDS if f not in mapping]
        if missing:
            self.last_error = f"required fields not found in file: {missing}"
            LOGGER.error(self.last_error)
            return False

        table = table.rename(columns={orig: key for key, orig in mapping.items()})
        for field in KEY_FIELDS:
            if field not in table.columns:
                LOGGER.warning("field '%s' not found; filled with zeros", field)
                table[field] = 0.0
        table["date"] = pd.to_datetime(table["date"], errors="coerce")
        for field in KEY_FIELDS[1:]:
            table[field] = pd.to_numeric(table[field], errors="coerce")
        table = table.sort_values("date", kind="mergesort",
                                  na_position="last").reset_index(drop=True)
        self.column_mapping = dict(mapping)
        self.raw_data = table
        return True

    def detect_columns(self, table):
        """Map key fields to original column names using keyword matching."""
        mapping = {}
        columns = list(table.columns)
        for key, keywords in _KEYWORDS.items():
            candidates = []
            for col in columns:
                if col in mapping.values():
                    continue
                name = str(col).lower()
                if any(marker in name for marker in _EXCLUDE_MARKERS):
                    continue
                if key != "date" and ("日期" in name or "date" in name):
                    continue
                if any(word in name for word in keywords):
                    candidates.append(col)
            if key == "date":
                dated = [c for c in candidates
                         if pd.api.types.is_datetime64_any_dtype(table[c])]
                if not dated:
                    dated = [c for c in columns
                             if pd.api.types.is_datetime64_any_dtype(table[c])
                             and c not in mapping.values()]
                candidates = dated or candidates
            if not candidates:
                continue
            cumulative = [c for c in candidates
                          if any(m in str(c).lower() for m in _CUMULATIVE_MARKERS)]
            mapping[key] = (cumulative or candidates)[0]
        return mapping

    def _series(self, field):
        """Numeric column as float array with gaps interpolated and zero-filled."""
        values = pd.to_numeric(self.raw_data[field], errors="coerce").astype(float)
        values = values.interpolate(limit_direction="both").fillna(0.0)
        return values.to_numpy()

    def compute_compartments(self, population, incubation_days=5):
        """Compute daily S, E, I, R values from the cumulative series.

        I(t) = C(t) - D(t) - Rc(t)           active confirmed cases
        R(t) = D(t) + Rc(t)                  deaths plus recoveries
        E(t) = C(t + L) - C(t)               cases confirmed within the next L days
                                             (exposed individuals who will become
                                             infectious; L = incubation_days)
        S(t) = N - E(t) - I(t) - R(t)        clipped at zero
        """
        if self.raw_data is None:
            raise ValueError("no raw data loaded; call load_raw_data() first")
        population = float(population)
        if not np.isfinite(population) or population <= 0:
            raise ValueError("population must be a positive number")
        incubation_days = int(incubation_days)
        if incubation_days < 1:
            raise ValueError("incubation_days must be >= 1")

        confirmed = np.maximum.accumulate(self._series("cumulative_confirmed"))
        deaths = np.maximum.accumulate(self._series("cumulative_deaths"))
        recovered = np.maximum.accumulate(self._series("cumulative_recovered"))
        n = confirmed.size
        if n < 2:
            raise ValueError("at least two data rows are required")

        infectious = np.clip(confirmed - deaths - recovered, 0.0, None)
        removed = deaths + recovered
        ahead = np.minimum(np.arange(n) + incubation_days, n - 1)
        exposed = np.clip(confirmed[ahead] - confirmed, 0.0, None)
        susceptible = np.clip(population - exposed - infectious - removed, 0.0, None)
        return {
            "S": susceptible,
            "E": exposed,
            "I": infectious,
            "R": removed,
            "cumulative_confirmed": confirmed,
            "dates": self.raw_data["date"].to_numpy(),
        }

    def save_processed_data(self, compartments, output_dir):
        """Write s.txt, i.txt, r.txt and e.txt (one daily value per line)."""
        os.makedirs(output_dir, exist_ok=True)
        paths = {}
        for key, filename in (("S", "s.txt"), ("I", "i.txt"),
                              ("R", "r.txt"), ("E", "e.txt")):
            path = os.path.join(output_dir, filename)
            np.savetxt(path, np.asarray(compartments[key], dtype=float), fmt="%.6f",
                       header=f"Daily {key} values, one per line", comments="# ")
            paths[key] = path
        return paths
