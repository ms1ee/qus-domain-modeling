"""Data loading, column matching, integrity checks and preprocessing.

Hubei COVID-19 data (Excel or CSV) is loaded, its columns are matched to the
standard field names (date, cumulative_confirmed, cumulative_deaths,
cumulative_recovered) using exact and fuzzy matching of several naming
styles, and daily compartments S, E, I, R are derived.
"""

import difflib
import logging
import re
import shutil
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

from config import EXPECTED_ROWS, HUBEI_POPULATION, LATENT_DAYS

logger = logging.getLogger(__name__)

# Standard field name -> accepted column name variants (mixed Chinese and
# English, underscores, spaces, hyphens and case differences are normalised).
ALIAS_TABLE = {
    "date": ["date", "日期", "time", "report_date", "datetime", "day"],
    "cumulative_confirmed": ["cumulative_confirmed", "cumulative_cases",
                             "total_confirmed", "confirmed_cumulative",
                             "累计确诊", "累计确诊病例", "ConfirmedCases",
                             "confirmed"],
    "cumulative_deaths": ["cumulative_deaths", "total_deaths", "deaths",
                          "death", "累计死亡", "累计死亡病例", "DeathCases"],
    "cumulative_recovered": ["cumulative_recovered", "cumulative_discharged",
                             "recovered", "discharged", "discharges",
                             "累计治愈", "累计出院", "出院", "治愈",
                             "cum_recovered"],
}

KEY_FIELDS = tuple(ALIAS_TABLE.keys())


def normalize_name(name):
    """Normalise a column name: lower case, separators unified to '_'."""
    text = str(name).strip().lower()
    text = re.sub(r"[\s\-\./]+", "_", text)
    text = re.sub(r"_+", "_", text).strip("_")
    return text


class DataProcessor:
    """Loads raw epidemic data and matches its columns to standard fields."""

    def __init__(self):
        self.raw_data = None
        self.column_mapping = {}
        self.match_log = []
        self.mapping_accuracy = 0.0

    def _log(self, message):
        """Store a matching log entry and emit it through logging."""
        self.match_log.append(message)
        logger.info(message)

    def match_columns(self, columns):
        """Match raw column names to standard field names.

        Exact matches on normalised names are tried first, then fuzzy matches
        (difflib similarity >= 0.8). Returns a dict standard -> original name.
        ``mapping_accuracy`` is the fraction of standard fields matched.
        """
        normalized = {}
        for col in columns:
            normalized.setdefault(normalize_name(col), col)

        mapping = {}
        used = set()
        for std_name, aliases in ALIAS_TABLE.items():
            found = None
            method = ""
            for alias in aliases:
                key = normalize_name(alias)
                if key in normalized and normalized[key] not in used:
                    found = normalized[key]
                    method = f"exact match on alias '{alias}'"
                    break
            if found is None:
                available = [key for key, orig in normalized.items()
                             if orig not in used]
                for alias in aliases:
                    close = difflib.get_close_matches(
                        normalize_name(alias), available, n=1, cutoff=0.8)
                    if close:
                        found = normalized[close[0]]
                        method = f"fuzzy match on alias '{alias}'"
                        break
            if found is None:
                self._log(f"[match] {std_name}: no matching column found")
            else:
                mapping[std_name] = found
                used.add(found)
                self._log(f"[match] {std_name} <- '{found}' via {method}")

        self.column_mapping = mapping
        self.mapping_accuracy = len(mapping) / len(ALIAS_TABLE)
        self._log(f"[match] mapping accuracy: {self.mapping_accuracy:.0%} "
                  f"({len(mapping)}/{len(ALIAS_TABLE)} fields)")
        return mapping

    def load_raw_data(self, path):
        """Load an Excel (.xlsx/.xls) or CSV file.

        Returns True on success. Returns False and leaves ``raw_data`` as None
        when the file cannot be loaded or the cumulative confirmed column is
        missing.
        """
        self.raw_data = None
        self.column_mapping = {}
        self.match_log = []
        file_path = Path(path)
        try:
            if not file_path.is_file():
                raise FileNotFoundError(f"file not found: {file_path}")
            suffix = file_path.suffix.lower()
            if suffix == ".csv":
                df = pd.read_csv(file_path)
            elif suffix in (".xlsx", ".xlsm"):
                df = pd.read_excel(file_path, engine="openpyxl")
            elif suffix == ".xls":
                df = pd.read_excel(file_path)
            else:
                raise ValueError(f"unsupported file type '{suffix}'")
        except Exception as exc:  # any I/O or parsing failure
            logger.error("Failed to load %s: %s", path, exc)
            return False

        if df.empty:
            logger.error("Data file %s contains no rows", path)
            return False

        mapping = self.match_columns(df.columns)
        if "cumulative_confirmed" not in mapping:
            logger.error("Required column cumulative_confirmed not found in %s",
                         path)
            return False

        renamed = {orig: std for std, orig in mapping.items()}
        self.raw_data = df.rename(columns=renamed)
        return True

    def save_raw_csv(self, path):
        """Store the loaded raw table as CSV. Returns True on success."""
        if self.raw_data is None:
            logger.error("No raw data loaded; nothing to save")
            return False
        try:
            Path(path).parent.mkdir(parents=True, exist_ok=True)
            self.raw_data.to_csv(path, index=False, encoding="utf-8-sig")
            return True
        except OSError as exc:
            logger.error("Could not write raw CSV %s: %s", path, exc)
            return False

    def compute_compartments(self, population=HUBEI_POPULATION,
                             latent_days=LATENT_DAYS):
        """Compute daily S, E, I, R from the loaded raw data."""
        return compute_compartments(self.raw_data, population, latent_days)


