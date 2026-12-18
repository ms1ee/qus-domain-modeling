"""Loading, validation and preprocessing of Hubei Province COVID-19 data."""
import logging
from pathlib import Path

import numpy as np
import pandas as pd

from models.numerics import check_nonnegative, check_positive
from validation import (REQUIRED_COLUMNS, check_raw_table,
                        clean_cumulative_series)

logger = logging.getLogger(__name__)

# Keywords used to recognise the key fields in the Excel header (English and
# Chinese names are both accepted).
FIELD_KEYWORDS = {
    "date": ("date", "日期"),
    "cumulative_confirmed": ("confirm", "确诊"),
    "cumulative_deaths": ("death", "died", "死亡"),
    "cumulative_recovered": ("recover", "discharg", "cure", "出院", "治愈"),
}
CUMULATIVE_HINTS = ("cum", "累计", "累积", "total")
SERIES_FILES = (("S", "s.txt"), ("E", "e.txt"), ("I", "i.txt"), ("R", "r.txt"))


def _parse_dates(values):
    """Convert a column to datetimes, supporting Excel serial numbers."""
    if pd.api.types.is_numeric_dtype(values):
        return pd.to_datetime(values, unit="D", origin="1899-12-30",
                              errors="coerce")
    return pd.to_datetime(values, errors="coerce")


class DataProcessor:
    """Reads the epidemic workbook and produces daily S, E, I, R series."""

    def __init__(self):
        self.raw_data = None
        self.column_mapping = {}

    def _map_columns(self, table):
        """Map each key field to a source column name (None if not found)."""
        mapping = {}
        for field in REQUIRED_COLUMNS:
            keywords = FIELD_KEYWORDS[field]
            candidates = [col for col in table.columns
                          if any(k in str(col).lower() for k in keywords)]
            if not candidates:
                logger.warning("no column found for field %s", field)
                mapping[field] = None
                continue
            preferred = [col for col in candidates
                         if any(h in str(col).lower()
                                for h in CUMULATIVE_HINTS)]
            mapping[field] = (preferred or candidates)[0]
        used = [col for col in mapping.values() if col is not None]
        if len(set(used)) != len(used):
            logger.warning("column mapping is ambiguous: %s", mapping)
        return mapping

    def load_raw_data(self, path):
        """Load the Excel workbook.

        Returns False (raw_data stays None) if the file cannot be read, is
        empty, or contains no valid dates. Key fields that cannot be located
        are kept as NaN columns and reported as warnings.
        """
        self.raw_data = None
        file_path = Path(path)
        if not file_path.is_file():
            logger.error("raw data file not found: %s", file_path)
            return False
        try:
            table = pd.read_excel(file_path, engine="openpyxl")
        except Exception as exc:  # pandas raises several exception types
            logger.error("could not read %s: %s", file_path, exc)
            return False
        if table.empty:
            logger.error("raw data file is empty: %s", file_path)
            return False
        mapping = self._map_columns(table)
        selected = pd.DataFrame(index=table.index)
        for field in REQUIRED_COLUMNS:
            source = mapping[field]
            selected[field] = table[source] if source is not None else np.nan
        selected["date"] = _parse_dates(selected["date"])
        for field in REQUIRED_COLUMNS[1:]:
            selected[field] = pd.to_numeric(selected[field], errors="coerce")
        selected = selected.dropna(subset=["date"])
        selected = selected.sort_values("date").reset_index(drop=True)
        if selected.empty:
            logger.error("no valid dates in %s", file_path)
            return False
        check_raw_table(selected)
        self.raw_data = selected
        self.column_mapping = mapping
        return True

    def preprocess(self, population, latent_days=5):
        """Compute daily S, E, I, R series.

        R: cumulative deaths plus recoveries (removed population).
        I: cumulative confirmed minus removed (active confirmed cases).
        E: cases expected to be confirmed within ``latent_days`` (exposed pool).
        S: population minus E, I and R (clipped at zero).
        Returns (series_dict, dates_array).
        """
        if self.raw_data is None:
            raise ValueError("no raw data loaded; call load_raw_data first")
        total = check_positive("population", population)
        latent = int(check_nonnegative("latent_days", latent_days))
        confirmed = clean_cumulative_series(
            self.raw_data["cumulative_confirmed"].to_numpy(float),
            "cumulative_confirmed")
        deaths = clean_cumulative_series(
            self.raw_data["cumulative_deaths"].to_numpy(float),
            "cumulative_deaths")
        recovered = clean_cumulative_series(
            self.raw_data["cumulative_recovered"].to_numpy(float),
            "cumulative_recovered")
        if confirmed.size < 2:
            raise ValueError("at least two records are required")
        removed = deaths + recovered
        n_days = confirmed.size
        future = np.minimum(np.arange(n_days) + latent, n_days - 1)
        exposed = np.maximum(confirmed[future] - confirmed, 0.0)
        infectious = np.maximum(confirmed - removed, 0.0)
        susceptible = total - exposed - infectious - removed
        if (susceptible < 0).any():
            logger.warning("susceptible count clipped at zero for %d days",
                           int((susceptible < 0).sum()))
            susceptible = np.maximum(susceptible, 0.0)
        series = {"S": susceptible, "E": exposed, "I": infectious,
                  "R": removed}
        return series, self.raw_data["date"].to_numpy()

    def save_processed(self, series, output_dir):
        """Write s.txt, e.txt, i.txt and r.txt (one value per line)."""
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        paths = []
        for key, filename in SERIES_FILES:
            target = out / filename
            np.savetxt(target, np.asarray(series[key], dtype=float),
                       fmt="%.6f", header=f"Daily {key} values, Hubei Province",
                       comments="# ")
            paths.append(target)
        return paths
