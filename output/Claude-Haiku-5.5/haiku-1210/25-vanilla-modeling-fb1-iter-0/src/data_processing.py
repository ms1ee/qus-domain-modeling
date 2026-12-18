"""Loading, column matching, cleaning and preprocessing of COVID-19 case data."""

from __future__ import annotations

import difflib
import logging
import re
import unicodedata
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

STANDARD_FIELDS = (
    "date",
    "cumulative_confirmed",
    "cumulative_deaths",
    "cumulative_recovered",
)

FIELD_ALIASES: Dict[str, List[str]] = {
    "date": ["date", "Date", "日期", "报告日期", "时间", "report_date", "report date", "day", "datetime"],
    "cumulative_confirmed": [
        "cumulative_confirmed", "Cumulative Confirmed", "累计确诊", "累计确诊病例",
        "confirmed", "total_confirmed", "cum_confirmed", "确诊", "累计确诊人数",
        "CumulativeConfirmed",
    ],
    "cumulative_deaths": [
        "cumulative_deaths", "Cumulative Deaths", "累计死亡", "死亡", "deaths",
        "total_deaths", "cum_deaths", "累计死亡人数", "CumulativeDeaths",
    ],
    "cumulative_recovered": [
        "cumulative_recovered", "Cumulative Recovered", "累计治愈", "治愈", "出院",
        "累计出院", "recovered", "discharges", "discharged", "cum_recovered",
        "累计出院人数", "cumulative_discharges", "CumulativeRecovered",
    ],
}

# Keywords (after normalization) used when no exact alias matches.
FIELD_KEYWORDS: Dict[str, List[str]] = {
    "date": ["date", "日期"],
    "cumulative_confirmed": ["confirm", "确诊"],
    "cumulative_deaths": ["death", "died", "死亡"],
    "cumulative_recovered": ["recover", "cure", "治愈", "出院", "discharg"],
}

# Columns containing these words describe daily increments, not cumulative totals.
NEGATIVE_KEYWORDS = ["新增", "new", "daily", "incre", "疑似", "suspect"]

EXACT_SCORE = 1.0
KEYWORD_SCORE = 0.92
FUZZY_THRESHOLD = 0.8
EXPECTED_ROWS = 77
EXPECTED_COLUMNS = 10


def _normalize_name(name) -> str:
    """Normalize a column name: NFKC, lowercase, drop spaces, underscores and punctuation."""
    text = unicodedata.normalize("NFKC", str(name)).strip().lower()
    return re.sub(r"[\s_\-\.\(\)\[\]/:：]+", "", text)


