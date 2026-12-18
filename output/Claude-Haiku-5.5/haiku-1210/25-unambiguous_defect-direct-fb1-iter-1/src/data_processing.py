"""Load, clean and standardise Hubei COVID-19 data."""

import difflib
import logging
import os
import re

import numpy as np
import pandas as pd

from app_config import HUBEI_POPULATION, LATENT_WINDOW_DAYS, PROCESSED_DIR

logger = logging.getLogger(__name__)

TARGET_COLUMNS = ("date", "cumulative_confirmed", "cumulative_deaths",
                  "cumulative_recovered")
REQUIRED_COLUMNS = ("date", "cumulative_confirmed")
FUZZY_CUTOFF = 0.85

# Accepted column-name variants (matched after normalisation: lower case,
# without spaces, underscores, dashes, dots and brackets).
FIELD_ALIASES = {
    "date": ["date", "日期", "time", "datetime", "report_date", "day"],
    "cumulative_confirmed": ["cumulative_confirmed", "cumulative_confirmed_cases",
                             "confirmed", "total_confirmed", "累计确诊",
                             "累计确诊病例", "ConfirmedCases", "cum_confirmed"],
    "cumulative_deaths": ["cumulative_deaths", "deaths", "death", "total_deaths",
                          "累计死亡", "累计死亡病例", "cum_deaths"],
    "cumulative_recovered": ["cumulative_recovered", "recovered", "discharged",
                             "cured", "累计出院", "累计治愈", "cum_recovered"],
}


def _normalize(name):
    """Normalise a column name for matching."""
    return re.sub(r"[\s_\-\.\(\)]+", "", str(name)).lower()


