"""Data loading, column-name matching, validation and preprocessing for COVID-19 data.

Pipeline: load an Excel/CSV table -> match its columns to the standard fields
-> validate and clean values -> derive daily S, E, I, R compartments ->
write the standardized text files.
"""

import difflib
import logging
import os
import re

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

REQUIRED_FIELDS = ("date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
NUMERIC_FIELDS = REQUIRED_FIELDS[1:]
MIN_MATCH_CONFIDENCE = 0.6
MIN_MAPPING_ACCURACY = 0.9
KEYWORD_CONFIDENCE = 0.8
MODIFIER_PENALTY = 0.3

FIELD_SYNONYMS = {
    "date": ["date", "day", "report_date", "stat_date", "statistics_date", "datetime",
             "record_date", "日期", "时间"],
    "cumulative_confirmed": ["cumulative_confirmed", "total_confirmed", "confirmed",
                             "confirmed_cases", "cum_confirmed", "accumulated_confirmed",
                             "累计确诊", "累计确诊病例", "累计确诊人数", "确诊", "确诊病例",
                             "确诊人数"],
    "cumulative_deaths": ["cumulative_deaths", "total_deaths", "deaths", "death",
                          "death_cases", "death_count", "cum_deaths", "accumulated_deaths",
                          "累计死亡", "死亡", "死亡病例", "累计死亡病例", "死亡人数",
                          "累计死亡人数"],
    "cumulative_recovered": ["cumulative_recovered", "recovered", "recovery",
                             "discharged", "discharges", "discharge", "discharge_cases",
                             "cured", "cum_discharged", "accumulated_recovered",
                             "累计出院", "出院", "出院病例", "治愈", "累计治愈",
                             "累计出院人数", "出院人数", "治愈人数"],
}

# Keywords matched against column tokens (English, prefix match for words of
# length >= 4) or as substrings (Chinese).
FIELD_KEYWORDS = {
    "date": ["date", "datetime", "日期"],
    "cumulative_confirmed": ["confirm", "confirmed", "确诊"],
    "cumulative_deaths": ["death", "deaths", "died", "dead", "死亡"],
    "cumulative_recovered": ["recover", "recovered", "recovery", "discharge",
                             "discharged", "discharges", "cured", "cure",
                             "出院", "治愈"],
}

# Words indicating a daily / current quantity rather than a cumulative total.
MODIFIER_KEYWORDS = ["new", "daily", "current", "active", "increase", "today",
                     "新增", "现存", "当日", "每日", "本日", "当前"]

CUMULATIVE_FIELDS = ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")


def normalize_column_name(name):
    """Normalise a column name: split CamelCase, lower-case, unify separators."""
    text = str(name).strip()
    text = re.sub(r"([a-z])([A-Z])", r"\1_\2", text)
    text = text.lower()
    text = re.sub(r"[\s\-\./]+", "_", text)
    text = re.sub(r"[^0-9a-z_\u4e00-\u9fff]", "", text)
    text = re.sub(r"_+", "_", text).strip("_")
    return text


def _squash(key):
    """Remove separators so that 'confirmed_cases' and 'confirmedcases' compare equal."""
    return key.replace("_", "")


def _tokens(key):
    """Split a normalised column name into word tokens."""
    return [token for token in re.split(r"_+", key) if token]


def _synonym_score(column_key, synonym_key):
    """Confidence in [0, 1] that a normalised column name equals a synonym."""
    if column_key == synonym_key:
        return 1.0
    if _squash(column_key) == _squash(synonym_key):
        return 0.95
    if (len(synonym_key) >= 6 or not synonym_key.isascii()) and synonym_key in column_key:
        return 0.9
    if synonym_key.isascii():
        syn_tokens = _tokens(synonym_key)
        col_tokens = _tokens(column_key)
        if syn_tokens and all(token in col_tokens for token in syn_tokens):
            return 0.85
    ratio = difflib.SequenceMatcher(None, _squash(column_key), _squash(synonym_key)).ratio()
    return ratio if ratio >= 0.8 else 0.0


def _keyword_score(column_key, field):
    """Confidence from keyword evidence (token prefix for English, substring for Chinese)."""
    col_tokens = _tokens(column_key)
    best = 0.0
    for keyword in FIELD_KEYWORDS[field]:
        if not keyword.isascii():
            if keyword in column_key:
                best = max(best, KEYWORD_CONFIDENCE)
            continue
        for token in col_tokens:
            if token == keyword or (len(keyword) >= 4 and token.startswith(keyword)):
                best = max(best, KEYWORD_CONFIDENCE)
    return best


def _has_modifier(column_key):
    """True when the column name denotes a daily/current quantity."""
    col_tokens = _tokens(column_key)
    for keyword in MODIFIER_KEYWORDS:
        if keyword.isascii():
            if keyword in col_tokens:
                return True
        elif keyword in column_key:
            return True
    return False


def _score(column_key, field):
    """Best confidence that a column matches a standard field."""
    synonym_score = max(_synonym_score(column_key, normalize_column_name(s))
                        for s in FIELD_SYNONYMS[field])
    score = max(synonym_score, _keyword_score(column_key, field))
    if field in CUMULATIVE_FIELDS and score > 0 and _has_modifier(column_key):
        score -= MODIFIER_PENALTY
    return max(score, 0.0)


class DataProcessor:
    """Loads Hubei COVID-19 data and derives daily S, E, I, R compartments."""

    def __init__(self):
        self.raw_data = None            # pandas.DataFrame with standard field names
        self.field_mapping = {}         # standard field -> source column name
        self.field_mappings = []        # list of FieldMapping-like dicts
        self.mapping_accuracy = 0.0
        self.mapping_log = []
        self.integrity_issues = []
        self.source_shape = None
        self.compartments = None        # DataFrame: date, S, E, I, R

    def _log(self, message, level=logging.INFO):
        self.mapping_log.append(message)
        logger.log(level, message)

    def match_columns(self, columns):
        """Match source column names to the standard fields.

        Every source column gets a log entry (matched or unmatched).

        Returns:
            (mapping dict standard_field -> source column, mapping accuracy in [0, 1]).
        """
        columns = [str(c) for c in columns]
        self.mapping_log = []
        self.field_mappings = []
        candidates = []
        for column in columns:
            key = normalize_column_name(column)
            for field in FIELD_SYNONYMS:
                score = _score(key, field)
                if score >= MIN_MATCH_CONFIDENCE:
                    candidates.append((score, column, field))
        candidates.sort(key=lambda item: (-item[0], item[1], item[2]))

        mapping, used = {}, set()
        for score, column, field in candidates:
            if field in mapping or column in used:
                continue
            mapping[field] = column
            used.add(column)
            self.field_mappings.append({
                "sourceColumnName": column,
                "standardFieldName": field,
                "matchConfidence": round(score, 3),
            })
            self._log(f"matched column '{column}' -> '{field}' (confidence {score:.2f})")
        for column in columns:
            if column not in used:
                self._log(f"column '{column}' left unmatched")

        matched = sum(1 for field in REQUIRED_FIELDS if field in mapping)
        self.mapping_accuracy = matched / len(REQUIRED_FIELDS)
        self._log(f"field mapping accuracy: {self.mapping_accuracy:.0%} "
                  f"({matched}/{len(REQUIRED_FIELDS)} required fields)")
        for field in REQUIRED_FIELDS:
            if field not in mapping:
                self._log(f"required field '{field}' has no matching column", logging.WARNING)
        self.field_mapping = dict(mapping)
        return dict(mapping), self.mapping_accuracy

    def load_raw_data(self, path):
        """Load the raw table (Excel or CSV) and standardise it.

        Returns:
            bool: True on success; False (raw_data stays None) on failure.
        """
        self.raw_data = None
        if not path or not os.path.isfile(path):
            logger.error("data file not found: %s", path)
            return False
        try:
            if path.lower().endswith(".csv"):
                df = pd.read_csv(path)
            else:
                df = pd.read_excel(path, engine="openpyxl")
        except Exception as exc:  # any I/O or parsing failure
            logger.error("cannot read data file %s: %s", path, exc)
            return False
        if df is None or df.empty:
            logger.error("data file %s contains no rows", path)
            return False

        df.columns = [str(c) for c in df.columns]
        self.source_shape = df.shape
        self._log(f"loaded {df.shape[0]} rows x {df.shape[1]} columns from {path}")
        mapping, _ = self.match_columns(df.columns)
        missing = [f for f in REQUIRED_FIELDS if f not in mapping]
        if missing:
            logger.error("missing required fields: %s", ", ".join(missing))
            return False

        table = pd.DataFrame({field: df[mapping[field]] for field in REQUIRED_FIELDS})
        table["date"] = pd.to_datetime(table["date"], errors="coerce")
        table = table.dropna(subset=["date"])
        for field in NUMERIC_FIELDS:
            table[field] = pd.to_numeric(table[field], errors="coerce")
        table = table.sort_values("date").drop_duplicates("date")
        table[list(NUMERIC_FIELDS)] = table[list(NUMERIC_FIELDS)].ffill().fillna(0)
        if table.empty:
            logger.error("no valid dated records in %s", path)
            return False

        self._check_integrity(table)
        for field in NUMERIC_FIELDS:
            table[field] = table[field].round().astype(np.int64)
        self.raw_data = table.reset_index(drop=True)
        return True

    def _check_integrity(self, table):
        """Detect and repair anomalies: negatives, decreasing cumulative counts,
        and deaths + recoveries exceeding confirmed cases."""
        issues = []
        for field in NUMERIC_FIELDS:
            negatives = int((table[field] < 0).sum())
            if negatives:
                issues.append(f"{field}: {negatives} negative values set to 0")
                table[field] = table[field].clip(lower=0)
            decreasing = int((table[field].diff() < 0).sum())
            if decreasing:
                issues.append(f"{field}: {decreasing} decreases in a cumulative series")
        removed = table["cumulative_deaths"] + table["cumulative_recovered"]
        inconsistent = int((removed > table["cumulative_confirmed"]).sum())
        if inconsistent:
            issues.append(f"{inconsistent} records where deaths + recovered exceed confirmed")
        for message in issues:
            self._log(f"integrity warning: {message}", logging.WARNING)
        self.integrity_issues = issues
        return issues

    def compute_compartments(self, population=58500000, latent_period_days=5.0):
        """Derive daily S, E, I, R values.

        R = cumulative deaths + cumulative recovered.
        I = cumulative confirmed - R (active infectious cases).
        E = daily new confirmed cases * mean latent period (Little's law).
        S = N - E - I - R (non-negative).

        Returns:
            pandas.DataFrame with columns date, S, E, I, R.
        """
        if self.raw_data is None:
            raise ValueError("no data loaded; call load_raw_data() first")
        if population <= 0:
            raise ValueError("population must be positive")
        if latent_period_days <= 0:
            raise ValueError("latent_period_days must be positive")
        df = self.raw_data
        confirmed = df["cumulative_confirmed"].to_numpy(dtype=float)
        removed = (df["cumulative_deaths"] + df["cumulative_recovered"]).to_numpy(dtype=float)
        new_cases = np.maximum(np.concatenate(([0.0], np.diff(confirmed))), 0.0)
        infectious = np.maximum(confirmed - removed, 0.0)
        exposed = np.minimum(new_cases * latent_period_days,
                             np.maximum(population - infectious - removed, 0.0))
        susceptible = np.maximum(population - exposed - infectious - removed, 0.0)
        self.compartments = pd.DataFrame({
            "date": df["date"].to_numpy(),
            "S": susceptible,
            "E": exposed,
            "I": infectious,
            "R": removed,
        })
        return self.compartments

    def write_compartment_files(self, directory):
        """Write s.txt, i.txt, r.txt, e.txt (one value per day) into ``directory``.

        Returns:
            dict compartment letter -> written file path.
        """
        if self.compartments is None:
            raise ValueError("compartments not computed")
        os.makedirs(directory, exist_ok=True)
        paths = {}
        for key, file_name in (("S", "s.txt"), ("I", "i.txt"), ("R", "r.txt"), ("E", "e.txt")):
            path = os.path.join(directory, file_name)
            np.savetxt(path, self.compartments[key].to_numpy(dtype=float), fmt="%.4f",
                       header=f"daily {key} values (one per day)")
            paths[key] = path
        return paths

    def write_mapping_log(self, path):
        """Write the column-matching log to a text file."""
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("Field matching log\n")
            for line in self.mapping_log:
                handle.write(line + "\n")
            handle.write(f"Mapping accuracy threshold: {MIN_MAPPING_ACCURACY:.0%}\n")
        return path
