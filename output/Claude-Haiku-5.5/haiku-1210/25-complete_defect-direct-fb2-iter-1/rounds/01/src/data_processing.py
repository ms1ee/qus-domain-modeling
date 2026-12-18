"""Loading, cleaning and preprocessing of Hubei Province COVID-19 data."""

import logging
import os

import numpy as np
import pandas as pd

from config import HUBEI_POPULATION, PROCESSED_DIR
from validation import check_positive

logger = logging.getLogger(__name__)

STANDARD_COLUMNS = ("date", "cumulative_confirmed", "cumulative_deaths",
                    "cumulative_recovered")
NUMERIC_COLUMNS = ("cumulative_confirmed", "cumulative_deaths",
                   "cumulative_recovered")

# Keywords (English or Chinese, lower case) used to identify fields.
_KEYWORDS = {
    "date": ("date", "日期", "时间"),
    "cumulative_confirmed": ("confirm", "确诊", "确证"),
    "cumulative_deaths": ("death", "died", "死亡"),
    "cumulative_recovered": ("recover", "discharg", "cure", "治愈", "出院"),
}
# Columns that hold daily increments rather than cumulative totals.
_EXCLUDE = ("新增", "new", "daily", "increase")


class DataProcessor:
    """Load raw epidemic data and derive daily S, E, I, R series."""

    def __init__(self):
        self.raw_data = None
        self.issues = []

    def load_raw_data(self, path):
        """Load and clean the Excel file.

        Args:
            path: Path to the Excel workbook.

        Returns:
            bool: True on success. False (with ``raw_data`` left as None) if
            the file cannot be read or the key fields cannot be found.
        """
        self.raw_data = None
        self.issues = []
        if path is None or not os.path.isfile(str(path)):
            logger.error("raw data file not found: %s", path)
            return False
        try:
            frame = pd.read_excel(path, engine="openpyxl")
        except Exception as exc:  # pandas/openpyxl raise several exception types
            logger.error("cannot read Excel file %s: %s", path, exc)
            return False
        if frame.empty:
            logger.error("raw data file %s contains no rows", path)
            return False

        mapping = self._map_columns(frame)
        missing = [name for name in STANDARD_COLUMNS if name not in mapping]
        if missing:
            logger.error("required fields not found in %s: %s", path, missing)
            return False

        table = frame[[mapping[name] for name in STANDARD_COLUMNS]].copy()
        table.columns = list(STANDARD_COLUMNS)
        table = self._clean(table)
        if table.empty:
            logger.error("no valid rows remain after cleaning %s", path)
            return False
        self.raw_data = table
        for issue in self.issues:
            logger.warning("data issue: %s", issue)
        return True

    def _map_columns(self, frame):
        """Map standard field names to the columns of the raw table."""
        mapping = {}
        used = set()
        for standard, keywords in _KEYWORDS.items():
            for column in frame.columns:
                if column in used:
                    continue
                label = str(column).strip().lower()
                if any(bad in label for bad in _EXCLUDE):
                    continue
                if any(key in label for key in keywords):
                    mapping[standard] = column
                    used.add(column)
                    break
        if "date" not in mapping:
            for column in frame.columns:
                if column not in used and pd.api.types.is_datetime64_any_dtype(frame[column]):
                    mapping["date"] = column
                    used.add(column)
                    break
        return mapping

    def _clean(self, table):
        """Handle invalid dates, missing and negative values, and monotonicity."""
        table = table.copy()
        table["date"] = pd.to_datetime(table["date"], errors="coerce")
        bad_dates = int(table["date"].isna().sum())
        if bad_dates:
            self.issues.append(f"dropped {bad_dates} rows with invalid dates")
        table = table.loc[table["date"].notna()].copy()

        for column in NUMERIC_COLUMNS:
            values = pd.to_numeric(table[column], errors="coerce").astype(float)
            n_missing = int(values.isna().sum())
            if n_missing:
                self.issues.append(f"{column}: {n_missing} missing values interpolated")
            n_negative = int((values < 0).sum())
            if n_negative:
                self.issues.append(f"{column}: {n_negative} negative values replaced")
            values[values < 0] = np.nan
            values = values.interpolate(limit_direction="both").fillna(0.0)
            table[column] = values.to_numpy(dtype=float)

        table = (table.drop_duplicates(subset="date", keep="last")
                      .sort_values("date")
                      .reset_index(drop=True))
        for column in NUMERIC_COLUMNS:
            raw = table[column].to_numpy(dtype=float)
            fixed = np.maximum.accumulate(raw)
            if np.any(fixed != raw):
                self.issues.append(f"{column}: non-monotone cumulative values corrected")
            table[column] = fixed
        return table

    def compute_states(self, population=HUBEI_POPULATION, latent_days=5.0):
        """Derive daily S, E, I, R values.

        Definitions (cumulative confirmed C, deaths D, recovered Rc):
            R = D + Rc                       (removed)
            E = min(daily new cases * latent_days, C - R)   (estimated)
            I = C - R - E
            S = N - E - I - R = N - C

        Args:
            population: Total population N.
            latent_days: Mean latent period used to estimate E.

        Returns:
            pandas.DataFrame with columns date, new_confirmed, S, E, I, R.
        """
        if self.raw_data is None:
            raise ValueError("no raw data loaded; call load_raw_data first")
        n_pop = check_positive("population", population)
        latent = check_positive("latent_days", latent_days)
        data = self.raw_data
        confirmed = data["cumulative_confirmed"].to_numpy(dtype=float)
        deaths = data["cumulative_deaths"].to_numpy(dtype=float)
        recovered = data["cumulative_recovered"].to_numpy(dtype=float)

        new_cases = np.maximum(np.diff(confirmed, prepend=confirmed[0]), 0.0)
        removed = deaths + recovered
        active_total = np.maximum(confirmed - removed, 0.0)
        exposed = np.minimum(new_cases * latent, active_total)
        infectious = active_total - exposed
        susceptible = n_pop - exposed - infectious - removed
        if np.any(susceptible < 0):
            self.issues.append("susceptible count negative; clipped to zero")
            susceptible = np.maximum(susceptible, 0.0)

        return pd.DataFrame({
            "date": data["date"].to_numpy(),
            "new_confirmed": new_cases,
            "S": susceptible,
            "E": exposed,
            "I": infectious,
            "R": removed,
        })

    @staticmethod
    def check_states(states, population):
        """Return a list of consistency problems found in the derived states."""
        problems = []
        for name in ("S", "E", "I", "R"):
            values = states[name].to_numpy(dtype=float)
            if not np.all(np.isfinite(values)):
                problems.append(f"{name} contains non-finite values")
            if np.any(values < -1e-9):
                problems.append(f"{name} contains negative values")
        total = states[["S", "E", "I", "R"]].sum(axis=1).to_numpy(dtype=float)
        if np.any(np.abs(total - population) > 1e-6 * population):
            problems.append("S+E+I+R deviates from the population")
        return problems

    def save_processed(self, states, out_dir=PROCESSED_DIR):
        """Write one-column text files s.txt, e.txt, i.txt, r.txt.

        Returns:
            dict: Mapping from state name to written file path.
        """
        os.makedirs(out_dir, exist_ok=True)
        start = pd.Timestamp(states["date"].iloc[0])
        end = pd.Timestamp(states["date"].iloc[-1])
        paths = {}
        for name in ("S", "E", "I", "R"):
            path = os.path.join(out_dir, f"{name.lower()}.txt")
            header = (f"Daily {name} values, Hubei Province, "
                      f"{start:%Y-%m-%d} to {end:%Y-%m-%d}, {len(states)} rows")
            np.savetxt(path, states[name].to_numpy(dtype=float), fmt="%.6f",
                       header=header, comments="# ")
            paths[name] = path
        return paths
