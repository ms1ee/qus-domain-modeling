"""Loading, cleaning and standardising the Hubei COVID-19 data set."""

import logging
from pathlib import Path

import numpy as np
import pandas as pd

from config import HUBEI_POPULATION

LOGGER = logging.getLogger(__name__)

STANDARD_COLUMNS = ("date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
NUMERIC_FIELDS = ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")

# Keyword rules used to identify key fields in the raw Excel header (English or Chinese).
COLUMN_RULES = {
    "date": {
        "keywords": ("date", "日期", "时间", "time"),
        "exclude": (),
        "prefer": (),
    },
    "cumulative_confirmed": {
        "keywords": ("confirm", "确诊"),
        "exclude": ("new", "新增", "suspect", "疑似", "daily", "每日"),
        "prefer": ("cumul", "累计", "累积", "total"),
    },
    "cumulative_deaths": {
        "keywords": ("death", "dead", "死亡"),
        "exclude": ("new", "新增", "rate", "率", "daily", "每日"),
        "prefer": ("cumul", "累计", "累积", "total"),
    },
    "cumulative_recovered": {
        "keywords": ("recover", "discharg", "cure", "出院", "治愈"),
        "exclude": ("new", "新增", "rate", "率", "daily", "每日"),
        "prefer": ("cumul", "累计", "累积", "total"),
    },
}


def _find_column(columns, rule):
    """Return the first column matching a rule, preferring cumulative fields."""
    candidates = []
    for col in columns:
        low = str(col).lower()
        if any(k in low for k in rule["keywords"]) and not any(e in low for e in rule["exclude"]):
            candidates.append(col)
    if not candidates:
        return None
    if rule["prefer"]:
        candidates.sort(key=lambda c: not any(p in str(c).lower() for p in rule["prefer"]))
    return candidates[0]


class DataProcessor:
    """Load raw epidemic data and derive daily S, E, I, R series.

    Definitions used for the daily series (N = population):
        S = N - cumulative confirmed
        I = cumulative confirmed - cumulative deaths - cumulative recovered (active cases)
        R = cumulative deaths + cumulative recovered
        E = daily new confirmed cases (proxy for recently exposed individuals)
    With these definitions S + I + R = N.
    """

    def __init__(self):
        self.raw_data = None
        self.daily_states = None
        self.population = None
        self.column_map = {}
        self.corrections = 0

    def load_raw_data(self, path):
        """Load the raw Excel (or CSV) file and extract the key fields.

        Returns:
            bool: True on success; False if the file cannot be loaded or the
            key fields cannot be found (raw_data is then None).
        """
        self.raw_data = None
        self.daily_states = None
        self.corrections = 0
        file_path = Path(path)
        if not file_path.is_file():
            LOGGER.error("Raw data file not found: %s", file_path)
            return False
        suffix = file_path.suffix.lower()
        try:
            if suffix in (".xlsx", ".xlsm"):
                frame = pd.read_excel(file_path, engine="openpyxl")
            elif suffix == ".csv":
                frame = pd.read_csv(file_path)
            else:
                LOGGER.error("Unsupported raw data format: %s", suffix)
                return False
        except Exception as exc:  # pandas/openpyxl raise several exception types
            LOGGER.error("Could not read %s: %s", file_path, exc)
            return False
        if frame is None or frame.empty:
            LOGGER.error("Raw data file %s contains no rows", file_path)
            return False
        table = self._standardise(frame)
        if table is None:
            return False
        self.raw_data = table
        return True

    def _standardise(self, frame):
        """Extract, type-convert and clean the key fields."""
        columns = list(frame.columns)
        mapping = {}
        for std_name, rule in COLUMN_RULES.items():
            col = _find_column(columns, rule)
            if col is None:
                LOGGER.error("Required field '%s' not found in columns %s", std_name, columns)
                return None
            mapping[std_name] = col
        self.column_map = mapping
        table = pd.DataFrame({name: frame[col].to_numpy() for name, col in mapping.items()})
        table["date"] = pd.to_datetime(table["date"], errors="coerce")
        table = table.dropna(subset=["date"]).copy()
        for name in NUMERIC_FIELDS:
            table[name] = pd.to_numeric(table[name], errors="coerce")
        table = table.sort_values("date").reset_index(drop=True)
        if table.empty:
            LOGGER.error("No valid dated rows found in raw data")
            return None
        # Abnormal data handling: fill gaps, drop negatives, enforce monotone cumulative counts.
        for name in NUMERIC_FIELDS:
            self.corrections += int(table[name].isna().sum())
            values = table[name].interpolate(limit_direction="both").fillna(0.0)
            self.corrections += int((values < 0).sum())
            values = values.clip(lower=0.0)
            running = values.cummax()
            self.corrections += int((running - values > 1e-9).sum())
            table[name] = running.astype(float)
        return table

    def compute_daily_states(self, population=None):
        """Derive the daily S, E, I, R series from the loaded raw data.

        Returns:
            pandas.DataFrame with columns date, S, E, I, R.
        """
        if self.raw_data is None:
            raise RuntimeError("no raw data loaded; call load_raw_data() first")
        total = float(population) if population is not None else float(HUBEI_POPULATION)
        if total <= 0:
            raise ValueError("population must be positive")
        table = self.raw_data
        confirmed = table["cumulative_confirmed"].to_numpy(dtype=float)
        deaths = table["cumulative_deaths"].to_numpy(dtype=float)
        recovered = table["cumulative_recovered"].to_numpy(dtype=float)
        if np.any(confirmed > total):
            raise ValueError("cumulative confirmed cases exceed the population")
        removed = deaths + recovered
        active = np.clip(confirmed - removed, 0.0, None)
        new_cases = np.clip(np.diff(confirmed, prepend=0.0), 0.0, None)
        susceptible = total - confirmed
        self.daily_states = pd.DataFrame({
            "date": table["date"].to_numpy(),
            "S": susceptible,
            "E": new_cases,
            "I": active,
            "R": removed,
        })
        self.population = total
        return self.daily_states

    def save_daily_states(self, output_dir):
        """Write s.txt, i.txt, r.txt and e.txt (one 'date value' line per day).

        Returns:
            dict mapping compartment name to the written file path.
        """
        if self.daily_states is None:
            raise RuntimeError("daily states not computed; call compute_daily_states() first")
        out_dir = Path(output_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        dates = pd.to_datetime(self.daily_states["date"])
        written = {}
        for column, filename in (("S", "s.txt"), ("I", "i.txt"), ("R", "r.txt"), ("E", "e.txt")):
            path = out_dir / filename
            with open(path, "w", encoding="utf-8") as fh:
                fh.write("# date value\n")
                for date, value in zip(dates, self.daily_states[column]):
                    fh.write(f"{date:%Y-%m-%d} {float(value):.6f}\n")
            written[column] = str(path)
        return written
