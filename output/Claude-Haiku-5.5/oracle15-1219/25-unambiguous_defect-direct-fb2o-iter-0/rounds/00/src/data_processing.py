"""Load the Hubei COVID-19 Excel data, match its fields and derive S, E, I, R."""

import logging
import os
import re

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

FIELD_ALIASES = {
    "date": ["date", "日期", "datetime", "reportdate", "time", "day"],
    "cumulative_confirmed": [
        "cumulative_confirmed",
        "cumulativeconfirmed",
        "cumconfirmed",
        "totalconfirmed",
        "confirmed_cumulative",
        "累计确诊",
        "累计确诊病例",
        "confirmed",
        "确诊",
    ],
    "cumulative_deaths": [
        "cumulative_deaths",
        "cumulativedeaths",
        "cumdeaths",
        "totaldeaths",
        "deaths",
        "death",
        "累计死亡",
        "死亡",
    ],
    "cumulative_recovered": [
        "cumulative_recovered",
        "cumulativerecovered",
        "cumrecovered",
        "cumulative_discharged",
        "recovered",
        "discharged",
        "discharges",
        "cured",
        "累计治愈",
        "累计出院",
        "出院",
        "治愈",
    ],
}

NUMERIC_FIELDS = ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")


def _normalize(name):
    """Lower-case a column name and strip punctuation, spaces and underscores."""
    return re.sub(r"[\W_]+", "", str(name).strip().lower())


def match_columns(columns):
    """Map standard field names to the spreadsheet column names.

    Exact (normalised) matches are preferred; otherwise the longest alias that
    is contained in a column name is used. Returns ``(mapping, log_lines)``.
    """
    normalized = {col: _normalize(col) for col in columns}
    mapping = {}
    log_lines = []
    used = set()
    for field, aliases in FIELD_ALIASES.items():
        norm_aliases = [_normalize(a) for a in aliases]
        chosen, reason = None, None
        for col in columns:
            if col not in used and normalized[col] in norm_aliases:
                chosen, reason = col, "exact match"
                break
        if chosen is None:
            best_len = 0
            for col in columns:
                if col in used:
                    continue
                for alias in norm_aliases:
                    if len(alias) >= 4 and alias in normalized[col] and len(alias) > best_len:
                        chosen, reason, best_len = col, f"contains '{alias}'", len(alias)
        if chosen is not None:
            mapping[field] = chosen
            used.add(chosen)
            log_lines.append(f"{field} <- '{chosen}' ({reason})")
        else:
            log_lines.append(f"{field} <- NOT FOUND")
    return mapping, log_lines


class DataProcessor:
    """Reads the epidemic spreadsheet and produces daily S, E, I, R series."""

    def __init__(self):
        self.raw_data = None
        self.column_mapping = {}
        self.match_log = []
        self.processed = None

    def load_raw_data(self, path):
        """Load the Excel file and build the standardised ``raw_data`` table.

        Returns True on success. On failure, logs the reason, leaves
        ``raw_data`` as None and returns False.
        """
        self.raw_data = None
        if not path or not os.path.isfile(path):
            logger.error("Raw data file not found: %s", path)
            return False
        try:
            df = pd.read_excel(path, engine="openpyxl")
        except Exception as exc:  # noqa: BLE001 - any read failure is reported
            logger.error("Could not read Excel file %s: %s", path, exc)
            return False
        if df is None or df.empty:
            logger.error("Excel file %s contains no data rows", path)
            return False

        mapping, log_lines = match_columns([str(c) for c in df.columns])
        df.columns = [str(c) for c in df.columns]
        self.match_log = log_lines
        for line in log_lines:
            logger.info("Field matching: %s", line)
        if "date" not in mapping or "cumulative_confirmed" not in mapping:
            logger.error("Required fields (date, cumulative confirmed) could not be matched")
            return False
        self.column_mapping = mapping
        for field in NUMERIC_FIELDS:
            if field not in mapping:
                logger.warning("Field %s not found; it is set to zero", field)

        clean = pd.DataFrame()
        clean["date"] = pd.to_datetime(df[mapping["date"]], errors="coerce")
        for field in NUMERIC_FIELDS:
            if field in mapping:
                clean[field] = pd.to_numeric(df[mapping[field]], errors="coerce")
            else:
                clean[field] = np.nan

        n_before = len(clean)
        clean = clean.dropna(subset=["date"]).sort_values("date").reset_index(drop=True)
        if len(clean) < n_before:
            logger.warning("Dropped %d rows with invalid dates", n_before - len(clean))
        if clean.empty:
            logger.error("No valid rows remain after date parsing")
            return False

        for field in NUMERIC_FIELDS:
            missing = int(clean[field].isna().sum())
            if missing:
                logger.warning("Field %s has %d missing values; filled forward", field, missing)
            clean[field] = clean[field].ffill().fillna(0.0)
            negatives = int((clean[field] < 0).sum())
            if negatives:
                logger.warning("Field %s has %d negative values; clipped to 0", field, negatives)
                clean[field] = clean[field].clip(lower=0.0)
            cummax = clean[field].cummax()
            decreases = int((cummax != clean[field]).sum())
            if decreases:
                logger.warning("Cumulative field %s decreases on %d days; enforced monotonic", field, decreases)
                clean[field] = cummax

        self.raw_data = clean
        logger.info("Loaded %d daily records from %s", len(clean), path)
        return True

    def preprocess(self, population, latent_days=5):
        """Derive daily S, E, I, R from the cumulative series.

        I = C - D - Rc (active cases), R = D + Rc, S = N - C, and
        E(t) = C(t + latent_days) - C(t), a proxy for people infected but not
        yet confirmed. Returns a DataFrame with columns date, S, E, I, R.
        """
        if self.raw_data is None:
            raise ValueError("no raw data loaded; call load_raw_data first")
        N = float(population)
        if N <= 0:
            raise ValueError("population must be positive")
        latent = int(latent_days)
        if latent < 0:
            raise ValueError("latent_days must be non-negative")
        df = self.raw_data
        confirmed = df["cumulative_confirmed"].to_numpy(dtype=float)
        deaths = df["cumulative_deaths"].to_numpy(dtype=float)
        recovered = df["cumulative_recovered"].to_numpy(dtype=float)
        n = len(confirmed)

        active = np.clip(confirmed - deaths - recovered, 0.0, None)
        removed = deaths + recovered
        susceptible = np.clip(N - confirmed, 0.0, None)
        if latent > 0:
            future = np.concatenate([confirmed[latent:], np.full(min(latent, n), confirmed[-1])])
        else:
            future = confirmed
        exposed = np.clip(future - confirmed, 0.0, None)

        self.processed = pd.DataFrame(
            {
                "date": df["date"].to_numpy(),
                "S": susceptible,
                "E": exposed,
                "I": active,
                "R": removed,
            }
        )
        logger.info("Derived daily S, E, I, R series for %d days (N=%.0f)", n, N)
        return self.processed

    def save_processed(self, output_dir):
        """Write s.txt, i.txt, r.txt and e.txt (one value per line) to ``output_dir``."""
        if self.processed is None:
            raise ValueError("nothing to save; call preprocess first")
        os.makedirs(output_dir, exist_ok=True)
        paths = []
        for column, filename in (("S", "s.txt"), ("I", "i.txt"), ("R", "r.txt"), ("E", "e.txt")):
            path = os.path.join(output_dir, filename)
            np.savetxt(path, self.processed[column].to_numpy(dtype=float), fmt="%.4f")
            paths.append(path)
        logger.info("Processed data written to %s", output_dir)
        return paths
