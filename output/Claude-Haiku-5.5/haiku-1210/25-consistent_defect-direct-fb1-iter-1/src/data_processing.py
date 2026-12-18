"""Data loading, automatic column matching, cleaning and compartment derivation.

Real data: Hubei Province COVID-19 cumulative counts. Column names may be
Chinese or English, separated by underscores or spaces, or use different
capitalisation; :meth:`DataProcessor.match_columns` maps them to the standard
fields in two passes: exact alias matches first, then keyword matches for the
fields that are still unmatched. Spreadsheets with title lines above the header
are handled by searching the first few rows for the best header row.
"""

import logging
import re
from pathlib import Path

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

STANDARD_FIELDS = ("date", "cumulative_confirmed", "cumulative_deaths",
                   "cumulative_recovered")
NUMERIC_FIELDS = STANDARD_FIELDS[1:]
EXPECTED_ROWS = 77
MAX_HEADER_SEARCH = 5

FIELD_ALIASES = {
    "date": ["date", "time", "day", "report_date", "stat_date", "日期", "报告日期", "统计日期"],
    "cumulative_confirmed": ["cumulative_confirmed", "total_confirmed", "confirmed_cumulative",
                             "cum_confirmed", "confirmed", "confirmed_cases", "累计确诊",
                             "累计确诊病例", "确诊累计"],
    "cumulative_deaths": ["cumulative_deaths", "total_deaths", "deaths", "death",
                          "cum_deaths", "death_cumulative", "累计死亡", "累计死亡病例",
                          "死亡累计"],
    "cumulative_recovered": ["cumulative_recovered", "total_recovered", "recovered",
                             "discharged", "cured", "cum_recovered", "累计治愈", "累计出院",
                             "累计治愈出院", "治愈累计"],
}

FIELD_KEYWORDS = {
    "date": ["date", "日期"],
    "cumulative_confirmed": ["confirmed", "确诊"],
    "cumulative_deaths": ["death", "死亡"],
    "cumulative_recovered": ["recovered", "discharg", "cured", "治愈", "出院"],
}

# Columns containing these words are increments or current (non-cumulative)
# counts and must never be matched to a cumulative field.
EXCLUDED_KEYWORDS = ("new", "daily", "increase", "current", "active", "existing",
                     "新增", "每日", "现有", "现存", "在院", "在治")


def normalize_column_name(name):
    """Normalise a column name: lower case, separators to '_', drop symbols."""
    text = str(name).strip().lower()
    text = re.sub(r"[\s\-\./\\()\[\]:]+", "_", text)
    text = re.sub(r"[^0-9a-z_\u4e00-\u9fff]", "", text)
    text = re.sub(r"_+", "_", text).strip("_")
    return text


def _map_columns(columns):
    """Pure matching: return (mapping, methods, matched_fields).

    mapping: original column -> standard field; methods: original column ->
    'exact' or 'fuzzy'; matched_fields: set of standard fields matched.
    """
    normalised = [(column, normalize_column_name(column)) for column in columns]
    mapping = {}
    methods = {}
    matched = set()

    # Pass 1: exact alias matches.
    for column, norm in normalised:
        for field, aliases in FIELD_ALIASES.items():
            if field not in matched and norm in aliases:
                mapping[column] = field
                methods[column] = "exact"
                matched.add(field)
                break

    # Pass 2: keyword matches for remaining fields.
    for column, norm in normalised:
        if column in mapping or any(word in norm for word in EXCLUDED_KEYWORDS):
            continue
        for field, keywords in FIELD_KEYWORDS.items():
            if field not in matched and any(kw in norm for kw in keywords):
                mapping[column] = field
                methods[column] = "fuzzy"
                matched.add(field)
                break
    return mapping, methods, matched, normalised


