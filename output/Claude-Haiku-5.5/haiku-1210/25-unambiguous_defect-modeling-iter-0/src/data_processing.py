"""Loading, field matching, validation and preprocessing of Hubei COVID-19 data."""

import difflib
import logging
import os
from dataclasses import dataclass

import numpy as np
import pandas as pd

from config import write_text
from models.common import require_positive

logger = logging.getLogger(__name__)

# Accepted column-name variants for each standard field (English and Chinese).
STANDARD_ALIASES = {
    "date": ["date", "day", "datetime", "report_date", "time", "日期"],
    "cumulative_confirmed": [
        "cumulative_confirmed", "total_confirmed", "cum_confirmed", "confirmed_cumulative",
        "cumulative_confirmed_cases", "confirmed", "confirmed_cases", "累计确诊", "累计确诊病例",
    ],
    "cumulative_deaths": [
        "cumulative_deaths", "total_deaths", "cum_deaths", "deaths", "death", "累计死亡",
    ],
    "cumulative_recovered": [
        "cumulative_recovered", "total_recovered", "cum_recovered", "recovered", "discharges",
        "discharged", "cumulative_discharges", "cumulative_discharged", "cured", "累计出院",
    ],
}

NUMERIC_FIELDS = ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
PROCESSED_FILES = {"S": "s.txt", "I": "i.txt", "R": "r.txt", "E": "e.txt"}
FUZZY_CUTOFF = 0.85


@dataclass
class DataFieldMapping:
    """Mapping of a source column to a standard field, with the matching log message."""

    source_column: str
    standard_field: str
    match_log: str


def normalize_column_name(name):
    """Lower-case a column name and replace separators with underscores."""
    text = str(name).strip().lower()
    for separator in (" ", "-", ".", "/", "\\"):
        text = text.replace(separator, "_")
    while "__" in text:
        text = text.replace("__", "_")
    return text.strip("_")


