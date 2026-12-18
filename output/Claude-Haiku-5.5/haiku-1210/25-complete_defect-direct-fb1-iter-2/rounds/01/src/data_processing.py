"""Loading, cleaning and preprocessing of the Hubei COVID-19 data set."""

import logging
from pathlib import Path

import numpy as np
import pandas as pd

from validation import check_positive, interpolate_missing

logger = logging.getLogger(__name__)

STANDARD_FIELDS = ("date", "cumulative_confirmed",
                   "cumulative_deaths", "cumulative_recovered")
NUMERIC_FIELDS = STANDARD_FIELDS[1:]

# Keywords used to locate the key fields in arbitrary Excel headers.
FIELD_KEYWORDS = {
    "date": ("date", "日期"),
    "cumulative_confirmed": ("confirm", "确诊"),
    "cumulative_deaths": ("death", "dead", "死亡"),
    "cumulative_recovered": ("recover", "discharg", "cure", "出院", "治愈"),
}
# Columns describing daily increments or suspected cases are not cumulative.
EXCLUDE_KEYWORDS = ("新增", "new", "daily", "当日", "疑似", "suspect")
# Positional fallback when no header matches (date, confirmed, deaths, discharges).
FALLBACK_POSITIONS = {
    "date": 0, "cumulative_confirmed": 1,
    "cumulative_deaths": 2, "cumulative_recovered": 3,
}


class DataProcessor:
    """Load raw epidemic data and derive daily S, E, I, R compartments."""

    def __init__(self):
        self.raw_data = None          # standardised, cleaned DataFrame
        self.compartments = None      # DataFrame with date, S, E, I, R
        self.source_path = None
        self.column_mapping = {}

    # ------------------------------------------------------------------
    # Loading and cleaning
    # ------------------------------------------------------------------
    def load_raw_data(self, path):
        """Load an Excel file and standardise its key fields.

        Returns:
            True on success; False (raw_data stays None) if the file cannot
            be loaded or does not contain usable data.
        """
        try:
            frame = pd.read_excel(path, engine="openpyxl")
        except FileNotFoundError:
            logger.error("raw data file not found: %s", path)
            self.raw_data = None
            return False
        except Exception as exc:  # noqa: BLE001 - any read failure is reported
            logger.error("could not read %s: %s", path, exc)
            self.raw_data = None
            return False
        if frame is None or frame.empty:
            logger.error("raw data file %s is empty", path)
            self.raw_data = None
            return False
        try:
            self.raw_data = self._standardize(frame)
        except ValueError as exc:
            logger.error("raw data integrity check failed: %s", exc)
            self.raw_data = None
            return False
        self.source_path = str(path)
        self.compartments = None
        logger.info("loaded %d rows from %s", len(self.raw_data), path)
        return True

    def _map_columns(self, frame):
        """Locate the key fields among the columns of the raw table."""
        names = [str(c) for c in frame.columns]
        mapping = {}
        used = set()
        for field, keywords in FIELD_KEYWORDS.items():
            found = None
            for j, name in enumerate(names):
                if j in used:
                    continue
                low = name.lower()
                if field != "date" and any(e in low for e in EXCLUDE_KEYWORDS):
                    continue
                if any(k in low for k in keywords):
                    found = j
                    break
            if found is None:
                position = FALLBACK_POSITIONS[field]
                if position < frame.shape[1] and position not in used:
                    logger.warning("column for %s not recognised; using column %d",
                                   field, position)
                    found = position
                else:
                    raise ValueError(f"cannot locate column for '{field}'")
            mapping[field] = found
            used.add(found)
        return mapping

    def _standardize(self, frame):
        """Select, type-convert and clean the key fields."""
        self.column_mapping = self._map_columns(frame)
        indices = [self.column_mapping[f] for f in STANDARD_FIELDS]
        table = frame.iloc[:, indices].copy()
        table.columns = list(STANDARD_FIELDS)

        table["date"] = pd.to_datetime(table["date"], errors="coerce")
        bad_dates = int(table["date"].isna().sum())
        if bad_dates:
            logger.warning("dropping %d rows with invalid dates", bad_dates)
        table = table.dropna(subset=["date"])

        for field in NUMERIC_FIELDS:
            table[field] = pd.to_numeric(table[field], errors="coerce")
            missing = int(table[field].isna().sum())
            if missing:
                logger.warning("%d missing values in %s interpolated", missing, field)
            table[field] = table[field].interpolate(limit_direction="both").fillna(0.0)
            if (table[field] < 0).any():
                logger.warning("negative values in %s clipped to 0", field)
                table[field] = table[field].clip(lower=0.0)

        table = table.sort_values("date").drop_duplicates("date", keep="last")
        table = table.reset_index(drop=True)
        if len(table) < 2:
            raise ValueError("at least two valid dated rows are required")
        for field in NUMERIC_FIELDS:
            # Cumulative counts must be non-decreasing.
            table[field] = np.maximum.accumulate(table[field].to_numpy(float))
        return table

    # ------------------------------------------------------------------
    # Compartment computation
    # ------------------------------------------------------------------
    def _require_data(self):
        if self.raw_data is None:
            raise RuntimeError("no raw data loaded")

    def compute_compartments(self, population, latent_days=5):
        """Derive daily S, E, I, R counts.

        R = cumulative deaths + cumulative recovered
        I = cumulative confirmed - R
        E = cases confirmed within the next `latent_days` days (exposed people
            who will become infectious and be detected in the latent window)
        S = N - E - I - R

        Returns:
            DataFrame with columns date, S, E, I, R (also stored in
            self.compartments).
        """
        self._require_data()
        n_pop = check_positive("population", population)
        window = int(check_positive("latent_days", latent_days))
        conf = self.raw_data["cumulative_confirmed"].to_numpy(dtype=float)
        removed = (self.raw_data["cumulative_deaths"].to_numpy(dtype=float)
                   + self.raw_data["cumulative_recovered"].to_numpy(dtype=float))
        infectious = np.maximum(conf - removed, 0.0)
        new_cases = np.clip(np.diff(conf, prepend=conf[0]), 0.0, None)

        n_days = len(conf)
        exposed = np.zeros(n_days)
        for t in range(n_days):
            exposed[t] = new_cases[t + 1:t + 1 + window].sum()

        susceptible = n_pop - exposed - infectious - removed
        if np.any(susceptible < 0):
            raise ValueError("population is too small for the observed cases")

        self.compartments = pd.DataFrame({
            "date": self.raw_data["date"].to_numpy(),
            "S": susceptible,
            "E": exposed,
            "I": infectious,
            "R": removed,
        })
        return self.compartments

    def get_series(self, name):
        """Return one compartment ("S", "E", "I" or "R") as a numpy array."""
        if self.compartments is None:
            raise RuntimeError("compartments have not been computed")
        if name not in ("S", "E", "I", "R"):
            raise ValueError(f"unknown compartment {name!r}")
        return interpolate_missing(self.compartments[name].to_numpy(dtype=float))

    def save_processed(self, out_dir):
        """Write s.txt, i.txt, r.txt, e.txt (one value per line).

        Returns:
            dict mapping compartment name to the written Path.
        """
        out = Path(out_dir)
        out.mkdir(parents=True, exist_ok=True)
        paths = {}
        for key, filename in (("S", "s.txt"), ("I", "i.txt"),
                              ("R", "r.txt"), ("E", "e.txt")):
            path = out / filename
            np.savetxt(path, self.get_series(key), fmt="%.6f")
            paths[key] = path
        return paths
