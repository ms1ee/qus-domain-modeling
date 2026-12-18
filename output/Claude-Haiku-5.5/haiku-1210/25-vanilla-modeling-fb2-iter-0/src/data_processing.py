"""Data loading, column matching, cleaning and preprocessing of COVID-19 data.

The raw Hubei Province table is matched to four standard fields (date,
cumulative confirmed, cumulative deaths, cumulative recovered) using
normalised names, so that Chinese/English mixtures, underscores, spaces and
case differences all match. Every matching decision is logged.
"""

import logging
import os
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

DEFAULT_POPULATION = 58_500_000
EXPECTED_ROWS = 77

STANDARD_FIELDS = {
    "date": ["date", "日期", "时间", "datetime", "report date", "report_date",
             "time", "statistical date", "统计日期"],
    "cumulative_confirmed": ["cumulative_confirmed", "cumulative confirmed",
                             "confirmed cumulative", "total confirmed", "confirmed",
                             "累计确诊", "累计确诊病例", "累计确诊人数", "确诊", "确诊人数"],
    "cumulative_deaths": ["cumulative_deaths", "cumulative deaths", "deaths", "death",
                          "total deaths", "累计死亡", "累计死亡人数", "死亡", "死亡人数"],
    "cumulative_recovered": ["cumulative_recovered", "cumulative recovered", "recovered",
                             "cumulative_discharged", "cumulative discharged", "discharged",
                             "discharge", "累计治愈", "治愈", "累计出院", "出院",
                             "累计治愈出院"],
}
REQUIRED_FIELDS = tuple(STANDARD_FIELDS)
NUMERIC_FIELDS = ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
IGNORE_TOKENS = ("新增", "日增", "new", "daily", "rate", "percent", "率", "比例", "ratio")
DAILY_OUTPUTS = {"s": "S", "i": "I", "r": "R", "e": "E"}


def normalize_name(name):
    """Lower-case a column name and remove separators and spaces."""
    text = str(name).strip().lower()
    return re.sub(r"[\s_\-./()（）:：]+", "", text)


@dataclass
class ColumnMapping:
    """Result of matching one source column to a standard field."""

    source_column: str
    standard_field: str
    match_succeeded: bool
    match_method: str = "none"


@dataclass
class MatchingLog:
    """One entry of the column matching log."""

    entry_timestamp: datetime
    message: str
    mapping_accuracy: float


