"""Hubei COVID-19 data loading, column matching, preprocessing and export."""

from __future__ import annotations

import difflib
import logging
import re
from pathlib import Path
from typing import Callable, Dict, List, Optional

import numpy as np
import pandas as pd

from config import (
    EXPECTED_DATA_COLUMNS,
    EXPECTED_DATA_ROWS,
    HUBEI_POPULATION,
    PROCESSED_DATA_DIR,
    REPORTS_DIR,
)

logger = logging.getLogger(__name__)

STANDARD_FIELDS: Dict[str, List[str]] = {
    "date": ["date", "日期", "report_date", "time", "dt"],
    "cumulative_confirmed": [
        "cumulative_confirmed", "confirmed_cumulative", "total_confirmed",
        "累计确诊", "累计确诊病例", "confirmed",
    ],
    "cumulative_deaths": [
        "cumulative_deaths", "total_deaths", "deaths_cumulative",
        "累计死亡", "死亡", "deaths",
    ],
    "cumulative_recovered": [
        "cumulative_recovered", "cumulative_discharged", "total_recovered",
        "recovered", "discharged", "cured", "累计出院", "累计治愈", "出院", "治愈",
    ],
}

# Columns whose names contain these tokens are daily increments, not cumulative.
NON_CUMULATIVE_TOKENS = {"new", "daily", "increase", "increment", "add", "added"}
NUMERIC_FIELDS = ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
EXPOSURE_WINDOW_DAYS = 5
FUZZY_CUTOFF = 0.75


def normalize_column_name(name: object) -> str:
    """Normalize a column name for matching.

    Splits CamelCase, lowercases, replaces separators (spaces, hyphens,
    punctuation) with underscores and keeps Chinese characters.
    """
    text = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", str(name).strip())
    text = text.lower()
    text = re.sub(r"[^0-9a-z\u4e00-\u9fff]+", "_", text)
    return text.strip("_")


