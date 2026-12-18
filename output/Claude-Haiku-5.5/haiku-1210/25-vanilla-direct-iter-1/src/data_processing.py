"""Data loading, column-name matching, integrity checks and preprocessing of COVID-19 data."""

import logging
import os
import re

import numpy as np
import pandas as pd

import io_utils

logger = logging.getLogger(__name__)

STANDARD_FIELDS = ("date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
MIN_MAPPING_ACCURACY = 0.9
EXPECTED_ROWS = 77

# Canonical aliases: lower-case with all separators (spaces, underscores, punctuation) removed.
FIELD_ALIASES = {
    "date": ["date", "datetime", "time", "reportdate", "day", "日期", "报告日期", "时间"],
    "cumulative_confirmed": [
        "cumulativeconfirmed", "cumconfirmed", "totalconfirmed", "cumulativecases",
        "confirmed", "confirmedcases", "累计确诊", "累计确诊病例", "确诊累计", "累计确诊人数",
    ],
    "cumulative_deaths": [
        "cumulativedeaths", "cumdeaths", "totaldeaths", "deaths", "death",
        "累计死亡", "累计死亡病例", "死亡", "死亡人数",
    ],
    "cumulative_recovered": [
        "cumulativerecovered", "cumrecovered", "totalrecovered", "cumulativedischarged",
        "recovered", "recovery", "discharged", "discharge", "cumulativecured", "cured",
        "累计治愈", "累计出院", "治愈", "出院", "累计治愈出院",
    ],
}


def canonical_name(name):
    """Normalise a column name: lower-case and drop spaces, underscores and punctuation.

    Chinese characters are preserved, so mixed Chinese/English headers can be matched.
    """
    return re.sub(r"[\W_]+", "", str(name).strip().lower())


def _format_date(value):
    """Format a date-like value as YYYY-MM-DD when possible."""
    if hasattr(value, "strftime"):
        return value.strftime("%Y-%m-%d")
    return str(value)


class DataProcessor:
    """Loads Excel/CSV epidemic data, matches columns, checks and preprocesses it."""

    def __init__(self):
        self.raw_data = None
        self.cleaned_data = None
        self.series = None
        self.field_mapping = {}
        self.match_log = []
        self.mapping_accuracy = 0.0
        self.integrity_issues = []
        self.source_columns = []

    def match_columns(self, columns):
        """Match source column names to standard fields.

        Exact matches on canonical names are tried first (by alias priority), then
        fuzzy matches where a sufficiently long alias is contained in the column name.
        Returns a dict {standard_field: source_column}; logs every decision.
        """
        mapping = {}
        used = set()
        self.match_log = []
        columns = list(columns)
        canon = {col: canonical_name(col) for col in columns}
        for std in STANDARD_FIELDS:
            aliases = FIELD_ALIASES[std]
            found, method = None, None
            for alias in aliases:
                for col in columns:
                    if col not in used and canon[col] == alias:
                        found, method = col, "exact"
                        break
                if found is not None:
                    break
            if found is None:
                for alias in aliases:
                    if len(alias) < 4:
                        continue
                    for col in columns:
                        if col not in used and alias in canon[col]:
                            found, method = col, "fuzzy"
                            break
                    if found is not None:
                        break
            if found is not None:
                mapping[std] = found
                used.add(found)
                self.match_log.append(f"MATCH     {std!r} <- {found!r} ({method})")
            else:
                self.match_log.append(f"NO MATCH  {std!r}: no source column matched")
        self.mapping_accuracy = len(mapping) / len(STANDARD_FIELDS)
        self.match_log.append(f"Mapping accuracy: {self.mapping_accuracy:.0%}")
        for line in self.match_log:
            logger.info(line)
        if self.mapping_accuracy < MIN_MAPPING_ACCURACY:
            logger.warning(
                "Column mapping accuracy %.0f%% is below the %.0f%% requirement",
                self.mapping_accuracy * 100,
                MIN_MAPPING_ACCURACY * 100,
            )
        return mapping

    def load_raw_data(self, path):
        """Load an Excel (or CSV) file. Returns False and leaves raw_data None on failure."""
        self.raw_data = None
        try:
            if not os.path.isfile(path):
                logger.error("Data file not found: %s", path)
                return False
            ext = os.path.splitext(path)[1].lower()
            if ext in (".xlsx", ".xlsm", ".xls"):
                frame = pd.read_excel(path)
            elif ext == ".csv":
                frame = pd.read_csv(path)
            else:
                logger.error("Unsupported data file type: %s", ext)
                return False
        except Exception as exc:  # any read/parse problem means the file cannot be loaded
            logger.error("Failed to load data file %s: %s", path, exc)
            return False
        if frame is None or frame.empty:
            logger.error("Data file %s contains no rows", path)
            return False
        self.source_columns = [str(c) for c in frame.columns]
        mapping = self.match_columns(frame.columns)
        frame = frame.rename(columns={src: std for std, src in mapping.items()})
        for std in STANDARD_FIELDS:
            if std not in frame.columns:
                frame[std] = np.nan
        self.field_mapping = mapping
        self.raw_data = frame
        return True

    def check_integrity(self):
        """Input data integrity checks. Returns a list of issue descriptions (empty if clean)."""
        issues = []
        if self.raw_data is None:
            self.integrity_issues = ["no data loaded"]
            return list(self.integrity_issues)
        frame = self.raw_data
        for std in STANDARD_FIELDS:
            if std not in self.field_mapping:
                issues.append(f"missing source column for field '{std}'")
                continue
            series = frame[std]
            n_missing = int(series.isna().sum())
            if n_missing:
                issues.append(f"{std}: {n_missing} missing value(s)")
            if std == "date":
                parsed = pd.to_datetime(series, errors="coerce")
                n_bad = int((parsed.isna() & series.notna()).sum())
                if n_bad:
                    issues.append(f"date: {n_bad} unparsable value(s)")
                continue
            numeric = pd.to_numeric(series, errors="coerce")
            n_bad = int((numeric.isna() & series.notna()).sum())
            if n_bad:
                issues.append(f"{std}: {n_bad} non-numeric value(s)")
            n_negative = int((numeric < 0).sum())
            if n_negative:
                issues.append(f"{std}: {n_negative} negative value(s)")
            n_decrease = int((numeric.diff() < 0).sum())
            if n_decrease:
                issues.append(f"{std}: {n_decrease} decrease(s) in a cumulative series")
        if len(frame) != EXPECTED_ROWS:
            issues.append(f"row count {len(frame)} differs from the expected {EXPECTED_ROWS}")
        for issue in issues:
            logger.warning("Integrity issue: %s", issue)
        self.integrity_issues = issues
        return list(issues)

    def clean_data(self):
        """Abnormal data handling: sort by date, drop bad dates, repair values, enforce monotonicity."""
        if self.raw_data is None:
            raise ValueError("no raw data loaded; call load_raw_data() first")
        frame = self.raw_data.copy().reset_index(drop=True)
        parsed = pd.to_datetime(frame["date"], errors="coerce")
        if parsed.notna().any():
            frame = frame.assign(date=parsed).loc[parsed.notna()]
            frame = frame.sort_values("date").drop_duplicates("date").reset_index(drop=True)
        else:
            logger.warning("No parsable dates found; using day indices instead")
            frame["date"] = [f"day_{i}" for i in range(len(frame))]
        for col in STANDARD_FIELDS[1:]:
            values = pd.to_numeric(frame[col], errors="coerce").astype(float)
            values[values < 0] = np.nan  # negative cumulative counts are invalid
            values = values.interpolate(limit_direction="both").fillna(0.0)
            frame[col] = np.maximum.accumulate(values.to_numpy())
        self.cleaned_data = frame
        return frame

    def compute_seir_series(self, population, incubation_days=7):
        """Derive daily S, E, I, R series from the cumulative data.

        - R = cumulative deaths + cumulative recovered
        - active = cumulative confirmed - R
        - E   = rolling sum of new confirmed cases over the incubation window (proxy for
                infected-but-not-yet-confirmed), capped by the active pool
        - I   = active - E
        - S   = population - E - I - R (clipped at 0)
        Returns a DataFrame with columns date, S, E, I, R.
        """
        if population is None or float(population) <= 0:
            raise ValueError(f"abnormal population value {population!r}")
        if int(incubation_days) <= 0:
            raise ValueError("incubation_days must be a positive integer")
        frame = self.cleaned_data if self.cleaned_data is not None else self.clean_data()
        confirmed = frame["cumulative_confirmed"].to_numpy(dtype=float)
        removed = frame["cumulative_deaths"].to_numpy(dtype=float) + frame[
            "cumulative_recovered"
        ].to_numpy(dtype=float)
        active = np.clip(confirmed - removed, 0.0, None)
        new_cases = np.clip(np.diff(confirmed, prepend=confirmed[0]), 0.0, None)
        exposed = pd.Series(new_cases).rolling(window=int(incubation_days), min_periods=1).sum()
        exposed = np.minimum(exposed.to_numpy(), active)
        infectious = active - exposed
        susceptible = np.clip(float(population) - exposed - infectious - removed, 0.0, None)
        self.series = pd.DataFrame(
            {
                "date": [_format_date(d) for d in frame["date"]],
                "S": susceptible,
                "E": exposed,
                "I": infectious,
                "R": removed,
            }
        )
        return self.series

    def save_processed_files(self, output_dir, series=None):
        """Write s.txt, i.txt, r.txt and e.txt (tab-separated: date, value)."""
        series = self.series if series is None else series
        if series is None:
            raise ValueError("no processed series available; call compute_seir_series() first")
        paths = []
        for column, filename in (("S", "s.txt"), ("I", "i.txt"), ("R", "r.txt"), ("E", "e.txt")):
            lines = ["date\tvalue"]
            lines += [f"{d}\t{v:.4f}" for d, v in zip(series["date"], series[column])]
            paths.append(io_utils.write_lines(os.path.join(output_dir, filename), lines))
        return paths
