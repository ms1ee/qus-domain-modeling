"""Load, clean and derive S/E/I/R daily series from Hubei COVID-19 data."""

import logging
from pathlib import Path

import numpy as np
import pandas as pd

from validation import require_positive, require_positive_int

logger = logging.getLogger(__name__)

HUBEI_POPULATION = 58500000

# Keywords (lower case) used to locate the key fields in the Excel table.
STANDARD_COLUMNS = {
    "date": ("date", "日期"),
    "cumulative_confirmed": ("confirmed", "确诊"),
    "cumulative_deaths": ("death", "死亡"),
    "cumulative_recovered": ("recover", "discharg", "治愈", "出院", "cure"),
}

# Columns containing these words describe daily increments, not cumulative totals.
EXCLUDE_WORDS = ("new", "新增", "daily", "每日")


def _find_column(columns, keywords):
    """Return the first column whose name contains a keyword, or None."""
    for col in columns:
        name = str(col).strip().lower()
        if any(word in name for word in EXCLUDE_WORDS):
            continue
        if any(keyword in name for keyword in keywords):
            return col
    return None


class DataProcessor:
    """Loads raw epidemic data and derives compartment time series."""

    def __init__(self):
        self.raw_data = None
        self.issues = []

    def load_raw_data(self, path):
        """Load and standardise the Excel table at ``path``.

        Returns True on success. Returns False (with raw_data left as None)
        when the file cannot be read or a key field is missing.
        """
        self.raw_data = None
        self.issues = []
        try:
            frame = pd.read_excel(path, engine="openpyxl")
        except Exception as exc:  # missing, locked or corrupt file
            logger.error("cannot load %s: %s", path, exc)
            return False
        if frame is None or frame.empty:
            logger.error("raw data file %s contains no rows", path)
            return False

        rename = {}
        for standard, keywords in STANDARD_COLUMNS.items():
            column = _find_column(frame.columns, keywords)
            if column is None:
                logger.error("required field '%s' not found in %s",
                             standard, path)
                return False
            rename[column] = standard
        frame = frame.rename(columns=rename)
        frame = frame.loc[:, ~frame.columns.duplicated()]

        frame["date"] = pd.to_datetime(frame["date"], errors="coerce")
        bad_dates = int(frame["date"].isna().sum())
        if bad_dates:
            self.issues.append(f"{bad_dates} rows with invalid dates dropped")
            frame = frame.dropna(subset=["date"])
        frame = frame.sort_values("date").reset_index(drop=True)

        for column in ("cumulative_confirmed", "cumulative_deaths",
                       "cumulative_recovered"):
            values = pd.to_numeric(frame[column], errors="coerce")
            missing = int(values.isna().sum())
            if missing:
                self.issues.append(
                    f"{missing} missing values in {column} interpolated")
                values = values.interpolate(limit_direction="both")
            if values.isna().all():
                logger.error("column %s has no usable values", column)
                return False
            negatives = int((values < 0).sum())
            if negatives:
                self.issues.append(f"{negatives} negative values in {column}"
                                   " clipped to zero")
                values = values.clip(lower=0)
            if not values.is_monotonic_increasing:
                self.issues.append(f"{column} decreases; enforced cumulative")
                values = values.cummax()
            frame[column] = values.astype(float)

        if frame.empty:
            logger.error("no valid rows remain after cleaning")
            return False
        self.raw_data = frame
        return True

    def compute_daily_compartments(self, population=HUBEI_POPULATION,
                                   latent_days=10):
        """Derive daily S, E, I and R values from the loaded data.

        I  = cumulative confirmed - deaths - recovered (active infections)
        R  = deaths + recovered (removed)
        E  = confirmations expected in the next ``latent_days`` days, a
             proxy for individuals still in the incubation period
        S  = population - E - I - R
        """
        if self.raw_data is None:
            raise RuntimeError("no data loaded; call load_raw_data() first")
        population = require_positive("population", population)
        latent_days = require_positive_int("latent_days", latent_days)
        frame = self.raw_data
        confirmed = frame["cumulative_confirmed"].to_numpy(dtype=float)
        removed = (frame["cumulative_deaths"].to_numpy(dtype=float)
                   + frame["cumulative_recovered"].to_numpy(dtype=float))

        infectious = np.clip(confirmed - removed, 0.0, None)
        recovered = np.minimum(removed, confirmed)
        new_cases = np.diff(confirmed, prepend=confirmed[0])
        new_cases = np.clip(new_cases, 0.0, None)
        exposed = np.zeros_like(confirmed)
        for t in range(len(confirmed)):
            exposed[t] = new_cases[t + 1:t + 1 + latent_days].sum()

        susceptible = population - exposed - infectious - recovered
        negative = int((susceptible < 0).sum())
        if negative:
            self.issues.append(f"{negative} days with negative S clipped; "
                               "population too small for the data")
            susceptible = np.clip(susceptible, 0.0, None)

        return pd.DataFrame({
            "date": frame["date"].to_numpy(),
            "S": susceptible,
            "E": exposed,
            "I": infectious,
            "R": recovered,
        })

    def save_processed(self, daily, output_dir):
        """Write s.txt, i.txt, r.txt and e.txt (one value per line)."""
        if daily is None or daily.empty:
            raise ValueError("no daily data to save")
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        written = []
        for column, name in (("S", "s.txt"), ("I", "i.txt"),
                             ("R", "r.txt"), ("E", "e.txt")):
            path = out / name
            np.savetxt(path, daily[column].to_numpy(dtype=float),
                       fmt="%.6f",
                       header=f"Daily {column} values, {len(daily)} days",
                       comments="# ")
            written.append(path)
        return written
