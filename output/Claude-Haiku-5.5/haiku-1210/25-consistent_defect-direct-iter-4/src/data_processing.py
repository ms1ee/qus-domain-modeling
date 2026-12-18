"""Loading, column-name matching, preprocessing and export of COVID-19 data.

The Hubei Province Excel file is read with pandas. Column headers may use mixed
Chinese/English names, underscores, spaces, hyphens or different letter cases;
they are normalised and matched against a dictionary of known aliases, with a
fuzzy fallback. Every matching decision is recorded in ``match_log``.
"""

import difflib
import logging
import re
from pathlib import Path

import numpy as np
import pandas as pd

from validation import check_data_integrity

logger = logging.getLogger(__name__)

REQUIRED_FIELDS = ("date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
NUMERIC_FIELDS = REQUIRED_FIELDS[1:]

FIELD_ALIASES = {
    "date": [
        "date", "dates", "report date", "report_date", "stat_date", "statistics date",
        "time", "day", "日期", "数据日期", "统计日期",
    ],
    "cumulative_confirmed": [
        "cumulative confirmed", "cumulative_confirmed", "confirmed_cumulative",
        "total_confirmed", "cum_confirmed", "confirmed total", "累计确诊", "累计确诊病例", "累计确诊人数",
    ],
    "cumulative_deaths": [
        "cumulative deaths", "total_deaths", "deaths_cumulative", "cum_deaths",
        "death total", "累计死亡", "累计死亡病例", "死亡累计",
    ],
    "cumulative_recovered": [
        "cumulative recovered", "cumulative_discharged", "total_recovered",
        "recovered_cumulative", "cum_recovered", "cumulative cured", "累计治愈", "累计出院",
        "累计治愈出院", "治愈累计",
    ],
}

STATE_FILES = {"S": "s.txt", "E": "e.txt", "I": "i.txt", "R": "r.txt"}


def normalize_column_name(name):
    """Normalise a column header: split camel case, lower-case, unify separators."""
    text = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", str(name).strip())
    text = text.lower()
    text = re.sub(r"[\s\-\./]+", "_", text)
    text = re.sub(r"_+", "_", text).strip("_")
    return text


def match_columns(columns):
    """Match raw column names to canonical field names.

    Returns
    -------
    mapping : dict
        canonical field -> original column name.
    log : list[str]
        Detailed matching log.
    accuracy : float
        Percentage (0-100) of required fields that were matched.
    """
    alias_index = {}
    for canonical, aliases in FIELD_ALIASES.items():
        alias_index[normalize_column_name(canonical)] = canonical
        for alias in aliases:
            alias_index[normalize_column_name(alias)] = canonical

    mapping, log = {}, []
    for column in columns:
        norm = normalize_column_name(column)
        canonical, method = None, ""
        if norm in alias_index:
            canonical, method = alias_index[norm], "normalised exact match"
        else:
            close = difflib.get_close_matches(norm, list(alias_index), n=1, cutoff=0.8)
            if close:
                canonical = alias_index[close[0]]
                method = f"fuzzy match against '{close[0]}'"
        if canonical is None:
            log.append(f"column '{column}': no matching field")
            continue
        if canonical in mapping:
            log.append(f"column '{column}' -> '{canonical}': skipped, already mapped to '{mapping[canonical]}'")
            continue
        mapping[canonical] = column
        log.append(f"column '{column}' -> '{canonical}' via {method}")

    missing = [field for field in REQUIRED_FIELDS if field not in mapping]
    accuracy = 100.0 * (len(REQUIRED_FIELDS) - len(missing)) / len(REQUIRED_FIELDS)
    log.append(f"mapping accuracy: {accuracy:.1f}%; missing fields: {missing if missing else 'none'}")
    return mapping, log, accuracy


class DataProcessor:
    """Load, clean and preprocess the cumulative COVID-19 series."""

    def __init__(self):
        self.raw_data = None          # cleaned table with canonical column names
        self.column_mapping = {}
        self.match_log = []
        self.match_accuracy = 0.0
        self.integrity_issues = []
        self.processed_data = None

    # ------------------------------------------------------------------
    # Loading
    # ------------------------------------------------------------------
    @staticmethod
    def _read_table(path):
        """Read an Excel or CSV file into a DataFrame (raises on unsupported types)."""
        suffix = path.suffix.lower()
        if suffix in (".xlsx", ".xlsm", ".xls"):
            return pd.read_excel(path)
        if suffix == ".csv":
            for encoding in ("utf-8-sig", "gbk"):
                try:
                    return pd.read_csv(path, encoding=encoding)
                except UnicodeDecodeError:
                    continue
            return None
        raise ValueError(f"unsupported file type '{suffix}'")

    def load_raw_data(self, path):
        """Load the data file.

        Returns True on success. Returns False and leaves ``raw_data`` as None
        if the file cannot be read or the required fields cannot be matched.
        """
        self.raw_data = None
        path = Path(path)
        if not path.is_file():
            logger.error("data file not found: %s", path)
            return False
        try:
            df = self._read_table(path)
        except Exception as exc:  # pandas/openpyxl raise many exception types
            logger.error("cannot read data file %s: %s", path, exc)
            return False
        if df is None or df.empty:
            logger.error("data file %s is empty or unreadable", path)
            return False

        mapping, log, accuracy = match_columns([str(c) for c in df.columns])
        self.column_mapping, self.match_log, self.match_accuracy = mapping, log, accuracy
        for line in log:
            logger.info("column matching: %s", line)

        missing = [field for field in REQUIRED_FIELDS if field not in mapping]
        if missing:
            logger.error("required fields could not be matched: %s", missing)
            return False

        table = df[[mapping[field] for field in REQUIRED_FIELDS]].copy()
        table.columns = list(REQUIRED_FIELDS)
        table["date"] = pd.to_datetime(table["date"], errors="coerce")
        bad_dates = int(table["date"].isna().sum())
        if bad_dates:
            logger.warning("dropping %d rows with unparseable dates", bad_dates)
        table = table.dropna(subset=["date"])
        for field in NUMERIC_FIELDS:
            table[field] = pd.to_numeric(table[field], errors="coerce")
        table = table.sort_values("date").drop_duplicates("date").reset_index(drop=True)

        # Abnormal data handling: fill gaps by interpolation and enforce that
        # cumulative series never decrease.
        table[list(NUMERIC_FIELDS)] = table[list(NUMERIC_FIELDS)].interpolate(limit_direction="both")
        for field in NUMERIC_FIELDS:
            values = table[field].fillna(0.0).clip(lower=0.0).to_numpy(dtype=float)
            table[field] = np.maximum.accumulate(values)

        if table.empty:
            logger.error("no usable rows after cleaning")
            return False

        self.raw_data = table
        self.integrity_issues = check_data_integrity(table)
        for issue in self.integrity_issues:
            logger.warning("integrity check: %s", issue)
        return True

    def save_raw_csv(self, path):
        """Store the cleaned raw table as CSV. Returns True on success."""
        if self.raw_data is None:
            return False
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self.raw_data.to_csv(path, index=False, encoding="utf-8")
        return True

    # ------------------------------------------------------------------
    # Preprocessing
    # ------------------------------------------------------------------
    def preprocess(self, population, latent_days=5):
        """Compute daily S, E, I and R series.

        Definitions (C = cumulative confirmed, D = cumulative deaths,
        Rc = cumulative recovered):
            R(t) = D(t) + Rc(t)                 removed (dead or recovered)
            I(t) = C(t) - D(t) - Rc(t)           active confirmed cases
            E(t) = C(t + L) - C(t)               cases that will be confirmed
                                                 within the latent period L
            S(t) = N - C(t) - E(t)               remaining susceptibles
        so that S + E + I + R = N on every day.

        Returns the DataFrame (also stored in ``processed_data``) or None if no
        raw data has been loaded.
        """
        if self.raw_data is None:
            logger.error("preprocess called without loaded raw data")
            return None
        if population <= 0:
            raise ValueError(f"Invalid population N={population}: must be greater than 0")
        if latent_days < 0:
            raise ValueError(f"Incorrect latent period latent_days={latent_days}: must be >= 0")

        table = self.raw_data
        n = len(table)
        confirmed = table["cumulative_confirmed"].to_numpy(dtype=float)
        deaths = table["cumulative_deaths"].to_numpy(dtype=float)
        recovered = table["cumulative_recovered"].to_numpy(dtype=float)

        shift_index = np.minimum(np.arange(n) + int(latent_days), n - 1)
        exposed = np.maximum(confirmed[shift_index] - confirmed, 0.0)
        removed = deaths + recovered
        infected = np.maximum(confirmed - deaths - recovered, 0.0)
        susceptible = np.maximum(population - confirmed - exposed, 0.0)

        self.processed_data = pd.DataFrame({
            "date": table["date"].to_numpy(),
            "S": susceptible,
            "E": exposed,
            "I": infected,
            "R": removed,
        })
        return self.processed_data

    def save_state_files(self, out_dir, processed=None):
        """Write s.txt, e.txt, i.txt and r.txt (one value per line). Returns the paths."""
        table = processed if processed is not None else self.processed_data
        if table is None:
            raise ValueError("no processed data available; call preprocess() first")
        out_dir = Path(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        written = []
        start = pd.Timestamp(table["date"].iloc[0]).date()
        end = pd.Timestamp(table["date"].iloc[-1]).date()
        for state, filename in STATE_FILES.items():
            values = table[state].to_numpy(dtype=float)
            header = f"Daily {state} series, {start} to {end}, rows={len(values)}"
            target = out_dir / filename
            np.savetxt(target, values, fmt="%.4f", header=header, comments="# ")
            written.append(target)
        return written