def _cumulative_array(df, column):
    """Return a monotone, gap-filled numpy array for a cumulative column."""
    if column not in df.columns:
        return np.zeros(len(df), dtype=float)
    values = pd.to_numeric(df[column], errors="coerce").ffill().fillna(0.0)
    return np.maximum.accumulate(values.to_numpy(dtype=float))


def compute_compartments(raw_df, population=HUBEI_POPULATION,
                         latent_days=LATENT_DAYS):
    """Derive daily compartments S, E, I, R from cumulative counts.

    - R (removed)   = cumulative deaths + cumulative recovered
    - E (exposed)   = cases confirmed within the next ``latent_days`` days,
                      an estimate of people infected but not yet detected
    - I (infectious)= cumulative confirmed - R - E (active cases)
    - S             = population - E - I - R
    The four compartments always sum to the population.
    """
    if raw_df is None or len(raw_df) == 0:
        raise ValueError("no raw data available for compartment computation")
    if "cumulative_confirmed" not in raw_df.columns:
        raise ValueError("cumulative_confirmed column is required")
    if latent_days < 0:
        raise ValueError("latent_days must be non-negative")
    if population <= 0:
        raise ValueError("population must be positive")

    n = len(raw_df)
    confirmed = _cumulative_array(raw_df, "cumulative_confirmed")
    deaths = _cumulative_array(raw_df, "cumulative_deaths")
    recovered = _cumulative_array(raw_df, "cumulative_recovered")
    removed = deaths + recovered

    future = np.minimum(np.arange(n) + int(latent_days), n - 1)
    exposed = np.maximum(confirmed[future] - confirmed, 0.0)
    infected = np.maximum(confirmed - removed - exposed, 0.0)
    susceptible = population - exposed - infected - removed
    if np.any(susceptible < 0):
        logger.warning("Negative susceptible counts clipped to zero; "
                       "check the population value.")
        susceptible = np.maximum(susceptible, 0.0)

    if "date" in raw_df.columns:
        dates = raw_df["date"].astype(str).to_numpy()
    else:
        dates = np.arange(n).astype(str)
    return pd.DataFrame({"date": dates, "S": susceptible, "E": exposed,
                         "I": infected, "R": removed})


def check_data_integrity(df):
    """Return a list of data integrity issues (empty when clean)."""
    issues = []
    if df is None or len(df) == 0:
        return ["data frame is empty"]
    if "cumulative_confirmed" not in df.columns:
        issues.append("missing required field: cumulative_confirmed")
    for field in KEY_FIELDS:
        if field not in df.columns:
            issues.append(f"field not found: {field}")
            continue
        raw_values = df[field]
        numeric = pd.to_numeric(raw_values, errors="coerce")
        bad = int(numeric.isna().sum() - raw_values.isna().sum())
        if bad > 0:
            issues.append(f"{field}: {bad} non-numeric value(s)")
        if (numeric < 0).any():
            issues.append(f"{field}: negative values present")
        if (numeric.diff().dropna() < 0).any():
            issues.append(f"{field}: cumulative values decrease somewhere")
    if "date" in df.columns:
        parsed = pd.to_datetime(df["date"], errors="coerce")
        if parsed.isna().any():
            issues.append("date: unparseable date value(s)")
        if df["date"].duplicated().any():
            issues.append("date: duplicated dates present")
    if len(df) != EXPECTED_ROWS:
        issues.append(f"row count {len(df)} differs from expected "
                      f"{EXPECTED_ROWS}")
    return issues


def save_processed_series(df, out_dir):
    """Write s.txt, e.txt, i.txt, r.txt (lines: 'date value').

    Returns a dict compartment -> file path.
    """
    out_path = Path(out_dir)
    out_path.mkdir(parents=True, exist_ok=True)
    paths = {}
    for column, file_name in (("S", "s.txt"), ("E", "e.txt"),
                              ("I", "i.txt"), ("R", "r.txt")):
        file_path = out_path / file_name
        with open(file_path, "w", encoding="utf-8") as handle:
            handle.write("# date value\n")
            for date, value in zip(df["date"], df[column]):
                handle.write(f"{date} {float(value):.6f}\n")
        paths[column] = file_path
    return paths


def backup_file(path, backup_dir):
    """Copy ``path`` into ``backup_dir`` with a timestamp suffix.

    Returns the backup path, or None if the copy failed.
    """
    source = Path(path)
    if not source.is_file():
        logger.warning("Nothing to back up: %s not found", source)
        return None
    try:
        Path(backup_dir).mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        target = Path(backup_dir) / f"{source.stem}_{stamp}{source.suffix}"
        shutil.copy2(source, target)
        return target
    except OSError as exc:
        logger.error("Backup of %s failed: %s", source, exc)
        return None
