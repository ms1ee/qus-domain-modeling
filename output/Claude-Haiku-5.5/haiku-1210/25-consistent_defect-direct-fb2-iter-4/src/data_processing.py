"""Data loading, column-name matching, integrity checks and preprocessing of COVID-19 data.

The raw table (Excel or CSV) is mapped onto four canonical fields:
``date``, ``cumulative_confirmed``, ``cumulative_deaths`` and ``cumulative_recovered``.
Column names are matched in three steps: normalised exact match (case, spaces,
underscores, hyphens and dots are ignored), known Chinese/English aliases, and fuzzy
string similarity as a fallback.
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

FIELD_ALIASES = {
    "date": ["date", "日期", "report_date", "reportdate", "day", "time",
             "statistic date", "stat_date"],
    "cumulative_confirmed": ["cumulative_confirmed", "cumulative confirmed",
                             "confirmed_cumulative", "confirmed", "累计确诊", "确诊累计",
                             "累计确诊病例", "total_confirmed", "cum_confirmed"],
    "cumulative_deaths": ["cumulative_deaths", "cumulative deaths", "deaths", "累计死亡",
                          "死亡累计", "累计死亡病例", "total_deaths", "cum_deaths"],
    "cumulative_recovered": ["cumulative_recovered", "cumulative recovered", "recovered",
                             "累计治愈", "治愈累计", "累计出院", "出院累计",
                             "cumulative_discharged", "discharged", "cum_recovered",
                             "total_recovered"],
}

MATCH_CUTOFF = 0.85
INCUBATION_DAYS = 5
POPULATION = 58500000


def normalize_name(name):
    """Normalise a column name: lower-case and drop spaces, underscores, hyphens, dots, slashes."""
    return re.sub(r"[\s_\-\./]+", "", str(name).strip().lower())


class DataProcessor:
    """Loads COVID-19 data, matches columns, checks integrity and computes S/E/I/R series."""

    def __init__(self):
        self.raw_data = None
        self.column_mapping = {}
        self.match_log = []
        self.match_accuracy = 0.0
        self.integrity_report = {}

    def match_columns(self, columns):
        """Map raw column names to canonical fields.

        Returns a dict {raw_name: canonical_name}. Every decision is recorded in
        ``self.match_log`` and emitted through the logger. ``match_accuracy`` is the
        fraction of required fields that were matched.
        """
        columns = [str(c) for c in columns]
        self.match_log = []
        alias_pairs = []
        for canonical, aliases in FIELD_ALIASES.items():
            for alias in aliases:
                alias_pairs.append((normalize_name(alias), canonical))

        candidates = []
        for raw in columns:
            norm = normalize_name(raw)
            for alias_norm, canonical in alias_pairs:
                if norm == alias_norm:
                    score = 1.0
                else:
                    score = difflib.SequenceMatcher(None, norm, alias_norm).ratio()
                if score >= MATCH_CUTOFF:
                    candidates.append((score, raw, canonical))

        mapping = {}
        used_fields = set()
        for score, raw, canonical in sorted(candidates, key=lambda c: -c[0]):
            if raw in mapping or canonical in used_fields:
                continue
            mapping[raw] = canonical
            used_fields.add(canonical)
            self.match_log.append("matched column '%s' -> '%s' (similarity %.2f)"
                                  % (raw, canonical, score))

        for raw in columns:
            if raw not in mapping:
                self.match_log.append("column '%s' not mapped to a known field" % raw)
        for field in REQUIRED_FIELDS:
            if field not in used_fields:
                self.match_log.append("required field '%s' was NOT matched" % field)

        self.match_accuracy = len([f for f in REQUIRED_FIELDS if f in used_fields]) \
            / float(len(REQUIRED_FIELDS))
        self.match_log.append("mapping accuracy (required fields): %.1f%%"
                              % (100.0 * self.match_accuracy))
        for line in self.match_log:
            logger.info(line)
        return mapping

    def load_raw_data(self, path):
        """Load an Excel (.xlsx) or CSV file.

        Returns True on success. Returns False and leaves ``raw_data`` as None when the file
        cannot be loaded or no cumulative confirmed-case column can be identified.
        """
        self.raw_data = None
        try:
            if not isinstance(path, str) or not os.path.isfile(path):
                raise FileNotFoundError("data file not found: %s" % (path,))
            ext = os.path.splitext(path)[1].lower()
            if ext == ".csv":
                table = pd.read_csv(path)
            elif ext == ".xlsx":
                table = pd.read_excel(path, engine="openpyxl")
            else:
                raise ValueError("unsupported file type '%s' (use .xlsx or .csv)" % ext)
        except Exception as exc:  # noqa: BLE001 - any loading failure is reported
            logger.error("failed to load %s: %s", path, exc)
            return False

        if table.empty:
            logger.error("data file %s contains no rows", path)
            return False

        table.columns = [str(c).strip() for c in table.columns]
        self.column_mapping = self.match_columns(list(table.columns))
        table = table.rename(columns=self.column_mapping)
        if "cumulative_confirmed" not in table.columns:
            logger.error("required field 'cumulative_confirmed' could not be matched")
            return False

        try:
            cleaned = self._clean_frame(table)
        except Exception as exc:  # noqa: BLE001
            logger.error("data cleaning failed: %s", exc)
            return False
        if cleaned.empty:
            logger.error("no usable rows after cleaning")
            return False
        self.raw_data = cleaned
        return True

    def _clean_frame(self, df):
        """Integrity checks and repairs: drop empty rows, parse dates, fix numeric anomalies."""
        report = {
            "rows_loaded": int(len(df)),
            "empty_rows_dropped": 0,
            "invalid_dates": 0,
            "negative_values_fixed": 0,
            "missing_values_filled": 0,
            "non_monotonic_values": 0,
            "missing_fields_filled_with_zero": [],
        }
        df = df.dropna(how="all").copy()
        report["empty_rows_dropped"] = report["rows_loaded"] - len(df)

        if "date" in df.columns:
            parsed = pd.to_datetime(df["date"], errors="coerce")
            report["invalid_dates"] = int(parsed.isna().sum())
            df["date"] = parsed
            df = df.sort_values("date", kind="mergesort")
        else:
            logger.warning("no date column found; using the row index as the day number")
            df["date"] = np.arange(len(df))
        df = df.reset_index(drop=True)

        for field in NUMERIC_FIELDS:
            if field not in df.columns:
                logger.warning("field '%s' missing; filled with zeros", field)
                report["missing_fields_filled_with_zero"].append(field)
                df[field] = 0.0
                continue
            values = pd.to_numeric(df[field], errors="coerce")
            negative = values < 0
            report["negative_values_fixed"] += int(negative.sum())
            values = values.mask(negative)
            report["missing_values_filled"] += int(values.isna().sum())
            values = values.interpolate(limit_direction="both").fillna(0.0)
            report["non_monotonic_values"] += int((np.diff(values.to_numpy(float)) < 0).sum())
            df[field] = values.astype(float)

        self.integrity_report = report
        return df

    def save_raw_csv(self, path):
        """Write the loaded raw table as CSV. Returns the path."""
        if self.raw_data is None:
            raise ValueError("no raw data loaded")
        directory = os.path.dirname(path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        self.raw_data.to_csv(path, index=False)
        return path

    def preprocess(self, population=POPULATION, incubation_days=INCUBATION_DAYS):
        """Compute daily S, E, I, R series from the cumulative data.

        * R = cumulative deaths + cumulative recovered (removed population)
        * I = cumulative confirmed - R (active infections)
        * S = population - cumulative confirmed
        * E = cases confirmed within the next ``incubation_days`` days (cases still incubating)

        Returns a DataFrame with columns date, cumulative_*, new_confirmed, S, E, I, R.
        """
        if self.raw_data is None:
            raise ValueError("no data loaded; call load_raw_data() successfully first")
        if population is None or population <= 0:
            raise ValueError("population must be positive")

        df = self.raw_data
        confirmed = np.maximum.accumulate(df["cumulative_confirmed"].to_numpy(float))
        deaths = np.maximum.accumulate(df["cumulative_deaths"].to_numpy(float))
        recovered = np.maximum.accumulate(df["cumulative_recovered"].to_numpy(float))
        removed = deaths + recovered

        inconsistent = int(np.sum(removed > confirmed))
        if inconsistent:
            logger.warning("%d rows have deaths+recovered > confirmed; confirmed raised to match",
                           inconsistent)
            confirmed = np.maximum(confirmed, removed)

        active = confirmed - removed
        susceptible = float(population) - confirmed
        if np.any(susceptible < 0):
            raise ValueError("population is smaller than the cumulative confirmed cases")

        n = len(confirmed)
        lag = int(min(max(int(incubation_days), 0), n))
        future = np.concatenate([confirmed[lag:], np.full(lag, confirmed[-1])])
        exposed = np.clip(future - confirmed, 0.0, None)
        new_cases = np.diff(confirmed, prepend=confirmed[0])

        return pd.DataFrame({
            "date": df["date"].to_numpy(),
            "cumulative_confirmed": confirmed,
            "cumulative_deaths": deaths,
            "cumulative_recovered": recovered,
            "new_confirmed": new_cases,
            "S": susceptible,
            "E": exposed,
            "I": active,
            "R": removed,
        })

    def save_standard_files(self, processed, directory):
        """Write s.txt, i.txt, r.txt and e.txt (one value per line). Returns {key: path}."""
        os.makedirs(directory, exist_ok=True)
        paths = {}
        for key, filename in (("S", "s.txt"), ("I", "i.txt"), ("R", "r.txt"), ("E", "e.txt")):
            path = os.path.join(directory, filename)
            np.savetxt(path, processed[key].to_numpy(float), fmt="%.6f")
            paths[key] = path
        return paths
