"""Loading, automatic column matching, cleaning and compartment preprocessing of COVID-19 data."""

import logging
import os
import re
import unicodedata
from difflib import SequenceMatcher

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

STANDARD_FIELDS = ("date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
NUMERIC_FIELDS = STANDARD_FIELDS[1:]
MATCH_THRESHOLD = 0.6
DEFAULT_POPULATION = 58_500_000

FIELD_ALIASES = {
    "date": ["date", "日期", "report_date", "stat_date", "time", "day"],
    "cumulative_confirmed": ["cumulative_confirmed", "累计确诊", "累计确诊病例", "total_confirmed",
                             "confirmed_cumulative", "cum_confirmed"],
    "cumulative_deaths": ["cumulative_deaths", "累计死亡", "累计死亡病例", "total_deaths",
                          "deaths_cumulative", "cum_deaths"],
    "cumulative_recovered": ["cumulative_recovered", "累计治愈", "累计出院", "total_recovered",
                             "recovered_cumulative", "cum_recovered", "discharged_cumulative"],
}
FIELD_KEYWORDS = {
    "date": ["date", "日期"],
    "cumulative_confirmed": ["confirm", "确诊"],
    "cumulative_deaths": ["death", "died", "死亡"],
    "cumulative_recovered": ["recover", "cure", "discharg", "治愈", "出院"],
}
CUMULATIVE_MARKERS = ("cumulat", "cum", "total", "累计")
DAILY_MARKERS = ("daily", "new", "increase", "新增", "当日", "每日")


def normalize_name(name):
    """Normalise a column name: NFKC, lower case, separators to underscores, no symbols."""
    text = unicodedata.normalize("NFKC", str(name)).strip().lower()
    text = re.sub(r"[\s\-./]+", "_", text)
    text = re.sub(r"[^0-9a-z_\u4e00-\u9fff]", "", text)
    return text.strip("_")


def _compact(name):
    """Name without separators, so 'Cumulative Confirmed' equals 'cumulative_confirmed'."""
    return normalize_name(name).replace("_", "")


def _score_column(column, field):
    """Return (score in [0, 1], method description) for matching column to a standard field."""
    key = _compact(column)
    best, method = 0.0, "no match"
    for alias in FIELD_ALIASES[field]:
        alias_key = _compact(alias)
        if key == alias_key:
            return 1.0, f"exact alias '{alias}'"
        ratio = SequenceMatcher(None, key, alias_key).ratio()
        if ratio > best:
            best, method = ratio, f"fuzzy alias '{alias}'"
    norm = normalize_name(column)
    if any(keyword in norm for keyword in FIELD_KEYWORDS[field]):
        keyword_score = 0.85
        if field != "date":
            if any(marker in norm for marker in CUMULATIVE_MARKERS):
                keyword_score += 0.05
            if any(marker in norm for marker in DAILY_MARKERS):
                keyword_score -= 0.4
        if keyword_score > best:
            best, method = keyword_score, "keyword"
    return best, method


class DataProcessor:
    """Load Hubei COVID-19 data, match columns, clean it and derive S, E, I, R series."""

    def __init__(self):
        self.raw_data = None
        self.match_log = []
        self.column_mapping = {}
        self.mapping_accuracy = 0.0
        self.integrity_issues = []
        self.source_path = None
        self.compartments = None
        self.population = None

    def match_columns(self, columns):
        """Map source column names to standard fields; returns dict field -> column."""
        candidates = []
        for column in columns:
            for field in STANDARD_FIELDS:
                score, method = _score_column(column, field)
                candidates.append((score, str(column), field, method))
        candidates.sort(key=lambda item: item[0], reverse=True)
        mapping, used = {}, set()
        log = []
        for score, column, field, method in candidates:
            if score < MATCH_THRESHOLD:
                break
            if field in mapping or column in used:
                continue
            mapping[field] = column
            used.add(column)
            log.append(f"MATCH '{column}' -> '{field}' (score={score:.2f}, {method})")
        for field in STANDARD_FIELDS:
            if field not in mapping:
                log.append(f"NO MATCH for standard field '{field}'")
        self.match_log = log
        self.column_mapping = mapping
        self.mapping_accuracy = len(mapping) / len(STANDARD_FIELDS)
        for line in log:
            logger.info(line)
        return mapping

    def load_raw_data(self, path):
        """Load an .xlsx or .csv file. Returns False (raw_data None) if it cannot be loaded."""
        self.raw_data = None
        self.match_log = []
        self.column_mapping = {}
        self.mapping_accuracy = 0.0
        self.integrity_issues = []
        self.source_path = path
        try:
            ext = os.path.splitext(str(path))[1].lower()
            if ext == ".xlsx":
                df = pd.read_excel(path, engine="openpyxl")
            elif ext == ".csv":
                df = pd.read_csv(path)
            else:
                logger.error("unsupported file type '%s' (expected .xlsx or .csv)", ext)
                return False
        except Exception as exc:  # any read failure means the file cannot be loaded
            logger.error("failed to read '%s': %s", path, exc)
            return False
        if df is None or df.empty:
            logger.error("file '%s' contains no data", path)
            return False

        mapping = self.match_columns(list(df.columns))
        if "date" not in mapping or "cumulative_confirmed" not in mapping:
            logger.error("required fields (date, cumulative_confirmed) could not be matched")
            return False

        table = pd.DataFrame()
        for field in STANDARD_FIELDS:
            if field in mapping:
                table[field] = df[mapping[field]].to_numpy()
            else:
                logger.warning("field '%s' missing in source; filled with 0", field)
                table[field] = 0.0
        cleaned = self._clean_table(table)
        if cleaned is None:
            logger.error("no valid rows remain after cleaning '%s'", path)
            return False
        self.raw_data = cleaned
        return True

    def _clean_table(self, table):
        """Integrity checks and cleaning: dates, missing values, negatives, monotonicity."""
        issues = []
        table = table.copy()
        table["date"] = pd.to_datetime(table["date"], errors="coerce")
        bad_dates = int(table["date"].isna().sum())
        if bad_dates:
            issues.append(f"{bad_dates} row(s) with unparseable date dropped")
        table = table.dropna(subset=["date"])
        for col in NUMERIC_FIELDS:
            table[col] = pd.to_numeric(table[col], errors="coerce")
            missing = int(table[col].isna().sum())
            if missing:
                issues.append(f"{missing} missing value(s) in {col} filled by forward fill / 0")
        table = table.sort_values("date").drop_duplicates(subset="date", keep="last")
        table[list(NUMERIC_FIELDS)] = table[list(NUMERIC_FIELDS)].ffill().fillna(0.0)
        for col in NUMERIC_FIELDS:
            negatives = int((table[col] < 0).sum())
            if negatives:
                issues.append(f"{negatives} negative value(s) in {col} clipped to 0")
            table[col] = table[col].clip(lower=0.0)
            decreases = int((table[col].diff() < 0).sum())
            if decreases:
                issues.append(f"{decreases} decrease(s) in cumulative {col}; enforced non-decreasing")
            table[col] = table[col].cummax()
        table = table.reset_index(drop=True)
        self.integrity_issues = issues
        for issue in issues:
            logger.warning("data integrity: %s", issue)
        return table if not table.empty else None

    def save_raw_csv(self, path):
        """Store the loaded (cleaned) raw table as CSV."""
        if self.raw_data is None:
            raise ValueError("no data loaded; call load_raw_data first")
        directory = os.path.dirname(path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        self.raw_data.to_csv(path, index=False, encoding="utf-8-sig")
        return path

    def compute_compartments(self, population=DEFAULT_POPULATION):
        """Derive daily S, E, I, R series.

        S = N - cumulative confirmed; I = cumulative confirmed - deaths - recovered;
        R = deaths + recovered; E = daily new confirmed cases (approximation of
        the unobserved exposed compartment). Stores and returns a dict of arrays.
        """
        if self.raw_data is None:
            raise ValueError("no data loaded; call load_raw_data first")
        if not population or population <= 0:
            raise ValueError("population must be a positive number")
        cum_conf = self.raw_data["cumulative_confirmed"].to_numpy(dtype=float)
        deaths = self.raw_data["cumulative_deaths"].to_numpy(dtype=float)
        recovered = self.raw_data["cumulative_recovered"].to_numpy(dtype=float)
        if cum_conf.max() > population:
            logger.warning("cumulative confirmed cases exceed the population size")
        new_cases = np.diff(cum_conf, prepend=cum_conf[0])
        self.compartments = {
            "S": np.clip(population - cum_conf, 0.0, None),
            "E": np.clip(new_cases, 0.0, None),
            "I": np.clip(cum_conf - deaths - recovered, 0.0, None),
            "R": deaths + recovered,
        }
        self.population = population
        return self.compartments

    def save_compartments(self, directory):
        """Write s.txt, e.txt, i.txt, r.txt (one daily value per line) into directory."""
        if self.compartments is None:
            raise ValueError("compartments not computed; call compute_compartments first")
        os.makedirs(directory, exist_ok=True)
        paths = []
        for key, filename in (("S", "s.txt"), ("E", "e.txt"), ("I", "i.txt"), ("R", "r.txt")):
            path = os.path.join(directory, filename)
            np.savetxt(path, self.compartments[key], fmt="%.6f")
            paths.append(path)
        return paths