class DataProcessor:
    """Loads the epidemic table, matches its fields and derives S, E, I, R series."""

    def __init__(self):
        self.raw_data = None
        self.mappings = []
        self.match_log = []
        self.compartments = None
        self.source_path = None

    def _log(self, message, level=logging.INFO):
        """Record a message in the matching log and in the module logger."""
        self.match_log.append(message)
        logger.log(level, message)

    def match_columns(self, columns):
        """Match source columns to standard fields (exact first, then fuzzy).

        Returns:
            dict mapping standard field name -> source column name.
        """
        alias_lookup = {}
        for standard, aliases in STANDARD_ALIASES.items():
            for alias in aliases:
                alias_lookup[normalize_column_name(alias)] = standard
        mapping = {}
        self.mappings = []
        for column in columns:
            normalized = normalize_column_name(column)
            standard = alias_lookup.get(normalized)
            method = "exact match"
            if standard is None:
                close = difflib.get_close_matches(normalized, list(alias_lookup),
                                                  n=1, cutoff=FUZZY_CUTOFF)
                if close:
                    standard = alias_lookup[close[0]]
                    method = f"fuzzy match to alias '{close[0]}'"
            if standard is None:
                self._log(f"column '{column}' is not mapped to any standard field",
                          logging.WARNING)
                continue
            if standard in mapping:
                self._log(f"additional candidate '{column}' for '{standard}' ignored",
                          logging.WARNING)
                continue
            mapping[standard] = column
            message = f"'{column}' -> '{standard}' ({method})"
            self._log(message)
            self.mappings.append(DataFieldMapping(str(column), standard, message))
        return mapping

    def load_raw_data(self, path):
        """Load an Excel or CSV file and standardise its key fields.

        Returns:
            True on success; False (with raw_data left as None) if the file cannot be loaded.
        """
        self.raw_data = None
        self.match_log = []
        self.mappings = []
        if not path or not os.path.isfile(path):
            self._log(f"data file not found: {path}", logging.ERROR)
            return False
        extension = os.path.splitext(path)[1].lower()
        try:
            if extension in (".xlsx", ".xlsm", ".xls"):
                table = pd.read_excel(path)
            elif extension == ".csv":
                table = pd.read_csv(path)
            else:
                self._log(f"unsupported file type: {extension}", logging.ERROR)
                return False
        except Exception as exc:  # any read failure is reported, not raised
            self._log(f"failed to read {path}: {exc}", logging.ERROR)
            return False
        if table.empty:
            self._log(f"data file {path} contains no rows", logging.ERROR)
            return False

        self.source_path = path
        mapping = self.match_columns(table.columns)
        if "date" not in mapping or "cumulative_confirmed" not in mapping:
            self._log("required fields 'date' and 'cumulative_confirmed' are missing",
                      logging.ERROR)
            return False

        table = table.rename(columns={source: std for std, source in mapping.items()})
        for field in NUMERIC_FIELDS:
            if field not in table.columns:
                self._log(f"field '{field}' not found; filled with zeros", logging.WARNING)
                table[field] = 0.0

        table["date"] = pd.to_datetime(table["date"], errors="coerce")
        bad_dates = int(table["date"].isna().sum())
        if bad_dates:
            self._log(f"{bad_dates} rows with unreadable dates were dropped", logging.WARNING)
        table = table.dropna(subset=["date"]).sort_values("date")
        table = table.drop_duplicates("date", keep="last").reset_index(drop=True)

        for field in NUMERIC_FIELDS:
            values = pd.to_numeric(table[field], errors="coerce")
            missing = int(values.isna().sum())
            if missing:
                self._log(f"{missing} missing values in '{field}' were interpolated",
                          logging.WARNING)
            values = values.interpolate(limit_direction="both").fillna(0.0)
            array = values.to_numpy(dtype=float)
            if np.any(np.diff(array) < 0):
                self._log(f"'{field}' is not monotone; applied running maximum",
                          logging.WARNING)
                array = np.maximum.accumulate(array)
            table[field] = array

        if table.empty:
            self._log("no valid rows remain after cleaning", logging.ERROR)
            return False
        self.raw_data = table
        self._log(f"loaded {len(table)} rows x {table.shape[1]} columns from {path}")
        return True

    def compute_compartments(self, population=58500000, incubation_days=5):
        """Derive daily S, E, I, R series from the cumulative counts.

        I = active cases = cumulative confirmed - deaths - recovered
        R = deaths + recovered
        E = cases confirmed within the next incubation_days (exposure proxy)
        S = population - cumulative confirmed - E
        The four series sum to the population.

        Returns:
            dict of numpy arrays with keys "S", "E", "I", "R".
        """
        if self.raw_data is None:
            raise ValueError("no data loaded")
        population = require_positive("population", population)
        lag = int(incubation_days)
        if lag < 0:
            raise ValueError("incubation_days must be non-negative")
        confirmed = self.raw_data["cumulative_confirmed"].to_numpy(dtype=float)
        deaths = self.raw_data["cumulative_deaths"].to_numpy(dtype=float)
        recovered = self.raw_data["cumulative_recovered"].to_numpy(dtype=float)
        n = len(confirmed)
        future_index = np.minimum(np.arange(n) + lag, n - 1)
        exposed = np.maximum(confirmed[future_index] - confirmed, 0.0)
        infectious = np.maximum(confirmed - deaths - recovered, 0.0)
        removed = deaths + recovered
        susceptible = np.maximum(population - confirmed - exposed, 0.0)
        self.compartments = {"S": susceptible, "E": exposed, "I": infectious, "R": removed}
        return self.compartments

    def save_processed(self, output_dir):
        """Write the daily S, I, R, E series to text files; returns the file paths."""
        if self.compartments is None:
            raise ValueError("compartments have not been computed")
        dates = self.raw_data["date"].dt.strftime("%Y-%m-%d").tolist()
        paths = []
        for key, filename in PROCESSED_FILES.items():
            lines = ["day\tdate\tvalue"]
            for index, (date, value) in enumerate(zip(dates, self.compartments[key])):
                lines.append(f"{index}\t{date}\t{value:.6f}")
            paths.append(write_text(os.path.join(output_dir, filename), lines))
        return paths

    def save_match_log(self, path):
        """Write the field matching log to a text file."""
        return write_text(path, self.match_log)