class DataProcessor:
    """Load the raw epidemic table, match its columns and derive S, E, I, R."""

    def __init__(
        self,
        log_path: Optional[Path | str] = None,
        population: float = HUBEI_POPULATION,
    ) -> None:
        self.raw_data: Optional[pd.DataFrame] = None
        self.source_path: Optional[Path] = None
        self.population = float(population)
        self.log_path = Path(log_path) if log_path else REPORTS_DIR / "field_matching_log.txt"
        self.column_mapping: Dict[str, str] = {}
        self.mapping_accuracy: float = 0.0
        self.match_log: List[str] = []
        self.compartments: Optional[pd.DataFrame] = None
        self.row_count = 0
        self.column_count = 0
        self._synonym_index: Dict[str, str] = {
            normalize_column_name(syn): field
            for field, synonyms in STANDARD_FIELDS.items()
            for syn in synonyms
        }

    # ------------------------------------------------------------------
    # logging helpers
    # ------------------------------------------------------------------
    def _log(self, message: str) -> None:
        logger.info(message)
        self.match_log.append(message)

    def _write_match_log(self) -> None:
        """Write the matching log to disk; failures are logged, not raised."""
        try:
            self.log_path.parent.mkdir(parents=True, exist_ok=True)
            with self.log_path.open("w", encoding="utf-8") as handle:
                handle.write("\n".join(self.match_log) + "\n")
        except OSError as exc:
            logger.warning("Could not write matching log %s: %s", self.log_path, exc)

    # ------------------------------------------------------------------
    # column matching
    # ------------------------------------------------------------------
    def _match_exact(self, column: str) -> Optional[str]:
        norm = normalize_column_name(column)
        return self._synonym_index.get(norm)

    def _match_substring(self, column: str) -> Optional[str]:
        norm = normalize_column_name(column)
        for synonym, field in self._synonym_index.items():
            if len(synonym) >= 4 and synonym in norm:
                return field
            if len(norm) >= 4 and norm in synonym:
                return field
        return None

    def _match_fuzzy(self, column: str) -> Optional[str]:
        norm = normalize_column_name(column)
        close = difflib.get_close_matches(
            norm, list(self._synonym_index), n=1, cutoff=FUZZY_CUTOFF
        )
        return self._synonym_index[close[0]] if close else None

    def build_column_mapping(self, columns) -> Dict[str, str]:
        """Map source column names to standard field names.

        Matching runs in three stages (exact normalized names, substring
        containment, fuzzy similarity). Each standard field is assigned at most
        once. ``mapping_accuracy`` is the fraction of standard fields matched.
        """
        columns = [str(c) for c in columns]
        mapping: Dict[str, str] = {}
        assigned: set = set()
        stages: List[tuple] = [
            ("exact", self._match_exact),
            ("substring", self._match_substring),
            ("fuzzy", self._match_fuzzy),
        ]
        for stage_name, matcher in stages:
            for column in columns:
                if column in mapping:
                    continue
                norm_tokens = set(normalize_column_name(column).split("_"))
                if norm_tokens & NON_CUMULATIVE_TOKENS:
                    continue
                field = matcher(column)
                if field is None or field in assigned:
                    continue
                mapping[column] = field
                assigned.add(field)
                self._log(f"MATCH '{column}' -> '{field}' (stage: {stage_name})")

        for column in columns:
            if column not in mapping:
                self._log(f"UNMATCHED column '{column}' ignored")
        for field in STANDARD_FIELDS:
            if field not in assigned:
                self._log(f"MISSING standard field '{field}'")

        self.mapping_accuracy = len(assigned) / len(STANDARD_FIELDS)
        self._log(f"mapping accuracy = {self.mapping_accuracy:.2%}")
        self.column_mapping = mapping
        return mapping

    # ------------------------------------------------------------------
    # loading
    # ------------------------------------------------------------------
    def load_raw_data(self, path: Path | str) -> bool:
        """Load an Excel or CSV file and standardize the key column names.

        Returns
        -------
        bool
            True on success. False if the file is missing, unreadable, empty or
            of an unsupported type; ``raw_data`` is then left as None.
        """
        self.raw_data = None
        self.match_log = []
        file_path = Path(path)
        if not file_path.exists():
            self._log(f"file not found: {file_path}")
            self._write_match_log()
            return False

        suffix = file_path.suffix.lower()
        try:
            if suffix in (".xlsx", ".xlsm"):
                frame = pd.read_excel(file_path, engine="openpyxl")
            elif suffix == ".xls":
                frame = pd.read_excel(file_path)
            elif suffix == ".csv":
                frame = pd.read_csv(file_path)
            else:
                self._log(f"unsupported file type '{suffix}' for {file_path}")
                self._write_match_log()
                return False
        except Exception as exc:  # any read failure means "cannot be loaded"
            self._log(f"failed to read {file_path}: {exc}")
            self._write_match_log()
            return False

        if frame.empty:
            self._log(f"file {file_path} contains no data")
            self._write_match_log()
            return False

        self.row_count, self.column_count = frame.shape
        if (self.row_count, self.column_count) != (EXPECTED_DATA_ROWS, EXPECTED_DATA_COLUMNS):
            self._log(
                f"integrity warning: expected {EXPECTED_DATA_ROWS}x{EXPECTED_DATA_COLUMNS}, "
                f"got {self.row_count}x{self.column_count}"
            )

        frame.columns = [str(c).strip() for c in frame.columns]
        mapping = self.build_column_mapping(frame.columns)
        self.raw_data = frame.rename(columns=mapping)
        self.source_path = file_path
        self._write_match_log()
        return True

    # ------------------------------------------------------------------
    # preprocessing
    # ------------------------------------------------------------------
    def clean_data(self) -> pd.DataFrame:
        """Return the standardized table sorted by date with cleaned values.

        Raises
        ------
        ValueError
            If no data is loaded or a required field is missing.
        """
        if self.raw_data is None:
            raise ValueError("no raw data loaded; call load_raw_data() first")
        missing = [field for field in STANDARD_FIELDS if field not in self.raw_data.columns]
        if missing:
            raise ValueError(f"required fields not found in data: {missing}")

        frame = self.raw_data[list(STANDARD_FIELDS)].copy()
        frame["date"] = pd.to_datetime(frame["date"], errors="coerce")
        for field in NUMERIC_FIELDS:
            frame[field] = pd.to_numeric(frame[field], errors="coerce")

        bad_dates = int(frame["date"].isna().sum())
        if bad_dates:
            self._log(f"data cleaning: dropped {bad_dates} rows with invalid dates")
        frame = frame.dropna(subset=["date"]).drop_duplicates("date").sort_values("date")

        missing_counts = int(frame[list(NUMERIC_FIELDS)].isna().sum().sum())
        if missing_counts:
            self._log(f"data cleaning: filled {missing_counts} missing counts by forward fill")
        frame[list(NUMERIC_FIELDS)] = frame[list(NUMERIC_FIELDS)].ffill().fillna(0.0)
        frame[list(NUMERIC_FIELDS)] = frame[list(NUMERIC_FIELDS)].clip(lower=0.0)

        for field in NUMERIC_FIELDS:
            monotone = frame[field].cummax()
            if (monotone != frame[field]).any():
                self._log(f"data cleaning: '{field}' was not monotone; applied running maximum")
                frame[field] = monotone
        return frame.reset_index(drop=True)

    def compute_compartments(self, exposure_window: int = EXPOSURE_WINDOW_DAYS) -> pd.DataFrame:
        """Derive daily S, E, I and R from the cumulative series.

        Definitions:
            S = N - C                 (C: cumulative confirmed)
            I = C - D - Rc            (active cases)
            R = D + Rc                (removed: deaths and recoveries)
            E = new cases over the last ``exposure_window`` days (approximation)

        S + I + R equals N by construction; E is an auxiliary exposed series.
        """
        clean = self.clean_data()
        confirmed = clean["cumulative_confirmed"].to_numpy(dtype=float)
        deaths = clean["cumulative_deaths"].to_numpy(dtype=float)
        recovered = clean["cumulative_recovered"].to_numpy(dtype=float)

        new_cases = np.clip(np.diff(confirmed, prepend=confirmed[0]), 0.0, None)
        removed = deaths + recovered
        active = np.clip(confirmed - removed, 0.0, None)
        exposed = (
            pd.Series(new_cases).rolling(exposure_window, min_periods=1).sum().to_numpy()
        )
        susceptible = np.clip(self.population - confirmed, 0.0, None)

        frame = pd.DataFrame({
            "date": clean["date"],
            "S": susceptible,
            "E": exposed,
            "I": active,
            "R": removed,
            "new_confirmed": new_cases,
        })
        self._check_consistency(frame)
        self.compartments = frame
        return frame

    def _check_consistency(self, frame: pd.DataFrame) -> None:
        """Result data consistency checks; violations are logged."""
        if (frame[["S", "E", "I", "R"]] < 0).any().any():
            self._log("consistency warning: negative compartment values detected")
        partition_error = float(np.max(np.abs(frame["S"] + frame["I"] + frame["R"] - self.population)))
        if partition_error > 1.0:
            self._log(f"consistency warning: S+I+R deviates from N by up to {partition_error:.1f}")
        self._log(f"compartments computed for {len(frame)} days")

    def get_observations(self) -> dict:
        """Return the daily observed series used for parameter estimation."""
        if self.compartments is None:
            raise ValueError("call compute_compartments() before get_observations()")
        frame = self.compartments
        return {
            "N": self.population,
            "days": np.arange(len(frame), dtype=float),
            "S": frame["S"].to_numpy(dtype=float),
            "E": frame["E"].to_numpy(dtype=float),
            "I": frame["I"].to_numpy(dtype=float),
            "R": frame["R"].to_numpy(dtype=float),
        }

    # ------------------------------------------------------------------
    # export
    # ------------------------------------------------------------------
    def write_outputs(self, output_dir: Path | str = PROCESSED_DATA_DIR) -> Dict[str, Path]:
        """Write s.txt, i.txt, r.txt, e.txt (one integer per line) and CSV tables."""
        if self.compartments is None:
            raise ValueError("call compute_compartments() before write_outputs()")
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        paths: Dict[str, Path] = {}
        for file_stem, column in (("s", "S"), ("i", "I"), ("r", "R"), ("e", "E")):
            target = out / f"{file_stem}.txt"
            values = np.rint(self.compartments[column].to_numpy(dtype=float)).astype(int)
            np.savetxt(target, values, fmt="%d")
            paths[file_stem] = target

        raw_target = out / "raw_data.csv"
        self.raw_data.to_csv(raw_target, index=False)
        paths["raw_csv"] = raw_target

        compartment_target = out / "compartments.csv"
        self.compartments.to_csv(compartment_target, index=False, date_format="%Y-%m-%d")
        paths["compartments_csv"] = compartment_target
        return paths
