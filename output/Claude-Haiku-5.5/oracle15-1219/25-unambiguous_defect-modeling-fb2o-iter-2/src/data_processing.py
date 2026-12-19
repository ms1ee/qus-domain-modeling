"""Hubei Province COVID-19 data processing.

Loads the Excel file, matches column names (with logging of every decision), converts
cumulative counts into daily S, E, I, R values and writes the processed text files.
"""

import logging
import re
from pathlib import Path

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

REQUIRED_FIELDS = ("date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
MANDATORY_FIELDS = ("date", "cumulative_confirmed")

COLUMN_ALIASES = {
    "date": ["date", "report_date", "day", "time", "日期"],
    "cumulative_confirmed": ["cumulative_confirmed", "cum_confirmed", "confirmed_cumulative",
                             "total_confirmed", "confirmed", "累计确诊", "确诊"],
    "cumulative_deaths": ["cumulative_deaths", "cum_deaths", "total_deaths", "deaths", "death",
                          "累计死亡", "死亡"],
    "cumulative_recovered": ["cumulative_recovered", "cum_recovered", "total_recovered",
                             "recovered", "discharges", "discharge", "cured", "累计出院",
                             "出院", "治愈"],
}
# Columns describing daily increments are not cumulative counts and are never matched.
EXCLUDED_TOKENS = ("new", "daily", "新增", "increase")


def normalize_column_name(name):
    """Lower-case a column name and replace whitespace, dashes and dots with underscores."""
    return re.sub(r"[\s\-.]+", "_", str(name).strip().lower())


class DataProcessor:
    """Loads and preprocesses the epidemic data set.

    Attributes:
        raw_data: pandas.DataFrame with columns date, cumulative_confirmed,
            cumulative_deaths, cumulative_recovered (None until loaded).
        match_log: list of messages describing the column matching decisions.
        daily_states: DataFrame with columns date, S, E, I, R (after compute_daily_states).
    """

    def __init__(self, population=58500000, latent_days=5):
        if population <= 0:
            raise ValueError("population must be positive")
        if latent_days < 0:
            raise ValueError("latent_days must be non-negative")
        self.population = float(population)
        self.latent_days = int(latent_days)
        self.raw_data = None
        self.match_log = []
        self.daily_states = None

    def match_columns(self, columns):
        """Map original column names to standard field names.

        Exact (normalised) matches are preferred; otherwise a partial match is used.
        Returns a dict {original_column: standard_field}.
        """
        normalized = {}
        for col in columns:
            normalized.setdefault(normalize_column_name(col), col)
        mapping = {}
        used = set()
        for field, aliases in COLUMN_ALIASES.items():
            chosen, method = None, None
            for alias in aliases:
                if alias in normalized and normalized[alias] not in used:
                    chosen, method = normalized[alias], "exact"
                    break
            if chosen is None:
                for alias in aliases:
                    for norm, orig in normalized.items():
                        if orig in used or any(tok in norm for tok in EXCLUDED_TOKENS):
                            continue
                        if len(alias) >= 3 and alias in norm:
                            chosen, method = orig, "partial"
                            break
                    if chosen is not None:
                        break
            if chosen is None:
                self.match_log.append(f"[WARN] field '{field}': no matching column found")
            else:
                used.add(chosen)
                mapping[chosen] = field
                self.match_log.append(f"[INFO] field '{field}' matched column '{chosen}' ({method})")
        return mapping

    def load_raw_data(self, path):
        """Load the Excel file. Returns True on success and False when loading is impossible.

        On failure ``raw_data`` stays None. Missing optional fields (deaths, recoveries)
        are filled with zeros and reported in the match log.
        """
        self.raw_data = None
        self.match_log = []
        path = Path(path)
        if not path.exists():
            logger.error("Data file not found: %s", path)
            return False
        try:
            table = pd.read_excel(path, engine="openpyxl")
        except Exception as exc:  # pandas/openpyxl raise many exception types
            logger.error("Cannot read Excel file %s: %s", path, exc)
            return False
        if table is None or table.empty:
            logger.error("Excel file %s contains no data", path)
            return False

        mapping = self.match_columns(table.columns)
        for line in self.match_log:
            logger.info(line)
        found_fields = set(mapping.values())
        missing = [f for f in MANDATORY_FIELDS if f not in found_fields]
        if missing:
            logger.error("Mandatory fields missing from data: %s", missing)
            return False

        selected = {}
        for original, field in mapping.items():
            selected.setdefault(field, table[original])
        clean = pd.DataFrame(index=table.index)
        for field in REQUIRED_FIELDS:
            if field in selected:
                clean[field] = selected[field]
            else:
                clean[field] = np.nan
                logger.warning("Optional field '%s' missing; filled with zeros", field)

        clean["date"] = pd.to_datetime(clean["date"], errors="coerce")
        bad_dates = int(clean["date"].isna().sum())
        if bad_dates:
            logger.warning("Dropping %d rows with invalid dates", bad_dates)
        clean = clean.dropna(subset=["date"])

        numeric_fields = REQUIRED_FIELDS[1:]
        for field in numeric_fields:
            clean[field] = pd.to_numeric(clean[field], errors="coerce")
            n_missing = int(clean[field].isna().sum())
            if n_missing:
                logger.warning("Field '%s': %d missing values forward-filled", field, n_missing)
            clean[field] = clean[field].ffill().fillna(0.0)

        clean = clean.sort_values("date").drop_duplicates("date", keep="last")
        clean = clean.reset_index(drop=True)
        if clean.empty:
            logger.error("No valid rows remain after preprocessing")
            return False
        self.raw_data = clean[list(REQUIRED_FIELDS)]
        logger.info("Loaded %d rows from %s", len(self.raw_data), path)
        return True

    def compute_daily_states(self):
        """Compute daily S, E, I, R values from the cumulative series.

        - S = N - cumulative confirmed (never negative)
        - I = cumulative confirmed - cumulative deaths - cumulative recovered (active cases)
        - R = cumulative deaths + cumulative recovered (removed)
        - E = proxy for the exposed population: cases confirmed within the next
          ``latent_days`` days (the incubation period), since exposure is not observed.
        """
        if self.raw_data is None:
            raise ValueError("no data loaded; call load_raw_data first")
        df = self.raw_data
        cum = df["cumulative_confirmed"].to_numpy(dtype=float)
        removed = (df["cumulative_deaths"] + df["cumulative_recovered"]).to_numpy(dtype=float)
        susceptible = np.clip(self.population - cum, 0.0, None)
        infectious = np.clip(cum - removed, 0.0, None)
        exposed = np.zeros_like(cum)
        last = len(cum) - 1
        for t in range(len(cum)):
            ahead = min(t + self.latent_days, last)
            exposed[t] = max(cum[ahead] - cum[t], 0.0)
        self.daily_states = pd.DataFrame({
            "date": df["date"].to_numpy(),
            "S": susceptible,
            "E": exposed,
            "I": infectious,
            "R": removed,
        })
        return self.daily_states

    def get_observed_arrays(self):
        """Return observed series as arrays (one value per day) for fitting and validation."""
        if self.daily_states is None:
            self.compute_daily_states()
        df = self.raw_data
        return {
            "dates": df["date"].to_numpy(),
            "cumulative_confirmed": df["cumulative_confirmed"].to_numpy(dtype=float),
            "recovered": (df["cumulative_deaths"] + df["cumulative_recovered"]).to_numpy(dtype=float),
            "S": self.daily_states["S"].to_numpy(dtype=float),
            "E": self.daily_states["E"].to_numpy(dtype=float),
            "I": self.daily_states["I"].to_numpy(dtype=float),
            "R": self.daily_states["R"].to_numpy(dtype=float),
        }

    def save_processed(self, output_dir):
        """Write s.txt, e.txt, i.txt and r.txt (one value per line). Returns a dict of paths."""
        if self.daily_states is None:
            self.compute_daily_states()
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        paths = {}
        first_date = str(self.daily_states["date"].iloc[0])[:10]
        last_date = str(self.daily_states["date"].iloc[-1])[:10]
        for key, filename in (("S", "s.txt"), ("E", "e.txt"), ("I", "i.txt"), ("R", "r.txt")):
            header = (f"Daily {key} values, Hubei Province COVID-19 data; population={self.population:.0f}; "
                      f"days={len(self.daily_states)}; period {first_date} to {last_date}")
            path = out / filename
            np.savetxt(path, self.daily_states[key].to_numpy(dtype=float), fmt="%.4f", header=header)
            paths[key] = path
        logger.info("Processed data written to %s", out)
        return paths
