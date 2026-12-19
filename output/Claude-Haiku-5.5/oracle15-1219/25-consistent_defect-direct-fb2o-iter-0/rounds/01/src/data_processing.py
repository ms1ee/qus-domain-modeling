"""Data loading, column-name matching, integrity checks and preprocessing."""

import difflib
import logging
import os
import re

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

STANDARD_FIELDS = ("date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")

FIELD_ALIASES = {
    "date": ["date", "Date", "日期", "report date", "report_date", "time", "day", "dt"],
    "cumulative_confirmed": [
        "cumulative_confirmed", "cumulative confirmed", "CumulativeConfirmed",
        "confirmed_cumulative", "total_confirmed", "confirmed_cases", "ConfirmedCases",
        "累计确诊", "累计确诊病例", "累计确诊人数", "confirmed",
    ],
    "cumulative_deaths": [
        "cumulative_deaths", "Cumulative Deaths", "total_deaths", "cumulative_death",
        "deaths", "累计死亡", "累计死亡病例", "死亡",
    ],
    "cumulative_recovered": [
        "cumulative_recovered", "cumulative recovered", "total_recovered",
        "recovered", "cumulative_cured", "cured", "discharged", "累计治愈",
        "累计出院", "治愈", "出院",
    ],
}

# Columns describing daily increments are never mapped to cumulative fields.
EXCLUDED_WORDS = ("daily", "new", "increase", "increment", "per", "新增", "每日")
FUZZY_THRESHOLD = 0.75


def normalize_column_name(name):
    """Lower-case a column name and unify separators (spaces, '-', '.', '/')."""
    text = str(name).strip().lower()
    text = re.sub(r"[\s\-\./\\]+", "_", text)
    text = re.sub(r"[^0-9a-z_\u4e00-\u9fff]", "", text)
    return text.strip("_")


def _compact(name):
    """Normalised name without underscores, used for comparisons."""
    return normalize_column_name(name).replace("_", "")


def _is_excluded(key):
    """True when a compact column key describes an increment, not a total."""
    return any(word in key for word in EXCLUDED_WORDS)


def _read_csv(path):
    """Read a CSV file trying UTF-8 first and GBK as fallback."""
    for encoding in ("utf-8-sig", "gbk"):
        try:
            return pd.read_csv(path, encoding=encoding)
        except UnicodeDecodeError:
            continue
    raise ValueError(f"Cannot decode CSV file {path}")


