"""Real-data handling for Hubei COVID-19 data.

Responsibilities:
    * load Excel/CSV files and match column names in several formats
      (Chinese/English, underscores/spaces, case differences), with logs;
    * clean the data and run integrity checks;
    * convert cumulative counts into daily S, E, I, R values and write the
      standardized text files s.txt, i.txt, r.txt and e.txt.
"""

from __future__ import annotations

import difflib
import logging
import os
import re
from datetime import datetime
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

HUBEI_POPULATION = 58500000

STANDARD_FIELDS: Tuple[str, ...] = (
    "date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
NUMERIC_FIELDS: Tuple[str, ...] = STANDARD_FIELDS[1:]

FIELD_SYNONYMS: Dict[str, List[str]] = {
    "date": ["date", "日期", "report_date", "reportdate", "datetime",
             "time", "statistic_date", "statisticdate"],
    "cumulative_confirmed": ["cumulative_confirmed", "cumulative confirmed",
                             "累计确诊", "累计确诊病例", "total_confirmed",
                             "confirmed_cumulative", "cum_confirmed"],
    "cumulative_deaths": ["cumulative_deaths", "cumulative deaths", "累计死亡",
                          "累计死亡病例", "total_deaths", "deaths_cumulative",
                          "cum_deaths"],
    "cumulative_recovered": ["cumulative_recovered", "cumulative recovered",
                             "累计治愈", "累计治愈出院", "累计出院",
                             "total_recovered", "recovered_cumulative",
                             "cum_recovered", "cumulative_discharged"],
}

FUZZY_THRESHOLD = 0.75


def normalize_column_name(name) -> str:
    """Normalize a column name: lower case, without spaces, underscores and punctuation."""
    text = str(name).strip().lower()
    return re.sub(r"[\s_\-\.\(\)\[\]/]+", "", text)


def _match_score(raw_norm: str, syn_norm: str) -> float:
    """Similarity in [0, 1] between two normalized names."""
    if not raw_norm or not syn_norm:
        return 0.0
    if raw_norm == syn_norm:
        return 1.0
    if len(syn_norm) >= 4 and (syn_norm in raw_norm or raw_norm in syn_norm):
        return 0.9
    return difflib.SequenceMatcher(None, raw_norm, syn_norm).ratio()


class DataProcessor:
    """Loads COVID-19 data and converts it into daily compartment values."""

    def __init__(self, population: int = HUBEI_POPULATION) -> None:
        """Create a processor.

        Args:
            population: Total population N used to compute S.
        """
        self.population = population
        self.raw_data: Optional[pd.DataFrame] = None
        self.source_file: Optional[str] = None
        self.column_mappings: List[Dict[str, object]] = []
        self.matching_logs: List[Tuple[datetime, str]] = []
        self.mapping_accuracy: float = 0.0
        self.integrity_messages: List[str] = []
        self.daily_states: Optional[pd.DataFrame] = None

    def _log(self, message: str) -> None:
        """Record a message in the matching log and the module logger."""
        self.matching_logs.append((datetime.now(), message))
        logger.info(message)

    def match_columns(self, columns) -> Dict[str, str]:
        """Map raw column names to standard field names.

        All (standard field, raw column) pairs are scored: exact normalized
        match scores 1.0, substring 0.9, otherwise a difflib similarity. Pairs
        are then assigned greedily from the highest score down, so each
        standard field and each raw column is used at most once. Pairs scoring
        below FUZZY_THRESHOLD are rejected.

        Returns:
            Dict from standard field name to raw column name.
        """
        columns = list(columns)
        pairs = []
        for std in STANDARD_FIELDS:
            for raw in columns:
                raw_norm = normalize_column_name(raw)
                best = 0.0
                for synonym in FIELD_SYNONYMS[std]:
                    best = max(best, _match_score(raw_norm, normalize_column_name(synonym)))
                pairs.append((best, std, raw))
        pairs.sort(key=lambda item: -item[0])

        mapping: Dict[str, str] = {}
        used = set()
        for score, std, raw in pairs:
            if score < FUZZY_THRESHOLD:
                break
            if std in mapping or raw in used:
                continue
            mapping[std] = raw
            used.add(raw)
            self.column_mappings.append({
                "rawColumnName": str(raw),
                "standardFieldName": std,
                "matchScore": round(float(score), 4),
            })
            self._log(f"matched '{raw}' -> '{std}' (score {score:.2f})")

        for std in STANDARD_FIELDS:
            if std not in mapping:
                best_score = max((s for s, f, _ in pairs if f == std), default=0.0)
                self._log(f"no column matched standard field '{std}' "
                          f"(best score {best_score:.2f})")
        self.mapping_accuracy = len(mapping) / len(STANDARD_FIELDS)
        self._log(f"column mapping accuracy: {self.mapping_accuracy:.0%}")
        return mapping

    def load_raw_data(self, path: str) -> bool:
        """Load an Excel (.xlsx/.xls) or CSV file and standardize its key fields.

        Returns:
            True on success. False (with raw_data left as None) if the file is
            missing, unsupported, unreadable, empty, or lacks the date or
            cumulative confirmed column.
        """
        self.raw_data = None
        if not os.path.isfile(path):
            self._log(f"file not found: {path}")
            return False
        ext = os.path.splitext(path)[1].lower()
        try:
            if ext in (".xlsx", ".xls"):
                frame = pd.read_excel(path)
            elif ext == ".csv":
                frame = pd.read_csv(path)
            else:
                self._log(f"unsupported file type: {ext}")
                return False
        except Exception as exc:  # pandas raises several exception types
            self._log(f"could not read {path}: {exc}")
            return False
        if frame.empty:
            self._log(f"file {path} contains no rows")
            return False

        mapping = self.match_columns(list(frame.columns))
        for required in ("date", "cumulative_confirmed"):
            if required not in mapping:
                self._log(f"required field '{required}' is missing; load aborted")
                return False
        self.source_file = path
        self.raw_data = self._clean(frame, mapping)
        if self.raw_data.empty:
            self._log("no valid rows after cleaning")
            self.raw_data = None
            return False
        self.integrity_messages = self.check_integrity()
        for message in self.integrity_messages:
            self._log(f"integrity: {message}")
        self._log(f"loaded {len(self.raw_data)} rows from {path}")
        return True

    def _clean(self, frame: pd.DataFrame, mapping: Dict[str, str]) -> pd.DataFrame:
        """Convert types, drop invalid dates, fill gaps and enforce monotone counts."""
        out = pd.DataFrame(index=frame.index)
        out["date"] = pd.to_datetime(frame[mapping["date"]], errors="coerce")
        for std in NUMERIC_FIELDS:
            if std in mapping:
                out[std] = pd.to_numeric(frame[mapping[std]], errors="coerce")
            else:
                out[std] = np.nan
                self._log(f"field '{std}' missing; treated as 0")
        before = len(out)
        out = out.dropna(subset=["date"])
        if len(out) < before:
            self._log(f"dropped {before - len(out)} rows with invalid dates")
        out = out.sort_values("date").drop_duplicates(subset="date", keep="last")
        for std in NUMERIC_FIELDS:
            n_missing = int(out[std].isna().sum())
            if n_missing:
                self._log(f"{n_missing} missing values in '{std}' filled from neighbours")
            out[std] = out[std].ffill().bfill().fillna(0.0)
            n_negative = int((out[std] < 0).sum())
            if n_negative:
                self._log(f"{n_negative} negative values in '{std}' set to 0")
            out[std] = out[std].clip(lower=0.0)
            values = out[std].to_numpy(dtype=float)
            n_decrease = int(np.sum(np.diff(values) < 0)) if len(values) > 1 else 0
            if n_decrease:
                self._log(f"{n_decrease} decreases in cumulative '{std}' corrected")
            out[std] = np.maximum.accumulate(values)
        return out.reset_index(drop=True)

    def check_integrity(self) -> List[str]:
        """Run data integrity checks on the loaded table and return messages."""
        if self.raw_data is None:
            return ["no data loaded"]
        df = self.raw_data
        messages: List[str] = []
        if df["date"].duplicated().any():
            messages.append("duplicate dates present")
        gaps = df["date"].diff().dropna().dt.days
        if (gaps != 1).any():
            messages.append(f"{int((gaps != 1).sum())} gaps or irregular steps in dates")
        removed = df["cumulative_deaths"] + df["cumulative_recovered"]
        n_bad = int((removed > df["cumulative_confirmed"]).sum())
        if n_bad:
            messages.append(f"deaths+recovered exceed confirmed on {n_bad} days (clipped)")
        if float(df["cumulative_confirmed"].max()) > self.population:
            messages.append("cumulative confirmed exceeds the population on some days")
        return messages

    def compute_daily_states(self) -> pd.DataFrame:
        """Compute daily S, E, I, R values.

        Definitions:
            R = cumulative recovered + cumulative deaths (removed)
            I = cumulative confirmed - R (active infections)
            E = daily newly confirmed cases (approximation of exposed)
            S = population - cumulative confirmed (so S + I + R = N)

        Returns:
            DataFrame with columns date, dailyS, dailyE, dailyI, dailyR.

        Raises:
            ValueError: If no data has been loaded.
        """
        if self.raw_data is None:
            raise ValueError("no data loaded; call load_raw_data first")
        df = self.raw_data
        confirmed = df["cumulative_confirmed"].to_numpy(dtype=float)
        removed = (df["cumulative_deaths"] + df["cumulative_recovered"]).to_numpy(dtype=float)
        removed = np.minimum(removed, confirmed)
        daily_r = removed
        daily_i = confirmed - removed
        daily_e = np.maximum(np.diff(confirmed, prepend=confirmed[0]), 0.0)
        daily_s = np.maximum(float(self.population) - confirmed, 0.0)
        self.daily_states = pd.DataFrame({
            "date": df["date"].to_numpy(),
            "dailyS": daily_s,
            "dailyE": daily_e,
            "dailyI": daily_i,
            "dailyR": daily_r,
        })
        return self.daily_states

    def save_raw_csv(self, path: str) -> str:
        """Store the cleaned raw table as CSV."""
        if self.raw_data is None:
            raise ValueError("no data loaded")
        directory = os.path.dirname(path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        self.raw_data.to_csv(path, index=False)
        return path

    def save_processed(self, output_dir: str) -> Dict[str, str]:
        """Write s.txt, i.txt, r.txt and e.txt (one daily value per line).

        Returns:
            Dict from name ("s", "i", "r", "e") to written file path.
        """
        if self.daily_states is None:
            raise ValueError("daily states not computed")
        os.makedirs(output_dir, exist_ok=True)
        columns = {"s": "dailyS", "i": "dailyI", "r": "dailyR", "e": "dailyE"}
        paths: Dict[str, str] = {}
        for name, column in columns.items():
            path = os.path.join(output_dir, f"{name}.txt")
            values = self.daily_states[column].to_numpy(dtype=float)
            with open(path, "w", encoding="utf-8") as handle:
                for value in values:
                    handle.write(f"{value:.4f}\n")
            paths[name] = path
        return paths

    def get_observed(self, column: str) -> np.ndarray:
        """Return a daily series (e.g. "dailyI") as a float array."""
        if self.daily_states is None:
            raise ValueError("daily states not computed")
        return self.daily_states[column].to_numpy(dtype=float)

    def matching_report_lines(self) -> List[str]:
        """Return the column-matching log as text lines."""
        lines = [f"[{stamp:%Y-%m-%d %H:%M:%S}] {message}"
                 for stamp, message in self.matching_logs]
        lines.append(f"mapping accuracy: {self.mapping_accuracy:.0%}")
        return lines
