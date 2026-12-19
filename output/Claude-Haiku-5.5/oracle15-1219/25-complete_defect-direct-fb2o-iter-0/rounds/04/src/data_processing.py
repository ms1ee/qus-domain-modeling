"""Load, clean and preprocess Hubei COVID-19 data (Excel input, text output)."""

import logging
from pathlib import Path

import numpy as np
import pandas as pd

from validation import check_raw_table, clean_series

LOGGER = logging.getLogger(__name__)

KEY_COLUMNS = ("date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
CUMULATIVE_COLUMNS = ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")

# Keywords used to locate the key fields in the source spreadsheet (English or Chinese).
COLUMN_KEYWORDS = {
    "date": ("date", "日期", "time"),
    "cumulative_confirmed": ("confirm", "确诊"),
    "cumulative_deaths": ("death", "死亡"),
    "cumulative_recovered": ("recover", "discharge", "cure", "出院", "治愈"),
}


class DataProcessor:
    """Loads raw epidemic tables and derives daily S, E, I, R series."""

    def __init__(self):
        self.raw_data = None
        self.source_path = None

    def load_raw_data(self, path):
        """Load an Excel file; return True on success, False otherwise."""
        self.raw_data = None
        try:
            table = pd.read_excel(path, engine="openpyxl")
        except Exception as exc:  # pandas raises several exception types
            LOGGER.error("Cannot load raw data from %s: %s", path, exc)
            return False

        mapping = self._map_columns(table)
        if mapping is None:
            LOGGER.error("Required key fields not found in %s", path)
            return False

        table = table.rename(columns={src: dst for dst, src in mapping.items()})
        table = table.loc[:, ~table.columns.duplicated()]
        table["date"] = pd.to_datetime(table["date"], errors="coerce")
        table = table.dropna(subset=["date"]).sort_values("date").reset_index(drop=True)

        for col in CUMULATIVE_COLUMNS:
            cleaned, repaired = clean_series(pd.to_numeric(table[col], errors="coerce").to_numpy(float))
            if repaired:
                LOGGER.warning("%s: repaired %d abnormal entries", col, repaired)
            # Cumulative counts must be non-decreasing.
            table[col] = np.maximum.accumulate(cleaned)

        if table.empty:
            LOGGER.error("No usable rows after cleaning %s", path)
            return False

        for issue in check_raw_table(table, list(KEY_COLUMNS)):
            LOGGER.warning("Data integrity: %s", issue)

        self.raw_data = table
        self.source_path = Path(path)
        LOGGER.info("Loaded %d rows from %s", len(table), path)
        return True

    @staticmethod
    def _map_columns(table):
        """Return {standard_name: source_name} or None if a key field is missing."""
        mapping = {}
        used = set()
        for standard, keywords in COLUMN_KEYWORDS.items():
            found = None
            for source in table.columns:
                if source in used:
                    continue
                lowered = str(source).lower()
                if any(keyword in lowered for keyword in keywords):
                    found = source
                    break
            if found is None:
                return None
            mapping[standard] = found
            used.add(found)
        return mapping

    def compute_seir_series(self, population, incubation_days=7):
        """Derive daily S, E, I, R arrays from the cumulative data.

        I  = active cases = confirmed - deaths - recovered
        R  = removed      = deaths + recovered
        E  = cases confirmed during the next `incubation_days` days (latent cases)
        S  = population - E - I - R (clipped at zero)
        """
        if self.raw_data is None:
            raise RuntimeError("No data loaded; call load_raw_data first")
        if population <= 0:
            raise ValueError("population must be positive")
        if incubation_days < 0:
            raise ValueError("incubation_days must be non-negative")

        confirmed = self.raw_data["cumulative_confirmed"].to_numpy(float)
        removed = (self.raw_data["cumulative_deaths"].to_numpy(float)
                   + self.raw_data["cumulative_recovered"].to_numpy(float))
        active = np.maximum(confirmed - removed, 0.0)
        new_cases = np.diff(confirmed, prepend=confirmed[0])

        n_days = len(confirmed)
        exposed = np.zeros(n_days)
        for day in range(n_days):
            window = new_cases[day + 1: day + 1 + incubation_days]
            exposed[day] = float(np.sum(window)) if window.size else 0.0

        susceptible = np.maximum(population - exposed - active - removed, 0.0)
        dates = self.raw_data["date"].dt.strftime("%Y-%m-%d").tolist()
        return {"S": susceptible, "E": exposed, "I": active, "R": removed, "dates": dates}

    def save_series(self, series, output_dir):
        """Write S, I, R, E daily values to s.txt, i.txt, r.txt, e.txt."""
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        dates = series.get("dates", [])
        span = f"from {dates[0]} to {dates[-1]}" if dates else ""
        paths = {}
        for key, filename in (("S", "s.txt"), ("I", "i.txt"), ("R", "r.txt"), ("E", "e.txt")):
            path = output_dir / filename
            header = f"Daily {key} values, {len(series[key])} rows {span}".strip()
            np.savetxt(path, np.asarray(series[key], float), fmt="%.6f", header=header)
            paths[key] = path
        return paths
