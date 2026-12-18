"""Real-data handling for the Hubei Province COVID-19 dataset.

Responsibilities:
    * load the Excel file (.xlsx) into a table,
    * automatically match column names in several formats (Chinese/English,
      underscores/spaces, letter case) to standard fields, with a match log,
    * validate the data (integrity, parameter ranges, monotonicity),
    * preprocess the cumulative counts into daily S, E, I, R values and
      write them as standardised text files.
"""

from __future__ import annotations

import difflib
import logging
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

HUBEI_POPULATION = 58_500_000
EXPECTED_ROW_COUNT = 77
EXPECTED_COLUMN_COUNT = 10
MIN_MAPPING_ACCURACY = 0.9
MATCH_THRESHOLD = 0.75
CONTAINMENT_SCORE = 0.9
CUMULATIVE_FIELDS = ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
REQUIRED_FIELDS = ("date", "cumulative_confirmed")

STANDARD_FIELDS: Dict[str, Tuple[str, ...]] = {
    "date": ("date", "日期", "时间", "report_date", "reportdate", "day"),
    "cumulative_confirmed": (
        "cumulative_confirmed", "累计确诊", "累计确诊病例", "total_confirmed",
        "cumulative confirmed", "confirmed_cumulative", "confirmed",
    ),
    "cumulative_deaths": (
        "cumulative_deaths", "累计死亡", "累计死亡病例", "total_deaths", "deaths", "death", "死亡",
    ),
    "cumulative_recovered": (
        "cumulative_recovered", "累计治愈", "累计出院", "cumulative_discharges",
        "recovered", "discharges", "discharge", "出院", "治愈",
    ),
}


@dataclass
class ColumnMapping:
    """Mapping from a source column name to a standard field."""

    source_column: str
    standard_field: str
    match_accuracy: float


def normalize_column_name(name) -> str:
    """Lower-case a column name and remove separators, spaces and punctuation."""
    text = str(name).strip().lower()
    return re.sub(r"[\s_\-./\\()（）:：]+", "", text)


