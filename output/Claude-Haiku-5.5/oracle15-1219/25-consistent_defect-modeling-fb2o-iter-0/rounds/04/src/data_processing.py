"""Real-data loading, column matching and compartment preprocessing (Hubei COVID-19)."""

from __future__ import annotations

import difflib
import re
from datetime import datetime
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

DEFAULT_POPULATION = 58_500_000   # approximate population of Hubei Province
COUNT_COLUMNS = ["cumulative_confirmed", "cumulative_deaths", "cumulative_recovered"]

# Standard field -> accepted column-name variants (mixed Chinese/English,
# underscores, spaces, case differences are all handled by normalisation).
STANDARD_FIELDS: Dict[str, List[str]] = {
    "date": ["date", "日期", "time", "report_date", "data_date"],
    "cumulative_confirmed": ["cumulative_confirmed", "cum_confirmed", "confirmed",
                             "confirmed_cases", "total_confirmed", "累计确诊",
                             "累计确诊病例", "确诊"],
    "cumulative_deaths": ["cumulative_deaths", "cum_deaths", "deaths", "death",
                          "total_deaths", "累计死亡", "死亡"],
    "cumulative_recovered": ["cumulative_recovered", "cumulative_discharged",
                             "cum_recovered", "recovered", "discharged", "cured",
                             "累计治愈", "累计出院", "出院", "治愈"],
}
REQUIRED_FIELDS = ("date", "cumulative_confirmed")


@dataclass
class MatchingLogEntry:
    """A timestamped message produced by the column matcher."""

    timestamp: datetime
    message: str


@dataclass
class ColumnMappingEntry:
    """A matched source column and its standard field."""

    source_column: str
    standard_field: str
    match_confidence: float


class ColumnMatcher:
    """Maps arbitrary column names onto standard fields with a confidence score."""

    def __init__(self, aliases: Optional[Dict[str, List[str]]] = None,
                 min_confidence: float = 0.8) -> None:
        self.aliases = dict(aliases or STANDARD_FIELDS)
        self.min_confidence = float(min_confidence)
        self.logs: List[MatchingLogEntry] = []
        self.mappings: List[ColumnMappingEntry] = []
        self.matching_accuracy = 0.0

    @staticmethod
    def normalize(name: str) -> str:
        """Lower-case, unify separators, keep letters, digits and CJK characters."""
        text = str(name).strip().lower()
        text = re.sub(r"[\s\-\./\\]+", "_", text)
        text = re.sub(r"[^0-9a-z_\u4e00-\u9fff]", "", text)
        text = re.sub(r"_+", "_", text).strip("_")
        return text

    def _log(self, message: str) -> None:
        self.logs.append(MatchingLogEntry(datetime.now(), message))

    @staticmethod
    def _score(column_norm: str, alias_norm: str) -> float:
        if column_norm == alias_norm:
            return 1.0
        if len(alias_norm) >= 4 and (alias_norm in column_norm or column_norm in alias_norm):
            return 0.95
        return difflib.SequenceMatcher(None, column_norm, alias_norm).ratio()

    def match(self, columns) -> Dict[str, str]:
        """Return {standard_field: source_column} for the columns that matched."""
        self.mappings = []
        cols = [str(c) for c in columns]
        normalized = {c: self.normalize(c) for c in cols}
        used = set()
        mapping: Dict[str, str] = {}
        for field, aliases in self.aliases.items():
            best_score, best_col, best_alias = 0.0, None, None
            for col in cols:
                if col in used:
                    continue
                for alias in aliases:
                    score = self._score(normalized[col], self.normalize(alias))
                    if score > best_score:
                        best_score, best_col, best_alias = score, col, alias
            if best_col is not None and best_score >= self.min_confidence:
                mapping[field] = best_col
                used.add(best_col)
                self.mappings.append(ColumnMappingEntry(best_col, field, round(best_score, 3)))
                self._log(f"matched column '{best_col}' -> '{field}' "
                          f"(confidence {best_score:.2f}, alias '{best_alias}')")
            else:
                self._log(f"no column matched standard field '{field}' "
                          f"(best confidence {best_score:.2f})")
        self.matching_accuracy = len(mapping) / len(self.aliases)
        self._log(f"mapping accuracy {self.matching_accuracy:.0%} "
                  f"({len(mapping)}/{len(self.aliases)} standard fields)")
        return mapping


