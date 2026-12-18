"""Loading, validating and preprocessing of Hubei Province COVID-19 data.

Pipeline:
    load_raw_data -> validate_raw_data -> preprocess -> write_standard_files
Preprocessing definitions (population N, cumulative confirmed C, cumulative
deaths D, cumulative recovered/discharged Rc, incubation window k):
    R = min(D + Rc, C)            removed individuals
    I = C - R                     active infectious individuals
    new = max(diff(C), 0)         daily new confirmed cases
    E = rolling sum of new over the last k days (cases still in the latent window)
    S = N - C - E                 susceptible individuals
so that S + E + I + R = N on every day.
"""

import logging
import os
import re
from dataclasses import dataclass

import numpy as np
import pandas as pd

from config import HUBEI_POPULATION

LOGGER = logging.getLogger("data_processing")

STANDARD_FIELDS = ("date", "cumulative_confirmed", "cumulative_deaths",
                   "cumulative_recovered")
NUMERIC_FIELDS = STANDARD_FIELDS[1:]

# Accepted column names (English and Chinese variants) for each standard field.
FIELD_ALIASES = {
    "date": ("date", "日期", "time", "datetime", "report_date", "reportdate"),
    "cumulative_confirmed": ("cumulative_confirmed", "cumulativeconfirmed",
                             "cumulative_cases", "total_confirmed", "confirmed",
                             "累计确诊", "累计确诊病例", "确诊"),
    "cumulative_deaths": ("cumulative_deaths", "cumulativedeaths", "total_deaths",
                          "deaths", "death", "累计死亡", "死亡"),
    "cumulative_recovered": ("cumulative_recovered", "cumulativerecovered",
                             "recovered", "discharges", "discharge", "discharged",
                             "cured", "累计治愈", "累计出院", "出院", "治愈"),
}


@dataclass
class FieldMapping:
    """Mapping from a standard field name to the column found in the file."""
    standard_name: str
    source_column: str
    matched: bool


def _normalize(name):
    """Normalise a column name for matching (case, spaces and separators)."""
    return re.sub(r"[\s_\-\(\)（）:：/]+", "", str(name)).lower()


