"""Loading, cleaning and preprocessing of Hubei Province COVID-19 data."""

import logging
import re
import shutil
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

from config import BACKUP_DIR, HUBEI_POPULATION, PROCESSED_DIR
from validators import check_input_integrity, require_positive, require_positive_int

logger = logging.getLogger(__name__)

# Accepted column-name variants (normalised: lower case, no spaces/underscores).
FIELD_ALIASES = {
    "date": ["date", "day", "time", "datetime", "reportdate", "日期", "报告日期", "时间"],
    "cumulative_confirmed": [
        "cumulative_confirmed", "cumulativeconfirmed", "total_confirmed",
        "confirmed_cumulative", "confirmed", "累计确诊", "累计确诊病例", "确诊",
    ],
    "cumulative_deaths": [
        "cumulative_deaths", "cumulativedeaths", "total_deaths", "deaths",
        "death", "累计死亡", "死亡",
    ],
    "cumulative_recovered": [
        "cumulative_recovered", "cumulativerecovered", "cumulative_discharged",
        "recovered", "discharged", "discharge", "cured", "累计出院", "出院",
        "累计治愈", "治愈",
    ],
}
# Tokens marking daily increments rather than cumulative totals.
EXCLUDE_TOKENS = ("new", "daily", "increase", "新增", "每日", "日增")
REQUIRED_FIELDS = ("cumulative_confirmed",)
KEY_FIELDS = ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")


def normalize_name(name):
    """Normalise a column name for matching."""
    return re.sub(r"[\s_\-./()（）]+", "", str(name).strip().lower())


def match_columns(columns):
    """Match table columns to standard field names.

    Returns (mapping, log): mapping maps standard name -> original column name;
    log lists human-readable matching decisions.
    """
    mapping = {}
    log = []
    used = set()
    for std, aliases in FIELD_ALIASES.items():
        norm_aliases = [normalize_name(alias) for alias in aliases]
        found, how = None, ""
        for col in columns:
            if col in used:
                continue
            if normalize_name(col) in norm_aliases:
                found, how = col, "exact"
                break
        if found is None:
            for col in columns:
                if col in used:
                    continue
                norm = normalize_name(col)
                if std != "date" and any(token in norm for token in EXCLUDE_TOKENS):
                    continue
                if any(len(alias) >= 2 and alias in norm for alias in norm_aliases):
                    found, how = col, "partial"
                    break
        if found is None:
            log.append(f"[no match] {std}")
        else:
            used.add(found)
            mapping[std] = found
            log.append(f"[{how} match] '{found}' -> {std}")
    return mapping, log


def _date_label(value):
    """Format a date-like value for file headers."""
    if hasattr(value, "strftime"):
        return value.strftime("%Y-%m-%d")
    return str(value)


