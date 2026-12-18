"""Loading, column-name matching, validation and preprocessing of epidemic data.

The Hubei COVID-19 table may use Chinese names, English names with spaces,
hyphens, underscores or mixed case. Columns are matched to the four standard
fields by normalised exact aliases first and then by keyword containment.
"""

import logging
import math
import os
import re

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

STANDARD_FIELDS = ("date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")

EXACT_ALIASES = {
    "date": ["date", "dates", "日期", "report_date", "stat_date", "statistic_date"],
    "cumulative_confirmed": ["cumulative_confirmed", "cum_confirmed", "total_confirmed",
                             "confirmed_cumulative", "confirmed_total", "累计确诊",
                             "累计确诊病例", "确诊累计"],
    "cumulative_deaths": ["cumulative_deaths", "cum_deaths", "total_deaths",
                          "deaths_cumulative", "deaths_total", "累计死亡",
                          "累计死亡病例", "死亡累计"],
    "cumulative_recovered": ["cumulative_recovered", "cum_recovered", "total_recovered",
                             "recovered_cumulative", "recovered_total",
                             "cumulative_discharged", "累计治愈", "累计出院", "治愈累计",
                             "出院累计"],
}

KEYWORDS = {
    "date": ("date", "日期"),
    "cumulative_confirmed": ("cumulative_confirm", "cum_confirm", "total_confirm", "累计确诊"),
    "cumulative_deaths": ("cumulative_death", "cum_death", "total_death", "累计死亡"),
    "cumulative_recovered": ("cumulative_recover", "cum_recover", "total_recover",
                             "cumulative_discharg", "累计治愈", "累计出院"),
}

# Columns containing these markers hold daily increments, not cumulative totals.
INCREMENTAL_MARKERS = ("new_", "_new", "daily", "increase", "新增", "当日", "每日")


def _normalize_name(name):
    """Lower-case a column name and unify separators (spaces, '-', '.', '/') to '_'."""
    text = str(name).strip().lower()
    text = re.sub(r"[\s\-\./\\]+", "_", text)
    text = re.sub(r"_+", "_", text)
    return text.strip("_")


def _is_incremental(normalized):
    return any(marker in normalized for marker in INCREMENTAL_MARKERS)


