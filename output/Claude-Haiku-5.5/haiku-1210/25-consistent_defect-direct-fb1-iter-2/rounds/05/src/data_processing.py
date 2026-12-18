"""Loading, column-name matching, integrity checks and preprocessing of COVID-19 data.

Column names are matched after normalisation: case is ignored and all separators
(underscores, spaces, hyphens, dots) are removed, so ``"Cumulative Confirmed"``,
``"cumulative_confirmed"``, ``"CumulativeConfirmed"``, ``"CUMULATIVE-CONFIRMED"``
and ``"累计确诊"`` all map to the same standard field.
"""

import logging
import os
import re

import numpy as np
import pandas as pd

from config import HUBEI_POPULATION, INCUBATION_DAYS
from utils import ensure_dir

logger = logging.getLogger(__name__)

KEY_FIELDS = ("date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
CUMULATIVE_FIELDS = KEY_FIELDS[1:]

FIELD_ALIASES = {
    "date": ("date", "day", "report_date", "stat_date", "statistic_date", "日期", "时间", "统计日期"),
    "cumulative_confirmed": ("cumulative_confirmed", "total_confirmed", "cum_confirmed",
                             "confirmed_cumulative", "confirmed", "累计确诊", "确诊"),
    "cumulative_deaths": ("cumulative_deaths", "total_deaths", "cum_deaths", "deaths_cumulative",
                          "deaths", "death", "累计死亡", "死亡"),
    "cumulative_recovered": ("cumulative_recovered", "total_recovered", "cum_recovered",
                             "recovered_cumulative", "cumulative_discharged", "discharged",
                             "recovered", "cured", "累计治愈", "累计出院", "治愈", "出院"),
}

# Tokens marking a column as a daily/incremental quantity; such columns must not be
# matched to cumulative fields by partial (containment) matching.
DAILY_MARKERS = ("new", "daily", "increase", "increment", "新增", "每日", "当日")


def normalize_column_name(name):
    """Normalise a column name for matching: lower case, separators removed.

    Only ASCII letters, digits and CJK characters are kept, so underscores,
    spaces, hyphens and dots do not affect matching.
    """
    text = str(name).strip().lower()
    return re.sub(r"[^0-9a-z\u4e00-\u9fff]+", "", text)


class DataProcessor:
    """Load Hubei COVID-19 data, clean it and derive daily S, E, I, R series."""

    def __init__(self):
        self.raw_data = None
        self.source_path = None
        self.column_mapping = {}
        self.match_log = []
        self.integrity_report = []
        self.series = None

    # ------------------------------------------------------------------ logging
    def _log(self, message):
        self.match_log.append(message)
        logger.info(message)

    # ------------------------------------------------------------- properties
    @property
    def mapping_accuracy(self):
        """Fraction of the key fields that were matched to a source column."""
        matched = sum(1 for field in KEY_FIELDS if field in self.column_mapping)
        return matched / len(KEY_FIELDS)

    # ---------------------------------------------------------------- loading
    def _read_file(self, path):
        """Read an Excel or CSV file into a DataFrame."""
        if not os.path.isfile(path):
            raise FileNotFoundError(f"file not found: {path}")
        extension = os.path.splitext(path)[1].lower()
        if extension in (".xlsx", ".xlsm"):
            return pd.read_excel(path, engine="openpyxl")
        if extension == ".csv":
            try:
                return pd.read_csv(path, encoding="utf-8-sig")
            except UnicodeDecodeError:
                return pd.read_csv(path, encoding="gbk")
        raise ValueError(f"unsupported file type '{extension}'")

    def match_columns(self, columns):
        """Map source column names to standard field names.

        Pass 1 uses exact matches on normalised names; pass 2 uses containment of the
        (longest-first) normalised aliases, excluding columns that denote daily or new
        quantities. Every decision is recorded in the match log.
        Returns a dict {standard_field: source_column}.
        """
        normalized = {column: normalize_column_name(column) for column in columns}
        mapping = {}
        used = set()

        for field, aliases in FIELD_ALIASES.items():
            alias_set = {normalize_column_name(alias) for alias in aliases}
            for column in columns:
                if column in used:
                    continue
                if normalized[column] in alias_set:
                    mapping[field] = column
                    used.add(column)
                    self._log(f"[MATCH exact] '{column}' -> '{field}'")
                    break

        for field, aliases in FIELD_ALIASES.items():
            if field in mapping:
                continue
            ordered = sorted({normalize_column_name(a) for a in aliases}, key=len, reverse=True)
            for column in columns:
                if column in used:
                    continue
                name = normalized[column]
                if any(normalize_column_name(marker) in name for marker in DAILY_MARKERS):
                    continue
                if any(alias and alias in name for alias in ordered):
                    mapping[field] = column
                    used.add(column)
                    self._log(f"[MATCH partial] '{column}' -> '{field}'")
                    break

        for field in KEY_FIELDS:
            if field not in mapping:
                self._log(f"[MATCH missing] no column found for '{field}'")
        for column in columns:
            if column not in used:
                self._log(f"[MATCH unused] column '{column}' not mapped")
        self._log(f"mapping accuracy: {len([f for f in KEY_FIELDS if f in mapping])}/"
                  f"{len(KEY_FIELDS)} key fields matched")
        return mapping

    def load_raw_data(self, path):
        """Load a CSV/Excel file and standardise the key fields.

        Returns True on success. On failure returns False and leaves ``raw_data`` None.
        """
        self.raw_data = None
        self.match_log = []
        self.column_mapping = {}
        self.integrity_report = []
        self.source_path = path
        try:
            frame = self._read_file(path)
        except Exception as exc:  # any read/parse failure is reported, not raised
            self._log(f"cannot load '{path}': {exc}")
            return False
        if frame is None or frame.empty:
            self._log(f"file '{path}' contains no rows")
            return False

        frame.columns = [str(c) for c in frame.columns]
        mapping = self.match_columns(list(frame.columns))
        self.column_mapping = mapping
        if any(field not in mapping for field in KEY_FIELDS):
            self._log("required key fields are missing; data not loaded")
            return False

        rename_map = {source: field for field, source in mapping.items()}
        frame = frame.rename(columns=rename_map)
        cleaned = self._clean(frame)
        if cleaned.empty:
            self._log("no valid rows remain after cleaning")
            return False
        self.raw_data = cleaned
        return True

    def _clean(self, frame):
        """Parse dates, coerce numbers, repair missing/negative/non-monotone values."""
        issues = []
        frame = frame.copy()
        raw_dates = frame["date"]
        if pd.api.types.is_numeric_dtype(raw_dates):
            parsed = pd.to_datetime(raw_dates, unit="D", origin="1899-12-30", errors="coerce")
        else:
            parsed = pd.to_datetime(raw_dates, errors="coerce")
        bad_dates = int(parsed.isna().sum())
        if bad_dates:
            issues.append(f"{bad_dates} rows with unparseable dates dropped")
        frame["date"] = parsed
        frame = frame.loc[frame["date"].notna()].copy()

        for field in CUMULATIVE_FIELDS:
            values = pd.to_numeric(frame[field], errors="coerce")
            missing = int(values.isna().sum())
            if missing:
                issues.append(f"{field}: {missing} missing values interpolated")
            values = values.interpolate(limit_direction="both").fillna(0.0)
            negatives = int((values < 0).sum())
            if negatives:
                issues.append(f"{field}: {negatives} negative values clipped to 0")
            values = values.clip(lower=0.0)
            monotone = values.cummax()
            corrected = int((monotone != values).sum())
            if corrected:
                issues.append(f"{field}: {corrected} non-monotone cumulative values corrected")
            frame[field] = monotone.astype(float)

        frame = frame.sort_values("date").drop_duplicates("date", keep="last")
        frame = frame.reset_index(drop=True)
        self.integrity_report = issues
        for issue in issues:
            logger.warning("data integrity: %s", issue)
        return frame

    def save_raw_csv(self, path):
        """Save the standardised raw table as CSV."""
        if self.raw_data is None:
            raise ValueError("no data loaded; call load_raw_data first")
        ensure_dir(os.path.dirname(os.path.abspath(path)))
        self.raw_data.to_csv(path, index=False, encoding="utf-8-sig")
        return path

    # ---------------------------------------------------------- preprocessing
    def compute_seir_series(self, population=HUBEI_POPULATION, incubation_days=INCUBATION_DAYS):
        """Derive daily S, E, I, R from cumulative confirmed, deaths and recoveries.

        I = active cases = confirmed - (deaths + recovered)
        R = removed = deaths + recovered
        E = new confirmed cases in the following ``incubation_days`` days
        S = population - confirmed - E
        Returns a DataFrame with columns date, S, E, I, R, new_confirmed.
        """
        if self.raw_data is None:
            raise ValueError("no data loaded; call load_raw_data first")
        if population <= 0:
            raise ValueError("population must be positive")
        if incubation_days < 1:
            raise ValueError("incubation_days must be at least 1")

        frame = self.raw_data
        confirmed = frame["cumulative_confirmed"].to_numpy(dtype=float)
        removed_raw = (frame["cumulative_deaths"].to_numpy(dtype=float)
                       + frame["cumulative_recovered"].to_numpy(dtype=float))
        if np.any(removed_raw > confirmed):
            logger.warning("deaths+recovered exceed confirmed on some days; capped at confirmed")
        removed = np.minimum(removed_raw, confirmed)
        infectious = np.maximum(confirmed - removed, 0.0)
        new_cases = np.maximum(np.diff(confirmed, prepend=confirmed[0]), 0.0)
        n_days = len(confirmed)
        exposed = np.array([new_cases[t:t + incubation_days].sum() for t in range(n_days)])
        susceptible = np.maximum(population - confirmed - exposed, 0.0)

        self.series = pd.DataFrame({
            "date": frame["date"].to_numpy(),
            "S": susceptible,
            "E": exposed,
            "I": infectious,
            "R": removed,
            "new_confirmed": new_cases,
        })
        return self.series

    def observed_arrays(self):
        """Return the derived daily S, E, I, R series as numpy arrays."""
        if self.series is None:
            raise ValueError("series not computed; call compute_seir_series first")
        return {key: self.series[key].to_numpy(dtype=float) for key in ("S", "E", "I", "R")}

    def write_standard_files(self, directory):
        """Write one-value-per-line text files s.txt, i.txt, r.txt and e.txt."""
        if self.series is None:
            raise ValueError("series not computed; call compute_seir_series first")
        ensure_dir(directory)
        paths = {}
        for filename, column in (("s.txt", "S"), ("i.txt", "I"), ("r.txt", "R"), ("e.txt", "E")):
            path = os.path.join(directory, filename)
            with open(path, "w", encoding="utf-8") as handle:
                for value in self.series[column].to_numpy(dtype=float):
                    handle.write(f"{value:.4f}\n")
            paths[filename] = path
        return paths