class DataProcessor:
    """Loads raw epidemic data and derives daily S, E, I, R series."""

    def __init__(self):
        self.raw_data = None
        self.column_mapping = {}
        self.match_log = []
        self.integrity_issues = []
        self.processed = None
        self.source_path = None

    def load_raw_data(self, path):
        """Load an Excel file into ``raw_data``.

        Returns False (and leaves raw_data as None) if the file cannot be loaded
        or does not contain the required cumulative confirmed-case column.
        """
        self.raw_data = None
        self.column_mapping = {}
        self.match_log = []
        self.integrity_issues = []
        self.processed = None
        path = Path(path)
        if not path.is_file():
            logger.error("raw data file not found: %s", path)
            return False
        if path.suffix.lower() != ".xlsx":
            logger.error("unsupported raw data format: %s", path.suffix)
            return False
        try:
            table = pd.read_excel(path, engine="openpyxl")
        except Exception as exc:  # any read failure is reported, never raised
            logger.error("cannot read %s: %s", path, exc)
            return False
        if table.empty:
            logger.error("raw data file %s contains no rows", path)
            return False

        mapping, log = match_columns(list(table.columns))
        self.match_log = log
        for line in log:
            logger.info("column matching: %s", line)
        if not all(field in mapping for field in REQUIRED_FIELDS):
            logger.error("required field(s) %s not found in %s", REQUIRED_FIELDS, path)
            return False
        self.column_mapping = dict(mapping)

        table = table.rename(columns={orig: std for std, orig in mapping.items()})
        self.integrity_issues = check_input_integrity(table, required=REQUIRED_FIELDS)

        if "date" in table.columns:
            table["date"] = pd.to_datetime(table["date"], errors="coerce")
            bad_dates = table["date"].isna()
            if bad_dates.any():
                logger.warning("dropping %d rows with invalid dates", int(bad_dates.sum()))
                table = table[~bad_dates]
            table = table.sort_values("date", kind="mergesort")
        else:
            logger.warning("no date column found; using row order as the day index")
            table["date"] = np.arange(len(table))
        if table.empty:
            logger.error("no usable rows remain after date cleaning")
            return False

        for col in KEY_FIELDS:
            if col not in table.columns:
                logger.warning("no column matched for %s; assuming zero", col)
                table[col] = 0.0
            else:
                table[col] = pd.to_numeric(table[col], errors="coerce")

        table = table.reset_index(drop=True)
        for col in KEY_FIELDS:
            negative = table[col] < 0
            if negative.any():
                logger.warning("%s: %d negative values set to missing", col, int(negative.sum()))
                table.loc[negative, col] = np.nan
            missing = int(table[col].isna().sum())
            if missing:
                logger.warning("%s: %d missing values filled from previous day", col, missing)
            table[col] = table[col].ffill().fillna(0.0)
            if (table[col].diff() < 0).any():
                logger.warning("%s: decreasing cumulative values corrected", col)
                table[col] = table[col].cummax()

        self.raw_data = table
        self.source_path = path
        logger.info("loaded %d rows from %s", len(table), path)
        return True

    def preprocess(self, population=HUBEI_POPULATION, incubation_days=5):
        """Derive daily S, E, I, R series from the cumulative data.

        R = cumulative recovered + cumulative deaths (removed);
        I = cumulative confirmed - R (active infectious);
        E = confirmations within the next ``incubation_days`` days (exposed proxy);
        S = N - E - I - R (clipped at zero).
        Returns a DataFrame with columns date, S, E, I, R.
        """
        if self.raw_data is None:
            raise ValueError("no raw data loaded; call load_raw_data() first")
        population = require_positive("population", population)
        lag = require_positive_int("incubation_days", incubation_days)
        table = self.raw_data
        confirmed = table["cumulative_confirmed"].to_numpy(dtype=float)
        deaths = table["cumulative_deaths"].to_numpy(dtype=float)
        recovered = table["cumulative_recovered"].to_numpy(dtype=float)
        n = len(confirmed)
        removed = deaths + recovered
        infectious = np.clip(confirmed - removed, 0.0, None)
        future_index = np.minimum(np.arange(n) + lag, n - 1)
        exposed = np.clip(confirmed[future_index] - confirmed, 0.0, None)
        susceptible = np.clip(population - exposed - infectious - removed, 0.0, None)
        self.processed = pd.DataFrame({
            "date": table["date"].to_numpy(),
            "S": susceptible,
            "E": exposed,
            "I": infectious,
            "R": removed,
        })
        return self.processed

    def save_processed(self, out_dir=PROCESSED_DIR):
        """Write s.txt, i.txt, r.txt and e.txt (one value per day) to ``out_dir``."""
        if self.processed is None:
            raise ValueError("preprocess() must be called before saving")
        out_dir = Path(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        dates = self.processed["date"]
        start, end = _date_label(dates.iloc[0]), _date_label(dates.iloc[-1])
        paths = {}
        for key, filename in (("S", "s.txt"), ("I", "i.txt"), ("R", "r.txt"), ("E", "e.txt")):
            path = out_dir / filename
            np.savetxt(
                path,
                self.processed[key].to_numpy(dtype=float),
                fmt="%.4f",
                header=f"Daily {key} values, one per line, {start} to {end}",
            )
            paths[key] = path
        return paths

    def backup_raw_data(self, dest_dir=BACKUP_DIR):
        """Copy the loaded raw Excel file into a timestamped backup folder."""
        if self.source_path is None:
            raise ValueError("no raw data file has been loaded")
        dest_dir = Path(dest_dir)
        dest_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        target = dest_dir / f"{Path(self.source_path).stem}_{stamp}.xlsx"
        shutil.copy2(self.source_path, target)
        logger.info("raw data backed up to %s", target)
        return target