class DataProcessor:
    """Load, check and preprocess epidemic time series."""

    def __init__(self, population=HUBEI_POPULATION):
        if population is None or float(population) <= 0:
            raise ValueError("population must be positive")
        self.population = float(population)
        self.raw_data = None
        self.processed_data = None
        self.field_mappings = []
        self.match_log = []
        self.source_file = None
        self.row_count = 0
        self.column_count = 0

    def _log(self, message, level=logging.INFO):
        """Record a message both in match_log and in the module logger."""
        self.match_log.append(message)
        LOGGER.log(level, message)

    def match_columns(self, columns):
        """Match file columns to standard fields; returns a list of FieldMapping.

        Exact (normalised) matches are preferred. Otherwise a column containing an
        alias is accepted, ignoring columns that are clearly incremental ("new").
        """
        normalized = {}
        for column in columns:
            normalized.setdefault(_normalize(column), column)
        mappings = []
        for standard, aliases in FIELD_ALIASES.items():
            found, how = None, ""
            for alias in aliases:
                key = _normalize(alias)
                if key in normalized:
                    found, how = normalized[key], "exact"
                    break
            if found is None:
                for alias in aliases:
                    key = _normalize(alias)
                    for norm, original in normalized.items():
                        if "new" in norm or "新增" in norm:
                            continue
                        if key and key in norm:
                            found, how = original, "partial"
                            break
                    if found is not None:
                        break
            matched = found is not None
            mappings.append(FieldMapping(standard, found if matched else "", matched))
            if matched:
                self._log(f"matched field '{standard}' -> column '{found}' ({how})")
            else:
                self._log(f"no column matched field '{standard}'", logging.WARNING)
        return mappings

    def load_raw_data(self, path):
        """Load the Excel file at ``path`` into ``raw_data``.

        Returns False (with raw_data left as None) when the file cannot be read, is
        empty, or has no cumulative confirmed-case column. Missing deaths or
        recovered columns are filled with zeros; a missing date column is replaced
        by a synthetic daily index.
        """
        self.raw_data = None
        self.processed_data = None
        self.field_mappings = []
        self.match_log = []
        self.source_file = path
        if not isinstance(path, str) or not os.path.isfile(path):
            self._log(f"data file not found: {path}", logging.ERROR)
            return False
        try:
            df = pd.read_excel(path, engine="openpyxl")
        except Exception as exc:  # any I/O or format problem means "not loaded"
            self._log(f"cannot read Excel file {path}: {exc}", logging.ERROR)
            return False
        if df is None or df.empty:
            self._log("Excel file contains no data", logging.ERROR)
            return False

        self.row_count, self.column_count = df.shape
        self._log(f"loaded {self.row_count} rows x {self.column_count} columns")
        self.field_mappings = self.match_columns(list(df.columns))
        mapping = {m.standard_name: m for m in self.field_mappings if m.matched}
        if "cumulative_confirmed" not in mapping:
            self._log("required field 'cumulative_confirmed' missing", logging.ERROR)
            return False

        table = pd.DataFrame(index=df.index)
        for name in STANDARD_FIELDS:
            if name in mapping:
                table[name] = df[mapping[name].source_column]
            elif name == "date":
                table[name] = pd.NaT
                self._log("date column missing; a synthetic daily index is used",
                          logging.WARNING)
            else:
                table[name] = 0.0
                self._log(f"field '{name}' missing; filled with zeros",
                          logging.WARNING)

        table["date"] = pd.to_datetime(table["date"], errors="coerce")
        if table["date"].isna().all():
            table["date"] = pd.date_range(start="2020-01-01", periods=len(table),
                                          freq="D")
        for name in NUMERIC_FIELDS:
            table[name] = pd.to_numeric(table[name], errors="coerce")
        self.raw_data = table.reset_index(drop=True)
        return True

    def validate_raw_data(self):
        """Run input integrity checks and return a list of issue descriptions."""
        if self.raw_data is None:
            return ["no raw data loaded"]
        df = self.raw_data
        issues = []
        if df.empty:
            issues.append("raw table is empty")
        bad_dates = int(df["date"].isna().sum())
        if bad_dates:
            issues.append(f"{bad_dates} row(s) with missing or invalid dates")
        if df["date"].dropna().duplicated().any():
            issues.append("duplicate dates found")
        for col in NUMERIC_FIELDS:
            values = pd.to_numeric(df[col], errors="coerce")
            missing = int(values.isna().sum())
            if missing:
                issues.append(f"{col}: {missing} missing or non-numeric value(s)")
            negative = int((values < 0).sum())
            if negative:
                issues.append(f"{col}: {negative} negative value(s)")
            if values.dropna().diff().lt(0).any():
                issues.append(f"{col}: cumulative series decreases")
        for issue in issues:
            LOGGER.warning("data integrity: %s", issue)
        if not issues:
            LOGGER.info("data integrity check passed")
        return issues

    def preprocess(self, incubation_days=7):
        """Compute daily S, E, I, R series and store them in processed_data.

        Missing values are interpolated, cumulative series are made monotone and
        counts are clipped to be non-negative. Returns the processed DataFrame.
        """
        if self.raw_data is None:
            raise ValueError("no raw data loaded; call load_raw_data() first")
        window = int(incubation_days)
        if window < 1:
            raise ValueError("incubation_days must be at least 1")

        df = (self.raw_data.dropna(subset=["date"])
              .sort_values("date")
              .drop_duplicates("date", keep="last")
              .reset_index(drop=True))
        if df.empty:
            raise ValueError("no rows with valid dates")

        arrays = {}
        for col in NUMERIC_FIELDS:
            values = pd.to_numeric(df[col], errors="coerce").astype(float)
            values = values.interpolate(limit_direction="both").fillna(0.0)
            values = values.clip(lower=0.0)
            arrays[col] = np.maximum.accumulate(values.to_numpy(dtype=float))

        confirmed = arrays["cumulative_confirmed"]
        if confirmed.max() > self.population:
            raise ValueError("cumulative confirmed cases exceed the population")
        removed = np.minimum(arrays["cumulative_deaths"]
                             + arrays["cumulative_recovered"], confirmed)
        infectious = confirmed - removed
        new_cases = np.clip(np.diff(confirmed, prepend=0.0), 0.0, None)
        exposed = pd.Series(new_cases).rolling(window=window, min_periods=1).sum()
        exposed = np.minimum(exposed.to_numpy(), np.clip(self.population - confirmed, 0, None))
        susceptible = self.population - confirmed - exposed

        self.processed_data = pd.DataFrame({
            "date": df["date"].to_numpy(),
            "S": susceptible,
            "E": exposed,
            "I": infectious,
            "R": removed,
            "cumulative_confirmed": confirmed,
            "new_cases": new_cases,
        })
        LOGGER.info("preprocessed %d daily records", len(self.processed_data))
        return self.processed_data

    def get_observations(self):
        """Return the processed series as a dict of numpy arrays with "time"."""
        if self.processed_data is None:
            raise ValueError("call preprocess() before get_observations()")
        df = self.processed_data
        return {
            "time": np.arange(len(df), dtype=float),
            "S": df["S"].to_numpy(dtype=float),
            "E": df["E"].to_numpy(dtype=float),
            "I": df["I"].to_numpy(dtype=float),
            "R": df["R"].to_numpy(dtype=float),
            "cumulative_confirmed": df["cumulative_confirmed"].to_numpy(dtype=float),
        }

    def write_standard_files(self, output_dir):
        """Write s.txt, i.txt, r.txt and e.txt (date and daily value per line)."""
        if self.processed_data is None:
            raise ValueError("call preprocess() before writing files")
        os.makedirs(output_dir, exist_ok=True)
        df = self.processed_data
        dates = [pd.Timestamp(d).strftime("%Y-%m-%d") for d in df["date"]]
        written = []
        for column, filename in (("S", "s.txt"), ("I", "i.txt"),
                                 ("R", "r.txt"), ("E", "e.txt")):
            path = os.path.join(output_dir, filename)
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(f"date\t{column}\n")
                for day, value in zip(dates, df[column]):
                    handle.write(f"{day}\t{value:.4f}\n")
            written.append(path)
        return written