class DataProcessor:
    """Load epidemic data, match columns, validate and compute S, E, I, R."""

    def __init__(self):
        self.raw_data = None
        self.processed = None
        self.match_log = []
        self.column_mapping = {}
        self.match_accuracy = 0.0
        self.validation_issues = []

    def _log(self, message, level=logging.INFO):
        self.match_log.append(message)
        logger.log(level, message)

    def match_columns(self, columns):
        """Map original column names to the standard fields.

        Returns a dict {standard_field: original_column}. Logs every decision
        and sets match_accuracy (percentage of standard fields matched).
        """
        self.match_log = []
        mapping = {}
        used = set()
        normalized = {col: _normalize_name(col) for col in columns}

        for field in STANDARD_FIELDS:
            for col, norm in normalized.items():
                if col in used:
                    continue
                if norm in EXACT_ALIASES[field]:
                    mapping[field] = col
                    used.add(col)
                    self._log(f"column '{col}' -> {field} (exact alias '{norm}')")
                    break

        for field in STANDARD_FIELDS:
            if field in mapping:
                continue
            for col, norm in normalized.items():
                if col in used or _is_incremental(norm):
                    continue
                if any(key in norm for key in KEYWORDS[field]):
                    mapping[field] = col
                    used.add(col)
                    self._log(f"column '{col}' -> {field} (keyword match on '{norm}')")
                    break

        for field in STANDARD_FIELDS:
            if field not in mapping:
                self._log(f"no column matched standard field '{field}'", logging.WARNING)

        self.column_mapping = mapping
        self.match_accuracy = 100.0 * len(mapping) / len(STANDARD_FIELDS)
        self._log(f"mapping accuracy: {self.match_accuracy:.1f}% "
                  f"({len(mapping)}/{len(STANDARD_FIELDS)} fields)")
        return mapping

    def load_raw_data(self, path):
        """Load an Excel or CSV file. Returns False (raw_data stays None) on failure."""
        self.raw_data = None
        try:
            ext = os.path.splitext(str(path))[1].lower()
            if ext == ".xlsx":
                df = pd.read_excel(path, engine="openpyxl")
            elif ext == ".xls":
                df = pd.read_excel(path)
            elif ext == ".csv":
                df = pd.read_csv(path)
            else:
                logger.error("Unsupported file type '%s' for %s", ext, path)
                return False
        except Exception as exc:  # any I/O or parsing failure means "cannot be loaded"
            logger.error("Cannot load data file %s: %s", path, exc)
            return False

        if df.empty:
            logger.error("Data file %s contains no rows", path)
            return False

        mapping = self.match_columns(list(df.columns))
        missing = [field for field in STANDARD_FIELDS if field not in mapping]
        if missing:
            logger.error("Required fields missing from %s: %s", path, ", ".join(missing))
            return False

        df = df.rename(columns={orig: field for field, orig in mapping.items()})
        df["date"] = pd.to_datetime(df["date"], errors="coerce")
        bad_dates = int(df["date"].isna().sum())
        if bad_dates:
            logger.warning("%d rows have an invalid date and were dropped", bad_dates)
            df = df.dropna(subset=["date"])
        for field in STANDARD_FIELDS[1:]:
            df[field] = pd.to_numeric(df[field], errors="coerce")
        df = df.sort_values("date").reset_index(drop=True)

        self.raw_data = df
        self.validation_issues = self.validate_data()
        for issue in self.validation_issues:
            logger.warning("Data validation: %s", issue)
        return True

    def validate_data(self):
        """Integrity checks: missing values, negatives, monotonicity, consistency."""
        issues = []
        df = self.raw_data
        if df is None:
            return ["no data loaded"]
        if df.empty:
            issues.append("dataset is empty")
            return issues
        for field in STANDARD_FIELDS[1:]:
            missing = int(df[field].isna().sum())
            if missing:
                issues.append(f"{field}: {missing} missing or non-numeric values")
            if (df[field].dropna() < 0).any():
                issues.append(f"{field}: negative values present")
            diffs = df[field].diff().dropna()
            if (diffs < 0).any():
                issues.append(f"{field}: cumulative series decreases in some rows")
        both = df[["cumulative_deaths", "cumulative_recovered"]].sum(axis=1)
        if (both > df["cumulative_confirmed"]).any():
            issues.append("deaths + recovered exceed confirmed cases in some rows")
        if df["date"].duplicated().any():
            issues.append("duplicated dates present")
        return issues

    def save_raw_csv(self, path):
        """Store the loaded table as a CSV file (raw data, CSV format)."""
        if self.raw_data is None:
            raise ValueError("No data loaded: call load_raw_data first")
        os.makedirs(os.path.dirname(str(path)) or ".", exist_ok=True)
        self.raw_data.to_csv(path, index=False)
        return str(path)

    def _series(self, field):
        """Numeric column with gaps forward-filled and any leading gaps set to 0."""
        return self.raw_data[field].ffill().fillna(0.0).to_numpy(dtype=float)

    def compute_compartments(self, population, latency_days=5):
        """Compute daily S, E, I, R from cumulative counts.

        I = confirmed - deaths - recovered (active cases)
        R = deaths + recovered (removed)
        E = new confirmed cases over the next latency_days (cases still latent)
        S = population - confirmed - E, so that S + E + I + R = population.
        """
        if self.raw_data is None:
            raise ValueError("No data loaded: call load_raw_data first")
        if not is_positive_number(population):
            raise ValueError(f"Abnormal population value: {population}")
        if latency_days < 0:
            raise ValueError("latency_days must be non-negative")

        confirmed = self._series("cumulative_confirmed")
        deaths = self._series("cumulative_deaths")
        recovered = self._series("cumulative_recovered")
        n = len(confirmed)

        new_cases = np.clip(np.diff(confirmed, prepend=0.0), 0.0, None)
        exposed = np.zeros(n)
        for t in range(n):
            exposed[t] = new_cases[t + 1: t + 1 + int(latency_days)].sum()

        infectious = np.clip(confirmed - deaths - recovered, 0.0, None)
        removed = deaths + recovered
        susceptible = np.clip(population - confirmed - exposed, 0.0, None)

        self.processed = pd.DataFrame({
            "date": self.raw_data["date"].to_numpy(),
            "S": susceptible,
            "E": exposed,
            "I": infectious,
            "R": removed,
        })
        return self.processed

    def save_processed(self, output_dir):
        """Write s.txt, e.txt, i.txt and r.txt (one value per line). Returns paths."""
        if self.processed is None:
            raise ValueError("No processed data: call compute_compartments first")
        os.makedirs(output_dir, exist_ok=True)
        start = self.processed["date"].iloc[0]
        end = self.processed["date"].iloc[-1]
        paths = {}
        for name in ("S", "E", "I", "R"):
            path = os.path.join(output_dir, f"{name.lower()}.txt")
            header = (f"Daily {name} values from Hubei COVID-19 data "
                      f"({start} to {end}), one value per line")
            np.savetxt(path, self.processed[name].to_numpy(dtype=float), fmt="%.6f", header=header)
            paths[name] = path
        return paths


def is_positive_number(value):
    """True when value is a finite number greater than zero."""
    return isinstance(value, (int, float)) and not isinstance(value, bool) \
        and math.isfinite(value) and value > 0
