"""Loading, cleaning and transforming the Hubei COVID-19 cumulative case data."""

import logging
from pathlib import Path

import numpy as np
import pandas as pd

from validation import check_raw_table, clean_numeric_series

logger = logging.getLogger(__name__)

KEY_FIELDS = ("date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")

# Keywords (lower-case, English or Chinese) used to locate the key columns.
_FIELD_KEYWORDS = {
    "date": ("date", "日期", "时间", "time"),
    "cumulative_confirmed": ("confirm", "确诊", "确证"),
    "cumulative_deaths": ("death", "died", "死亡", "deaths"),
    "cumulative_recovered": ("recover", "discharg", "cure", "出院", "治愈"),
}
# Columns describing daily (non-cumulative) quantities are not used.
_EXCLUDE_KEYWORDS = ("new", "daily", "新增", "日增", "当日", "每日", "suspect", "疑似")


class DataProcessor:
    """Load raw epidemic data and derive the S, E, I, R compartments."""

    def __init__(self):
        """Create an empty processor."""
        self.raw_data = None
        self.compartments = None

    def load_raw_data(self, path):
        """Load the Excel file and extract the key fields.

        Args:
            path: path to an .xlsx file.

        Returns:
            bool: True on success; False if the file cannot be loaded or the key
            columns cannot be identified (``raw_data`` is then None).
        """
        try:
            frame = pd.read_excel(Path(path), engine="openpyxl")
        except Exception as exc:  # any read failure makes the data unusable
            logger.error("Cannot load raw data from %s: %s", path, exc)
            self.raw_data = None
            return False

        try:
            table = self._extract_key_fields(frame)
        except ValueError as exc:
            logger.error("Raw data in %s has an unexpected layout: %s", path, exc)
            self.raw_data = None
            return False

        issues = check_raw_table(table)
        for issue in issues:
            logger.warning("Raw data check: %s", issue)
        self.raw_data = table
        logger.info("Loaded %d daily records from %s", len(table), path)
        return True

    @staticmethod
    def _find_column(columns, keywords):
        """Return the first column whose name matches a keyword (and no exclusion)."""
        for column in columns:
            name = str(column).lower()
            if any(k in name for k in keywords) and not any(e in name for e in _EXCLUDE_KEYWORDS):
                return column
        return None

    def _extract_key_fields(self, frame):
        """Select, rename and clean the key fields from the raw frame."""
        if frame.empty:
            raise ValueError("the spreadsheet contains no rows")
        mapping = {}
        for field in KEY_FIELDS:
            column = self._find_column(frame.columns, _FIELD_KEYWORDS[field])
            if column is None:
                raise ValueError(f"no column found for '{field}'")
            mapping[field] = column

        table = pd.DataFrame({field: frame[column] for field, column in mapping.items()})
        table["date"] = pd.to_datetime(table["date"], errors="coerce")
        dropped = int(table["date"].isna().sum())
        if dropped:
            logger.warning("Dropping %d rows with invalid dates", dropped)
        table = table.dropna(subset=["date"])
        table = table.drop_duplicates(subset=["date"], keep="last")
        table = table.sort_values("date").reset_index(drop=True)
        if table.empty:
            raise ValueError("no valid dated rows")

        for field in KEY_FIELDS[1:]:
            table[field] = clean_numeric_series(table[field])
        if table[list(KEY_FIELDS[1:])].isna().all().any():
            raise ValueError("a key numeric column contains no valid values")

        # Cumulative counts must not decrease; enforce monotonicity and report it.
        for field in KEY_FIELDS[1:]:
            if (table[field].diff().dropna() < 0).any():
                logger.warning("Cumulative field '%s' decreases; applying running maximum",
                               field)
                table[field] = table[field].cummax()
        return table

    def compute_compartments(self, population, incubation_days=5):
        """Compute daily S, E, I, R values from the cumulative data.

        Definitions:
            I(t) = cumulative confirmed - cumulative deaths - cumulative recovered
            R(t) = cumulative deaths + cumulative recovered
            E(t) = new confirmed cases over the next ``incubation_days`` days
                   (approximates the cases still in the latent period)
            S(t) = population - E(t) - I(t) - R(t)  (non-negative)

        Args:
            population: total population N.
            incubation_days: look-ahead window used for E.

        Returns:
            pandas.DataFrame: columns date, S, E, I, R, new_confirmed.

        Raises:
            RuntimeError: if no data has been loaded.
            ValueError: for invalid population or window.
        """
        if self.raw_data is None:
            raise RuntimeError("no raw data loaded; call load_raw_data first")
        if population <= 0:
            raise ValueError("population must be positive")
        if incubation_days < 1:
            raise ValueError("incubation_days must be at least 1")

        table = self.raw_data
        confirmed = table["cumulative_confirmed"].to_numpy(dtype=float)
        deaths = table["cumulative_deaths"].to_numpy(dtype=float)
        recovered = table["cumulative_recovered"].to_numpy(dtype=float)
        n = len(table)

        infectious = np.maximum(confirmed - deaths - recovered, 0.0)
        removed = deaths + recovered
        future_index = np.minimum(np.arange(n) + int(incubation_days), n - 1)
        exposed = np.maximum(confirmed[future_index] - confirmed, 0.0)
        susceptible = np.maximum(population - exposed - infectious - removed, 0.0)
        new_confirmed = np.diff(confirmed, prepend=confirmed[0])

        self.compartments = pd.DataFrame({
            "date": table["date"].to_numpy(),
            "S": susceptible,
            "E": exposed,
            "I": infectious,
            "R": removed,
            "new_confirmed": new_confirmed,
        })
        return self.compartments


def save_standard_files(compartments, directories):
    """Write one-value-per-line text files s.txt, e.txt, i.txt, r.txt.

    Args:
        compartments: DataFrame produced by ``DataProcessor.compute_compartments``.
        directories: iterable of directories to write into.

    Returns:
        dict: compartment name -> path of the first file written.
    """
    if compartments is None or len(compartments) == 0:
        raise ValueError("no compartment data to save")
    written = {}
    for name in ("S", "E", "I", "R"):
        values = compartments[name].to_numpy(dtype=float)
        for directory in directories:
            directory = Path(directory)
            directory.mkdir(parents=True, exist_ok=True)
            path = directory / f"{name.lower()}.txt"
            np.savetxt(path, values, fmt="%.4f")
            written.setdefault(name, path)
    return written