class DataProcessor:
    """Reads the Excel case table and derives daily S, E, I, R series."""

    def __init__(self):
        # Full loaded table: every original column is kept; the matched key
        # fields are renamed to the standard names in TARGET_COLUMNS.
        self.raw_data = None          # pandas.DataFrame | None
        self.column_mapping = {}      # target field -> source column name
        self.clean_data = None        # cleaned key-field table used for analysis
        self.series = None            # daily S, E, I, R table

    def load_raw_data(self, path):
        """Load the Excel file. Returns False (raw_data stays None) on failure."""
        self.raw_data = None
        self.column_mapping = {}
        if not path or not os.path.isfile(path):
            logger.error("Raw data file not found: %s", path)
            return False
        try:
            table = pd.read_excel(path, engine="openpyxl")
        except Exception as exc:  # any read failure must not crash the program
            logger.error("Could not read %s: %s", path, exc)
            return False
        if table is None or table.empty:
            logger.error("Raw data file %s contains no rows", path)
            return False
        logger.info("Loaded %d rows x %d columns from %s", table.shape[0],
                    table.shape[1], path)

        mapping = self.match_columns(list(table.columns))
        missing = [col for col in REQUIRED_COLUMNS if col not in mapping]
        if missing:
            logger.error("Required field(s) not found: %s", ", ".join(missing))
            return False

        frame = table.copy()
        # Rename matched key fields to the standard names, keep all other columns.
        frame = frame.rename(columns={src: tgt for tgt, src in mapping.items()})
        for target in TARGET_COLUMNS:
            if target not in mapping:
                logger.warning("Field %r not found; it will be filled with zeros", target)
                frame[target] = 0.0
        frame["date"] = pd.to_datetime(frame["date"], errors="coerce")
        for col in TARGET_COLUMNS[1:]:
            frame[col] = pd.to_numeric(frame[col], errors="coerce")

        self.raw_data = frame
        self.column_mapping = mapping
        return True

    def match_columns(self, columns):
        """Map standard field names to source column names, logging each decision."""
        normalized = {}
        for col in columns:
            normalized.setdefault(_normalize(col), col)
        mapping = {}
        used = set()
        for target, aliases in FIELD_ALIASES.items():
            match_key, method = None, None
            for alias in aliases:
                key = _normalize(alias)
                if key in normalized and normalized[key] not in used:
                    match_key, method = key, "exact"
                    break
            if match_key is None:
                candidates = [k for k in normalized if normalized[k] not in used]
                for alias in aliases:
                    close = difflib.get_close_matches(
                        _normalize(alias), candidates, n=1, cutoff=FUZZY_CUTOFF)
                    if close:
                        match_key, method = close[0], "fuzzy"
                        break
            if match_key is None:
                logger.warning("No source column matched field %r", target)
                continue
            column = normalized[match_key]
            used.add(column)
            mapping[target] = column
            logger.info("Matched field %r to column %r (%s match)", target, column, method)
        return mapping

    def clean_table(self, frame):
        """Parse types, drop unusable rows and enforce cumulative-count consistency."""
        df = frame[list(TARGET_COLUMNS)].copy()
        df["date"] = pd.to_datetime(df["date"], errors="coerce")
        for col in TARGET_COLUMNS[1:]:
            df[col] = pd.to_numeric(df[col], errors="coerce")

        before = len(df)
        df = df.dropna(subset=["date", "cumulative_confirmed"])
        if len(df) < before:
            logger.warning("Dropped %d rows with invalid date or confirmed count",
                           before - len(df))
        if df.empty:
            logger.error("No usable rows remain after cleaning")
            return None

        df = df.sort_values("date").drop_duplicates("date", keep="last")
        df = df.reset_index(drop=True)

        for col in TARGET_COLUMNS[2:]:
            n_missing = int(df[col].isna().sum())
            if n_missing:
                logger.warning("%d missing values in %s; forward-filled / set to 0",
                               n_missing, col)
            df[col] = df[col].ffill().fillna(0.0)

        for col in TARGET_COLUMNS[1:]:
            n_neg = int((df[col] < 0).sum())
            if n_neg:
                logger.warning("%d negative values in %s clipped to 0", n_neg, col)
            df[col] = df[col].clip(lower=0.0)
            fixed = df[col].cummax()
            n_fix = int((fixed != df[col]).sum())
            if n_fix:
                logger.warning("%d non-monotone values in cumulative %s corrected",
                               n_fix, col)
            df[col] = fixed
        return df

    def compute_compartments(self, population=HUBEI_POPULATION,
                             latent_days=LATENT_WINDOW_DAYS):
        """Compute daily S, E, I, R from the cleaned table.

        I = cumulative confirmed - deaths - recovered (active cases)
        R = cumulative deaths + recovered
        E = new confirmed cases expected in the next `latent_days` days (approximation)
        S = N - cumulative confirmed - E   (so that S + E + I + R = N)
        """
        if self.raw_data is None:
            raise RuntimeError("no data loaded; call load_raw_data() first")
        df = self.clean_table(self.raw_data)
        if df is None:
            raise RuntimeError("no usable rows after cleaning")
        self.clean_data = df
        total = float(population)
        conf = df["cumulative_confirmed"].to_numpy(dtype=float)
        removed = (df["cumulative_deaths"] + df["cumulative_recovered"]).to_numpy(dtype=float)
        new = np.diff(conf, prepend=conf[0])
        new = np.clip(new, 0.0, None)

        exposed = np.zeros_like(conf)
        for k in range(1, int(latent_days) + 1):
            exposed += np.concatenate([new[k:], np.zeros(k)])

        infected = np.clip(conf - removed, 0.0, None)
        susceptible = np.clip(total - conf - exposed, 0.0, None)
        self.series = pd.DataFrame({
            "date": df["date"].to_numpy(),
            "S": susceptible,
            "E": exposed,
            "I": infected,
            "R": removed,
            "new_confirmed": new,
        })
        return self.series

    def time_series(self):
        """Return the daily series as a dict of numpy arrays (t, S, E, I, R)."""
        if self.series is None:
            raise RuntimeError("compartments not computed yet")
        return {
            "t": np.arange(len(self.series), dtype=float),
            "S": self.series["S"].to_numpy(dtype=float),
            "E": self.series["E"].to_numpy(dtype=float),
            "I": self.series["I"].to_numpy(dtype=float),
            "R": self.series["R"].to_numpy(dtype=float),
        }

    def write_standard_series(self, output_dir=PROCESSED_DIR):
        """Write s.txt, i.txt, r.txt and e.txt (date and value per line)."""
        if self.series is None:
            raise RuntimeError("compartments not computed yet")
        os.makedirs(output_dir, exist_ok=True)
        paths = {}
        for col, filename in (("S", "s.txt"), ("I", "i.txt"),
                              ("R", "r.txt"), ("E", "e.txt")):
            path = os.path.join(output_dir, filename)
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("date\tvalue\n")
                for date, value in zip(self.series["date"], self.series[col]):
                    handle.write(f"{pd.Timestamp(date).strftime('%Y-%m-%d')}\t{value:.4f}\n")
            paths[col] = path
        logger.info("Wrote standardised series to %s", output_dir)
        return paths
