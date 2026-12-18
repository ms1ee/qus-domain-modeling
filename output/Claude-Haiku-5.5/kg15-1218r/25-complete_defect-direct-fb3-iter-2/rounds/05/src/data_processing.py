"""Loading, cleaning and preprocessing of the Hubei COVID-19 data.

The raw Excel table is mapped onto the standard columns ``date``,
``cumulative_confirmed``, ``cumulative_deaths`` and ``cumulative_recovered``.
Daily compartments are derived as follows:

    I(t) = confirmed(t) - deaths(t) - recovered(t)        (active cases)
    R(t) = deaths(t) + recovered(t)                       (removed)
    E(t) = sum of new confirmed cases in the next L days  (exposed, L = incubation window)
    S(t) = N - confirmed(t) - E(t)                        (susceptible)

so that S + E + I + R = N on every day.
"""

import logging
import shutil
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

from config import EXPECTED_RAW_ROWS, HUBEI_POPULATION, INCUBATION_WINDOW_DAYS

LOGGER = logging.getLogger(__name__)

REQUIRED_COLUMNS = ("date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
NUMERIC_COLUMNS = REQUIRED_COLUMNS[1:]

# Keywords (lower-case) used to recognise the columns of the source Excel file.
_KEYWORDS = {
    "date": ("date", "日期", "时间", "time"),
    "cumulative_confirmed": ("confirm", "确诊"),
    "cumulative_deaths": ("death", "死亡", "died"),
    "cumulative_recovered": ("recover", "discharg", "出院", "治愈", "cure"),
}
_EXCLUDE = ("新增", "new", "daily", "increase")   # daily increments, not cumulative totals
_PREFER = ("累计", "cumul", "total", "cum")       # cumulative totals are preferred


def match_columns(columns):
    """Map standard field names onto the actual column labels of a table.

    Returns:
        dict mapping each recognised standard name to the source column label.
    """
    lowered = {column: str(column).lower() for column in columns}
    mapping = {}
    for target, keywords in _KEYWORDS.items():
        candidates = [
            column for column, low in lowered.items()
            if any(key in low for key in keywords) and not any(ex in low for ex in _EXCLUDE)
        ]
        if not candidates:
            continue
        preferred = [c for c in candidates if any(p in lowered[c] for p in _PREFER)]
        mapping[target] = (preferred or candidates)[0]
    return mapping


class DataProcessor:
    """Loads raw epidemic data and derives the S, E, I, R daily compartments."""

    def __init__(self):
        self.raw_data = None
        self.load_report = {}

    def load_raw_data(self, path):
        """Load the Excel file at ``path``.

        Returns:
            bool: True on success. False (with ``raw_data`` left as None) if the
            file is missing, unreadable, or lacks the required fields.
        """
        path = Path(path)
        self.raw_data = None
        self.load_report = {}
        if not path.is_file():
            LOGGER.error("Raw data file not found: %s", path)
            return False
        try:
            table = pd.read_excel(path)
        except Exception as exc:  # pandas/openpyxl raise several exception types
            LOGGER.error("Could not read Excel file %s: %s", path, exc)
            return False
        if table.empty:
            LOGGER.error("Raw data file %s contains no rows", path)
            return False

        mapping = match_columns(table.columns)
        missing = [name for name in REQUIRED_COLUMNS if name not in mapping]
        if missing:
            LOGGER.error("Raw data is missing required fields: %s", missing)
            return False
        if len(table) != EXPECTED_RAW_ROWS:
            LOGGER.warning("Expected %d raw rows, found %d", EXPECTED_RAW_ROWS, len(table))

        selected = table[[mapping[name] for name in REQUIRED_COLUMNS]].copy()
        selected.columns = list(REQUIRED_COLUMNS)
        try:
            cleaned = self._clean(selected)
        except Exception as exc:
            LOGGER.error("Data cleaning failed: %s", exc)
            return False
        if cleaned.empty:
            LOGGER.error("No valid rows remain after cleaning")
            return False
        self.raw_data = cleaned
        return True

    def _clean(self, table):
        """Standardise types, handle missing/invalid values and enforce monotone totals."""
        df = table.copy()
        df["date"] = pd.to_datetime(df["date"], errors="coerce")
        invalid_dates = int(df["date"].isna().sum())
        df = df.dropna(subset=["date"])

        for column in NUMERIC_COLUMNS:
            df[column] = pd.to_numeric(df[column], errors="coerce")
        missing_values = int(df[list(NUMERIC_COLUMNS)].isna().sum().sum())

        df = df.sort_values("date").drop_duplicates(subset="date", keep="last")
        df[list(NUMERIC_COLUMNS)] = df[list(NUMERIC_COLUMNS)].ffill().fillna(0.0)
        negative_values = int((df[list(NUMERIC_COLUMNS)] < 0).sum().sum())
        df[list(NUMERIC_COLUMNS)] = df[list(NUMERIC_COLUMNS)].clip(lower=0.0)

        monotone_fixes = 0
        for column in NUMERIC_COLUMNS:
            values = df[column].to_numpy(dtype=float)
            fixed = np.maximum.accumulate(values)
            monotone_fixes += int(np.sum(fixed != values))
            df[column] = fixed

        self.load_report = {
            "invalid_dates_dropped": invalid_dates,
            "missing_values_filled": missing_values,
            "negative_values_clipped": negative_values,
            "non_monotone_corrections": monotone_fixes,
        }
        return df.reset_index(drop=True)

    def compute_compartments(self, population=HUBEI_POPULATION,
                             window=INCUBATION_WINDOW_DAYS):
        """Derive the daily S, E, I, R compartments.

        Returns:
            pandas.DataFrame with columns "date", "S", "E", "I", "R".

        Raises:
            RuntimeError: if no data has been loaded.
            ValueError: if the population or window is invalid.
        """
        if self.raw_data is None:
            raise RuntimeError("No data loaded; call load_raw_data() first")
        if population <= 0 or window < 1:
            raise ValueError("population must be positive and window at least 1 day")

        df = self.raw_data
        confirmed = df["cumulative_confirmed"].to_numpy(dtype=float)
        deaths = df["cumulative_deaths"].to_numpy(dtype=float)
        recovered = df["cumulative_recovered"].to_numpy(dtype=float)

        new_cases = pd.Series(np.diff(confirmed, prepend=0.0))
        exposed = np.zeros(len(confirmed))
        for lag in range(1, window + 1):
            exposed += new_cases.shift(-lag).fillna(0.0).to_numpy()

        infected = np.maximum(confirmed - deaths - recovered, 0.0)
        removed = deaths + recovered
        susceptible = np.maximum(population - confirmed - exposed, 0.0)

        return pd.DataFrame({
            "date": df["date"].to_numpy(),
            "S": susceptible,
            "E": exposed,
            "I": infected,
            "R": removed,
        })

    def save_processed(self, compartments, output_dir):
        """Write S, I, R, E daily values (one per line) to s.txt, i.txt, r.txt, e.txt.

        Returns:
            dict mapping compartment name to the written Path.
        """
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        start = pd.Timestamp(compartments["date"].iloc[0]).date()
        end = pd.Timestamp(compartments["date"].iloc[-1]).date()
        paths = {}
        for name, filename in (("S", "s.txt"), ("I", "i.txt"), ("R", "r.txt"), ("E", "e.txt")):
            path = output_dir / filename
            np.savetxt(path, compartments[name].to_numpy(dtype=float), fmt="%.6f",
                       header=f"Daily {name} values from {start} to {end}, one value per line")
            paths[name] = path
        return paths


def backup_raw_data(path, backup_dir):
    """Copy the raw data file into ``backup_dir`` with a timestamp in its name.

    Returns:
        Path of the backup copy.

    Raises:
        OSError: if the source is missing or cannot be copied.
    """
    path = Path(path)
    if not path.is_file():
        raise OSError(f"Raw data file not found: {path}")
    backup_dir = Path(backup_dir)
    backup_dir.mkdir(parents=True, exist_ok=True)
    target = backup_dir / f"{path.stem}_{datetime.now():%Y%m%d_%H%M%S}{path.suffix}"
    shutil.copy2(path, target)
    return target
