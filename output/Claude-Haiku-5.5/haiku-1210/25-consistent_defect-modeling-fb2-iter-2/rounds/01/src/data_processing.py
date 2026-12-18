"""Data loading, column-name matching and preprocessing for the Hubei COVID-19 data (PRD 2.2, 2.6).

Column matching normalises names (case, spaces, underscores, punctuation are
ignored; Chinese and English are both supported) and then tries two formats:
    * "exact-normalized":   normalised name equals a known alias
    * "keyword-substring":  normalised name contains a keyword and no exclusion token
"""
from __future__ import annotations

import logging
import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

from config import HUBEI_POPULATION, INCUBATION_WINDOW_DAYS

logger = logging.getLogger(__name__)

STANDARD_COLUMNS = ("date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
VALUE_COLUMNS = ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
MAPPING_ACCURACY_THRESHOLD = 0.9

FIELD_ALIASES = {
    "date": {
        "exact": ["date", "日期", "报告日期", "统计日期", "datetime", "reportdate", "report_date"],
        "keywords": ["date", "日期"],
        "exclude": [],
    },
    "cumulative_confirmed": {
        "exact": ["cumulative_confirmed", "cumulativeconfirmed", "累计确诊", "累计确诊病例",
                  "confirmedcumulative", "totalconfirmed", "confirmed"],
        "keywords": ["confirmed", "确诊"],
        "exclude": ["new", "daily", "increase", "suspect", "疑似", "新增"],
    },
    "cumulative_deaths": {
        "exact": ["cumulative_deaths", "cumulativedeaths", "累计死亡", "累计死亡病例",
                  "deaths", "death", "死亡", "totaldeaths"],
        "keywords": ["death", "died", "死亡", "病亡"],
        "exclude": ["new", "daily", "新增", "rate", "率"],
    },
    "cumulative_recovered": {
        "exact": ["cumulative_recovered", "cumulativerecovered", "累计治愈", "累计出院",
                  "出院", "discharges", "discharge", "recovered", "cured", "治愈"],
        "keywords": ["recover", "discharg", "cured", "出院", "治愈"],
        "exclude": ["new", "daily", "新增", "rate", "率"],
    },
}


@dataclass
class ColumnMapping:
    """Mapping of one source column to a standard field."""

    source_column: str
    standard_field: str
    match_format: str
    matched: bool = True


@dataclass
class MatchingLogEntry:
    """One line of the column-matching log."""

    timestamp: datetime
    message: str
    mapping_accuracy: float


def _normalize(name) -> str:
    """Lower-case, NFKC-normalise and strip everything except letters/digits/CJK."""
    text = unicodedata.normalize("NFKC", str(name)).lower()
    return re.sub(r"[^0-9a-z\u4e00-\u9fff]", "", text)


def match_columns(columns) -> tuple:
    """Match source column names to the standard fields.

    Returns (mappings, accuracy, messages): mappings maps standard field ->
    ColumnMapping; accuracy is the fraction of standard fields matched.
    """
    normalized = {col: _normalize(col) for col in columns}
    used = set()
    mappings = {}
    messages = []
    for std in STANDARD_COLUMNS:
        spec = FIELD_ALIASES[std]
        exact = {_normalize(a) for a in spec["exact"]}
        keywords = [_normalize(k) for k in spec["keywords"]]
        excludes = [_normalize(x) for x in spec["exclude"]]
        match = None
        for col in columns:
            if col not in used and normalized[col] in exact:
                match = (col, "exact-normalized")
                break
        if match is None:
            for col in columns:
                norm = normalized[col]
                if col in used or not norm:
                    continue
                if any(k and k in norm for k in keywords) and \
                        not any(x and x in norm for x in excludes):
                    match = (col, "keyword-substring")
                    break
        if match is not None:
            col, fmt = match
            mappings[std] = ColumnMapping(source_column=str(col), standard_field=std,
                                          match_format=fmt, matched=True)
            used.add(col)
            messages.append(f"matched column '{col}' -> '{std}' (format: {fmt})")
        else:
            messages.append(f"no source column matched standard field '{std}'")
    accuracy = len(mappings) / len(STANDARD_COLUMNS)
    messages.append(f"column mapping accuracy: {accuracy:.0%} "
                    f"({len(mappings)}/{len(STANDARD_COLUMNS)} fields)")
    return mappings, accuracy, messages


class DataProcessor:
    """Loads the epidemic table, standardises it and derives S, E, I, R series."""

    def __init__(self):
        self.raw_data = None          # standardised DataFrame (see interface)
        self.source_df = None         # the table exactly as read from file
        self.source_file = None
        self.column_mappings = {}
        self.mapping_accuracy = 0.0
        self.matching_log = []
        self.quality_issues = []

    # ------------------------------------------------------------------ logging
    def _log(self, message: str) -> None:
        entry = MatchingLogEntry(datetime.now(), message, self.mapping_accuracy)
        self.matching_log.append(entry)
        logger.info(message)

    # ------------------------------------------------------------------ loading
    @staticmethod
    def _read_file(path: Path) -> pd.DataFrame:
        suffix = path.suffix.lower()
        if suffix in (".xlsx", ".xlsm", ".xls"):
            return pd.read_excel(path)
        if suffix == ".csv":
            try:
                return pd.read_csv(path, encoding="utf-8-sig")
            except UnicodeDecodeError:
                return pd.read_csv(path, encoding="gbk")
        raise ValueError(f"unsupported file type: {suffix}")

    def load_raw_data(self, path) -> bool:
        """Load the epidemic table from Excel or CSV and standardise it.

        Returns True on success. On failure returns False and leaves raw_data None.
        """
        self.raw_data = None
        self.matching_log = []
        self.quality_issues = []
        try:
            path = Path(path)
            if not path.exists():
                self._log(f"data file not found: {path}")
                return False
            frame = self._read_file(path)
        except Exception as exc:  # any read failure must not crash the program
            logger.error("could not load %s: %s", path, exc)
            return False
        self.source_file = str(path)
        self.source_df = frame
        if frame.empty:
            self._log("data file contains no rows")
            return False
        return self._standardize(frame)

    @property
    def source_shape(self) -> tuple:
        """(rows, columns) of the table as read from the file."""
        if self.source_df is None:
            return (0, 0)
        return tuple(self.source_df.shape)

    def _standardize(self, frame: pd.DataFrame) -> bool:
        mappings, accuracy, messages = match_columns(list(frame.columns))
        self.column_mappings = mappings
        self.mapping_accuracy = accuracy
        for message in messages:
            self._log(message)
        if accuracy < MAPPING_ACCURACY_THRESHOLD or len(mappings) < len(STANDARD_COLUMNS):
            self._log("required fields could not all be matched; data not usable")
            return False

        table = pd.DataFrame({std: frame[mappings[std].source_column]
                              for std in STANDARD_COLUMNS})
        cleaned = self._clean(table)
        if cleaned is None:
            return False
        self.raw_data = cleaned
        return True

    def _clean(self, table: pd.DataFrame):
        """Integrity checks and abnormal-data handling for the standardised table."""
        issues = []
        table = table.copy()
        table["date"] = pd.to_datetime(table["date"], errors="coerce")
        bad_dates = int(table["date"].isna().sum())
        if bad_dates:
            issues.append(f"dropped {bad_dates} row(s) with unreadable dates")
            table = table.dropna(subset=["date"])
        for col in VALUE_COLUMNS:
            table[col] = pd.to_numeric(table[col], errors="coerce")
        table = table.sort_values("date", kind="mergesort")
        missing = int(table[list(VALUE_COLUMNS)].isna().sum().sum())
        if missing:
            issues.append(f"interpolated {missing} missing numeric value(s)")
            table[list(VALUE_COLUMNS)] = table[list(VALUE_COLUMNS)].interpolate(
                limit_direction="both")
        for col in VALUE_COLUMNS:
            negatives = int((table[col] < 0).sum())
            if negatives:
                issues.append(f"clipped {negatives} negative value(s) in '{col}' to 0")
                table[col] = table[col].clip(lower=0)
            decreases = int((table[col].diff() < 0).sum())
            if decreases:
                issues.append(f"enforced non-decreasing cumulative values in '{col}' "
                              f"({decreases} decrease(s) corrected)")
                table[col] = table[col].cummax()
        duplicates = int(table["date"].duplicated().sum())
        if duplicates:
            issues.append(f"removed {duplicates} duplicated date(s)")
            table = table.drop_duplicates("date", keep="last")
        table = table.reset_index(drop=True)
        self.quality_issues = issues
        for issue in issues:
            self._log(f"data quality: {issue}")
        if table.empty:
            self._log("no usable rows remain after cleaning")
            return None
        return table

    # ------------------------------------------------------------- processing
    def compute_daily_states(self, population: float = HUBEI_POPULATION,
                             incubation_days: int = INCUBATION_WINDOW_DAYS):
        """Derive daily S, E, I, R series from the cumulative counts.

        I = confirmed - deaths - recovered (active cases)
        R = deaths + recovered (removed)
        E = confirmed cases over the next ``incubation_days`` days (unconfirmed
            exposed pool, an estimate)
        S = N - E - I - R (so that S + E + I + R = N)
        Returns a DataFrame with columns date, S, E, I, R, or None on failure.
        """
        if self.raw_data is None:
            logger.error("no standardised data loaded")
            return None
        if population <= 0:
            logger.error("population must be positive")
            return None
        df = self.raw_data
        confirmed = df["cumulative_confirmed"].to_numpy(dtype=float)
        removed = (df["cumulative_deaths"] + df["cumulative_recovered"]).to_numpy(dtype=float)
        if population < confirmed.max():
            logger.error("population is smaller than the cumulative confirmed count")
            return None
        n = len(df)
        infected = np.clip(confirmed - removed, 0.0, None)
        new_cases = np.clip(np.diff(confirmed, prepend=confirmed[0]), 0.0, None)
        exposed = np.zeros(n)
        for day in range(n):
            exposed[day] = new_cases[day + 1:day + 1 + incubation_days].sum()
        susceptible = np.clip(population - exposed - infected - removed, 0.0, None)
        return pd.DataFrame({
            "date": df["date"].to_numpy(),
            "S": susceptible,
            "E": exposed,
            "I": infected,
            "R": removed,
        })

    # ------------------------------------------------------------- outputs
    def save_standardized_files(self, daily: pd.DataFrame, output_dir) -> dict:
        """Write one value per day to s.txt, i.txt, r.txt and e.txt."""
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        paths = {}
        for file_name, column in (("s.txt", "S"), ("i.txt", "I"),
                                  ("r.txt", "R"), ("e.txt", "E")):
            path = output_dir / file_name
            try:
                np.savetxt(path, daily[column].to_numpy(dtype=float), fmt="%.4f",
                           header=f"Daily {column} for Hubei Province (one value per day)")
                paths[file_name] = str(path)
            except OSError as exc:
                logger.error("could not write %s: %s", path, exc)
        return paths

    def save_raw_csv(self, path) -> bool:
        """Save the standardised raw table as CSV."""
        if self.raw_data is None:
            return False
        try:
            Path(path).parent.mkdir(parents=True, exist_ok=True)
            self.raw_data.to_csv(path, index=False, encoding="utf-8-sig")
            return True
        except OSError as exc:
            logger.error("could not write %s: %s", path, exc)
            return False

    def write_matching_log(self, path) -> bool:
        """Write the column-matching log to a text file."""
        try:
            Path(path).parent.mkdir(parents=True, exist_ok=True)
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("Column matching log\n")
                for entry in self.matching_log:
                    handle.write(f"{entry.timestamp:%Y-%m-%d %H:%M:%S} | "
                                 f"accuracy={entry.mapping_accuracy:.2f} | {entry.message}\n")
            return True
        except OSError as exc:
            logger.error("could not write matching log: %s", exc)
            return False
