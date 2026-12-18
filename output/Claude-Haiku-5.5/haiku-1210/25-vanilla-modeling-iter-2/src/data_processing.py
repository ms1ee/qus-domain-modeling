"""Loading, column matching, cleaning and preprocessing of the Hubei COVID-19 Excel data."""

import datetime
import difflib
import os
import re

import numpy as np
import pandas as pd

from config import HUBEI_POPULATION

STANDARD_COLUMNS = ("date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
NUMERIC_COLUMNS = STANDARD_COLUMNS[1:]
EXPECTED_ROWS = 77

COLUMN_ALIASES = {
    "date": ["date", "dates", "report_date", "day", "日期", "时间", "统计日期"],
    "cumulative_confirmed": [
        "cumulative_confirmed", "cumulative confirmed", "confirmed_cumulative",
        "total_confirmed", "confirmed", "累计确诊", "累计确诊病例", "确诊累计",
    ],
    "cumulative_deaths": [
        "cumulative_deaths", "cumulative deaths", "total_deaths", "deaths",
        "death", "累计死亡", "累计死亡病例",
    ],
    "cumulative_recovered": [
        "cumulative_recovered", "cumulative recovered", "recovered",
        "cumulative_discharged", "discharged", "cured", "累计治愈", "累计出院",
        "累计治愈出院",
    ],
}

NEGATIVE_TOKENS = ("new", "daily", "increase", "新增", "每日")
ACCEPT_THRESHOLD = 0.85


def normalize_column_name(name):
    """Lower-case a column name and replace separators and punctuation with underscores."""
    text = str(name).strip().lower()
    text = re.sub(r"[^0-9a-z\u4e00-\u9fff]+", "_", text)
    return text.strip("_")


def _compact(name):
    """Normalized name without underscores (used for robust comparisons)."""
    return normalize_column_name(name).replace("_", "")


class DataProcessor:
    """Loads the epidemic Excel file, matches column names and derives S, E, I, R series."""

    def __init__(self):
        self.raw_data = None
        self.compartments = None
        self.column_mappings = {}
        self.mapping_accuracy = 0.0
        self.source_path = None
        self._log = []

    def _log_message(self, message):
        stamp = datetime.datetime.now().isoformat(timespec="seconds")
        self._log.append(f"{stamp} {message}")

    def get_matching_log(self):
        """Return the accumulated log messages (matching, cleaning and loading)."""
        return list(self._log)

    def _score(self, standard, column):
        """Similarity score (0..1) between a source column and a standard field."""
        column_key = _compact(column)
        best_score, best_method = 0.0, "none"
        for alias in COLUMN_ALIASES[standard]:
            alias_key = _compact(alias)
            if not alias_key or not column_key:
                continue
            if (any(tok in column_key for tok in NEGATIVE_TOKENS)
                    and not any(tok in alias_key for tok in NEGATIVE_TOKENS)):
                continue  # e.g. "new confirmed" is a daily series, not cumulative
            if column_key == alias_key:
                score, method = 1.0, "exact"
            elif min(len(alias_key), len(column_key)) >= 5 and (
                    alias_key in column_key or column_key in alias_key):
                score, method = 0.95, "partial"
            else:
                score = difflib.SequenceMatcher(None, column_key, alias_key).ratio()
                method = "fuzzy"
            if score > best_score:
                best_score, best_method = score, method
        return best_score, best_method

    def match_columns(self, columns):
        """Map source column names to the standard fields.

        Returns a dict {standard_field: (source_column, score)} and logs every decision.
        ``mapping_accuracy`` is the mean match score over the four standard fields.
        """
        columns = [str(c) for c in columns]
        self._log_message(f"matching {len(columns)} source columns: {columns}")
        mappings = {}
        used = set()
        for standard in STANDARD_COLUMNS:
            best_col, best_score, best_method = None, 0.0, "none"
            for column in columns:
                if column in used:
                    continue
                score, method = self._score(standard, column)
                if score > best_score:
                    best_col, best_score, best_method = column, score, method
            if best_col is None or best_score < ACCEPT_THRESHOLD:
                self._log_message(f"no acceptable source column for field '{standard}'")
                continue
            mappings[standard] = (best_col, best_score)
            used.add(best_col)
            self._log_message(f"matched '{best_col}' -> '{standard}' "
                              f"({best_method}, score={best_score:.2f})")
        self.column_mappings = mappings
        self.mapping_accuracy = sum(score for _, score in mappings.values()) / len(STANDARD_COLUMNS)
        self._log_message(f"matched {len(mappings)}/{len(STANDARD_COLUMNS)} fields, "
                          f"mapping accuracy {self.mapping_accuracy:.2%}")
        return mappings

    def load_raw_data(self, path):
        """Load the Excel file and standardise its key columns.

        Returns True on success. Returns False (raw_data stays None) if the file cannot be
        read, is empty, or lacks one of the required fields.
        """
        self.raw_data = None
        self.source_path = str(path)
        self._log_message(f"loading '{path}'")
        if not os.path.exists(path):
            self._log_message("error: file does not exist")
            return False
        try:
            table = pd.read_excel(path, engine="openpyxl")
        except Exception as exc:  # any read failure is reported, never raised
            self._log_message(f"error: cannot read Excel file: {exc}")
            return False
        if table.empty:
            self._log_message("error: Excel sheet is empty")
            return False
        self._log_message(f"loaded table with {table.shape[0]} rows x {table.shape[1]} columns")
        table.columns = [str(c) for c in table.columns]
        mappings = self.match_columns(list(table.columns))
        missing = [field for field in STANDARD_COLUMNS if field not in mappings]
        if missing:
            self._log_message(f"error: required fields missing: {missing}")
            return False
        rename = {source: standard for standard, (source, _) in mappings.items()}
        table = table.rename(columns=rename)
        try:
            self.raw_data = self._clean(table)
        except (ValueError, KeyError, TypeError) as exc:
            self._log_message(f"error: cleaning failed: {exc}")
            self.raw_data = None
            return False
        self._log_message(f"raw data ready: {len(self.raw_data)} daily records")
        return True

    def _clean(self, table):
        """Parse dates, coerce numbers, fill gaps, enforce non-negative monotone series."""
        df = table.copy()
        df["date"] = pd.to_datetime(df["date"], errors="coerce")
        bad_dates = int(df["date"].isna().sum())
        if bad_dates:
            self._log_message(f"warning: dropping {bad_dates} rows with invalid dates")
            df = df.dropna(subset=["date"])
        df = df.sort_values("date").drop_duplicates(subset="date", keep="last")
        for column in NUMERIC_COLUMNS:
            df[column] = pd.to_numeric(df[column], errors="coerce")
            missing = int(df[column].isna().sum())
            if missing:
                self._log_message(f"warning: {missing} missing values in '{column}', interpolated")
                df[column] = df[column].interpolate(limit_direction="both").fillna(0)
            negatives = int((df[column] < 0).sum())
            if negatives:
                self._log_message(f"warning: {negatives} negative values in '{column}' clipped to 0")
                df[column] = df[column].clip(lower=0)
            if not df[column].is_monotonic_increasing:
                self._log_message(f"warning: '{column}' is not cumulative; applying running maximum")
                df[column] = df[column].cummax()
        df = df.reset_index(drop=True)
        if df.empty:
            raise ValueError("no valid records remain after cleaning")
        if len(df) != EXPECTED_ROWS:
            self._log_message(f"note: expected {EXPECTED_ROWS} rows, found {len(df)}")
        return df

    def get_dataset_info(self):
        """Return (source path, row count, column count) of the loaded table."""
        if self.raw_data is None:
            return None
        return self.source_path, len(self.raw_data), self.raw_data.shape[1]

    def compute_compartments(self, population=HUBEI_POPULATION, lead_days=5):
        """Derive daily S, E, I, R series from the cumulative data.

        R = cumulative deaths + cumulative recovered
        I = cumulative confirmed - R (active confirmed cases)
        E = confirmed cases expected within ``lead_days`` days (proxy for the exposed)
        S = N - cumulative confirmed - E
        Returns a DataFrame with columns date, S, E, I, R.
        """
        if self.raw_data is None:
            raise ValueError("no data loaded; call load_raw_data() first")
        total = float(population)
        if total <= 0:
            raise ValueError("population must be positive")
        lead = max(0, int(lead_days))
        df = self.raw_data
        confirmed = df["cumulative_confirmed"].to_numpy(dtype=float)
        removed = df["cumulative_deaths"].to_numpy(dtype=float) + \
            df["cumulative_recovered"].to_numpy(dtype=float)
        infected = np.maximum(confirmed - removed, 0.0)
        index = np.minimum(np.arange(len(confirmed)) + lead, len(confirmed) - 1)
        exposed = np.maximum(confirmed[index] - confirmed, 0.0)
        susceptible = np.maximum(total - confirmed - exposed, 0.0)
        self.compartments = pd.DataFrame({
            "date": df["date"].to_numpy(),
            "S": susceptible,
            "E": exposed,
            "I": infected,
            "R": removed,
        })
        self._log_message(f"computed compartments for {len(self.compartments)} days")
        return self.compartments

    def save_compartment_files(self, directory):
        """Write s.txt, i.txt, r.txt and e.txt (one value per day) into ``directory``."""
        if self.compartments is None:
            raise ValueError("compartments not computed; call compute_compartments() first")
        os.makedirs(directory, exist_ok=True)
        paths = {}
        for key, filename in (("S", "s.txt"), ("I", "i.txt"), ("R", "r.txt"), ("E", "e.txt")):
            path = os.path.join(directory, filename)
            np.savetxt(path, self.compartments[key].to_numpy(dtype=float), fmt="%.4f",
                       header=f"daily {key} values for Hubei Province", comments="# ")
            paths[key] = path
        self._log_message(f"saved compartment files to '{directory}'")
        return paths
