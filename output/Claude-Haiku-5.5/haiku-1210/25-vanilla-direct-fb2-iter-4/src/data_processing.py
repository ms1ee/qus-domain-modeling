"""Loading, column-name matching, preprocessing and export of COVID-19 data.

The loader accepts Excel (.xlsx) or CSV files whose column names may mix
Chinese and English, use underscores, spaces or hyphens as separators, or differ
in letter case.  Each column is normalised (lower case, separators removed) and
matched against known synonyms first exactly and then with a fuzzy ratio.
"""

import difflib
import logging
import os
import re

import numpy as np
import pandas as pd

from io_utils import write_lines

logger = logging.getLogger(__name__)

HUBEI_POPULATION = 58_500_000
EXPECTED_ROWS = 77
MATCH_THRESHOLD = 0.85
KEY_FIELDS = ("date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
FIELD_SYNONYMS = {
    "date": ["date", "日期", "report_date", "report date", "时间", "day"],
    "cumulative_confirmed": [
        "cumulative_confirmed", "Cumulative Confirmed", "累计确诊", "累计确诊病例",
        "confirmed_cumulative", "total_confirmed", "cum-confirmed",
    ],
    "cumulative_deaths": [
        "cumulative_deaths", "Cumulative Deaths", "累计死亡", "累计死亡病例",
        "deaths_cumulative", "total_deaths",
    ],
    "cumulative_recovered": [
        "cumulative_recovered", "Cumulative Recovered", "累计治愈", "累计出院",
        "累计治愈出院", "cumulative_discharged", "recovered_cumulative", "total_recovered",
    ],
}


def normalize_column_name(name):
    """Lower-case a column name and drop separators and punctuation.

    'Cumulative_Confirmed', 'cumulative confirmed' and 'CUMULATIVE-CONFIRMED'
    all become 'cumulativeconfirmed'; Chinese characters are preserved.
    """
    text = str(name).strip().lower()
    return re.sub(r"[^0-9a-z\u4e00-\u9fff]", "", text)


def _clean_cumulative(series):
    """Numeric, gap-filled, non-negative and non-decreasing cumulative series."""
    values = pd.to_numeric(series, errors="coerce").ffill().fillna(0.0).clip(lower=0.0)
    return np.maximum.accumulate(values.to_numpy(dtype=float))


class DataProcessor:
    """Load, check and preprocess the Hubei COVID-19 data set."""

    def __init__(self, population=HUBEI_POPULATION, incubation_days=5):
        if population is None or population <= 0:
            raise ValueError("population must be a positive number")
        if incubation_days < 0:
            raise ValueError("incubation_days must be non-negative")
        self.population = float(population)
        self.incubation_days = int(incubation_days)
        self.raw_data = None
        self.daily_data = None
        self.column_mapping = {}
        self.match_log = []
        self.mapping_accuracy = 0.0
        self.integrity_issues = []

    # ------------------------------------------------------------------ loading
    def match_columns(self, columns):
        """Map original column names to standard field names.

        Returns
        -------
        (dict, list[str], float)
            mapping from original column to standard name, detailed log lines,
            and the fraction of key fields that were matched.
        """
        mapping, log, used = {}, [], set()
        for std_name, synonyms in FIELD_SYNONYMS.items():
            targets = {normalize_column_name(s): s for s in synonyms}
            chosen, method, score = None, None, 0.0
            for col in columns:
                if col in used:
                    continue
                if normalize_column_name(col) in targets:
                    chosen, method, score = col, "exact", 1.0
                    break
            if chosen is None:
                best_ratio, best_col = 0.0, None
                for col in columns:
                    key = normalize_column_name(col)
                    if col in used or not key:
                        continue
                    ratio = max(
                        difflib.SequenceMatcher(None, key, t).ratio() for t in targets
                    )
                    if ratio > best_ratio:
                        best_ratio, best_col = ratio, col
                if best_col is not None and best_ratio >= MATCH_THRESHOLD:
                    chosen, method, score = best_col, "fuzzy", best_ratio
            if chosen is None:
                log.append(f"[MISS] no column matched standard field '{std_name}'")
            else:
                mapping[chosen] = std_name
                used.add(chosen)
                log.append(f"[{method.upper()}] '{chosen}' -> '{std_name}' (score={score:.2f})")
        matched = sum(1 for f in KEY_FIELDS if f in mapping.values())
        accuracy = matched / len(KEY_FIELDS)
        log.append(f"column mapping accuracy: {accuracy:.0%} ({matched}/{len(KEY_FIELDS)} key fields)")
        return mapping, log, accuracy

    def load_raw_data(self, path):
        """Load the raw table.  Returns False (raw_data stays None) on failure."""
        self.raw_data = None
        if not path or not os.path.isfile(str(path)):
            logger.error("data file not found: %s", path)
            return False
        try:
            if str(path).lower().endswith(".csv"):
                df = pd.read_csv(path)
            else:
                df = pd.read_excel(path, engine="openpyxl")
        except Exception as exc:  # any read/parse problem means "cannot be loaded"
            logger.error("failed to read %s: %s", path, exc)
            return False
        if df.empty:
            logger.error("data file %s contains no rows", path)
            return False

        mapping, log, accuracy = self.match_columns(list(df.columns))
        self.column_mapping = mapping
        self.match_log = log
        self.mapping_accuracy = accuracy
        for line in log:
            logger.info("column matching: %s", line)

        df = df.rename(columns=mapping)
        if "date" in df.columns:
            df["date"] = pd.to_datetime(df["date"], errors="coerce")
            df = df.dropna(subset=["date"]).sort_values("date").drop_duplicates("date")
        for field in KEY_FIELDS[1:]:
            if field in df.columns:
                df[field] = pd.to_numeric(df[field], errors="coerce")
        df = df.reset_index(drop=True)
        if df.empty:
            logger.error("no usable rows remain in %s after cleaning", path)
            return False

        self.raw_data = df
        self.integrity_issues = self.check_integrity()
        return True

    def check_integrity(self):
        """Input data integrity checks; returns a list of issue descriptions."""
        if self.raw_data is None:
            return ["no data loaded"]
        df = self.raw_data
        issues = []
        for field in KEY_FIELDS:
            if field not in df.columns:
                issues.append(f"missing key field '{field}'")
                continue
            missing = int(df[field].isna().sum())
            if missing:
                issues.append(f"'{field}' has {missing} missing or non-numeric values")
            if field != "date":
                values = df[field].dropna()
                negatives = int((values < 0).sum())
                if negatives:
                    issues.append(f"'{field}' has {negatives} negative values")
                decreases = int((values.diff().dropna() < 0).sum())
                if decreases:
                    issues.append(f"'{field}' decreases {decreases} times (cumulative series expected)")
        if "date" in df.columns:
            duplicates = int(df["date"].duplicated().sum())
            if duplicates:
                issues.append(f"{duplicates} duplicated dates")
        if len(df) != EXPECTED_ROWS:
            issues.append(f"row count {len(df)} differs from expected {EXPECTED_ROWS}")
        for issue in issues:
            logger.warning("data integrity: %s", issue)
        return issues

    # ------------------------------------------------------------ preprocessing
    def compute_daily_series(self):
        """Compute daily S, E, I, R values from the cumulative data.

        I = confirmed - deaths - recovered (active infectious cases)
        R = deaths + recovered (removed)
        E = confirmed cases appearing within the next ``incubation_days`` days
            (estimated exposed, not yet confirmed)
        S = population - confirmed - E

        Returns
        -------
        pandas.DataFrame with columns date, S, E, I, R.
        """
        if self.raw_data is None:
            raise ValueError("no raw data loaded; call load_raw_data first")
        df = self.raw_data
        missing = [f for f in KEY_FIELDS[1:] if f not in df.columns]
        if missing:
            raise ValueError(f"cannot compute daily series, missing fields: {missing}")

        confirmed = _clean_cumulative(df["cumulative_confirmed"])
        deaths = _clean_cumulative(df["cumulative_deaths"])
        recovered = _clean_cumulative(df["cumulative_recovered"])
        n = len(confirmed)
        future_idx = np.minimum(np.arange(n) + self.incubation_days, n - 1)

        exposed = np.clip(confirmed[future_idx] - confirmed, 0.0, None)
        infectious = np.clip(confirmed - deaths - recovered, 0.0, None)
        removed = deaths + recovered
        susceptible = np.clip(self.population - confirmed - exposed, 0.0, None)

        if "date" in df.columns:
            dates = df["date"].reset_index(drop=True)
        else:
            dates = pd.Series(np.arange(n))
        self.daily_data = pd.DataFrame(
            {"date": dates, "S": susceptible, "E": exposed, "I": infectious, "R": removed}
        )
        return self.daily_data

    def get_series(self):
        """Return the daily series as numpy arrays keyed by 'S', 'E', 'I', 'R'."""
        if self.daily_data is None:
            raise ValueError("daily series not computed; call compute_daily_series first")
        return {k: self.daily_data[k].to_numpy(dtype=float) for k in ("S", "E", "I", "R")}

    def save_processed(self, directory):
        """Write standardised text files s.txt, i.txt, r.txt and e.txt."""
        if self.daily_data is None:
            raise ValueError("daily series not computed; call compute_daily_series first")
        paths = []
        for name, column in (("s", "S"), ("i", "I"), ("r", "R"), ("e", "E")):
            lines = ["# date\tvalue"]
            for date, value in zip(self.daily_data["date"], self.daily_data[column]):
                if isinstance(date, (int, np.integer)):
                    label = str(int(date))
                else:
                    label = pd.Timestamp(date).strftime("%Y-%m-%d")
                lines.append(f"{label}\t{value:.4f}")
            path = os.path.join(str(directory), f"{name}.txt")
            paths.append(write_lines(path, lines))
        return paths
