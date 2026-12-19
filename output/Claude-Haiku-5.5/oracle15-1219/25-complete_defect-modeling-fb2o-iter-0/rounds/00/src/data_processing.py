"""Loading, validation and preprocessing of the Hubei COVID-19 Excel dataset."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple, Union

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

STANDARD_COLUMNS = (
    "date",
    "cumulative_confirmed",
    "cumulative_deaths",
    "cumulative_recovered",
)

# keyword lists (lower-case) used to identify columns; exclusions remove daily-increment columns
_COLUMN_KEYWORDS: Dict[str, Tuple[Tuple[str, ...], Tuple[str, ...]]] = {
    "date": (("date", "time", "日期"), ()),
    "cumulative_confirmed": (("confirm", "确诊"), ("new", "daily", "新增", "每日", "suspect", "疑似")),
    "cumulative_deaths": (("death", "dead", "死亡"), ("new", "daily", "新增", "每日")),
    "cumulative_recovered": (
        ("recover", "discharg", "cure", "出院", "治愈"),
        ("new", "daily", "新增", "每日"),
    ),
}

COMPARTMENT_FILES = (("S", "s.txt"), ("I", "i.txt"), ("R", "r.txt"), ("E", "e.txt"))


@dataclass
class ValidationCheck:
    """Result of one data validation check."""

    check_type: str
    passed: bool
    message: str


def _find_column(columns: Sequence, keywords: Tuple[str, ...], excludes: Tuple[str, ...]):
    """Return the first column whose lower-case name contains a keyword and no exclusion."""
    for col in columns:
        name = str(col).strip().lower()
        if any(k in name for k in keywords) and not any(e in name for e in excludes):
            return col
    return None


class DataProcessor:
    """Loads the raw epidemic table, validates it and derives daily S, E, I, R values.

    Attributes:
        raw_data: standardized DataFrame (columns date, cumulative_confirmed,
            cumulative_deaths, cumulative_recovered) or None.
        daily_records: DataFrame with columns date, S, E, I, R or None.
    """

    def __init__(self) -> None:
        self.raw_data: Optional[pd.DataFrame] = None
        self.daily_records: Optional[pd.DataFrame] = None
        self.source_file_path: Optional[str] = None
        self.raw_row_count = 0
        self.raw_column_count = 0
        self.region = "Hubei"
        self.bias_correction_applied = False
        self.missing_value_count = 0
        self.monotonic_violations = 0
        self.clipped_susceptible_count = 0
        self.load_errors: List[str] = []

    # ------------------------------------------------------------------ loading
    def load_raw_data(self, path: Union[str, Path]) -> bool:
        """Load and standardize the Excel file.

        Returns True on success. On failure returns False and leaves raw_data as None.
        """
        self.raw_data = None
        self.load_errors = []
        file_path = Path(path)
        try:
            if not file_path.is_file():
                raise FileNotFoundError(f"data file not found: {file_path}")
            df = pd.read_excel(file_path, engine="openpyxl")
        except Exception as exc:  # noqa: BLE001 - any read failure is reported, not raised
            message = f"cannot load raw data from {file_path}: {exc}"
            logger.error(message)
            self.load_errors.append(message)
            return False
        try:
            table = self._standardize(df)
        except ValueError as exc:
            message = f"invalid raw data layout: {exc}"
            logger.error(message)
            self.load_errors.append(message)
            return False
        self.raw_data = table
        self.source_file_path = str(file_path)
        self.raw_row_count = int(len(df))
        self.raw_column_count = int(df.shape[1])
        self.bias_correction_applied = bool(self.missing_value_count or self.monotonic_violations)
        logger.info("loaded %d daily records from %s", len(table), file_path)
        return True

    def _standardize(self, df: pd.DataFrame) -> pd.DataFrame:
        """Map columns to standard names, parse types, fix gaps and enforce monotonicity."""
        if df.shape[1] == 0 or df.shape[0] == 0:
            raise ValueError("the sheet is empty")
        mapping = {}
        for std_name, (keywords, excludes) in _COLUMN_KEYWORDS.items():
            mapping[std_name] = _find_column(df.columns, keywords, excludes)
        if mapping["date"] is None:
            mapping["date"] = df.columns[0]
        missing = [k for k in STANDARD_COLUMNS[1:] if mapping[k] is None]
        if missing:
            raise ValueError(f"required columns not found: {missing}")

        table = pd.DataFrame({std: df[col].reset_index(drop=True) for std, col in mapping.items()})
        table["date"] = pd.to_datetime(table["date"], errors="coerce")
        table = table.dropna(subset=["date"])
        for col in STANDARD_COLUMNS[1:]:
            table[col] = pd.to_numeric(table[col], errors="coerce")
        self.missing_value_count = int(table[list(STANDARD_COLUMNS[1:])].isna().sum().sum())

        table = table.drop_duplicates(subset="date").sort_values("date").reset_index(drop=True)
        if len(table) < 2:
            raise ValueError("at least two dated records are required")

        for col in STANDARD_COLUMNS[1:]:
            series = table[col]
            self.monotonic_violations += int((series.diff().dropna() < 0).sum())
            filled = series.interpolate(limit_direction="both").fillna(0.0)
            # cumulative counts cannot decrease: enforce with a running maximum
            table[col] = filled.cummax().clip(lower=0.0).round().astype(np.int64)
        return table

    # ------------------------------------------------------------- processing
    def compute_daily_compartments(
        self, population: float, incubation_days: int = 5
    ) -> pd.DataFrame:
        """Derive daily S, E, I, R from the cumulative counts.

        I = active confirmed cases (confirmed - deaths - recovered).
        R = cumulative removed (deaths + recovered).
        E = cases that will be confirmed within ``incubation_days`` (approximation of the
            exposed-but-not-yet-confirmed population).
        S = population - E - I - R (clipped at zero, with the number of clipped days recorded).
        """
        if self.raw_data is None:
            raise RuntimeError("no data loaded; call load_raw_data() first")
        if population is None or float(population) <= 0:
            raise ValueError("population must be positive")
        if int(incubation_days) < 1:
            raise ValueError("incubation_days must be >= 1")
        raw = self.raw_data
        confirmed = raw["cumulative_confirmed"].to_numpy(dtype=float)
        removed = (raw["cumulative_deaths"] + raw["cumulative_recovered"]).to_numpy(dtype=float)
        n = len(raw)
        active = np.clip(confirmed - removed, 0.0, None)
        future_idx = np.minimum(np.arange(n) + int(incubation_days), n - 1)
        exposed = np.clip(confirmed[future_idx] - confirmed, 0.0, None)
        susceptible = float(population) - exposed - active - removed
        self.clipped_susceptible_count = int(np.sum(susceptible < 0))
        if self.clipped_susceptible_count:
            logger.warning("%d days had negative susceptible counts; clipped to 0",
                           self.clipped_susceptible_count)
        susceptible = np.clip(susceptible, 0.0, None)
        self.daily_records = pd.DataFrame({
            "date": raw["date"].to_numpy(),
            "S": susceptible,
            "E": exposed,
            "I": active,
            "R": removed,
        })
        return self.daily_records

    def write_compartment_files(self, daily: pd.DataFrame, directory: Union[str, Path]) -> Dict[str, Path]:
        """Write s.txt, i.txt, r.txt and e.txt (tab-separated: date and value)."""
        if daily is None or daily.empty:
            raise ValueError("no daily records to write")
        out_dir = Path(directory)
        out_dir.mkdir(parents=True, exist_ok=True)
        written: Dict[str, Path] = {}
        dates = [pd.Timestamp(d).strftime("%Y-%m-%d") for d in daily["date"]]
        for column, file_name in COMPARTMENT_FILES:
            path = out_dir / file_name
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("# date\tvalue\n")
                for date_text, value in zip(dates, daily[column].to_numpy(dtype=float)):
                    handle.write(f"{date_text}\t{value:.4f}\n")
            written[column] = path
        return written

    # ------------------------------------------------------------- validation
    def run_validation_checks(self) -> List[ValidationCheck]:
        """Input integrity, parameter validity and result consistency checks."""
        checks: List[ValidationCheck] = []
        rows = 0 if self.raw_data is None else len(self.raw_data)
        checks.append(ValidationCheck(
            "input_integrity", rows >= 2,
            f"{rows} dated records loaded from {self.raw_row_count} raw rows",
        ))
        checks.append(ValidationCheck(
            "missing_values", self.missing_value_count == 0,
            f"{self.missing_value_count} missing numeric values (filled by interpolation)",
        ))
        checks.append(ValidationCheck(
            "cumulative_monotonicity", self.monotonic_violations == 0,
            f"{self.monotonic_violations} decreases in cumulative counts (corrected with cummax)",
        ))
        if self.daily_records is not None:
            totals = self.daily_records[["S", "E", "I", "R"]].sum(axis=1)
            consistent = bool(np.all(totals.to_numpy() > 0))
            checks.append(ValidationCheck(
                "result_consistency", consistent,
                f"compartment totals positive on all days: {consistent}",
            ))
            checks.append(ValidationCheck(
                "susceptible_non_negative", self.clipped_susceptible_count == 0,
                f"{self.clipped_susceptible_count} days with clipped susceptible counts",
            ))
        return checks
