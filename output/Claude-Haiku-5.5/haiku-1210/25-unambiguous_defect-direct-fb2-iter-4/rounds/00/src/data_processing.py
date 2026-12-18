"""Load, match, validate and preprocess Hubei COVID-19 data."""

import logging
import os
import re

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

REQUIRED_FIELDS = (
    "date",
    "cumulative_confirmed",
    "cumulative_deaths",
    "cumulative_recovered",
)

# Keywords (normalized: lowercase, no separators) used to match column names.
FIELD_KEYWORDS = {
    "date": ["date", "日期", "time", "day"],
    "cumulative_confirmed": [
        "cumulativeconfirmed", "totalconfirmed", "accumulatedconfirmed",
        "累计确诊", "累计确诊病例", "confirmed", "确诊",
    ],
    "cumulative_deaths": [
        "cumulativedeath", "totaldeath", "accumulateddeath",
        "累计死亡", "deaths", "death", "死亡",
    ],
    "cumulative_recovered": [
        "cumulativerecover", "cumulativecure", "cumulativedischarge",
        "totalrecover", "累计治愈", "累计出院", "recovered", "discharg",
        "cured", "治愈", "出院",
    ],
}

# Columns containing these words are daily values, not cumulative ones.
EXCLUDE_KEYWORDS = ("new", "daily", "新增", "每日", "当日", "incre")

STATE_FILES = {"S": "s.txt", "E": "e.txt", "I": "i.txt", "R": "r.txt"}


def _normalize(name):
    """Normalize a column name for keyword matching."""
    return re.sub(r"[\s_\-\(\)\uff08\uff09/]+", "", str(name).strip().lower())


def match_columns(columns):
    """Map original column names to standard field names.

    Returns
    -------
    dict
        Mapping ``original_name -> standard_field`` for each matched field.
        Each field and each column is used at most once. Matching decisions
        are logged.
    """
    normalized = {col: _normalize(col) for col in columns}
    mapping = {}
    used = set()
    for field, keywords in FIELD_KEYWORDS.items():
        found = None
        for keyword in keywords:
            for col in columns:
                if col in used:
                    continue
                name = normalized[col]
                if keyword in name and not any(ex in name for ex in EXCLUDE_KEYWORDS):
                    found = col
                    break
            if found is not None:
                break
        if found is not None:
            mapping[found] = field
            used.add(found)
            logger.info("Column matching: '%s' -> '%s'", found, field)
        else:
            logger.warning("Column matching: no column found for '%s'", field)
    return mapping


