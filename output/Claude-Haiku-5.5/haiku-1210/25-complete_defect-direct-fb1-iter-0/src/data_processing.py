"""Data loading, validation and preprocessing for Hubei COVID-19 data."""

import logging
from pathlib import Path

import numpy as np
import pandas as pd

from validation import require_nonnegative, require_positive

logger = logging.getLogger(__name__)

HUBEI_POPULATION = 58_500_000

# standard field -> (keywords to look for, keywords that disqualify a column)
STANDARD_FIELDS = {
    "date": (("date", "日期", "time"), ()),
    "cumulative_confirmed": (("confirm", "确诊"), ("new", "新增", "daily")),
    "cumulative_deaths": (("death", "死亡", "dead"), ("new", "新增", "daily")),
    "cumulative_recovered": (
        ("recover", "discharg", "出院", "治愈", "cured"),
        ("new", "新增", "daily"),
    ),
}
CUMULATIVE_HINTS = ("cum", "累计", "累积", "total")
NUMERIC_FIELDS = ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")


def _match_column(columns, field, keywords, excludes):
    """Return the column that matches a standard field, or None.

    An exact (case-insensitive) match on the standard field name is preferred.
    Otherwise the column whose name contains a keyword is used, preferring
    names that look cumulative.
    """
    for column in columns:
        if str(column).strip().lower() == field:
            return column

    best, best_score = None, -1
    for column in columns:
        name = str(column).lower()
        if not any(key in name for key in keywords):
            continue
        if any(bad in name for bad in excludes):
            continue
        score = 1 if any(hint in name for hint in CUMULATIVE_HINTS) else 0
        if score > best_score:
            best, best_score = column, score
    return best


class DataProcessor:
    """Loads raw epidemic data and derives daily S, E, I, R series."""

    def __init__(self, population=HUBEI_POPULATION):
        self.population = require_positive("population", population)
        self.raw_data = None
        self.daily = None
        self.last_error = None

    def load_raw_data(self, path):
        """Load an Excel file and standardise its key columns.

        Returns True on success. On failure returns False and leaves raw_data as None.
        """
        self.raw_data = None
        self.last_error = None
        try:
            if not Path(path).exists():
                raise FileNotFoundError(f"file not found: {path}")
            df = pd.read_excel(path, engine="openpyxl")
        except Exception as exc:  # noqa: BLE001 - any read failure is reported
            self.last_error = str(exc)
            logger.error("Could not load raw data from %s: %s", path, exc)
            return False

        table = self._standardize(df)
        if table is None:
            self.last_error = "required columns missing or no valid rows"
            return False
        self.raw_data = table
        logger.info("Loaded %d valid rows from %s", len(table), path)
        return True

    def _standardize(self, df):
        """Select, rename and clean the key columns; return None if impossible."""
        if df is None or df.empty:
            logger.error("Raw data table is empty")
            return None

        mapping = {}
        for field, (keywords, excludes) in STANDARD_FIELDS.items():
            column = _match_column(df.columns, field, keywords, excludes)
            if column is None:
                logger.error("Required field '%s' not found in columns %s",
                             field, list(df.columns))
                return None
            mapping[field] = column

        table = df[list(mapping.values())].copy()
        table.columns = list(mapping.keys())
        table["date"] = pd.to_datetime(table["date"], errors="coerce")
        for field in NUMERIC_FIELDS:
            table[field] = pd.to_numeric(table[field], errors="coerce")

        original_rows = len(table)
        table = table.dropna(subset=["date"]).sort_values("date")
        table = table.drop_duplicates(subset="date", keep="last")
        table[list(NUMERIC_FIELDS)] = table[list(NUMERIC_FIELDS)].ffill().bfill()
        table = table.dropna(subset=list(NUMERIC_FIELDS)).reset_index(drop=True)

        dropped = original_rows - len(table)
        if dropped:
            logger.warning("Dropped %d invalid or duplicate rows during cleaning", dropped)
        if table.empty:
            return None
        return table

    def compute_daily_series(self, incubation_days=5):
        """Derive daily S, E, I, R series from the cumulative raw data.

        R = cumulative deaths + cumulative recovered
        I = cumulative confirmed - R (active cases)
        E = cases confirmed within the next `incubation_days` days (exposed proxy)
        S = N - E - I - R
        """
        if self.raw_data is None:
            raise ValueError("no raw data loaded; call load_raw_data first")
        incubation_days = int(require_nonnegative("incubation_days", incubation_days))

        def monotone(name):
            values = self.raw_data[name].to_numpy(dtype=float)
            return np.maximum.accumulate(np.clip(values, 0.0, None))

        confirmed = monotone("cumulative_confirmed")
        deaths = monotone("cumulative_deaths")
        recovered = monotone("cumulative_recovered")
        n = len(confirmed)

        removed = deaths + recovered
        infectious = np.clip(confirmed - removed, 0.0, None)
        future_index = np.minimum(np.arange(n) + incubation_days, n - 1)
        exposed = np.clip(confirmed[future_index] - confirmed, 0.0, None)
        susceptible = np.clip(self.population - exposed - infectious - removed, 0.0, None)

        self.daily = {
            "date": self.raw_data["date"].to_numpy(),
            "S": susceptible,
            "E": exposed,
            "I": infectious,
            "R": removed,
        }
        return self.daily

    def write_daily_series(self, output_dir):
        """Write s.txt, i.txt, r.txt and e.txt (one value per line)."""
        if self.daily is None:
            raise ValueError("compute_daily_series must be called first")
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        written = []
        for key, filename in (("S", "s.txt"), ("I", "i.txt"), ("R", "r.txt"), ("E", "e.txt")):
            path = out / filename
            np.savetxt(path, self.daily[key], fmt="%.6f")
            written.append(path)
        return written
