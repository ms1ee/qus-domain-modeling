"""Loading, column-name matching, cleaning and S/E/I/R preprocessing of epidemic data."""

import logging
import os
import re

import numpy as np
import pandas as pd

from utils import save_csv, save_series_txt

logger = logging.getLogger(__name__)

KEY_FIELDS = ("date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
NUMERIC_FIELDS = KEY_FIELDS[1:]
REQUIRED_FIELDS = ("date", "cumulative_confirmed")
MIN_MAPPING_ACCURACY = 0.9
NEGATIVE_HINTS = ("new", "daily", "increase", "新增", "每日", "当日")

# Known header variants (Chinese, English, underscores, spaces, mixed case)
FIELD_ALIASES = {
    "date": ["date", "日期", "report date", "report_date", "reportdate", "datetime", "time"],
    "cumulative_confirmed": [
        "cumulative confirmed", "cumulative_confirmed", "confirmed cumulative",
        "total confirmed", "total_confirmed", "confirmed", "累计确诊", "累计确诊病例",
        "确诊累计", "累计病例",
    ],
    "cumulative_deaths": [
        "cumulative deaths", "cumulative_deaths", "total deaths", "total_deaths",
        "deaths", "death", "累计死亡", "累计死亡病例", "死亡累计",
    ],
    "cumulative_recovered": [
        "cumulative recovered", "cumulative_recovered", "cumulative discharged",
        "cumulative_discharged", "recovered", "discharged", "discharges", "累计治愈",
        "累计出院", "出院", "治愈", "累计治愈出院",
    ],
}


def normalize_column_name(name):
    """Lower-case a column name and remove spaces, underscores and punctuation."""
    text = str(name).strip().lower()
    return re.sub(r"[\s_\-\./\\()（）\[\]:：]+", "", text)


def match_columns(columns):
    """Match table columns to the canonical key fields.

    Pass 1 accepts normalised exact alias matches; pass 2 accepts partial
    matches for long aliases unless the column is marked as a daily/new value.
    Returns (mapping, accuracy, log_lines).
    """
    mapping = {field: None for field in KEY_FIELDS}
    log_lines = []
    used = set()
    for field in KEY_FIELDS:
        aliases = [normalize_column_name(a) for a in FIELD_ALIASES[field]]
        found, how = None, ""
        for col in columns:
            if col in used:
                continue
            if normalize_column_name(col) in aliases:
                found, how = col, "exact alias match"
                break
        if found is None:
            for col in columns:
                if col in used:
                    continue
                norm = normalize_column_name(col)
                if (any(len(a) >= 6 and a in norm for a in aliases)
                        and not any(h in norm for h in NEGATIVE_HINTS)):
                    found, how = col, "partial match"
                    break
        if found is not None:
            used.add(found)
            mapping[field] = found
            log_lines.append(f"MATCH   {field:<22} <- '{found}' ({how})")
        else:
            log_lines.append(f"NOMATCH {field:<22} <- no column found")
    accuracy = sum(v is not None for v in mapping.values()) / len(KEY_FIELDS)
    log_lines.append(f"Mapping accuracy: {accuracy:.0%} ({sum(v is not None for v in mapping.values())}"
                     f"/{len(KEY_FIELDS)} fields)")
    return mapping, accuracy, log_lines


class DataProcessor:
    """Loads epidemic data and derives daily S, E, I, R series."""

    def __init__(self):
        self.raw_data = None
        self.column_mapping = {}
        self.mapping_accuracy = 0.0
        self.mapping_log = []
        self.compartments = None

    def load_raw_data(self, path):
        """Load an Excel/CSV file; returns True on success, False otherwise."""
        try:
            if str(path).lower().endswith(".csv"):
                df = pd.read_csv(path)
            else:
                df = pd.read_excel(path, engine="openpyxl")
        except Exception as exc:  # file missing, corrupt, wrong format, ...
            logger.error("Cannot load data file %s: %s", path, exc)
            self.raw_data = None
            return False
        if df is None or df.empty:
            logger.error("Data file %s is empty", path)
            self.raw_data = None
            return False

        mapping, accuracy, log_lines = match_columns(list(df.columns))
        self.column_mapping = mapping
        self.mapping_accuracy = accuracy
        self.mapping_log = log_lines
        for line in log_lines:
            logger.info(line)
        if accuracy < MIN_MAPPING_ACCURACY:
            logger.warning("Column mapping accuracy %.0f%% is below the %.0f%% target",
                           accuracy * 100, MIN_MAPPING_ACCURACY * 100)
        missing_required = [f for f in REQUIRED_FIELDS if mapping[f] is None]
        if missing_required:
            logger.error("Required fields not found: %s", missing_required)
            self.raw_data = None
            return False

        rename = {col: field for field, col in mapping.items() if col is not None}
        df = df.rename(columns=rename)
        try:
            self.raw_data = self._clean(df)
        except Exception as exc:
            logger.error("Data cleaning failed: %s", exc)
            self.raw_data = None
            return False
        return True

    def _clean(self, df):
        """Integrity checks: drop empty rows, parse dates, fix negatives and gaps."""
        df = df.dropna(how="all").copy()
        df["date"] = pd.to_datetime(df["date"], errors="coerce")
        bad_dates = int(df["date"].isna().sum())
        if bad_dates:
            logger.warning("Dropping %d rows with unparseable dates", bad_dates)
            df = df.dropna(subset=["date"])
        df = df.sort_values("date").drop_duplicates("date").reset_index(drop=True)
        for field in NUMERIC_FIELDS:
            if field not in df.columns:
                logger.warning("Column for %s missing; assuming zeros", field)
                df[field] = 0.0
            values = pd.to_numeric(df[field], errors="coerce")
            invalid = values.isna() | (values < 0)
            if invalid.any():
                logger.warning("%s: %d missing/negative values repaired by interpolation",
                               field, int(invalid.sum()))
            values = values.mask(invalid).interpolate(limit_direction="both").fillna(0.0)
            # cumulative counts must be non-decreasing
            df[field] = np.maximum.accumulate(values.to_numpy(dtype=float))
        return df

    def save_raw_csv(self, path):
        """Store the cleaned raw table as CSV."""
        if self.raw_data is None:
            raise RuntimeError("No data loaded")
        return save_csv(path, list(self.raw_data.columns), self.raw_data.values.tolist())

    def compute_compartments(self, population, latent_days=5):
        """Derive daily S, E, I, R arrays from cumulative counts.

        R: cumulative deaths + recovered. Active cases = confirmed - R.
        E: approximated as new cases over the last `latent_days` days (capped
           by active cases); I is the remaining active cases; S = N - E - I - R.
        """
        if self.raw_data is None:
            raise RuntimeError("No data loaded; call load_raw_data() first")
        if population <= 0 or latent_days < 1:
            raise ValueError("population must be positive and latent_days >= 1")
        confirmed = self.raw_data["cumulative_confirmed"].to_numpy(dtype=float)
        removed = self.raw_data["cumulative_deaths"].to_numpy(dtype=float) \
            + self.raw_data["cumulative_recovered"].to_numpy(dtype=float)
        removed = np.minimum(removed, confirmed)
        active = np.clip(confirmed - removed, 0.0, None)
        new_cases = np.clip(np.diff(confirmed, prepend=confirmed[0]), 0.0, None)
        n = confirmed.size
        exposed = np.array([new_cases[max(0, t - latent_days + 1):t + 1].sum()
                            for t in range(n)])
        exposed = np.minimum(exposed, active)
        infectious = active - exposed
        susceptible = population - exposed - infectious - removed
        if np.any(susceptible < 0):
            raise ValueError("population is too small for the observed case counts")
        self.compartments = {
            "S": susceptible, "E": exposed, "I": infectious, "R": removed,
            "dates": self.raw_data["date"].dt.strftime("%Y-%m-%d").tolist(),
        }
        return self.compartments

    def save_compartments(self, out_dir):
        """Write s.txt, i.txt, r.txt and e.txt (one value per line) to out_dir."""
        if self.compartments is None:
            raise RuntimeError("Compartments not computed")
        paths = {}
        for key, filename in (("S", "s.txt"), ("I", "i.txt"), ("R", "r.txt"), ("E", "e.txt")):
            path = os.path.join(out_dir, filename)
            save_series_txt(path, np.rint(self.compartments[key]))
            paths[key] = path
        return paths