class DataProcessor:
    """Reads the raw epidemic table and derives daily S, E, I, R series."""

    def __init__(self):
        self.raw_data = None
        self.column_mapping = {}
        self.compartments = None

    def load_raw_data(self, path):
        """Load an Excel (or CSV) file with COVID-19 data.

        Returns
        -------
        bool
            True on success; False (with ``raw_data`` left as None) if the file
            cannot be loaded or lacks required fields.
        """
        self.raw_data = None
        self.column_mapping = {}
        if not path or not os.path.isfile(str(path)):
            logger.error("Data file not found: %s", path)
            return False
        ext = os.path.splitext(str(path))[1].lower()
        try:
            if ext in (".xlsx", ".xlsm", ".xls"):
                table = pd.read_excel(path)
            elif ext == ".csv":
                table = pd.read_csv(path)
            else:
                logger.error("Unsupported data file type: %s", ext)
                return False
        except Exception as exc:  # any read failure must not crash the program
            logger.error("Failed to read %s: %s", path, exc)
            return False
        if table.empty:
            logger.error("Data file %s contains no rows", path)
            return False

        table.columns = [str(c).strip() for c in table.columns]
        mapping = match_columns(list(table.columns))
        missing = [f for f in REQUIRED_FIELDS if f not in mapping.values()]
        if missing:
            logger.error("Required fields missing from data: %s", missing)
            return False
        table = table.rename(columns=mapping)

        table["date"] = pd.to_datetime(table["date"], errors="coerce")
        bad_dates = int(table["date"].isna().sum())
        if bad_dates:
            logger.warning("%d rows with unparseable dates were dropped", bad_dates)
        table = table.dropna(subset=["date"])

        for field in REQUIRED_FIELDS[1:]:
            table[field] = pd.to_numeric(table[field], errors="coerce")
            n_missing = int(table[field].isna().sum())
            if n_missing:
                logger.warning("'%s': %d missing values filled from previous day", field, n_missing)
                table[field] = table[field].ffill().fillna(0.0)

        table = table.sort_values("date").drop_duplicates("date", keep="last")
        table = table.reset_index(drop=True)
        if len(table) < 2:
            logger.error("At least two valid dated rows are required")
            return False

        for field in REQUIRED_FIELDS[1:]:
            if (table[field] < 0).any():
                logger.warning("'%s' contains negative values; clipped to zero", field)
                table[field] = table[field].clip(lower=0.0)
            if (table[field].diff() < 0).any():
                logger.warning("'%s' is not monotone; replaced by running maximum", field)
                table[field] = table[field].cummax()

        self.raw_data = table
        self.column_mapping = mapping
        logger.info("Loaded %d daily records from %s", len(table), path)
        return True

    def compute_compartments(self, population, latent_days=5):
        """Derive daily S, E, I, R values.

        - I = cumulative confirmed - deaths - recovered (currently infectious)
        - R = deaths + recovered (removed)
        - E = new confirmed cases over the next ``latent_days`` days (estimated
          exposed individuals who will be confirmed after the latent period)
        - S = population - E - I - R

        Returns
        -------
        pandas.DataFrame
            Columns: date, S, E, I, R, new_cases.
        """
        if self.raw_data is None:
            raise RuntimeError("no data loaded; call load_raw_data first")
        population = float(population)
        if not np.isfinite(population) or population <= 0:
            raise ValueError("population must be a positive number")
        latent = int(round(float(latent_days)))
        if latent < 1:
            raise ValueError("latent_days must be at least 1")

        df = self.raw_data
        confirmed = df["cumulative_confirmed"].to_numpy(dtype=float)
        deaths = df["cumulative_deaths"].to_numpy(dtype=float)
        recovered = df["cumulative_recovered"].to_numpy(dtype=float)
        new_cases = np.maximum(np.diff(confirmed, prepend=confirmed[0]), 0.0)

        n = confirmed.size
        exposed = np.array(
            [new_cases[t + 1: t + 1 + latent].sum() for t in range(n)], dtype=float
        )
        infectious = np.maximum(confirmed - deaths - recovered, 0.0)
        removed = deaths + recovered
        susceptible = population - exposed - infectious - removed
        if np.any(susceptible < 0):
            logger.warning("S became negative on some days and was clipped to zero")
            susceptible = np.maximum(susceptible, 0.0)

        self.compartments = pd.DataFrame(
            {
                "date": df["date"].to_numpy(),
                "S": susceptible,
                "E": exposed,
                "I": infectious,
                "R": removed,
                "new_cases": new_cases,
            }
        )
        return self.compartments

    def get_series(self, key):
        """Return one compartment series ('S', 'E', 'I', 'R') as a numpy array."""
        if self.compartments is None:
            raise RuntimeError("compartments not computed")
        return self.compartments[key].to_numpy(dtype=float)

    def save_processed(self, directories):
        """Write s.txt, e.txt, i.txt, r.txt (one value per line) into each directory.

        Returns
        -------
        list[str]
            Paths of all written files.
        """
        if self.compartments is None:
            raise RuntimeError("compartments not computed")
        written = []
        n_days = len(self.compartments)
        for directory in directories:
            os.makedirs(directory, exist_ok=True)
            for key, filename in STATE_FILES.items():
                path = os.path.join(directory, filename)
                np.savetxt(
                    path,
                    self.get_series(key),
                    fmt="%.6f",
                    header=f"daily {key} values, {n_days} days (one per line)",
                )
                written.append(path)
        return written
