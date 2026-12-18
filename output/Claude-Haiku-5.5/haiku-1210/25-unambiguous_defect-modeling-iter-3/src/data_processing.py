"""Loading, column matching, preprocessing and export of Hubei COVID-19 data."""

import datetime
import logging
import os
import re
import shutil

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

REQUIRED_FIELDS = ("date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
FIELD_ALIASES = {
    "date": ("date", "日期", "time", "report date", "datetime"),
    "cumulative_confirmed": ("cumulative confirmed", "total confirmed", "confirmed cumulative",
                             "累计确诊", "累计确诊病例", "ljqz", "确诊", "confirmed"),
    "cumulative_deaths": ("cumulative deaths", "total deaths", "deaths", "death",
                          "累计死亡", "死亡", "ljsw"),
    "cumulative_recovered": ("cumulative recovered", "recovered", "discharged", "discharges",
                             "cured", "累计治愈", "累计出院", "治愈", "出院", "ljcy"),
}
# Columns whose names contain these markers are daily increments, never cumulative totals.
DAILY_MARKERS = ("new", "daily", "increase", "新增", "每日", "当日")


def _normalize_name(name):
    """Lower-case a column name and strip separators for tolerant comparison."""
    return re.sub(r"[\s_\-\.\(\)（）]+", "", str(name)).lower()


def backup_raw_file(path, backup_dir):
    """Copy the raw data file into a timestamped backup folder.

    Returns the backup path, or None when the copy fails.
    """
    try:
        os.makedirs(backup_dir, exist_ok=True)
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        base, ext = os.path.splitext(os.path.basename(path))
        target = os.path.join(backup_dir, f"{base}_{stamp}{ext}")
        shutil.copy2(path, target)
        return target
    except OSError as exc:
        logger.warning("Backup of %s failed: %s", path, exc)
        return None


class DataProcessor:
    """Reads the epidemic Excel file and derives daily S, E, I, R compartments."""

    def __init__(self):
        self.raw_data = None          # standardised DataFrame (see REQUIRED_FIELDS)
        self.full_data = None         # the table exactly as read from Excel
        self.source_path = None
        self.row_count = 0
        self.column_count = 0
        self.column_mapping = {}
        self.match_log = []

    def _log(self, message):
        """Record a column-matching message both locally and in the logger."""
        self.match_log.append(message)
        logger.info("column matching: %s", message)

    def match_columns(self, columns):
        """Map standard field names onto the actual column names of the file.

        Exact (normalised) matches are preferred; otherwise a partial match is
        accepted, but daily-increment columns are never used for cumulative fields.
        """
        normalized = {col: _normalize_name(col) for col in columns}
        daily_cols = {c for c, n in normalized.items() if any(m in n for m in DAILY_MARKERS)}
        mapping = {}
        for field in REQUIRED_FIELDS:
            aliases = sorted({_normalize_name(a) for a in FIELD_ALIASES[field]},
                             key=len, reverse=True)
            chosen, how = None, ""
            for alias in aliases:
                hits = [c for c, n in normalized.items()
                        if n == alias and c not in mapping.values()]
                if hits:
                    chosen, how = hits[0], f"exact match on alias '{alias}'"
                    break
            if chosen is None:
                for alias in aliases:
                    hits = [c for c, n in normalized.items()
                            if alias in n and c not in mapping.values() and c not in daily_cols]
                    if hits:
                        chosen, how = hits[0], f"partial match on alias '{alias}'"
                        break
            if chosen is None:
                self._log(f"{field}: no matching column found")
            else:
                mapping[field] = chosen
                self._log(f"{field}: matched column '{chosen}' ({how})")
        self.column_mapping = mapping
        return mapping

    def load_raw_data(self, path):
        """Load the Excel file and standardise the key fields.

        Returns True on success. On failure returns False and leaves raw_data as None.
        """
        self.raw_data = None
        self.full_data = None
        self.match_log = []
        try:
            if not path or not os.path.isfile(path):
                raise FileNotFoundError(f"file not found: {path}")
            df = pd.read_excel(path, engine="openpyxl")
        except Exception as exc:  # any load failure is reported, never raised
            logger.error("Cannot load raw data from %s: %s", path, exc)
            return False
        self.source_path = path
        self.row_count, self.column_count = df.shape
        if df.empty:
            logger.error("Raw data file %s contains no rows", path)
            return False
        mapping = self.match_columns(list(df.columns))
        missing = [f for f in REQUIRED_FIELDS if f not in mapping]
        if missing:
            logger.error("Required fields missing from %s: %s", path, ", ".join(missing))
            return False
        data = pd.DataFrame({f: df[mapping[f]].to_numpy() for f in REQUIRED_FIELDS})
        data["date"] = pd.to_datetime(data["date"], errors="coerce")
        for field in REQUIRED_FIELDS[1:]:
            data[field] = pd.to_numeric(data[field], errors="coerce")
        bad_rows = int(data.isna().any(axis=1).sum())
        if bad_rows:
            logger.warning("Dropping %d rows with missing or invalid values", bad_rows)
        data = data.dropna().sort_values("date").reset_index(drop=True)
        if data.empty:
            logger.error("No valid rows remain after cleaning %s", path)
            return False
        for field in REQUIRED_FIELDS[1:]:
            data[field] = data[field].round().astype(np.int64)
        self.full_data = df
        self.column_mapping = mapping
        self.raw_data = data
        return True

    def compute_compartments(self, population, incubation_window=5):
        """Derive daily S, E, I, R counts from the cumulative series.

        R: cumulative deaths plus cumulative recoveries (removed).
        I: active cases = cumulative confirmed minus removed.
        E: cases confirmed within the next `incubation_window` days (incubating pool).
        S: population minus the other three compartments.
        """
        if self.raw_data is None:
            raise ValueError("no raw data loaded; call load_raw_data first")
        if population <= 0:
            raise ValueError("population must be positive")
        if incubation_window < 1:
            raise ValueError("incubation_window must be at least 1 day")
        df = self.raw_data
        confirmed = np.maximum.accumulate(df["cumulative_confirmed"].to_numpy(dtype=float))
        removed_raw = (df["cumulative_deaths"].to_numpy(dtype=float)
                       + df["cumulative_recovered"].to_numpy(dtype=float))
        removed = np.maximum.accumulate(removed_raw)
        new_cases = np.clip(np.diff(confirmed, prepend=confirmed[0]), 0.0, None)
        n = len(confirmed)
        exposed = np.zeros(n)
        for t in range(n):
            exposed[t] = new_cases[t + 1: t + 1 + incubation_window].sum()
        recovered = np.minimum(removed, population)
        infectious = np.clip(confirmed - removed, 0.0, None)
        infectious = np.minimum(infectious, population - recovered)
        exposed = np.clip(np.minimum(exposed, population - recovered - infectious), 0.0, None)
        susceptible = np.clip(population - exposed - infectious - recovered, 0.0, None)
        return pd.DataFrame({
            "day": np.arange(n),
            "date": df["date"].to_numpy(),
            "S": susceptible,
            "E": exposed,
            "I": infectious,
            "R": recovered,
        })

    def save_compartments(self, compartments, output_dir):
        """Write s.txt, e.txt, i.txt and r.txt (one value per day). Returns the paths."""
        os.makedirs(output_dir, exist_ok=True)
        paths = {}
        for key in ("S", "E", "I", "R"):
            path = os.path.join(output_dir, f"{key.lower()}.txt")
            np.savetxt(path, compartments[key].to_numpy(dtype=float), fmt="%.4f",
                       header=f"Daily {key} compartment, Hubei Province (day 0 first)")
            paths[key] = path
        return paths