class DataProcessor:
    """Load, check, clean and transform the epidemic data table."""

    def __init__(self):
        self.raw_data = None
        self.clean_df = None
        self.column_mapping = {}
        self.match_log = []
        self.mapping_accuracy = 0.0
        self.compartments = None
        self.header_row = 0

    # ------------------------------------------------------------------ loading
    def _read_table(self, path, header, suffix):
        """Read the table with the given header row index."""
        if suffix in (".xlsx", ".xlsm"):
            return pd.read_excel(path, header=header)
        try:
            return pd.read_csv(path, encoding="utf-8", header=header)
        except UnicodeDecodeError:
            return pd.read_csv(path, encoding="gbk", header=header)

    def load_raw_data(self, path):
        """Load an Excel or CSV file into ``raw_data``.

        The header row is searched among the first rows of the file; the row
        yielding the most standard-field matches is used. Returns False
        (raw_data stays None) if the file is missing, has an unsupported
        extension, cannot be parsed, is empty, or does not contain all four
        required fields after column matching.
        """
        self.raw_data = None
        path = Path(path)
        suffix = path.suffix.lower()
        if not path.exists():
            logger.error("data file not found: %s", path)
            return False
        if suffix not in (".xlsx", ".xlsm", ".csv"):
            logger.error("unsupported data file type: %s", path.suffix)
            return False
        try:
            first = self._read_table(path, 0, suffix)
        except Exception as exc:
            logger.error("failed to read %s: %s", path, exc)
            return False
        if first is None or first.empty and len(first.columns) == 0:
            logger.error("data file %s contains no rows", path)
            return False

        best_df, best_header, best_count = first, 0, len(_map_columns(first.columns)[2])
        for header in range(1, MAX_HEADER_SEARCH):
            try:
                candidate = self._read_table(path, header, suffix)
            except Exception:
                break
            if candidate is None or candidate.empty:
                continue
            count = len(_map_columns(candidate.columns)[2])
            if count > best_count:
                best_df, best_header, best_count = candidate, header, count
        self.header_row = best_header
        df = best_df
        if df.empty:
            logger.error("data file %s contains no rows", path)
            return False

        mapping = self.match_columns(df.columns)
        self.column_mapping = mapping
        df = df.rename(columns=mapping)
        missing = [field for field in STANDARD_FIELDS if field not in df.columns]
        if missing:
            logger.error("required fields not found in data: %s", ", ".join(missing))
            return False
        self.raw_data = df
        return True

    # ----------------------------------------------------------- column matching
    def match_columns(self, columns):
        """Map original column names to standard field names.

        Pass 1 matches normalised names exactly against the alias lists for all
        columns. Pass 2 applies keyword containment (rejecting increment and
        current-count columns) only to fields still unmatched. Every decision is
        written to ``self.match_log``; ``self.mapping_accuracy`` is the share of
        standard fields matched.
        """
        mapping, methods, matched, normalised = _map_columns(columns)
        self.match_log = []
        for column, norm in normalised:
            if column in mapping:
                entry = "matched '{}' (normalised '{}') -> {} [{}]".format(
                    column, norm, mapping[column], methods[column])
            else:
                entry = "unmatched column '{}' (normalised '{}')".format(column, norm)
            self.match_log.append(entry)
            logger.info(entry)
        self.mapping_accuracy = len(matched) / len(STANDARD_FIELDS)
        self.match_log.append("mapping accuracy: {:.1%} ({}/{} fields)".format(
            self.mapping_accuracy, len(matched), len(STANDARD_FIELDS)))
        logger.info(self.match_log[-1])
        return mapping

    # --------------------------------------------------------- integrity/cleaning
    def check_integrity(self):
        """Return a list of data-quality issues (empty list means no issues)."""
        if self.raw_data is None:
            return ["no data loaded"]
        df = self.raw_data
        issues = []
        for field in STANDARD_FIELDS:
            if field not in df.columns:
                issues.append("missing field: {}".format(field))
        if len(df) != EXPECTED_ROWS:
            issues.append("row count {} differs from expected {}".format(len(df), EXPECTED_ROWS))
        if "date" in df.columns:
            parsed = pd.to_datetime(df["date"], errors="coerce")
            if parsed.isna().any():
                issues.append("{} date values could not be parsed".format(int(parsed.isna().sum())))
            if parsed.duplicated().any():
                issues.append("{} duplicated dates".format(int(parsed.duplicated().sum())))
        for field in NUMERIC_FIELDS:
            if field not in df.columns:
                continue
            values = pd.to_numeric(df[field], errors="coerce")
            if values.isna().any():
                issues.append("{}: {} non-numeric or missing values".format(
                    field, int(values.isna().sum())))
            if (values < 0).any():
                issues.append("{}: negative values present".format(field))
            if (values.diff().dropna() < 0).any():
                issues.append("{}: cumulative series decreases".format(field))
        return issues

    def clean_data(self):
        """Clean the raw table: parse dates, coerce numbers, fill gaps, enforce monotonicity.

        Returns the cleaned DataFrame (also stored in ``clean_df``).
        """
        if self.raw_data is None:
            raise ValueError("no data loaded; call load_raw_data first")
        if "date" not in self.raw_data.columns:
            raise ValueError("required field 'date' is missing from the data")
        df = self.raw_data.copy()
        df["date"] = pd.to_datetime(df["date"], errors="coerce")
        df = df.dropna(subset=["date"]).sort_values("date").reset_index(drop=True)
        for field in NUMERIC_FIELDS:
            if field not in df.columns:
                raise ValueError("required field '{}' is missing from the data".format(field))
            values = pd.to_numeric(df[field], errors="coerce")
            values = values.interpolate(limit_direction="both").fillna(0.0).clip(lower=0.0)
            df[field] = np.maximum.accumulate(values.to_numpy(dtype=float))
        self.clean_df = df
        return df

    # ------------------------------------------------------------- compartments
    def compute_compartments(self, population, latent_days=5):
        """Derive daily S, E, I, R series.

        I = cumulative confirmed - deaths - recovered (active cases);
        R = deaths + recovered;
        E = cumulative confirmed gained over the next ``latent_days`` (proxy for
        people currently exposed who will be confirmed later);
        S = population - cumulative confirmed - E.
        """
        if self.clean_df is None:
            self.clean_data()
        df = self.clean_df
        confirmed = df["cumulative_confirmed"].to_numpy(dtype=float)
        deaths = df["cumulative_deaths"].to_numpy(dtype=float)
        recovered = df["cumulative_recovered"].to_numpy(dtype=float)
        n = len(confirmed)
        lead = np.minimum(np.arange(n) + int(latent_days), n - 1)
        E = np.maximum(confirmed[lead] - confirmed, 0.0)
        I = np.maximum(confirmed - deaths - recovered, 0.0)
        R = deaths + recovered
        S = np.maximum(population - confirmed - E, 0.0)
        self.compartments = {
            "date": df["date"].dt.strftime("%Y-%m-%d").tolist(),
            "S": S,
            "E": E,
            "I": I,
            "R": R,
            "daily_new_confirmed": np.diff(confirmed, prepend=confirmed[0]),
        }
        return self.compartments

    # ------------------------------------------------------------------ output
    def save_raw_csv(self, path):
        """Save the (renamed) raw table as CSV."""
        if self.raw_data is None:
            raise ValueError("no data loaded")
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self.raw_data.to_csv(path, index=False)
        return path

    def write_processed_files(self, out_dir):
        """Write s.txt, i.txt, r.txt, e.txt (one value per line) into ``out_dir``."""
        if self.compartments is None:
            raise ValueError("compartments not computed; call compute_compartments first")
        out_dir = Path(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        written = []
        for filename, key in (("s.txt", "S"), ("i.txt", "I"), ("r.txt", "R"), ("e.txt", "E")):
            path = out_dir / filename
            np.savetxt(path, np.asarray(self.compartments[key], dtype=float), fmt="%.6f")
            written.append(path)
        return written
