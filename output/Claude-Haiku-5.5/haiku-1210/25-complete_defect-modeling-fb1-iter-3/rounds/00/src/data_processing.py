"""Loading, cleaning and preprocessing of Hubei Province COVID-19 data.

The Excel file is expected to hold one row per day with cumulative
confirmed cases, deaths and discharges. Column names are matched by
keyword, so both English and Chinese headers are supported.

Daily state definitions (population N):
    R(t) = cumulative deaths + cumulative discharges
    I(t) = cumulative confirmed - R(t)                  (active cases)
    E(t) = cumulative confirmed(t + L) - cumulative confirmed(t)
           (cases expected to be confirmed within the incubation lag L,
            i.e. cases currently exposed but not yet confirmed)
    S(t) = N - cumulative confirmed(t) - E(t)
so that S + E + I + R = N.
"""

import logging
from pathlib import Path

import numpy as np
import pandas as pd

from config import HUBEI_POPULATION
from models.base import validate_positive

logger = logging.getLogger(__name__)

KEY_FIELDS = ("date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
NUMERIC_FIELDS = ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
INCUBATION_LAG_DAYS = 7

_KEYWORDS = {
    "date": ("date", "日期", "time", "day"),
    "cumulative_confirmed": ("confirm", "确诊"),
    "cumulative_deaths": ("death", "死亡"),
    "cumulative_recovered": ("recover", "discharg", "cure", "出院", "治愈"),
}
_EXCLUDE_KEYWORDS = ("new", "新增", "daily", "increase")
_CUMULATIVE_HINTS = ("cum", "累计", "total")


def _match_column(columns, field):
    """Return the column name matching a key field, or None."""
    lowered = {col: str(col).lower() for col in columns}
    candidates = [col for col, low in lowered.items()
                  if any(key in low for key in _KEYWORDS[field])
                  and not any(ex in low for ex in _EXCLUDE_KEYWORDS)]
    if not candidates:
        return None
    if field == "date":
        return candidates[0]
    cumulative = [col for col in candidates
                  if any(hint in lowered[col] for hint in _CUMULATIVE_HINTS)]
    return (cumulative or candidates)[0]


def clean_series(values, monotonic=False):
    """Clean a numeric series.

    Non-numeric and negative entries become NaN, are interpolated linearly,
    rounded to integers and optionally forced to be non-decreasing.
    """
    series = pd.to_numeric(pd.Series(values).reset_index(drop=True), errors="coerce")
    series = series.where(series >= 0)
    series = series.interpolate(limit_direction="both").fillna(0.0)
    if monotonic:
        series = series.cummax()
    return series.round().astype(np.int64)


class DataProcessor:
    """Loads raw epidemic data and derives daily SEIR-type states."""

    def __init__(self, population=HUBEI_POPULATION, incubation_lag=INCUBATION_LAG_DAYS):
        self.population = validate_positive("population", population)
        self.incubation_lag = int(incubation_lag)
        if self.incubation_lag < 0:
            raise ValueError("incubation_lag must be non-negative")
        self.raw_data = None
        self.column_map = {}
        self.source_file = None

    def load_raw_data(self, path):
        """Load and standardise the raw Excel table.

        Returns True on success. On failure returns False and leaves
        raw_data as None.
        """
        self.raw_data = None
        path = Path(path)
        try:
            table = pd.read_excel(path, engine="openpyxl")
        except Exception as exc:  # pandas/openpyxl raise many exception types
            logger.error("cannot load raw data file %s: %s", path, exc)
            return False
        table = table.reset_index(drop=True)
        if table.empty:
            logger.error("raw data file %s contains no rows", path)
            return False
        mapping = {field: _match_column(table.columns, field) for field in KEY_FIELDS}
        missing = [field for field, col in mapping.items() if col is None]
        if missing:
            logger.error("raw data file %s lacks columns for %s", path, missing)
            return False
        cleaned = pd.DataFrame({
            "date": pd.to_datetime(table[mapping["date"]], errors="coerce"),
            "cumulative_confirmed": table[mapping["cumulative_confirmed"]],
            "cumulative_deaths": table[mapping["cumulative_deaths"]],
            "cumulative_recovered": table[mapping["cumulative_recovered"]],
        })
        cleaned = cleaned.dropna(subset=["date"]).sort_values("date")
        cleaned = cleaned.drop_duplicates("date", keep="last").reset_index(drop=True)
        if cleaned.empty:
            logger.error("raw data file %s has no valid dates", path)
            return False
        for field in NUMERIC_FIELDS:
            cleaned[field] = clean_series(cleaned[field],
                                          monotonic=(field == "cumulative_confirmed"))
        self.raw_data = cleaned
        self.column_map = mapping
        self.source_file = str(path)
        logger.info("loaded %d rows from %s", len(cleaned), path)
        return True

    def compute_daily_states(self):
        """Derive daily S, E, I, R values from the loaded data.

        Returns a DataFrame with columns date, S, E, I, R.
        """
        if self.raw_data is None:
            raise ValueError("no raw data loaded; call load_raw_data first")
        table = self.raw_data
        cum = table["cumulative_confirmed"].to_numpy(dtype=float)
        removed = (table["cumulative_deaths"].to_numpy(dtype=float)
                   + table["cumulative_recovered"].to_numpy(dtype=float))
        n_days = len(cum)
        future = np.minimum(np.arange(n_days) + self.incubation_lag, n_days - 1)
        exposed = np.clip(cum[future] - cum, 0.0, None)
        infectious = np.clip(cum - removed, 0.0, None)
        susceptible = np.clip(self.population - cum - exposed, 0.0, None)
        return pd.DataFrame({
            "date": table["date"].to_numpy(),
            "S": susceptible,
            "E": exposed,
            "I": infectious,
            "R": removed,
        })

    def export_processed(self, daily, output_dir):
        """Write s.txt, e.txt, i.txt and r.txt (one value per line).

        Returns the list of written paths.
        """
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        written = []
        for file_stem, column in (("s", "S"), ("i", "I"), ("r", "R"), ("e", "E")):
            path = output_dir / f"{file_stem}.txt"
            values = daily[column].to_numpy(dtype=float)
            np.savetxt(path, values, fmt="%.4f",
                       header=f"Daily {column} values, N={self.population:.0f}",
                       comments="# ")
            written.append(path)
        return written