class DataProcessor:
    """Loads the epidemic table and derives daily S, E, I, R series."""

    def __init__(self, population: float = DEFAULT_POPULATION,
                 incubation_days: int = 5) -> None:
        self.population = float(population)
        self.incubation_days = int(incubation_days)
        self.matcher = ColumnMatcher()
        self.raw_data: Optional[pd.DataFrame] = None
        self.compartments: Optional[pd.DataFrame] = None
        self.source_path: Optional[str] = None
        self.integrity_messages: List[str] = []

    def _note(self, message: str) -> None:
        self.integrity_messages.append(message)

    def load_raw_data(self, path) -> bool:
        """Load an Excel or CSV file. Returns False (raw_data stays None) on failure."""
        self.raw_data = None
        self.source_path = str(path)
        try:
            if str(path).lower().endswith(".csv"):
                frame = pd.read_csv(path)
            else:
                frame = pd.read_excel(path, engine="openpyxl")
        except Exception as exc:  # file missing, corrupt, wrong format
            self._note(f"cannot load '{path}': {exc}")
            return False
        if frame is None or frame.empty:
            self._note(f"'{path}' contains no rows")
            return False
        self._note(f"loaded {len(frame)} rows x {frame.shape[1]} columns from '{path}'")
        mapping = self.matcher.match(frame.columns)
        missing = [f for f in REQUIRED_FIELDS if f not in mapping]
        if missing:
            self._note(f"required fields missing: {missing}")
            return False
        data = pd.DataFrame({"date": pd.to_datetime(frame[mapping["date"]], errors="coerce")})
        for field in COUNT_COLUMNS:
            if field in mapping:
                data[field] = pd.to_numeric(frame[mapping[field]], errors="coerce").to_numpy(float)
            else:
                data[field] = 0.0
                self._note(f"{field} not found in the file; assumed 0 for all days")
        self.raw_data = self._clean(data)
        return True

    def _clean(self, data: pd.DataFrame) -> pd.DataFrame:
        """Integrity checks and abnormal-value handling for the loaded table."""
        n_before = len(data)
        bad_dates = int(data["date"].isna().sum())
        if bad_dates:
            self._note(f"dropped {bad_dates} rows with unparseable dates")
        data = data.dropna(subset=["date"])
        data = data.sort_values("date").drop_duplicates("date", keep="last").copy()
        for column in COUNT_COLUMNS:
            missing = int(data[column].isna().sum())
            if missing:
                self._note(f"{column}: {missing} missing values filled from previous day")
            data[column] = data[column].ffill().fillna(0.0)
            negative = int((data[column] < 0).sum())
            if negative:
                self._note(f"{column}: {negative} negative values set to 0")
                data[column] = data[column].clip(lower=0.0)
            monotone = data[column].cummax()
            changed = int((monotone != data[column]).sum())
            if changed:
                self._note(f"{column}: {changed} non-monotonic cumulative values corrected")
                data[column] = monotone
        data = data.reset_index(drop=True)
        self._note(f"rows after cleaning: {len(data)} (from {n_before})")
        return data

    def matching_log_lines(self) -> List[str]:
        """Human-readable column matching log (plus integrity messages)."""
        lines = [f"{entry.timestamp:%Y-%m-%d %H:%M:%S} {entry.message}"
                 for entry in self.matcher.logs]
        lines.extend(f"integrity: {msg}" for msg in self.integrity_messages)
        return lines

    def save_raw_csv(self, path) -> Path:
        """Store the cleaned raw table as CSV."""
        if self.raw_data is None:
            raise RuntimeError("no data loaded")
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self.raw_data.to_csv(path, index=False)
        return path

    def compute_compartments(self) -> pd.DataFrame:
        """Derive daily S, E, I, R.

        I = cumulative confirmed - deaths - recovered (active cases).
        R = deaths + recovered.
        E = new confirmed cases over the next ``incubation_days`` days (cases
            infected today are confirmed after the incubation period).
        S = N - E - I - R (clipped at 0).
        """
        if self.raw_data is None:
            raise RuntimeError("no data loaded; call load_raw_data first")
        data = self.raw_data
        confirmed = data["cumulative_confirmed"].to_numpy(float)
        removed = (data["cumulative_deaths"] + data["cumulative_recovered"]).to_numpy(float)
        infectious = np.clip(confirmed - removed, 0.0, None)
        new_cases = np.clip(np.diff(confirmed, prepend=0.0), 0.0, None)
        n = len(confirmed)
        exposed = np.zeros(n)
        window = max(1, self.incubation_days)
        for t in range(n):
            exposed[t] = new_cases[t + 1:t + 1 + window].sum()
        susceptible = np.clip(self.population - exposed - infectious - removed, 0.0, None)
        self.compartments = pd.DataFrame({
            "date": data["date"].to_numpy(),
            "S": susceptible,
            "E": exposed,
            "I": infectious,
            "R": removed,
        })
        return self.compartments

    def write_compartment_files(self, directory) -> Dict[str, str]:
        """Write s.txt, e.txt, i.txt, r.txt (one daily value per line)."""
        if self.compartments is None:
            self.compute_compartments()
        directory = Path(directory)
        directory.mkdir(parents=True, exist_ok=True)
        written: Dict[str, str] = {}
        for label, filename in (("S", "s.txt"), ("E", "e.txt"),
                                ("I", "i.txt"), ("R", "r.txt")):
            path = directory / filename
            np.savetxt(path, self.compartments[label].to_numpy(float), fmt="%.4f")
            written[label] = str(path)
        return written
