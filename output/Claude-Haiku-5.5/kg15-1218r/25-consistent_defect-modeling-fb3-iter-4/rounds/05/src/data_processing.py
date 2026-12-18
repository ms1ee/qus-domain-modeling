"""Loading, column matching, cleaning and preprocessing of Hubei COVID-19 data."""
from __future__ import annotations

import logging
import os
import re
from dataclasses import dataclass
from difflib import SequenceMatcher

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

# Known column-name formats for each standard field (mixed Chinese/English,
# underscores, spaces, and differing case are all handled by normalisation).
FIELD_ALIASES = {
    "date": ["date", "dates", "report date", "日期", "报告日期", "time", "day"],
    "cumulative_confirmed": [
        "cumulative confirmed", "total confirmed", "confirmed cases", "confirmed",
        "累计确诊", "累计确诊病例", "确诊",
    ],
    "cumulative_deaths": [
        "cumulative deaths", "total deaths", "deaths", "death", "累计死亡", "死亡",
    ],
    "cumulative_recovered": [
        "cumulative recovered", "total recovered", "recovered", "discharged",
        "discharges", "cured", "累计治愈", "累计出院", "治愈", "出院",
    ],
}
REQUIRED_FIELDS = ("date", "cumulative_confirmed")
NUMERIC_FIELDS = ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
STANDARD_COLUMNS = ("date",) + NUMERIC_FIELDS
MATCH_THRESHOLD = 0.8
HUBEI_POPULATION = 58_500_000


@dataclass
class ColumnMapping:
    """Mapping from an original column name to a standard field."""

    original_column_name: str
    standard_field_name: str
    match_confidence: float


def normalize_column_name(name) -> str:
    """Lower-case, strip, and unify separators (underscore, hyphen, dot, space)."""
    text = str(name).strip().lower()
    text = re.sub(r"[_\-\.\s]+", " ", text)
    return text.strip()


def match_column_name(name) -> tuple[str | None, float]:
    """Return (standard_field, confidence) for a raw column name, or (None, score)."""
    norm = normalize_column_name(name)
    best_field, best_score = None, 0.0
    for field, aliases in FIELD_ALIASES.items():
        for alias in aliases:
            target = normalize_column_name(alias)
            if norm == target:
                return field, 1.0
            if len(norm) >= 3 and (target in norm or norm in target):
                score = 0.9
            else:
                score = SequenceMatcher(None, norm, target).ratio()
            if score > best_score:
                best_field, best_score = field, score
    if best_score < MATCH_THRESHOLD:
        return None, best_score
    return best_field, best_score