class DataProcessor:
    """Loads, matches, validates and preprocesses the epidemic dataset."""

    def __init__(self) -> None:
        self.raw_data: Optional[pd.DataFrame] = None
        self.processed: Optional[pd.DataFrame] = None
        self.source_path: Optional[Path] = None
        self.column_mappings: List[ColumnMapping] = []
        self.mapping_accuracy: float = 0.0
        self.match_log: List[str] = []
        self.row_count = 0
        self.column_count = 0

    # ------------------------------------------------------------------ loading
    def load_raw_data(self, path) -> bool:
        """Load the Excel file and map its columns to the standard fields.

        Returns False (and leaves raw_data as None) if the file cannot be loaded
        or the required fields cannot be matched.
        """
        self.raw_data = None
        self.processed = None
        self.column_mappings = []
        self.mapping_accuracy = 0.0
        self.match_log = []
        file_path = Path(path)
        self.source_path = file_path

        if file_path.suffix.lower() not in (".xlsx", ".xlsm"):
            logger.error("Unsupported data file type for %s (expected .xlsx)", file_path)
            return False
        if not file_path.is_file():
            logger.error("Data file not found: %s", file_path)
            return False
        try:
            table = pd.read_excel(file_path, engine="openpyxl")
        except Exception as exc:  # any read failure means the file cannot be loaded
            logger.error("Cannot read Excel file %s: %s", file_path, exc)
            return False
        if table.empty:
            logger.error("Excel file %s contains no data rows", file_path)
            return False

        self.row_count, self.column_count = table.shape
        if self.row_count != EXPECTED_ROW_COUNT or self.column_count != EXPECTED_COLUMN_COUNT:
            logger.warning(
                "Dataset shape is %d x %d; expected %d x %d",
                self.row_count, self.column_count, EXPECTED_ROW_COUNT, EXPECTED_COLUMN_COUNT,
            )

        mappings, _accuracy = self.match_columns(list(table.columns))
        matched = {m.standard_field: m.source_column for m in mappings}
        for field in REQUIRED_FIELDS:
            if field not in matched:
                logger.error("Required field '%s' could not be matched; load aborted", field)
                return False

        data: Dict[str, pd.Series] = {}
        for field in STANDARD_FIELDS:
            if field in matched:
                data[field] = table[matched[field]].reset_index(drop=True)
            else:
                logger.warning("Field '%s' not found; filled with zeros", field)
                data[field] = pd.Series(0, index=range(len(table)))
        self.raw_data = pd.DataFrame(data)
        if self.mapping_accuracy < MIN_MAPPING_ACCURACY:
            logger.warning(
                "Column mapping accuracy %.0f%% is below the required %.0f%%",
                self.mapping_accuracy * 100, MIN_MAPPING_ACCURACY * 100,
            )
        logger.info("Loaded %d rows from %s", len(self.raw_data), file_path)
        return True

    # ----------------------------------------------------------- column mapping
    @staticmethod
    def _similarity(column: str, aliases: Sequence[str]) -> Tuple[float, str]:
        """Score a normalised column name against normalised aliases."""
        if column in aliases:
            return 1.0, "exact"
        best = (0.0, "fuzzy")
        for alias in aliases:
            if len(column) >= 2 and len(alias) >= 2 and (alias in column or column in alias):
                if CONTAINMENT_SCORE > best[0]:
                    best = (CONTAINMENT_SCORE, "contains")
            ratio = difflib.SequenceMatcher(None, column, alias).ratio()
            if ratio > best[0]:
                best = (ratio, "fuzzy")
        return best

    def match_columns(self, columns: Sequence) -> Tuple[List[ColumnMapping], float]:
        """Match source column names to the standard fields.

        Matching is done on normalised names (case, spaces, underscores and
        punctuation ignored). Exact matches score 1.0, substring matches 0.9,
        and fuzzy matches their similarity ratio. Each column is used once.
        Returns the mappings and the mapping accuracy (matched fields / total fields).
        """
        used = set()
        mappings: List[ColumnMapping] = []
        log: List[str] = []
        for field, aliases in STANDARD_FIELDS.items():
            normalized_aliases = [normalize_column_name(alias) for alias in aliases]
            best_score, best_column, best_reason = 0.0, None, ""
            for column in columns:
                if column in used:
                    continue
                score, reason = self._similarity(normalize_column_name(column), normalized_aliases)
                if score > best_score:
                    best_score, best_column, best_reason = score, column, reason
            if best_column is not None and best_score >= MATCH_THRESHOLD:
                mappings.append(ColumnMapping(str(best_column), field, round(best_score, 3)))
                used.add(best_column)
                log.append(
                    f"MATCH    '{best_column}' -> {field} (accuracy {best_score:.2f}, {best_reason})"
                )
            else:
                log.append(f"NO MATCH for {field} (best score {best_score:.2f})")
        accuracy = len(mappings) / len(STANDARD_FIELDS)
        log.append(f"Column mapping accuracy: {accuracy * 100:.1f}%")
        self.match_log = log
        self.column_mappings = mappings
        self.mapping_accuracy = accuracy
        for line in log:
            logger.info(line)
        return mappings, accuracy

    # --------------------------------------------------------------- validation
    def validate_data(self) -> List[Dict[str, object]]:
        """Run integrity and consistency checks; returns ValidationResult-like dicts."""
        results: List[Dict[str, object]] = []

        def add(check: str, passed: bool, message: str = "") -> None:
            results.append({"checkType": check, "passed": bool(passed), "errorMessage": message})

        if self.raw_data is None:
            add("data_loaded", False, "no raw data loaded")
            return results
        df = self.raw_data
        add("row_count", len(df) == EXPECTED_ROW_COUNT,
            "" if len(df) == EXPECTED_ROW_COUNT else f"expected {EXPECTED_ROW_COUNT} rows, found {len(df)}")
        add("column_mapping_accuracy", self.mapping_accuracy >= MIN_MAPPING_ACCURACY,
            f"mapping accuracy {self.mapping_accuracy:.0%} is below {MIN_MAPPING_ACCURACY:.0%}")
        dates = pd.to_datetime(df["date"], errors="coerce")
        bad_dates = int(dates.isna().sum())
        add("date_parsable", bad_dates == 0, f"{bad_dates} dates could not be parsed")
        for field in CUMULATIVE_FIELDS:
            values = pd.to_numeric(df[field], errors="coerce")
            missing = int(values.isna().sum())
            add(f"{field}_integrity", missing == 0, f"{missing} missing or non-numeric values")
            negatives = int((values < 0).sum())
            add(f"{field}_non_negative", negatives == 0, f"{negatives} negative values")
            add(f"{field}_monotonic", values.dropna().is_monotonic_increasing,
                "cumulative counts decrease over time")
        return results

    # ------------------------------------------------------------ preprocessing
    def preprocess(self, population: float = HUBEI_POPULATION) -> pd.DataFrame:
        """Convert cumulative counts into daily S, E, I, R values.

        S = N - cumulative confirmed (susceptible);
        I = cumulative confirmed - deaths - recovered (active infectious);
        R = deaths + recovered (removed);
        E = daily new confirmed cases (exposure proxy, not part of the N balance).
        Abnormal values are repaired and logged: missing values are interpolated,
        negatives clipped to zero and decreasing cumulative series replaced by
        their running maximum.
        """
        if self.raw_data is None:
            raise RuntimeError("no raw data loaded; call load_raw_data() first")
        if population <= 0:
            raise ValueError(f"population must be positive, got {population}")

        df = self.raw_data.copy()
        df["date"] = pd.to_datetime(df["date"], errors="coerce")
        bad_dates = int(df["date"].isna().sum())
        if bad_dates:
            logger.warning("Dropping %d rows with unparsable dates", bad_dates)
        df = df.dropna(subset=["date"]).sort_values("date").drop_duplicates(subset="date", keep="last")
        df = df.reset_index(drop=True)
        if df.empty:
            raise ValueError("no valid rows remain after date parsing")

        for field in CUMULATIVE_FIELDS:
            df[field] = pd.to_numeric(df[field], errors="coerce")
            missing = int(df[field].isna().sum())
            if missing:
                logger.warning("%s has %d missing values; interpolated", field, missing)
        df[list(CUMULATIVE_FIELDS)] = df[list(CUMULATIVE_FIELDS)].interpolate(limit_direction="both")
        df[list(CUMULATIVE_FIELDS)] = df[list(CUMULATIVE_FIELDS)].fillna(0.0)

        for field in CUMULATIVE_FIELDS:
            negatives = int((df[field] < 0).sum())
            if negatives:
                logger.warning("%s has %d negative values; clipped to zero", field, negatives)
                df[field] = df[field].clip(lower=0.0)
            if not df[field].is_monotonic_increasing:
                logger.warning("%s decreases over time; replaced by running maximum", field)
                df[field] = df[field].cummax()

        confirmed = df["cumulative_confirmed"]
        deaths = df["cumulative_deaths"]
        recovered = df["cumulative_recovered"]
        new_confirmed = confirmed.diff().fillna(confirmed.iloc[0]).clip(lower=0.0)
        self.processed = pd.DataFrame({
            "date": df["date"].reset_index(drop=True),
            "S": (population - confirmed).clip(lower=0.0).reset_index(drop=True),
            "E": new_confirmed.reset_index(drop=True),
            "I": (confirmed - deaths - recovered).clip(lower=0.0).reset_index(drop=True),
            "R": (deaths + recovered).reset_index(drop=True),
        })
        return self.processed

    def save_processed(self, output_dir) -> Dict[str, Path]:
        """Write the standardised daily series to s.txt, e.txt, i.txt and r.txt."""
        if self.processed is None:
            raise RuntimeError("no processed data; call preprocess() first")
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        start = self.processed["date"].iloc[0]
        end = self.processed["date"].iloc[-1]
        written: Dict[str, Path] = {}
        for key, filename in (("S", "s.txt"), ("E", "e.txt"), ("I", "i.txt"), ("R", "r.txt")):
            path = out / filename
            values = self.processed[key].to_numpy(dtype=float)
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(
                    f"# Hubei Province daily {key} values, {start:%Y-%m-%d} to {end:%Y-%m-%d}, "
                    f"one value per line\n"
                )
                for value in values:
                    handle.write(f"{value:.4f}\n")
            written[key] = path
        logger.info("Standardised data written to %s", out)
        return written

    def generated_at(self) -> str:
        """Timestamp string used in reports."""
        return datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    def observed_series(self) -> Dict[str, np.ndarray]:
        """Return the processed S, E, I, R series as numpy arrays."""
        if self.processed is None:
            raise RuntimeError("no processed data; call preprocess() first")
        return {key: self.processed[key].to_numpy(dtype=float) for key in ("S", "E", "I", "R")}
