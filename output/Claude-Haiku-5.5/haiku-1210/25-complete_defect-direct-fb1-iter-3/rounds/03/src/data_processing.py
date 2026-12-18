"""Loading, cleaning and compartment computation for Hubei COVID-19 data."""

import logging
import os

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

REQUIRED_FIELDS = ("date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")

# Keywords (lower-case) used to recognise the key columns when the standard
# names are not present in the raw table.
FIELD_KEYWORDS = {
    "date": ("date", "日期", "时间"),
    "cumulative_confirmed": ("confirm", "确诊"),
    "cumulative_deaths": ("death", "died", "死亡"),
    "cumulative_recovered": ("recover", "discharg", "cure", "出院", "治愈"),
}
# Columns with these words describe daily increments, not cumulative totals.
EXCLUDE_KEYWORDS = ("新增", "new", "daily", "每日", "increase")


def _find_column(columns, keywords):
    """Return the first column whose name contains one of the keywords."""
    for col in columns:
        name = str(col).strip().lower()
        if any(word in name for word in EXCLUDE_KEYWORDS):
            continue
        if any(word in name for word in keywords):
            return col
    return None


def _map_columns(columns):
    """Map standard field names to the actual column names of a raw table.

    Exact standard names take priority; keyword matching is the fallback.
    """
    column_list = list(columns)
    mapping = {}
    missing = []
    for field in REQUIRED_FIELDS:
        if field in column_list:
            mapping[field] = field
            continue
        found = _find_column(column_list, FIELD_KEYWORDS[field])
        if found is None:
            missing.append(field)
        else:
            mapping[field] = found
    if missing:
        raise KeyError(f"missing required fields: {missing}")
    return mapping


class DataProcessor:
    """Loads raw Excel data, cleans it and derives daily S, E, I, R values."""

    def __init__(self):
        self.raw_data = None
        self.cleaned_data = None
        self.compartments = None
        self.source_path = None

    def load_raw_data(self, path):
        """Load the Excel file. Returns False (raw_data stays None) on failure."""
        self.raw_data = None
        try:
            if not os.path.isfile(path):
                raise FileNotFoundError(f"file not found: {path}")
            frame = pd.read_excel(path, engine="openpyxl")
        except Exception as exc:  # any read/parse problem is reported, not raised
            logger.error("could not load raw data from %s: %s", path, exc)
            return False

        try:
            mapping = _map_columns(list(frame.columns))
        except KeyError as exc:
            logger.error("raw data %s: %s", path, exc)
            return False

        table = pd.DataFrame({
            "date": pd.to_datetime(frame[mapping["date"]], errors="coerce"),
            "cumulative_confirmed": pd.to_numeric(frame[mapping["cumulative_confirmed"]], errors="coerce"),
            "cumulative_deaths": pd.to_numeric(frame[mapping["cumulative_deaths"]], errors="coerce"),
            "cumulative_recovered": pd.to_numeric(frame[mapping["cumulative_recovered"]], errors="coerce"),
        })
        # Drop only rows that carry no information at all.
        numeric_cols = list(REQUIRED_FIELDS[1:])
        empty = table["date"].isna() & table[numeric_cols].isna().all(axis=1)
        table = table[~empty]
        if table.empty:
            logger.error("raw data %s contains no valid rows", path)
            return False
        table = table.sort_values("date", na_position="last").reset_index(drop=True)

        self.raw_data = table
        self.source_path = path
        logger.info("loaded %d raw rows from %s", len(table), path)
        return True

    def clean_data(self):
        """Clean the raw table: remove duplicate dates, fix missing and negative
        values, and enforce non-decreasing cumulative counts."""
        if self.raw_data is None:
            raise ValueError("no raw data loaded")
        df = self.raw_data.copy()
        if df["date"].notna().any():
            df = df[df["date"].notna()].drop_duplicates(subset="date", keep="last").copy()
        for col in REQUIRED_FIELDS[1:]:
            series = df[col].astype(float)
            # Negative values are abnormal for cumulative counts.
            series = series.mask(series < 0)
            series = series.interpolate(limit_direction="both").fillna(0.0)
            df[col] = np.maximum.accumulate(series.to_numpy(dtype=float))
        self.cleaned_data = df.reset_index(drop=True)
        return self.cleaned_data

    def compute_compartments(self, population, incubation_days=5):
        """Compute daily S, E, I, R counts.

        R = cumulative deaths + cumulative recovered.
        I = cumulative confirmed - R (active infected).
        E = confirmations within the next incubation_days (exposed cases not yet confirmed),
            capped so that all compartments remain non-negative.
        S = N - E - I - R.
        """
        if self.raw_data is None:
            raise ValueError("no raw data loaded")
        if population <= 0:
            raise ValueError("population must be positive")
        if self.cleaned_data is None:
            self.clean_data()
        df = self.cleaned_data

        confirmed = df["cumulative_confirmed"].to_numpy(dtype=float)
        n = confirmed.size
        removed = df["cumulative_deaths"].to_numpy(dtype=float) + \
            df["cumulative_recovered"].to_numpy(dtype=float)
        removed = np.minimum(removed, confirmed)
        infected = confirmed - removed

        if np.any(population - infected - removed < 0):
            raise ValueError("cumulative cases exceed the population")

        lead = np.minimum(np.arange(n) + int(incubation_days), n - 1)
        exposed = np.maximum(confirmed[lead] - confirmed, 0.0)
        exposed = np.minimum(exposed, population - infected - removed)
        susceptible = population - exposed - infected - removed

        self.compartments = pd.DataFrame({
            "date": df["date"].to_numpy(),
            "S": susceptible,
            "E": exposed,
            "I": infected,
            "R": removed,
        })
        return self.compartments

    def save_compartment_files(self, output_dir, compartments=None):
        """Write s.txt, i.txt, r.txt and e.txt (date and value, tab separated)."""
        comps = compartments if compartments is not None else self.compartments
        if comps is None:
            raise ValueError("no compartments computed")
        try:
            os.makedirs(output_dir, exist_ok=True)
        except OSError as exc:
            raise OSError(f"cannot create {output_dir}: {exc}") from exc

        paths = {}
        for name, filename in (("S", "s.txt"), ("I", "i.txt"), ("R", "r.txt"), ("E", "e.txt")):
            path = os.path.join(output_dir, filename)
            try:
                with open(path, "w", encoding="utf-8") as handle:
                    handle.write(f"date\t{name}\n")
                    for date, value in zip(comps["date"], comps[name]):
                        handle.write(f"{pd.Timestamp(date):%Y-%m-%d}\t{float(value):.4f}\n")
            except OSError as exc:
                raise OSError(f"cannot write {path}: {exc}") from exc
            paths[name] = path
        return paths