class DataProcessor:
    """Load raw epidemic data, match columns, clean and derive S, E, I, R series."""

    def __init__(self):
        self.raw_data: Optional[pd.DataFrame] = None
        self.processed_data: Optional[pd.DataFrame] = None
        self.column_mapping: Dict[str, str] = {}
        self.mapping_accuracy: float = 0.0
        self.match_log: List[str] = []
        self.integrity_messages: List[str] = []
        self.source_path: Optional[str] = None
        self.population: Optional[int] = None
        self._alias_norm = {
            field: [_normalize_name(a) for a in aliases]
            for field, aliases in FIELD_ALIASES.items()
        }

    # ------------------------------------------------------------------ logging
    def _log(self, message: str, level: int = logging.INFO) -> None:
        stamp = datetime.now().isoformat(timespec="seconds")
        self.match_log.append(f"{stamp} {message}")
        logger.log(level, message)

    def write_match_log(self, path) -> Path:
        """Write the column matching and integrity log to ``path``."""
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        lines = list(self.match_log)
        lines.append("")
        lines.append(f"Mapping accuracy (mean match score): {self.mapping_accuracy:.4f}")
        lines.append(f"Integrity messages: {len(self.integrity_messages)}")
        lines.extend(self.integrity_messages)
        target.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return target

    # ------------------------------------------------------------------ loading
    def _reset(self) -> None:
        self.raw_data = None
        self.processed_data = None
        self.column_mapping = {}
        self.mapping_accuracy = 0.0
        self.match_log = []
        self.integrity_messages = []

    def load_raw_data(self, path) -> bool:
        """Load the epidemic table and standardize its key fields.

        Returns False (raw_data stays None) if the file cannot be loaded or
        required fields cannot be matched.
        """
        self._reset()
        self.source_path = str(path)
        file_path = Path(path)
        if not file_path.exists():
            self._log(f"[ERROR] file not found: {file_path}", logging.ERROR)
            return False

        try:
            if file_path.suffix.lower() == ".xlsx":
                raw = pd.read_excel(file_path, engine="openpyxl")
            elif file_path.suffix.lower() == ".xls":
                raw = pd.read_excel(file_path)
            else:
                raw = pd.read_csv(file_path)
        except Exception as exc:  # pragma: no cover - depends on file contents
            self._log(f"[ERROR] could not read {file_path}: {exc}", logging.ERROR)
            return False

        if raw.empty:
            self._log("[ERROR] the input table is empty", logging.ERROR)
            return False

        rows, cols = raw.shape
        if (rows, cols) != (EXPECTED_ROWS, EXPECTED_COLUMNS):
            msg = (
                f"[WARN] integrity: expected {EXPECTED_ROWS} rows x {EXPECTED_COLUMNS} columns, "
                f"found {rows} x {cols}"
            )
            self.integrity_messages.append(msg)
            self._log(msg, logging.WARNING)

        mapping = self.match_columns(raw)
        missing = [f for f in STANDARD_FIELDS if f not in mapping]
        if missing:
            self._log(f"[ERROR] required fields not matched: {missing}", logging.ERROR)
            return False

        table = pd.DataFrame({field: raw[mapping[field]] for field in STANDARD_FIELDS})
        table = self._clean(table)
        if table.empty:
            self._log("[ERROR] no valid rows remain after cleaning", logging.ERROR)
            return False

        self.raw_data = table
        self._log(f"[INFO] loaded {len(table)} valid rows from {file_path.name}")
        return True

    # ------------------------------------------------------------ column match
    def _match_score(self, field: str, column) -> Tuple[float, str]:
        """Return (score, method) describing how well a column matches a standard field."""
        norm = _normalize_name(column)
        if any(neg in norm for neg in NEGATIVE_KEYWORDS):
            return 0.0, "rejected (incremental column)"
        if norm in self._alias_norm[field]:
            return EXACT_SCORE, "exact alias"
        for keyword in FIELD_KEYWORDS[field]:
            if keyword in norm:
                return KEYWORD_SCORE, f"keyword '{keyword}'"
        ratio = max(
            difflib.SequenceMatcher(None, norm, alias).ratio()
            for alias in self._alias_norm[field]
        )
        if ratio >= FUZZY_THRESHOLD:
            return float(ratio), "fuzzy"
        return 0.0, "no match"

    def match_columns(self, df: pd.DataFrame) -> Dict[str, str]:
        """Map source column names to standard fields.

        Each source column is used at most once. The mapping, per-field
        accuracy and the decision log are stored on the instance.
        """
        mapping: Dict[str, str] = {}
        scores: List[float] = []
        used = set()
        for field in STANDARD_FIELDS:
            best = None
            for column in df.columns:
                if column in used:
                    continue
                score, method = self._match_score(field, column)
                if score > 0 and (best is None or score > best[1]):
                    best = (column, score, method)
            if best is None:
                scores.append(0.0)
                self._log(f"[MISS] {field}: no source column matched", logging.WARNING)
                continue
            column, score, method = best
            used.add(column)
            mapping[field] = column
            scores.append(score)
            self._log(f"[MATCH] {field} <- '{column}' (method={method}, accuracy={score:.2f})")

        self.column_mapping = mapping
        self.mapping_accuracy = float(np.mean(scores)) if scores else 0.0
        self._log(
            f"[SUMMARY] matched {len(mapping)}/{len(STANDARD_FIELDS)} fields, "
            f"mean accuracy={self.mapping_accuracy:.2f}"
        )
        return mapping

    # ----------------------------------------------------------------- cleaning
    def _clean(self, table: pd.DataFrame) -> pd.DataFrame:
        """Parse dates and numbers, repair missing/negative/non-monotonic values."""
        date_text = (
            table["date"].astype(str)
            .str.replace(r"[年/\.]", "-", regex=True)
            .str.replace("月", "-", regex=False)
            .str.replace("日", "", regex=False)
        )
        table = table.assign(date=pd.to_datetime(date_text, errors="coerce"))
        bad_dates = int(table["date"].isna().sum())
        if bad_dates:
            msg = f"[WARN] integrity: {bad_dates} rows with unparseable dates were dropped"
            self.integrity_messages.append(msg)
            self._log(msg, logging.WARNING)
        table = table.dropna(subset=["date"])
        table = table.sort_values("date")
        duplicates = int(table.duplicated(subset=["date"]).sum())
        if duplicates:
            msg = f"[WARN] integrity: {duplicates} duplicate dates; keeping the last occurrence"
            self.integrity_messages.append(msg)
            self._log(msg, logging.WARNING)
        table = table.drop_duplicates(subset=["date"], keep="last").reset_index(drop=True)

        numeric_fields = [f for f in STANDARD_FIELDS if f != "date"]
        for field in numeric_fields:
            values = pd.to_numeric(
                table[field].astype(str).str.replace(",", "", regex=False).str.strip(),
                errors="coerce",
            )
            missing = int(values.isna().sum())
            if missing:
                msg = f"[WARN] integrity: {field} has {missing} missing/non-numeric values (interpolated)"
                self.integrity_messages.append(msg)
                self._log(msg, logging.WARNING)
            values = values.interpolate(limit_direction="both").fillna(0.0)
            negatives = int((values < 0).sum())
            if negatives:
                msg = f"[WARN] integrity: {field} has {negatives} negative values (set to 0)"
                self.integrity_messages.append(msg)
                self._log(msg, logging.WARNING)
                values = values.clip(lower=0.0)
            if not values.is_monotonic_increasing:
                msg = f"[WARN] integrity: {field} is not cumulative (non-monotonic); applying running maximum"
                self.integrity_messages.append(msg)
                self._log(msg, logging.WARNING)
                values = values.cummax()
            table[field] = np.rint(values.to_numpy(dtype=float)).astype(np.int64)
        return table

    # ------------------------------------------------------------ preprocessing
    def preprocess(self, population: int, latency_days: int = 5) -> pd.DataFrame:
        """Derive daily S, E, I, R counts from the cumulative series.

        Definitions (N = population, C = cumulative confirmed, D = cumulative
        deaths, Rc = cumulative recovered):
          I(t) = C(t) - D(t) - Rc(t)           active infectious cases
          R(t) = D(t) + Rc(t)                  removed cases
          E(t) = C(t + L) - C(t)               cases confirmed within the
                                               latency window L (proxy for exposed)
          S(t) = N - C(t) - E(t)               remaining susceptibles
        """
        if self.raw_data is None:
            raise RuntimeError("no raw data loaded; call load_raw_data() first")
        if not (isinstance(population, (int, float)) and population > 0):
            raise ValueError(f"[abnormal_population] population must be positive, got {population!r}")

        df = self.raw_data
        confirmed = df["cumulative_confirmed"].to_numpy(dtype=float)
        deaths = df["cumulative_deaths"].to_numpy(dtype=float)
        recovered = df["cumulative_recovered"].to_numpy(dtype=float)
        n = len(confirmed)

        removed_raw = deaths + recovered
        inconsistent = int((removed_raw > confirmed).sum())
        if inconsistent:
            msg = f"[WARN] integrity: {inconsistent} rows with deaths+recovered > confirmed (clipped)"
            self.integrity_messages.append(msg)
            self._log(msg, logging.WARNING)

        infectious = np.clip(confirmed - removed_raw, 0.0, None)
        removed = np.minimum(removed_raw, confirmed)

        latency = max(int(latency_days), 0)
        future_index = np.minimum(np.arange(n) + latency, n - 1)
        exposed = np.clip(confirmed[future_index] - confirmed, 0.0, None)
        susceptible = np.clip(population - confirmed - exposed, 0.0, None)

        self.population = int(population)
        self.processed_data = pd.DataFrame(
            {
                "date": df["date"].to_numpy(),
                "S": susceptible,
                "E": exposed,
                "I": infectious,
                "R": removed,
            }
        )
        self._log(f"[INFO] derived daily S, E, I, R for {n} days (N={population}, latency={latency})")
        return self.processed_data

    def get_observed_series(self) -> Dict[str, np.ndarray]:
        """Return the processed S, E, I, R series as numpy arrays."""
        if self.processed_data is None:
            raise RuntimeError("no processed data; call preprocess() first")
        return {
            key: self.processed_data[key].to_numpy(dtype=float)
            for key in ("S", "E", "I", "R")
        }

    def save_processed(self, directory) -> List[Path]:
        """Write s.txt, i.txt, r.txt and e.txt (one integer value per line)."""
        if self.processed_data is None:
            raise RuntimeError("no processed data; call preprocess() first")
        out_dir = Path(directory)
        out_dir.mkdir(parents=True, exist_ok=True)
        first_date = str(self.processed_data["date"].iloc[0])[:10]
        last_date = str(self.processed_data["date"].iloc[-1])[:10]
        written = []
        for file_name, column in (("s.txt", "S"), ("i.txt", "I"), ("r.txt", "R"), ("e.txt", "E")):
            values = np.rint(self.processed_data[column].to_numpy(dtype=float)).astype(np.int64)
            header = (
                f"Daily {column} counts, Hubei Province, N={self.population}, "
                f"{len(values)} days ({first_date} to {last_date})"
            )
            path = out_dir / file_name
            np.savetxt(path, values, fmt="%d", header=header, comments="# ")
            written.append(path)
        return written
