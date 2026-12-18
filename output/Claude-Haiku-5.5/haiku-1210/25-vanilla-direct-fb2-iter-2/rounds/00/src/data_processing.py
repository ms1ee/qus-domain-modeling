"""Hubei COVID-19 data processing: loading, column matching, preprocessing and S/E/I/R computation."""
import difflib
import logging
import os
import re

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

CUMULATIVE_FIELDS = ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
KEY_FIELDS = ("date",) + CUMULATIVE_FIELDS

FIELD_SPECS = {
    "date": {
        "aliases": ["date", "day", "report_date", "time", "日期", "时间", "报告日期"],
        "keywords": ["date", "day", "日期", "时间"],
    },
    "cumulative_confirmed": {
        "aliases": ["cumulative_confirmed", "confirmed_cumulative", "total_confirmed",
                    "confirmed_total", "cum_confirmed", "accumulated_confirmed",
                    "cumulative_confirmed_cases", "累计确诊", "累计确诊病例", "确诊累计"],
        "keywords": ["confirm", "确诊"],
    },
    "cumulative_deaths": {
        "aliases": ["cumulative_deaths", "deaths_cumulative", "total_deaths", "deaths_total",
                    "cum_deaths", "accumulated_deaths", "cumulative_death", "累计死亡",
                    "累计死亡病例", "死亡累计"],
        "keywords": ["death", "died", "死亡"],
    },
    "cumulative_recovered": {
        "aliases": ["cumulative_recovered", "recovered_cumulative", "total_recovered",
                    "recovered_total", "cum_recovered", "cumulative_discharged",
                    "discharged_cumulative", "cumulative_cured", "累计治愈", "累计出院",
                    "出院累计", "治愈累计"],
        "keywords": ["recover", "discharg", "cure", "heal", "治愈", "出院", "痊愈"],
    },
}
CUMULATIVE_HINTS = ("cum", "total", "accum", "累计", "总计", "累积")
NON_CUMULATIVE_HINTS = ("new", "daily", "increase", "新增", "每日", "当日", "日增")


def normalize_column_name(name):
    """Normalise a column name: CamelCase split, lower case, separators -> underscore."""
    text = str(name).strip()
    text = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", text)
    text = text.lower()
    text = re.sub(r"[^\w]+", "_", text)
    text = re.sub(r"_+", "_", text).strip("_")
    return text


def _score_column(norm, field):
    """Score how well a normalised column name matches a standard field.

    Returns (score in [0, 1], method description).
    """
    spec = FIELD_SPECS[field]
    aliases = [normalize_column_name(a) for a in spec["aliases"]]
    if norm in aliases:
        return 1.0, "exact alias"
    if field != "date" and any(h in norm for h in NON_CUMULATIVE_HINTS):
        return 0.0, "rejected (non-cumulative column)"
    if any(k in norm for k in spec["keywords"]):
        score = 0.7 if field == "date" else 0.6
        if field != "date" and any(h in norm for h in CUMULATIVE_HINTS):
            score += 0.2
        return score, "keyword"
    ratio = max((difflib.SequenceMatcher(None, norm, a).ratio() for a in aliases),
                default=0.0)
    if ratio >= 0.8:
        return 0.9 * ratio, "fuzzy"
    return 0.0, "no match"


def _column_values(df, column):
    """Return a column as a numpy array (first occurrence if the name is duplicated)."""
    values = df[column]
    if isinstance(values, pd.DataFrame):
        values = values.iloc[:, 0]
    return values.to_numpy()