class DataProcessor:
    """Loads, validates, cleans and converts the epidemic table."""

    def __init__(self, population=DEFAULT_POPULATION, latent_window=5):
        if population <= 0:
            raise ValueError("population must be positive")
        if latent_window < 1:
            raise ValueError("latent window must be at least one day")
        self.population = float(population)
        self.latent_window = int(latent_window)
        self.raw_data = None
        self.source_path = None
        self.column_mappings = []
        self.matching_logs = []
        self.mapping_accuracy = 0.0
        self.integrity_issues = []
        self.daily_data = None

    def _log(self, message, accuracy=None):
        """Record a matching or processing log entry."""
        value = self.mapping_accuracy if accuracy is None else accuracy
        self.matching_logs.append(MatchingLog(datetime.now(), message, float(value)))
        logger.info(message)

    def match_columns(self, columns):
        """Match source column names to the standard fields.

        Exact matches of normalised names score higher than substring matches.
        A source column is used for at most one standard field.

        Returns:
            list of ColumnMapping, one per standard field.
        """
        mappings = []
        used = set()
        matched = 0
        for field, synonyms in STANDARD_FIELDS.items():
            normalized_synonyms = [normalize_name(s) for s in synonyms]
            best_column, best_score, best_method = None, 0, "none"
            for column in columns:
                if column in used:
                    continue
                name = normalize_name(column)
                if not name:
                    continue
                if name in normalized_synonyms:
                    score, method = 3, "exact"
                elif any(token in name for token in IGNORE_TOKENS):
                    continue
                elif len(name) >= 2 and any(
                        len(s) >= 2 and (s in name or name in s) for s in normalized_synonyms):
                    score, method = 1, "fuzzy"
                else:
                    continue
                if score > best_score:
                    best_column, best_score, best_method = column, score, method
            if best_column is None:
                mappings.append(ColumnMapping("", field, False, "none"))
                self._log(f"no source column matched standard field '{field}'")
            else:
                used.add(best_column)
                matched += 1
                mappings.append(ColumnMapping(best_column, field, True, best_method))
                self._log(f"matched '{best_column}' -> '{field}' ({best_method} match)")
        accuracy = matched / len(STANDARD_FIELDS)
        self.column_mappings = mappings
        self.mapping_accuracy = accuracy
        self._log(f"column mapping accuracy {accuracy:.0%} "
                  f"({matched}/{len(STANDARD_FIELDS)} fields)", accuracy)
        return mappings

    def _resolve_date_column(self, table, mappings):
        """Auto-detect a date column when none matched by name."""
        date_index = next((i for i, m in enumerate(mappings)
                           if m.standard_field == "date"), None)
        if date_index is None or mappings[date_index].match_succeeded:
            return mappings
        used = {m.source_column for m in mappings if m.match_succeeded}
        for column in table.columns:
            if column in used:
                continue
            series = table[column]
            if not (pd.api.types.is_datetime64_any_dtype(series) or series.dtype == object):
                continue
            ratio = pd.to_datetime(series, errors="coerce").notna().mean()
            if ratio >= 0.9:
                mappings[date_index] = ColumnMapping(column, "date", True, "auto-detected")
                self._log(f"auto-detected date column '{column}' ({ratio:.0%} parseable)")
                matched = sum(1 for m in mappings if m.match_succeeded)
                self.mapping_accuracy = matched / len(STANDARD_FIELDS)
                self.column_mappings = mappings
                break
        return mappings

    def load_raw_data(self, path):
        """Load the epidemic table (Excel or CSV) and prepare it.

        Returns:
            True on success; False (raw_data stays None) if the file cannot be
            loaded or required fields cannot be matched.
        """
        self.raw_data = None
        file_path = os.fspath(path) if path is not None else ""
        if not file_path or not os.path.isfile(file_path):
            self._log(f"data file not found: '{file_path}'", 0.0)
            return False
        try:
            if file_path.lower().endswith(".csv"):
                table = pd.read_csv(file_path)
            else:
                table = pd.read_excel(file_path, sheet_name=0, engine="openpyxl")
        except Exception as exc:  # pandas raises many exception types
            self._log(f"failed to read '{file_path}': {exc}", 0.0)
            return False
        if table.empty:
            self._log(f"data file '{file_path}' contains no rows", 0.0)
            return False
        table.columns = [str(c).strip() for c in table.columns]
        self._log(f"loaded {len(table)} rows x {table.shape[1]} columns from {file_path}")
        mappings = self.match_columns(list(table.columns))
        mappings = self._resolve_date_column(table, mappings)
        missing = [m.standard_field for m in mappings if not m.match_succeeded]
        if missing:
            self._log(f"cannot load data: missing standard fields {missing}")
            return False
        rename = {m.source_column: m.standard_field for m in mappings}
        table = table.rename(columns=rename)
        table = self._clean(table)
        if table.empty:
            self._log("no usable rows remain after cleaning")
            return False
        self.raw_data = table
        self.source_path = file_path
        self.validate_integrity()
        return True

    def _clean(self, table):
        """Parse dates and numbers, repair anomalies and enforce monotonic totals."""
        table = table.copy()
        original_rows = len(table)
        table["date"] = pd.to_datetime(table["date"], errors="coerce")
        invalid_dates = int(table["date"].isna().sum())
        if invalid_dates:
            self.integrity_issues.append(f"{invalid_dates} rows with unreadable dates dropped")
            self._log(f"dropped {invalid_dates} rows with unreadable dates")
            table = table[table["date"].notna()].copy()
        for field in NUMERIC_FIELDS:
            values = pd.to_numeric(table[field], errors="coerce")
            non_numeric = int(values.isna().sum())
            negative = int((values < 0).sum())
            values = values.mask(values < 0)
            if non_numeric or negative:
                message = (f"{field}: {non_numeric} missing/invalid and {negative} "
                           f"negative values repaired by interpolation")
                self.integrity_issues.append(message)
                self._log(message)
            values = values.interpolate(limit_direction="both")
            if values.isna().all():
                values = values.fillna(0)
            table[field] = np.round(values.to_numpy(dtype=float)).astype(np.int64)
        table = table.sort_values("date").drop_duplicates("date", keep="last")
        table = table.reset_index(drop=True)
        for field in NUMERIC_FIELDS:
            table[field] = np.maximum.accumulate(table[field].to_numpy())
        removed = table["cumulative_deaths"] + table["cumulative_recovered"]
        inconsistent = int((table["cumulative_confirmed"] < removed).sum())
        if inconsistent:
            table["cumulative_confirmed"] = np.maximum(table["cumulative_confirmed"], removed)
            message = f"{inconsistent} rows had confirmed < deaths + recovered; corrected"
            self.integrity_issues.append(message)
            self._log(message)
        if len(table) != original_rows:
            self._log(f"cleaned table has {len(table)} rows (input had {original_rows})")
        return table

    def validate_integrity(self):
        """Check the loaded table and return a list of issue descriptions."""
        issues = []
        if self.raw_data is None:
            return ["no data loaded"]
        table = self.raw_data
        for field in REQUIRED_FIELDS:
            if field not in table.columns:
                issues.append(f"missing column '{field}'")
        if table["date"].isna().any():
            issues.append("missing dates present")
        if table["date"].duplicated().any():
            issues.append("duplicate dates present")
        for field in NUMERIC_FIELDS:
            if field not in table.columns:
                continue
            if (table[field] < 0).any():
                issues.append(f"negative values in '{field}'")
            if not table[field].is_monotonic_increasing:
                issues.append(f"'{field}' is not monotonically non-decreasing")
        removed = table["cumulative_deaths"] + table["cumulative_recovered"]
        if (table["cumulative_confirmed"] < removed).any():
            issues.append("confirmed cases smaller than deaths + recovered")
        if len(table) != EXPECTED_ROWS:
            issues.append(f"expected {EXPECTED_ROWS} rows, found {len(table)}")
        for issue in issues:
            self._log(f"integrity check: {issue}")
        return issues

    def compute_daily_values(self):
        """Compute daily S, E, I and R counts from the cumulative data.

        Returns:
            pandas.DataFrame with columns date, S, E, I, R, new_confirmed.
        """
        if self.raw_data is None:
            raise ValueError("no data loaded: call load_raw_data() first")
        table = self.raw_data
        confirmed = table["cumulative_confirmed"].to_numpy(dtype=float)
        removed = (table["cumulative_deaths"] + table["cumulative_recovered"]).to_numpy(dtype=float)
        new_cases = np.maximum(np.diff(confirmed, prepend=confirmed[0]), 0.0)
        cumulative_new = np.cumsum(new_cases)
        lagged = np.zeros_like(cumulative_new)
        window = self.latent_window
        if window < len(cumulative_new):
            lagged[window:] = cumulative_new[:-window]
        exposed_window = cumulative_new - lagged
        active = np.maximum(confirmed - removed, 0.0)
        exposed = np.minimum(exposed_window, active)
        infectious = active - exposed
        susceptible = np.maximum(self.population - confirmed, 0.0)
        if confirmed.max() > self.population:
            self._log("cumulative confirmed cases exceed the assumed population")
        daily = pd.DataFrame({
            "date": table["date"].to_numpy(),
            "S": np.rint(susceptible).astype(np.int64),
            "E": np.rint(exposed).astype(np.int64),
            "I": np.rint(infectious).astype(np.int64),
            "R": np.rint(removed).astype(np.int64),
            "new_confirmed": np.rint(new_cases).astype(np.int64),
        })
        self.daily_data = daily
        return daily

    def daily_arrays(self):
        """Return the daily series as float arrays keyed by S, E, I, R."""
        if self.daily_data is None:
            self.compute_daily_values()
        return {key: self.daily_data[key].to_numpy(dtype=float) for key in ("S", "E", "I", "R")}

    def write_standardized_files(self, output_dir):
        """Write s.txt, i.txt, r.txt and e.txt (tab-separated date and value).

        Returns:
            dict mapping stem names ("s", "i", "r", "e") to file paths.
        """
        if self.daily_data is None:
            self.compute_daily_values()
        directory = Path(output_dir)
        directory.mkdir(parents=True, exist_ok=True)
        paths = {}
        dates = pd.to_datetime(self.daily_data["date"]).dt.strftime("%Y-%m-%d")
        for stem, column in DAILY_OUTPUTS.items():
            path = directory / f"{stem}.txt"
            frame = pd.DataFrame({"date": dates, "value": self.daily_data[column]})
            frame.to_csv(path, sep="\t", index=False)
            paths[stem] = str(path)
        self._log(f"wrote standardized files to {directory}")
        return paths
