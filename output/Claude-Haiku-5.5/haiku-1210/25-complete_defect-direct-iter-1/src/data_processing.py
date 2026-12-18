"""Real-data processing for Hubei Province COVID-19 cases.

The Excel file has 77 daily rows and about 10 columns. The key fields are
located by keyword matching on the column headers (Chinese or English), so
that the standard names date, cumulative_confirmed, cumulative_deaths and
cumulative_recovered can be used throughout the program.
"""

import logging
from pathlib import Path

import numpy as np
import pandas as pd

import data_validation
import io_utils

logger = logging.getLogger(__name__)

STANDARD_COLUMNS = data_validation.STANDARD_COLUMNS

# Keywords searched (case-insensitive) in the column headers.
_KEYWORDS = {
    "date": ("date", "日期"),
    "cumulative_confirmed": ("confirm", "确诊"),
    "cumulative_deaths": ("death", "dead", "死亡"),
    "cumulative_recovered": ("recover", "discharg", "cure", "出院", "治愈"),
}
# Headers containing these words describe daily increments, not cumulative totals.
_EXCLUDE = ("new", "daily", "increase", "新增", "当日", "当天")

_SAVE_FILES = {
    "S": ("s.txt", "Daily susceptible S (Hubei, one value per day)"),
    "I": ("i.txt", "Daily infectious I (Hubei, one value per day)"),
    "R": ("r.txt", "Daily recovered/removed R (Hubei, one value per day)"),
    "E": ("e.txt", "Daily exposed E (Hubei, one value per day)"),
}


class DataProcessor:
    """Loads the Excel case data and converts it into S, E, I, R compartments."""

    def __init__(self):
        self.raw_data = None
        self.compartments = None

    @staticmethod
    def _map_columns(columns):
        """Return a mapping {standard name: header} or None if a key field is missing."""
        mapping = {}
        used = set()
        for std_name, keywords in _KEYWORDS.items():
            found = None
            for col in columns:
                if col in used:
                    continue
                low = str(col).lower()
                if std_name != "date" and any(word in low for word in _EXCLUDE):
                    continue
                if any(word in low for word in keywords):
                    found = col
                    break
            if found is None and std_name == "date" and len(columns) > 0:
                # Fallback: the first column is assumed to hold the dates.
                found = columns[0] if columns[0] not in used else None
            if found is None:
                logger.error("required field '%s' not found in the Excel header", std_name)
                return None
            mapping[std_name] = found
            used.add(found)
        return mapping

    def load_raw_data(self, path):
        """Load the Excel file into self.raw_data.

        Returns True on success. Returns False and leaves raw_data as None when
        the file is missing, unreadable, or lacks the required fields.
        """
        self.raw_data = None
        source = Path(path)
        if not source.is_file():
            logger.error("raw data file not found: %s", source)
            return False
        try:
            frame = pd.read_excel(str(source), engine="openpyxl")
        except Exception as exc:  # any read failure means the data cannot be loaded
            logger.error("cannot read Excel file %s: %s", source, exc)
            return False

        mapping = self._map_columns(list(frame.columns))
        if mapping is None:
            return False
        try:
            standard = frame[[mapping[name] for name in STANDARD_COLUMNS]].copy()
        except KeyError as exc:
            logger.error("column selection failed: %s", exc)
            return False
        standard.columns = list(STANDARD_COLUMNS)

        try:
            cleaned, issues = data_validation.clean_raw_frame(standard)
        except Exception as exc:
            logger.error("data cleaning failed: %s", exc)
            return False
        for message in issues:
            logger.warning("input data check: %s", message)
        if cleaned.empty:
            logger.error("no usable rows after cleaning")
            return False
        self.raw_data = cleaned
        return True

    def compute_compartments(self, population, incubation_days=5):
        """Compute daily S, E, I, R arrays.

        I = cumulative confirmed - cumulative recovered - cumulative deaths (active cases)
        R = cumulative recovered + cumulative deaths
        E = cases confirmed within the next `incubation_days` days (exposed proxy)
        S = population - E - I - R  (so that S+E+I+R = population every day)
        """
        if self.raw_data is None:
            raise RuntimeError("no raw data loaded; call load_raw_data first")
        data_validation.validate_population(population)
        confirmed = self.raw_data["cumulative_confirmed"].to_numpy(dtype=float)
        deaths = self.raw_data["cumulative_deaths"].to_numpy(dtype=float)
        recovered = self.raw_data["cumulative_recovered"].to_numpy(dtype=float)
        days = len(confirmed)
        if days < 2:
            raise ValueError("at least two daily rows are required")

        lead = max(int(incubation_days), 1)
        future_index = np.minimum(np.arange(days) + lead, days - 1)
        exposed = np.maximum(confirmed[future_index] - confirmed, 0.0)
        removed = deaths + recovered
        infectious = np.maximum(confirmed - removed, 0.0)
        susceptible = population - exposed - infectious - removed
        if np.any(susceptible < 0):
            raise ValueError("population is too small for the observed case counts")

        self.compartments = {
            "S": susceptible,
            "E": exposed,
            "I": infectious,
            "R": removed,
        }
        data_validation.check_compartments(self.compartments, population)
        return self.compartments

    def dates(self):
        """Return the dates of the cleaned data as a list of strings."""
        if self.raw_data is None:
            return []
        return [d.strftime("%Y-%m-%d") for d in self.raw_data["date"]]

    def save_compartments(self, directory):
        """Write s.txt, i.txt, r.txt and e.txt into the given directory."""
        if self.compartments is None:
            raise RuntimeError("compartments have not been computed")
        written = []
        for key, (filename, header) in _SAVE_FILES.items():
            written.append(io_utils.save_array_txt(Path(directory) / filename,
                                                   self.compartments[key], header=header))
        return written