class DataProcessor:
    """Loads and preprocesses the Hubei COVID-19 table and derives daily S/E/I/R values."""

    def __init__(self):
        self.raw_data = None
        self.clean_data = None
        self.column_mapping = {}
        self.match_log = []
        self.mapping_accuracy = 0.0
        self.integrity_issues = []
        self.preprocess_log = []
        self.daily = None

    # ------------------------------------------------------------------
    # Loading and column matching
    # ------------------------------------------------------------------
    def match_columns(self, columns):
        """Map original column names to standard field names.

        Returns a dict {standard_field: original_column}. Every decision is recorded
        in self.match_log and mapping_accuracy is set to matched / required fields.
        """
        self.match_log = []
        candidates = []
        for col in columns:
            norm = normalize_column_name(col)
            for field in FIELD_SPECS:
                score, method = _score_column(norm, field)
                if score > 0:
                    candidates.append((score, field, col, method))
        candidates.sort(key=lambda item: -item[0])

        mapping = {}
        used = set()
        for score, field, col, method in candidates:
            if field in mapping or col in used or score < 0.5:
                continue
            mapping[field] = col
            used.add(col)
            self.match_log.append(
                f"MATCH '{col}' -> '{field}' (method={method}, score={score:.2f})")
        for field in FIELD_SPECS:
            if field not in mapping:
                self.match_log.append(f"UNMATCHED required field '{field}'")
        self.mapping_accuracy = len(mapping) / float(len(FIELD_SPECS))
        self.match_log.append(
            f"column mapping accuracy: {self.mapping_accuracy * 100:.1f}% "
            f"({len(mapping)}/{len(FIELD_SPECS)} fields)")
        for message in self.match_log:
            logger.info(message)
        return mapping

    def load_raw_data(self, path):
        """Load the Excel table and keep the key fields.

        Returns False (raw_data stays None) if the file cannot be loaded or key fields
        cannot be matched; True otherwise.
        """
        self.raw_data = None
        if not path or not os.path.isfile(path):
            logger.error("Data file not found: %s", path)
            return False
        try:
            df = pd.read_excel(path, engine="openpyxl")
        except Exception as exc:  # file corrupt, wrong format, missing openpyxl, ...
            logger.error("Failed to read Excel file %s: %s", path, exc)
            return False
        if df is None or df.empty:
            logger.error("Excel file %s contains no data", path)
            return False
        mapping = self.match_columns(list(df.columns))
        missing = [f for f in FIELD_SPECS if f not in mapping]
        if missing:
            logger.error("Cannot load data: missing key fields %s", missing)
            return False
        table = pd.DataFrame({field: _column_values(df, col) for field, col in mapping.items()})
        self.column_mapping = mapping
        self.raw_data = table[list(KEY_FIELDS)]
        self.integrity_issues = self.check_integrity(self.raw_data)
        return True

    # ------------------------------------------------------------------
    # Validation and preprocessing
    # ------------------------------------------------------------------
    def check_integrity(self, table=None):
        """Input data integrity checks. Returns a list of issue descriptions."""
        table = self.raw_data if table is None else table
        if table is None:
            return ["no data loaded"]
        issues = []
        if table.empty:
            issues.append("table is empty")
            return issues
        dates = pd.to_datetime(table["date"], errors="coerce")
        bad_dates = int(dates.isna().sum())
        if bad_dates:
            issues.append(f"{bad_dates} invalid date value(s)")
        if dates.dropna().duplicated().any():
            issues.append("duplicate dates found")
        for field in CUMULATIVE_FIELDS:
            values = pd.to_numeric(table[field], errors="coerce")
            n_missing = int(values.isna().sum())
            if n_missing:
                issues.append(f"{field}: {n_missing} missing or non-numeric value(s)")
            n_negative = int((values < 0).sum())
            if n_negative:
                issues.append(f"{field}: {n_negative} negative value(s)")
            diffs = values.diff().dropna()
            if len(diffs) and diffs.min() < 0:
                issues.append(f"{field}: cumulative series decreases")
        for message in issues:
            logger.warning("Data integrity issue: %s", message)
        return issues

    def preprocess(self):
        """Clean the raw table: parse dates, fix numbers, sort, enforce monotone cumulatives."""
        if self.raw_data is None:
            raise ValueError("No data loaded; call load_raw_data() first")
        self.preprocess_log = []
        df = self.raw_data.copy()
        df["date"] = pd.to_datetime(df["date"], errors="coerce")
        before = len(df)
        df = df[df["date"].notna()].copy()
        if len(df) < before:
            self.preprocess_log.append(f"dropped {before - len(df)} row(s) with invalid dates")
        for field in CUMULATIVE_FIELDS:
            df[field] = pd.to_numeric(df[field], errors="coerce")
            n_missing = int(df[field].isna().sum())
            if n_missing:
                self.preprocess_log.append(f"{field}: interpolated {n_missing} missing value(s)")
            df[field] = df[field].interpolate(limit_direction="both").fillna(0.0)
            n_negative = int((df[field] < 0).sum())
            if n_negative:
                self.preprocess_log.append(f"{field}: clipped {n_negative} negative value(s)")
            df[field] = df[field].clip(lower=0.0)
        df = df.sort_values("date").drop_duplicates(subset="date", keep="last")
        df = df.reset_index(drop=True)
        for field in CUMULATIVE_FIELDS:
            values = df[field].to_numpy(dtype=float)
            fixed = np.maximum.accumulate(values)
            n_changed = int(np.sum(fixed != values))
            if n_changed:
                self.preprocess_log.append(f"{field}: corrected {n_changed} non-monotone value(s)")
            df[field] = fixed
        for message in self.preprocess_log:
            logger.info("Preprocessing: %s", message)
        self.clean_data = df
        return df

    def compute_daily_seir(self, population, latent_days=5):
        """Compute daily S, E, I, R counts for the population.

        S = N - cumulative confirmed
        R = cumulative deaths + cumulative recovered
        active = confirmed - R
        E = min(active, sum of new confirmed cases over the last latent_days days)
        I = active - E
        Hence S + E + I + R = N on every day.
        Returns a dict with arrays S, E, I, R and dates.
        """
        if population is None or not np.isfinite(population) or population <= 0:
            raise ValueError("population must be a positive finite number")
        if self.clean_data is None:
            self.preprocess()
        df = self.clean_data
        confirmed = df["cumulative_confirmed"].to_numpy(dtype=float)
        deaths = df["cumulative_deaths"].to_numpy(dtype=float)
        recovered = df["cumulative_recovered"].to_numpy(dtype=float)
        if confirmed.max() > population:
            raise ValueError("population is smaller than the maximum cumulative confirmed count")
        removed = deaths + recovered
        active = np.maximum(confirmed - removed, 0.0)
        new_cases = np.maximum(np.diff(confirmed, prepend=confirmed[0]), 0.0)
        window = max(int(latent_days), 1)
        exposed_window = pd.Series(new_cases).rolling(window=window, min_periods=1).sum()
        E = np.minimum(exposed_window.to_numpy(dtype=float), active)
        I = active - E
        S = np.maximum(population - confirmed, 0.0)
        R = removed
        self.daily = {"S": S, "E": E, "I": I, "R": R, "dates": df["date"].to_numpy()}
        return self.daily

    def save_daily_files(self, daily, output_dir):
        """Write s.txt, e.txt, i.txt, r.txt (one value per day). Returns {name: path}."""
        os.makedirs(output_dir, exist_ok=True)
        paths = {}
        for key in ("S", "E", "I", "R"):
            path = os.path.join(output_dir, f"{key.lower()}.txt")
            np.savetxt(path, np.asarray(daily[key], dtype=float), fmt="%.4f")
            paths[key] = path
        logger.info("Saved daily S/E/I/R files to %s", output_dir)
        return paths