class DataProcessor:
    """Loads epidemic data and produces daily compartment series.

    Attributes:
        raw_data: pandas.DataFrame with columns date, cumulative_confirmed,
            cumulative_deaths, cumulative_recovered, or None if not loaded.
        match_log: list of column-matching decisions.
        mapping_accuracy: percentage of standard fields matched.
        column_mapping: standard field -> original column name.
    """

    def __init__(self):
        self.raw_data = None
        self.raw_columns = []
        self.column_mapping = {}
        self.match_log = []
        self.mapping_accuracy = 0.0
        self.integrity_issues = []

    def _log(self, message):
        """Record a message in the match log and the module logger."""
        self.match_log.append(message)
        logger.info(message)

    def match_columns(self, columns):
        """Map original column names to the standard fields.

        Matching passes: (1) exact match after normalisation, (2) containment
        of an alias in the column name, (3) fuzzy similarity. Each column is
        used at most once.

        Returns:
            dict standard field -> original column name.
        """
        self.match_log = []
        columns = list(columns)
        compact = {col: _compact(col) for col in columns}
        mapping = {}
        used = set()

        # Pass 1: exact match on normalised names.
        for field in STANDARD_FIELDS:
            alias_keys = {_compact(a) for a in FIELD_ALIASES[field]}
            for col in columns:
                if col not in used and compact[col] in alias_keys:
                    mapping[field] = col
                    used.add(col)
                    self._log(f"MATCH exact: '{col}' -> {field}")
                    break

        # Pass 2 and 3: substring containment, then fuzzy similarity.
        for field in STANDARD_FIELDS:
            if field in mapping:
                continue
            alias_keys = [_compact(a) for a in FIELD_ALIASES[field]]
            best_col, best_len = None, 0
            for col in columns:
                key = compact[col]
                if col in used or _is_excluded(key):
                    continue
                for alias in alias_keys:
                    if len(alias) >= 2 and alias in key and len(alias) > best_len:
                        best_col, best_len = col, len(alias)
            method = "substring"
            if best_col is None:
                method = "fuzzy"
                best_ratio = 0.0
                for col in columns:
                    key = compact[col]
                    if col in used or _is_excluded(key):
                        continue
                    ratio = max(
                        difflib.SequenceMatcher(None, key, alias).ratio()
                        for alias in alias_keys
                    )
                    if ratio > best_ratio:
                        best_col, best_ratio = col, ratio
                if best_col is not None and best_ratio < FUZZY_THRESHOLD:
                    best_col = None
            if best_col is not None:
                mapping[field] = best_col
                used.add(best_col)
                self._log(f"MATCH {method}: '{best_col}' -> {field}")
            else:
                self._log(f"NO MATCH found for standard field {field}")

        self.column_mapping = mapping
        self.mapping_accuracy = 100.0 * len(mapping) / len(STANDARD_FIELDS)
        if self.mapping_accuracy < 90.0:
            logger.warning("Column mapping accuracy %.1f%% is below 90%%", self.mapping_accuracy)
        return mapping

    def load_raw_data(self, path):
        """Load an Excel or CSV file and standardise its key fields.

        Returns:
            True on success; False (with raw_data left as None) if the file
            cannot be loaded or required fields cannot be matched.
        """
        self.raw_data = None
        if not path or not os.path.isfile(path):
            logger.error("Data file not found: %s", path)
            return False
        ext = os.path.splitext(path)[1].lower()
        try:
            if ext in (".xlsx", ".xls"):
                df = pd.read_excel(path)
            elif ext == ".csv":
                df = _read_csv(path)
            else:
                logger.error("Unsupported data file type: %s", ext)
                return False
        except Exception as exc:  # pandas/openpyxl raise many exception types
            logger.error("Failed to read %s: %s", path, exc)
            return False
        if df is None or df.empty:
            logger.error("Data file %s contains no rows", path)
            return False

        self.raw_columns = list(df.columns)
        mapping = self.match_columns(self.raw_columns)
        missing = [f for f in STANDARD_FIELDS if f not in mapping]
        if missing:
            logger.error("Required fields could not be matched: %s", ", ".join(missing))
            return False

        table = df[[mapping[f] for f in STANDARD_FIELDS]].copy()
        table.columns = list(STANDARD_FIELDS)
        try:
            table = self._clean(table)
        except Exception as exc:
            logger.error("Data cleaning failed: %s", exc)
            return False
        if table.empty:
            logger.error("No valid rows remain after cleaning")
            return False
        self.raw_data = table
        self.check_integrity()
        return True

    def _clean(self, table):
        """Parse types, handle missing values and enforce monotone totals."""
        table["date"] = pd.to_datetime(table["date"], errors="coerce")
        bad_dates = int(table["date"].isna().sum())
        if bad_dates:
            self._log(f"Dropped {bad_dates} row(s) with unparseable dates")
            table = table[table["date"].notna()]

        value_cols = list(STANDARD_FIELDS[1:])
        for col in value_cols:
            table[col] = pd.to_numeric(table[col], errors="coerce")
        missing = int(table[value_cols].isna().sum().sum())
        if missing:
            self._log(f"Filled {missing} missing numeric value(s) by interpolation")
            table[value_cols] = table[value_cols].interpolate(limit_direction="both").fillna(0.0)

        table = table.sort_values("date").drop_duplicates(subset="date", keep="last")
        for col in value_cols:
            values = table[col].to_numpy(dtype=float)
            fixed = np.maximum.accumulate(np.maximum(values, 0.0))
            changes = int(np.sum(fixed != values))
            if changes:
                self._log(f"Corrected {changes} non-monotone or negative value(s) in {col}")
            table[col] = fixed
        return table.reset_index(drop=True)

    def check_integrity(self):
        """Run integrity checks on the loaded data.

        Returns:
            list of issue descriptions (empty when the data is clean).
        """
        if self.raw_data is None:
            self.integrity_issues = ["no data loaded"]
            return self.integrity_issues
        df = self.raw_data
        value_cols = list(STANDARD_FIELDS[1:])
        issues = []
        if df["date"].duplicated().any():
            issues.append("duplicate dates present")
        if (df[value_cols] < 0).any().any():
            issues.append("negative cumulative values present")
        if (df["cumulative_deaths"] + df["cumulative_recovered"] > df["cumulative_confirmed"]).any():
            issues.append("deaths + recovered exceed confirmed cases on some dates")
        gaps = df["date"].diff().dt.days.dropna()
        if (gaps != 1).any():
            issues.append(f"{int((gaps != 1).sum())} non-consecutive date step(s)")
        if len(df) < 3:
            issues.append("fewer than three observations")
        self.integrity_issues = issues
        for issue in issues:
            logger.warning("Integrity issue: %s", issue)
        return issues

    def compute_compartments(self, population, latent_period=5):
        """Compute daily S, E, I, R series from the cumulative data.

        Definitions:
            I(t) = confirmed(t) - deaths(t) - recovered(t)   (active cases)
            R(t) = deaths(t) + recovered(t)
            E(t) = confirmed(t + L) - confirmed(t)            (proxy for the
                   exposed population that will be confirmed within the latent
                   period L)
            S(t) = N - confirmed(t) - E(t)
        so that S + E + I + R = N at every day.

        Returns:
            dict with keys "date" (list of str), "S", "E", "I", "R" (numpy arrays).
        """
        if self.raw_data is None:
            raise ValueError("No data loaded; call load_raw_data() first")
        N = float(population)
        if N <= 0:
            raise ValueError(f"Population must be positive, got {population}")
        confirmed = self.raw_data["cumulative_confirmed"].to_numpy(dtype=float)
        deaths = self.raw_data["cumulative_deaths"].to_numpy(dtype=float)
        recovered = self.raw_data["cumulative_recovered"].to_numpy(dtype=float)
        n = len(confirmed)
        lag = max(int(latent_period), 1)

        I = np.maximum(confirmed - deaths - recovered, 0.0)
        R = deaths + recovered
        idx = np.minimum(np.arange(n) + lag, n - 1)
        E = np.maximum(confirmed[idx] - confirmed, 0.0)
        S = np.maximum(N - confirmed - E, 0.0)
        dates = self.raw_data["date"].dt.strftime("%Y-%m-%d").tolist()
        return {"date": dates, "S": S, "E": E, "I": I, "R": R}

    @staticmethod
    def save_series(values, path, fmt="%.6f"):
        """Write a one-value-per-line text file."""
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        np.savetxt(path, np.asarray(values, dtype=float), fmt=fmt)

    def save_raw_csv(self, path):
        """Save the standardised raw data as CSV."""
        if self.raw_data is None:
            raise ValueError("No data loaded")
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        self.raw_data.to_csv(path, index=False, encoding="utf-8-sig")
