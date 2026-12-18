"""Loading, validation and preprocessing of the Hubei COVID-19 epidemic data."""

import logging
from pathlib import Path

import numpy as np
import pandas as pd

from config import DATA_OUT_DIR
from models.numerics import check_int, check_positive
from validation import REQUIRED_RAW_COLUMNS, repair_cumulative_series

logger = logging.getLogger(__name__)

STANDARD_COLUMNS = REQUIRED_RAW_COLUMNS

# Keywords (English and Chinese) used to find the key fields in the Excel sheet.
_COLUMN_KEYWORDS = {
    "date": ("date", "日期", "时间"),
    "cumulative_confirmed": ("confirm", "确诊"),
    "cumulative_deaths": ("death", "死亡"),
    "cumulative_recovered": ("discharg", "recover", "出院", "治愈", "cure"),
}
_CUMULATIVE_HINTS = ("cumul", "累计", "累积", "total")
_INCREMENT_HINTS = ("new", "新增", "daily", "当日", "每日", "increase")
_STATE_FILES = (("s.txt", "S"), ("i.txt", "I"), ("r.txt", "R"), ("e.txt", "E"))


def _match_column(columns, keywords, target):
    """Return the best column name for a standard field, or None if no column matches."""
    lowered = {column: str(column).lower() for column in columns}
    candidates = [c for c in columns if any(k in lowered[c] for k in keywords)]
    if target != "date":
        # Daily increments are not wanted; prefer explicitly cumulative columns.
        candidates = [c for c in candidates
                      if not any(h in lowered[c] for h in _INCREMENT_HINTS)]
        preferred = [c for c in candidates
                     if any(h in lowered[c] for h in _CUMULATIVE_HINTS)]
        candidates = preferred or candidates
    return candidates[0] if candidates else None


class DataProcessor:
    """Loads the raw epidemic Excel table and converts it into compartment time series."""

    def __init__(self):
        self.raw_data = None
        self.source_path = None

    def load_raw_data(self, path):
        """Load the Excel file and extract the key fields.

        Returns True on success. On failure returns False and leaves ``raw_data`` as None.
        """
        self.raw_data = None
        path = Path(path)
        if not path.is_file():
            logger.error("Raw data file not found: %s", path)
            return False
        try:
            table = pd.read_excel(path, engine="openpyxl")
        except Exception as exc:  # any read failure is reported, not raised
            logger.error("Cannot read Excel file %s: %s", path, exc)
            return False

        mapping = {}
        for target, keywords in _COLUMN_KEYWORDS.items():
            column = _match_column(list(table.columns), keywords, target)
            if column is None:
                logger.error("No column found for field '%s' in %s", target, path)
                return False
            mapping[target] = column

        data = table[[mapping[name] for name in STANDARD_COLUMNS]].copy()
        data.columns = list(STANDARD_COLUMNS)
        data["date"] = pd.to_datetime(data["date"], errors="coerce")
        for column in STANDARD_COLUMNS[1:]:
            data[column] = pd.to_numeric(data[column], errors="coerce")

        before = len(data)
        data = data.dropna().drop_duplicates(subset="date", keep="last")
        data = data.sort_values("date").reset_index(drop=True)
        if len(data) < before:
            logger.warning("Dropped %d invalid or duplicate rows from raw data", before - len(data))
        if data.empty:
            logger.error("Raw data contains no usable rows")
            return False

        self.raw_data = data
        self.source_path = path
        logger.info("Loaded %d rows of raw data from %s", len(data), path)
        return True

    def compute_daily_states(self, population, incubation_days=10):
        """Convert cumulative counts into daily S, E, I and R values.

        I = cumulative confirmed - deaths - discharges (active cases)
        R = deaths + discharges (removed)
        E = cases expected to be confirmed within the incubation window (next ``incubation_days``)
        S = population - cumulative confirmed - E
        """
        if self.raw_data is None:
            raise ValueError("no raw data loaded; call load_raw_data() first")
        population = check_positive("population", population)
        lag = check_int("incubation_days", incubation_days, minimum=1)

        confirmed, fixed_c = repair_cumulative_series(self.raw_data["cumulative_confirmed"])
        deaths, fixed_d = repair_cumulative_series(self.raw_data["cumulative_deaths"])
        recovered, fixed_r = repair_cumulative_series(self.raw_data["cumulative_recovered"])
        if fixed_c + fixed_d + fixed_r:
            logger.warning("Repaired %d abnormal values in the case data", fixed_c + fixed_d + fixed_r)
        if confirmed[-1] > population:
            raise ValueError("cumulative confirmed cases exceed the population")

        new_cases = np.diff(confirmed, prepend=0.0)
        n = confirmed.size
        cumsum = np.concatenate(([0.0], np.cumsum(new_cases)))
        days = np.arange(n)
        ends = np.minimum(days + lag + 1, n)
        exposed = cumsum[ends] - cumsum[days + 1]

        infected = np.clip(confirmed - deaths - recovered, 0.0, None)
        removed = deaths + recovered
        susceptible = np.clip(population - confirmed - exposed, 0.0, None)

        return pd.DataFrame({
            "day": days,
            "date": self.raw_data["date"].dt.strftime("%Y-%m-%d").to_numpy(),
            "S": susceptible,
            "E": exposed,
            "I": infected,
            "R": removed,
        })

    def save_state_series(self, states, out_dir=DATA_OUT_DIR):
        """Write the S, I, R and E daily series as text files; returns a dict of paths."""
        out_dir = Path(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        paths = {}
        for file_name, column in _STATE_FILES:
            path = out_dir / file_name
            with path.open("w", encoding="utf-8") as handle:
                handle.write(f"# day\tvalue ({column}, daily)\n")
                for day, value in zip(states["day"], states[column]):
                    handle.write(f"{int(day)}\t{float(value):.4f}\n")
            paths[file_name] = path
        return paths
