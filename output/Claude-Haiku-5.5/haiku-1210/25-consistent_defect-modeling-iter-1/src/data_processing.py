"""Loading, column-name matching and preprocessing of Hubei COVID-19 data.

Standard fields produced by the matching step:
    date, cumulative_confirmed, cumulative_deaths, cumulative_recovered

Compartments derived from the cumulative counts (N = population):
    S = N - cumulative_confirmed
    E = new cases within the latent window (carved out of active cases)
    I = active cases - E                    (active = confirmed - deaths - recovered)
    R = cumulative_deaths + cumulative_recovered
so that S + E + I + R = N on every day.
"""

import difflib
import logging
import os
import re
from dataclasses import dataclass
from datetime import datetime

import numpy as np
import pandas as pd

from config import HUBEI_POPULATION, LATENT_WINDOW_DAYS

logger = logging.getLogger(__name__)

STANDARD_FIELDS = ("date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
CUMULATIVE_FIELDS = ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
MATCH_THRESHOLD = 0.75
NEW_CASE_MARKERS = ("new", "daily", "新增", "当日", "每日")

FIELD_SYNONYMS = {
    "date": ["date", "日期", "time", "report date", "report_date", "reportdate",
             "day", "dt", "数据日期", "统计日期", "Date", "DATE"],
    "cumulative_confirmed": ["cumulative_confirmed", "cumulative confirmed",
                             "confirmed_cumulative", "total_confirmed",
                             "累计确诊", "累计确诊病例", "累计确诊人数",
                             "确诊累计", "confirmed", "cum_confirmed",
                             "Cumulative Confirmed", "Confirmed"],
    "cumulative_deaths": ["cumulative_deaths", "cumulative deaths", "death_cumulative",
                          "total_deaths", "deaths", "death", "累计死亡",
                          "累计死亡病例", "死亡", "死亡累计", "Deaths"],
    "cumulative_recovered": ["cumulative_recovered", "cumulative recovered",
                             "recovered", "累计治愈", "累计出院", "治愈", "出院",
                             "cumulative_discharges", "discharges", "discharge",
                             "累计治愈出院", "累计出院病例", "Recovered", "Discharges"],
}


def normalize_name(name):
    """Lower-case a column name and strip spaces, underscores and punctuation."""
    text = str(name).strip().lower()
    return re.sub(r"[\s_\-\.\(\)\uff08\uff09/]+", "", text)


def similarity_score(raw_norm, syn_norm):
    """Similarity in [0, 1] between two normalised names.

    Exact match -> 1.0; containment -> 0.8..0.95; otherwise difflib ratio.
    """
    if not raw_norm or not syn_norm:
        return 0.0
    if raw_norm == syn_norm:
        return 1.0
    shorter, longer = sorted((raw_norm, syn_norm), key=len)
    if shorter in longer:
        return 0.8 + 0.15 * len(shorter) / len(longer)
    return difflib.SequenceMatcher(None, raw_norm, syn_norm).ratio()


@dataclass
class ColumnMapping:
    """A raw column matched to a standard field."""

    raw_column_name: str
    standard_field: str
    match_accuracy: float


@dataclass
class MappingLog:
    """Timestamped message produced during column matching or preprocessing."""

    timestamp: datetime
    message: str


class DataProcessor:
    """Loads epidemic data, matches columns and derives S, E, I, R series."""

    def __init__(self):
        self.raw_data = None
        self.raw_frame = None
        self.source_path = None
        self.column_mappings = []
        self.mapping_logs = []
        self.mapping_accuracy = 0.0
        self.compartments = None

    # ------------------------------------------------------------------ logging
    def _log(self, message, level="INFO"):
        self.mapping_logs.append(MappingLog(datetime.now(), f"[{level}] {message}"))
        getattr(logger, level.lower(), logger.info)(message)

    # --------------------------------------------------------------- matching
    def match_columns(self, columns):
        """Match raw column names to the standard fields.

        Returns:
            list of ColumnMapping, one per matched standard field.
            self.mapping_accuracy holds the fraction of standard fields matched.
        """
        columns = [str(c) for c in columns]
        self._log(f"matching {len(columns)} raw columns: {columns}")
        candidates = []
        for raw in columns:
            raw_norm = normalize_name(raw)
            is_new_case_column = any(marker in raw_norm for marker in NEW_CASE_MARKERS)
            for std, synonyms in FIELD_SYNONYMS.items():
                if is_new_case_column and std in CUMULATIVE_FIELDS:
                    continue
                score = max(similarity_score(raw_norm, normalize_name(s)) for s in synonyms)
                if score >= MATCH_THRESHOLD:
                    candidates.append((score, raw, std))

        candidates.sort(key=lambda item: (-item[0], item[1], item[2]))
        chosen = {}
        used_columns = set()
        for score, raw, std in candidates:
            if std in chosen or raw in used_columns:
                continue
            chosen[std] = (raw, score)
            used_columns.add(raw)
            self._log(f"mapped '{raw}' -> '{std}' (accuracy {score:.2f})")

        mappings = []
        for std in STANDARD_FIELDS:
            if std in chosen:
                raw, score = chosen[std]
                mappings.append(ColumnMapping(raw, std, float(score)))
            else:
                self._log(f"no raw column matched standard field '{std}'", "WARNING")
        self.column_mappings = mappings
        self.mapping_accuracy = len(mappings) / len(STANDARD_FIELDS)
        self._log(f"mapping accuracy (matched fields / standard fields) = "
                  f"{self.mapping_accuracy:.2%}")
        return mappings

    # ---------------------------------------------------------------- loading
    @staticmethod
    def _read_csv(path):
        try:
            return pd.read_csv(path, encoding="utf-8-sig")
        except UnicodeDecodeError:
            return pd.read_csv(path, encoding="gbk")

    def _standardize(self, frame):
        """Rename matched columns, clean values and enforce monotone cumulatives."""
        rename_map = {m.raw_column_name: m.standard_field for m in self.column_mappings}
        df = frame.rename(columns=rename_map)
        if "date" not in df.columns:
            self._log("date column not found; cannot build the time series", "ERROR")
            return None

        df["date"] = pd.to_datetime(df["date"], errors="coerce")
        invalid = df["date"].isna()
        if invalid.any():
            self._log(f"dropping {int(invalid.sum())} rows with unparsable dates", "WARNING")
            df = df.loc[~invalid]
        df = df.sort_values("date", kind="stable").reset_index(drop=True)

        for field in CUMULATIVE_FIELDS:
            if field not in df.columns:
                self._log(f"field '{field}' missing; filled with zeros", "WARNING")
                df[field] = 0.0
            values = pd.to_numeric(df[field], errors="coerce")
            n_missing = int(values.isna().sum())
            n_negative = int((values < 0).sum())
            if n_missing or n_negative:
                self._log(f"field '{field}': {n_missing} missing and {n_negative} "
                          f"negative values repaired", "WARNING")
            values = values.mask(values < 0).ffill().fillna(0.0)
            # Cumulative counts cannot decrease; enforce monotonicity.
            df[field] = np.maximum.accumulate(values.to_numpy(dtype=float))

        if df.empty:
            self._log("no valid rows after cleaning", "ERROR")
            return None
        return df

    def load_raw_data(self, path):
        """Load a CSV or Excel file and build the standardised table.

        Returns:
            True on success; False (with raw_data left as None) if the file
            cannot be loaded or has no usable data.
        """
        self.raw_data = None
        self.compartments = None
        try:
            path_str = os.fspath(path)
        except TypeError:
            self._log(f"invalid path object: {path!r}", "ERROR")
            return False
        self.source_path = path_str
        if not os.path.isfile(path_str):
            self._log(f"data file not found: {path_str}", "ERROR")
            return False

        extension = os.path.splitext(path_str)[1].lower()
        try:
            if extension in (".xlsx", ".xlsm"):
                frame = pd.read_excel(path_str, engine="openpyxl")
            elif extension == ".csv":
                frame = self._read_csv(path_str)
            else:
                self._log(f"unsupported file type: {extension}", "ERROR")
                return False
        except Exception as exc:  # noqa: BLE001 - any read failure means "cannot load"
            self._log(f"failed to read {path_str}: {exc}", "ERROR")
            return False

        frame = frame.dropna(how="all").reset_index(drop=True)
        if frame.empty:
            self._log("data file contains no rows", "ERROR")
            return False

        self.raw_frame = frame.copy()
        self.match_columns(list(frame.columns))
        standardized = self._standardize(frame)
        if standardized is None:
            return False
        self.raw_data = standardized
        self._log(f"loaded {len(standardized)} rows x {standardized.shape[1]} columns "
                  f"from {path_str}")
        return True

    # ---------------------------------------------------------- preprocessing
    def _require_data(self):
        if self.raw_data is None:
            raise ValueError("no data loaded; call load_raw_data() successfully first")

    def compute_compartments(self, population=HUBEI_POPULATION,
                             latent_window=LATENT_WINDOW_DAYS):
        """Compute daily S, E, I, R from the cumulative series.

        Returns:
            pandas.DataFrame with date, cumulative columns, new_confirmed, S, E, I, R.
        """
        self._require_data()
        if population <= 0:
            raise ValueError("population must be positive")
        if latent_window < 1:
            raise ValueError("latent_window must be at least 1 day")
        df = self.raw_data
        cumulative = df["cumulative_confirmed"].to_numpy(dtype=float)
        deaths = df["cumulative_deaths"].to_numpy(dtype=float)
        recovered = df["cumulative_recovered"].to_numpy(dtype=float)
        removed = deaths + recovered

        new_cases = np.maximum(np.diff(cumulative, prepend=0.0), 0.0)
        n = len(cumulative)
        exposed = np.array([new_cases[max(0, t - latent_window + 1):t + 1].sum()
                            for t in range(n)])
        active = np.maximum(cumulative - removed, 0.0)
        exposed = np.minimum(exposed, active)
        infectious = active - exposed
        susceptible = np.maximum(population - cumulative, 0.0)

        self.compartments = pd.DataFrame({
            "date": df["date"].to_numpy(),
            "cumulative_confirmed": cumulative,
            "cumulative_deaths": deaths,
            "cumulative_recovered": recovered,
            "new_confirmed": new_cases,
            "S": susceptible,
            "E": exposed,
            "I": infectious,
            "R": removed,
        })
        self._log(f"computed daily S, E, I, R for {n} days (N={population})")
        return self.compartments

    def export_processed_files(self, output_dir):
        """Write s.txt, e.txt, i.txt, r.txt (one value per line) into output_dir.

        Returns:
            dict mapping "S", "E", "I", "R" to the written file paths.
        """
        if self.compartments is None:
            self.compute_compartments()
        os.makedirs(output_dir, exist_ok=True)
        paths = {}
        for variable in ("S", "E", "I", "R"):
            path = os.path.join(output_dir, f"{variable.lower()}.txt")
            np.savetxt(path, self.compartments[variable].to_numpy(dtype=float),
                       fmt="%.6f", header=f"Daily {variable} (Hubei COVID-19)",
                       comments="# ")
            paths[variable] = path
        return paths

    def save_raw_csv(self, path):
        """Store the standardised raw table as CSV. Returns True on success."""
        self._require_data()
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        self.raw_data.to_csv(path, index=False, encoding="utf-8-sig")
        return True

    def write_mapping_log(self, path):
        """Write the column-matching and preprocessing log to a text file."""
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            for entry in self.mapping_logs:
                handle.write(f"{entry.timestamp.isoformat(timespec='seconds')} "
                             f"{entry.message}\n")
        return path

    def integrity_report(self):
        """Return a list of human-readable data integrity findings."""
        if self.raw_data is None:
            return ["no data loaded"]
        issues = []
        df = self.raw_data
        for field in STANDARD_FIELDS:
            if field not in df.columns:
                issues.append(f"missing standard field: {field}")
        if df["date"].duplicated().any():
            issues.append("duplicate dates found")
        for field in CUMULATIVE_FIELDS:
            if field in df.columns and (df[field].diff().dropna() < 0).any():
                issues.append(f"{field} is not monotone after cleaning")
        issues.append(f"rows={len(df)}, columns={df.shape[1]}, "
                      f"mapping accuracy={self.mapping_accuracy:.2%}")
        return issues