class DataProcessor:
    """Loads epidemic data, standardises columns and derives S, E, I, R series."""

    def __init__(self) -> None:
        self.raw_data: pd.DataFrame | None = None
        self.column_mappings: list[ColumnMapping] = []
        self.unmatched_columns: list[str] = []
        self.mapping_accuracy: float = 0.0
        self.source_file: str | None = None
        self.processed: dict | None = None

    # ------------------------------------------------------------------ loading
    @staticmethod
    def _read_table(path) -> pd.DataFrame:
        if not os.path.isfile(str(path)):
            raise FileNotFoundError(f"file not found: {path}")
        ext = os.path.splitext(str(path))[1].lower()
        if ext in (".xlsx", ".xlsm", ".xls"):
            return pd.read_excel(path)
        if ext == ".csv":
            return pd.read_csv(path)
        raise ValueError(f"unsupported file type: {ext}")

    def match_columns(self, table: pd.DataFrame) -> list[ColumnMapping]:
        """Match raw column names to standard fields and log every decision."""
        candidates = []
        for col in table.columns:
            field, conf = match_column_name(col)
            if field is not None:
                candidates.append((conf, str(col), field))
            else:
                logger.warning("Column '%s' could not be matched to any standard field", col)
        candidates.sort(key=lambda item: -item[0])

        used_fields: set[str] = set()
        used_columns: set[str] = set()
        mappings: list[ColumnMapping] = []
        for conf, col, field in candidates:
            if field in used_fields or col in used_columns:
                continue
            used_fields.add(field)
            used_columns.add(col)
            mappings.append(ColumnMapping(col, field, conf))
            logger.info("Mapped column '%s' -> '%s' (confidence %.2f)", col, field, conf)

        self.column_mappings = mappings
        self.unmatched_columns = [str(c) for c in table.columns if str(c) not in used_columns]
        self.mapping_accuracy = len(used_fields) / len(FIELD_ALIASES)
        logger.info("Column mapping accuracy: %.0f%%", 100.0 * self.mapping_accuracy)
        if self.mapping_accuracy < 0.9:
            logger.warning("Column mapping accuracy is below the 90%% target")
        return mappings

    def load_raw_data(self, path) -> bool:
        """Load an Excel or CSV table. Returns False (raw_data stays None) on failure."""
        self.raw_data = None
        self.source_file = str(path)
        try:
            table = self._read_table(path)
        except Exception as exc:  # noqa: BLE001 - any loading problem is reported
            logger.error("Cannot load data file %s: %s", path, exc)
            return False
        if table is None or table.empty:
            logger.error("Data file %s contains no rows", path)
            return False

        mappings = self.match_columns(table)
        found = {m.standard_field_name for m in mappings}
        missing = [f for f in REQUIRED_FIELDS if f not in found]
        if missing:
            logger.error("Required fields missing from %s: %s", path, ", ".join(missing))
            return False

        cleaned = self._standardize(table, mappings)
        if cleaned is None:
            return False
        self.raw_data = cleaned
        return True

    # ----------------------------------------------------------------- cleaning
    def _standardize(self, table: pd.DataFrame, mappings: list[ColumnMapping]) -> pd.DataFrame | None:
        """Select matched columns, rename them and run integrity checks."""
        data = pd.DataFrame(index=table.index)
        for mapping in mappings:
            data[mapping.standard_field_name] = table[mapping.original_column_name]
        for field in NUMERIC_FIELDS:
            if field not in data:
                logger.warning("Field '%s' not found; filled with zeros", field)
                data[field] = 0
        data = data[list(STANDARD_COLUMNS)].copy()

        data["date"] = pd.to_datetime(data["date"], errors="coerce")
        bad_dates = int(data["date"].isna().sum())
        if bad_dates:
            logger.warning("Dropping %d rows with unparseable dates", bad_dates)
            data = data.dropna(subset=["date"]).copy()

        for field in NUMERIC_FIELDS:
            data[field] = pd.to_numeric(data[field], errors="coerce")
            n_nan = int(data[field].isna().sum())
            if n_nan:
                logger.warning("Field '%s' has %d missing values; forward-filled", field, n_nan)
            data[field] = data[field].ffill().fillna(0)
            n_neg = int((data[field] < 0).sum())
            if n_neg:
                logger.warning("Field '%s' has %d negative values; clipped to 0", field, n_neg)
                data[field] = data[field].clip(lower=0)

        data = data.sort_values("date").drop_duplicates("date", keep="last").reset_index(drop=True)
        for field in NUMERIC_FIELDS:
            values = data[field].to_numpy(dtype=float)
            fixed = np.maximum.accumulate(values)  # cumulative counts must not decrease
            n_fix = int(np.sum(fixed != values))
            if n_fix:
                logger.warning("Field '%s': %d non-monotonic values corrected", field, n_fix)
            data[field] = np.round(fixed).astype("int64")

        if len(data) < 2:
            logger.error("At least two valid dated rows are required")
            return None
        logger.info("Loaded %d daily rows from %s", len(data), self.source_file)
        return data

    # ------------------------------------------------------------ preprocessing
    def preprocess(self, population: float = HUBEI_POPULATION, incubation_days: int = 5) -> dict:
        """Derive daily S, E, I, R series.

        I = cumulative confirmed - deaths - recovered (active confirmed cases)
        R = deaths + recovered
        E = cases confirmed within the next incubation_days (approximate exposed pool)
        S = N - E - I - R, so that S + E + I + R = N on every day.
        """
        if self.raw_data is None:
            raise ValueError("no raw data loaded; call load_raw_data first")
        if population <= 0:
            raise ValueError("population must be positive")
        if incubation_days < 0:
            raise ValueError("incubation_days must be non-negative")

        cum_c = self.raw_data["cumulative_confirmed"].to_numpy(dtype=float)
        cum_d = self.raw_data["cumulative_deaths"].to_numpy(dtype=float)
        cum_r = self.raw_data["cumulative_recovered"].to_numpy(dtype=float)
        n_days = len(cum_c)

        future = np.minimum(np.arange(n_days) + int(incubation_days), n_days - 1)
        exposed = np.maximum(cum_c[future] - cum_c, 0.0)
        infectious = np.maximum(cum_c - cum_d - cum_r, 0.0)
        removed = cum_d + cum_r
        susceptible = population - exposed - infectious - removed
        if np.any(susceptible < 0):
            logger.warning("Negative susceptible counts detected; population may be too small")

        dates = self.raw_data["date"].dt.strftime("%Y-%m-%d").tolist()
        self.processed = {
            "dates": dates,
            "time": np.arange(n_days, dtype=float),
            "N": float(population),
            "S": susceptible,
            "E": exposed,
            "I": infectious,
            "R": removed,
        }
        logger.info("Preprocessing complete for %d days", n_days)
        return self.processed

    # ------------------------------------------------------------------ output
    def save_raw_csv(self, path) -> bool:
        """Save the standardised raw table as CSV."""
        if self.raw_data is None:
            return False
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        self.raw_data.to_csv(path, index=False)
        return True

    def save_processed(self, directory) -> dict:
        """Write s.txt, i.txt, r.txt and e.txt (date, day, value) to directory."""
        if self.processed is None:
            raise ValueError("nothing to save; call preprocess first")
        os.makedirs(directory, exist_ok=True)
        paths = {}
        for key, filename in (("S", "s.txt"), ("I", "i.txt"), ("R", "r.txt"), ("E", "e.txt")):
            path = os.path.join(directory, filename)
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("date\tday\tvalue\n")
                for date, day, value in zip(self.processed["dates"], self.processed["time"],
                                            self.processed[key]):
                    handle.write(f"{date}\t{int(day)}\t{value:.4f}\n")
            paths[key] = path
        return paths

    def write_mapping_log(self, path) -> None:
        """Write a detailed record of column matching decisions."""
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("Column mapping log\n")
            handle.write(f"Source file: {self.source_file}\n")
            handle.write("original_column\tstandard_field\tconfidence\n")
            for m in self.column_mappings:
                handle.write(f"{m.original_column_name}\t{m.standard_field_name}\t"
                             f"{m.match_confidence:.2f}\n")
            handle.write(f"Unmatched columns: {', '.join(self.unmatched_columns) or 'none'}\n")
            handle.write(f"Mapping accuracy: {100.0 * self.mapping_accuracy:.1f}%\n")
