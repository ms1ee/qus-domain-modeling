"""Load, match and preprocess Hubei Province COVID-19 epidemic data."""

import logging
import os
import re

import numpy as np
import pandas as pd

from config import PROCESSED_DATA_DIR
from validation import check_raw_dataframe, require_positive

logger = logging.getLogger(__name__)

STANDARD_FIELDS = (
    "date",
    "cumulative_confirmed",
    "cumulative_deaths",
    "cumulative_recovered",
)
NUMERIC_FIELDS = STANDARD_FIELDS[1:]

FIELD_ALIASES = {
    "date": ["date", "day", "time", "datetime", "日期", "报告日期", "时间"],
    "cumulative_confirmed": [
        "cumulative_confirmed", "cumulativeconfirmed", "total_confirmed",
        "confirmed_total", "confirmed", "累计确诊", "确诊", "累计确诊病例",
    ],
    "cumulative_deaths": [
        "cumulative_deaths", "cumulativedeaths", "total_deaths", "deaths",
        "death", "累计死亡", "死亡",
    ],
    "cumulative_recovered": [
        "cumulative_recovered", "cumulativerecovered", "total_recovered",
        "recovered", "discharged", "discharge", "cured", "累计治愈", "治愈",
        "累计出院", "出院",
    ],
}

# Columns that hold daily increments are never matched to cumulative fields.
EXCLUDE_TOKENS = ("new", "daily", "新增", "每日", "当日")


def _normalize(name):
    """Lower-case a column name and strip separators and punctuation."""
    text = str(name).strip().lower()
    return re.sub(r"[\s_\-\./()\[\]（）:：]+", "", text)


class DataProcessor:
    """Reads the epidemic workbook, matches columns and derives S, E, I, R series."""

    def __init__(self):
        self.raw_data = None
        self.processed_data = None
        self.column_mapping = {}
        self.match_log = []

    def _log(self, message, level=logging.INFO):
        """Record a matching message both in memory and in the logger."""
        self.match_log.append(message)
        logger.log(level, message)

    def _find_column(self, field, candidates, used):
        """Find the column matching ``field``: exact aliases first, then substrings."""
        aliases = [_normalize(a) for a in FIELD_ALIASES[field]]
        for alias in aliases:
            for col, norm in candidates.items():
                if col not in used and norm == alias:
                    return col, "exact"
        for alias in aliases:
            for col, norm in candidates.items():
                if col not in used and alias in norm:
                    return col, "partial"
        return None, None

    def match_columns(self, columns):
        """Map standard field names to the actual column names of the workbook."""
        normalized = {col: _normalize(col) for col in columns}
        candidates = {
            col: norm for col, norm in normalized.items()
            if not any(token in norm for token in EXCLUDE_TOKENS)
        }
        mapping = {}
        used = set()
        for field in STANDARD_FIELDS:
            col, how = self._find_column(field, candidates, used)
            if col is None:
                self._log(f"No column matched standard field '{field}'", logging.WARNING)
                continue
            mapping[field] = col
            used.add(col)
            self._log(f"Matched field '{field}' -> column '{col}' ({how} match)")
        return mapping

    def load_raw_data(self, path):
        """Load the Excel workbook. Returns False (raw_data stays None) on failure."""
        self.raw_data = None
        self.match_log = []
        if not path or not os.path.isfile(path):
            logger.error("Raw data file not found: %s", path)
            return False
        try:
            df = pd.read_excel(path, engine="openpyxl")
        except Exception as exc:  # any read failure must not crash the program
            logger.error("Cannot read Excel file %s: %s", path, exc)
            return False
        if df is None or df.empty:
            logger.error("Excel file %s contains no data", path)
            return False

        self.column_mapping = self.match_columns(list(df.columns))
        df = df.rename(columns={orig: std for std, orig in self.column_mapping.items()})
        for field in STANDARD_FIELDS:
            if field not in df.columns:
                df[field] = np.nan
                self._log(f"Field '{field}' missing; filled with NaN", logging.WARNING)

        df["date"] = pd.to_datetime(df["date"], errors="coerce")
        for field in NUMERIC_FIELDS:
            df[field] = pd.to_numeric(df[field], errors="coerce")

        check_raw_dataframe(df)
        df = df.dropna(subset=["date"]).sort_values("date").reset_index(drop=True)
        if df.empty:
            logger.error("No rows with valid dates in %s", path)
            return False
        self.raw_data = df
        self._log(f"Loaded {len(df)} rows from {os.path.basename(path)}")
        return True

    def preprocess(self, population, latent_days=5):
        """Derive daily S, E, I, R series from the cumulative counts.

        I = active cases = cumulative confirmed - deaths - recovered
        R = deaths + recovered
        E = cases confirmed within the next ``latent_days`` days (incubating)
        S = N - I - R - E
        """
        if self.raw_data is None:
            raise RuntimeError("load_raw_data() must succeed before preprocess()")
        N = require_positive("population", population)
        latent = int(require_positive("latent_days", latent_days))
        df = self.raw_data

        def cumulative(field):
            values = df[field].ffill().fillna(0.0).clip(lower=0.0).to_numpy(dtype=float)
            return np.maximum.accumulate(values)

        confirmed = cumulative("cumulative_confirmed")
        deaths = cumulative("cumulative_deaths")
        recovered = cumulative("cumulative_recovered")

        infectious = np.clip(confirmed - deaths - recovered, 0.0, N)
        removed = np.clip(deaths + recovered, 0.0, N)
        idx = np.minimum(np.arange(len(confirmed)) + latent, len(confirmed) - 1)
        exposed = np.clip(confirmed[idx] - confirmed, 0.0, None)
        susceptible = np.clip(N - infectious - removed - exposed, 0.0, None)

        self.processed_data = pd.DataFrame({
            "date": df["date"].to_numpy(),
            "S": susceptible,
            "E": exposed,
            "I": infectious,
            "R": removed,
        })
        self._log(f"Computed daily S, E, I, R for {len(self.processed_data)} days")
        return self.processed_data

    def get_series(self, name):
        """Return one processed series (S, E, I or R) as a float array."""
        if self.processed_data is None:
            raise RuntimeError("preprocess() has not been run")
        return self.processed_data[name].to_numpy(dtype=float)

    def save_processed(self, output_dir=None):
        """Write s.txt, i.txt, r.txt and e.txt (one value per line)."""
        if self.processed_data is None:
            raise RuntimeError("preprocess() must run before save_processed()")
        output_dir = output_dir or PROCESSED_DATA_DIR
        os.makedirs(output_dir, exist_ok=True)
        paths = {}
        for column, filename in (("S", "s.txt"), ("I", "i.txt"),
                                 ("R", "r.txt"), ("E", "e.txt")):
            path = os.path.join(output_dir, filename)
            values = self.get_series(column)
            header = f"Daily {column} values, Hubei Province COVID-19, {len(values)} days"
            np.savetxt(path, values, fmt="%.6f", header=header)
            paths[column] = path
        logger.info("Processed data written to %s", output_dir)
        return paths
