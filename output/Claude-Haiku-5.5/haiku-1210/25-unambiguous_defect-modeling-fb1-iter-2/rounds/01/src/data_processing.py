"""Loading, cleaning and standardising the Hubei COVID-19 epidemic data."""

from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

from validation import check_mass_conservation

LOGGER = logging.getLogger(__name__)

STANDARD_FIELDS = ("date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
REQUIRED_FIELDS = ("date", "cumulative_confirmed")
NUMERIC_FIELDS = ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
EXPECTED_ROWS = 77

FIELD_ALIASES = {
    "date": ["date", "day", "reportdate", "time", "日期", "报告日期", "时间"],
    "cumulative_confirmed": [
        "cumulativeconfirmed", "cumconfirmed", "totalconfirmed", "confirmed",
        "confirmedcases", "累计确诊", "累计确诊病例", "确诊", "确诊病例",
    ],
    "cumulative_deaths": [
        "cumulativedeaths", "cumdeaths", "totaldeaths", "deaths", "death",
        "累计死亡", "死亡",
    ],
    "cumulative_recovered": [
        "cumulativerecovered", "cumulativedischarges", "cumrecovered", "recovered",
        "discharges", "discharge", "cured", "累计治愈", "累计出院", "治愈", "出院",
    ],
}

# Columns containing these tokens describe daily increments, not cumulative totals.
EXCLUDED_TOKENS = ("new", "daily", "increase", "新增", "每日", "当日")


def normalize_name(name: object) -> str:
    """Lower-case a column name and strip everything except letters and digits."""
    text = str(name).strip().lower()
    return re.sub(r"[^0-9a-z\u4e00-\u9fff]", "", text)


def match_columns(columns: List[object]) -> Dict[str, object]:
    """Map standard field names to the original column labels.

    Pass 1 uses exact matches on normalised names; pass 2 uses substring
    matches for variant spellings. Each column is used at most once.
    """
    normalized = [(col, normalize_name(col)) for col in columns]
    mapping: Dict[str, object] = {}
    used: set = set()

    for std, aliases in FIELD_ALIASES.items():
        for idx, (col, norm) in enumerate(normalized):
            if idx in used or not norm:
                continue
            if norm in aliases:
                mapping[std] = col
                used.add(idx)
                LOGGER.info("Column %r matched to field '%s' (exact)", col, std)
                break

    for std, aliases in FIELD_ALIASES.items():
        if std in mapping:
            continue
        for idx, (col, norm) in enumerate(normalized):
            if idx in used or not norm:
                continue
            if any(token in norm for token in EXCLUDED_TOKENS):
                continue
            if any(len(alias) >= 2 and alias in norm for alias in aliases):
                mapping[std] = col
                used.add(idx)
                LOGGER.info("Column %r matched to field '%s' (variant)", col, std)
                break

    for idx, (col, _) in enumerate(normalized):
        if idx not in used:
            LOGGER.info("Column %r not used", col)
    return mapping


class DataProcessor:
    """Reads the epidemic workbook, cleans it and derives SEIR state series."""

    def __init__(self) -> None:
        self.raw_data: Optional[pd.DataFrame] = None
        self.source_path: Optional[Path] = None
        self.column_mapping: Dict[str, object] = {}
        self.source_shape = (0, 0)
        self.messages: List[str] = []

    def _note(self, message: str, level: int = logging.INFO) -> None:
        """Log a message and keep it for the analysis report."""
        LOGGER.log(level, message)
        self.messages.append(message)

    def load_raw_data(self, path: object) -> bool:
        """Load the Excel file. Returns False (raw_data stays None) on failure."""
        self.raw_data = None
        self.column_mapping = {}
        self.messages = []
        self.source_path = Path(path)
        if not self.source_path.is_file():
            self._note(f"Data file not found: {self.source_path}", logging.ERROR)
            return False
        try:
            if self.source_path.suffix.lower() == ".xlsx":
                raw = pd.read_excel(self.source_path, engine="openpyxl")
            else:
                raw = pd.read_excel(self.source_path)
        except Exception as exc:  # pandas raises several exception types
            self._note(f"Could not read Excel file {self.source_path}: {exc}", logging.ERROR)
            return False

        self.source_shape = (int(raw.shape[0]), int(raw.shape[1]))
        self._note(f"Read {raw.shape[0]} rows x {raw.shape[1]} columns from {self.source_path.name}")
        if raw.empty:
            self._note("Data file contains no rows", logging.ERROR)
            return False

        mapping = match_columns(list(raw.columns))
        missing = [field for field in REQUIRED_FIELDS if field not in mapping]
        if missing:
            self._note(f"Required fields not found: {', '.join(missing)}", logging.ERROR)
            return False

        table = pd.DataFrame({std: raw[col].to_numpy() for std, col in mapping.items()})
        for std in STANDARD_FIELDS:
            if std not in table.columns:
                self._note(f"Field '{std}' not found; filled with 0", logging.WARNING)
                table[std] = np.nan

        cleaned = self._clean_table(table)
        if cleaned is None:
            return False
        self.raw_data = cleaned
        self.column_mapping = mapping
        return True

    def _clean_table(self, table: pd.DataFrame) -> Optional[pd.DataFrame]:
        """Parse dates, repair abnormal numeric values and enforce monotone totals."""
        table = table.copy()
        table["date"] = pd.to_datetime(table["date"], errors="coerce")
        bad_dates = int(table["date"].isna().sum())
        if bad_dates:
            self._note(f"Dropped {bad_dates} rows with unparseable dates", logging.WARNING)
        table = table[table["date"].notna()].copy()

        for field in NUMERIC_FIELDS:
            values = pd.to_numeric(table[field], errors="coerce").astype(float)
            negative = values < 0
            if negative.any():
                self._note(f"{field}: {int(negative.sum())} negative values set to missing", logging.WARNING)
                values = values.mask(negative)
            if values.isna().any() and values.notna().any():
                self._note(f"{field}: {int(values.isna().sum())} missing values interpolated")
                values = values.interpolate(limit_direction="both")
            table[field] = values

        before = len(table)
        table = table.dropna(subset=["cumulative_confirmed"])
        if len(table) < before:
            self._note(f"Dropped {before - len(table)} rows without confirmed counts", logging.WARNING)
        if table.empty:
            self._note("No usable rows remain after cleaning", logging.ERROR)
            return None

        table = table.sort_values("date").drop_duplicates(subset="date", keep="last")
        table = table.reset_index(drop=True)

        for field in NUMERIC_FIELDS:
            values = table[field].fillna(0.0)
            monotone = values.cummax()
            corrected = int((monotone != values).sum())
            if corrected:
                self._note(f"{field}: {corrected} decreasing values corrected (cumulative maximum)", logging.WARNING)
            table[field] = monotone.round().astype("int64")

        if len(table) != EXPECTED_ROWS:
            self._note(f"Row count {len(table)} differs from expected {EXPECTED_ROWS}", logging.WARNING)
        return table

    def mapping_lines(self) -> List[str]:
        """Human-readable description of the column mapping."""
        if not self.column_mapping:
            return ["Column mapping: none"]
        return [f"Column mapping: {std} <- {col!r}" for std, col in self.column_mapping.items()]

    def compute_daily_states(self, population: float, incubation_days: int = 5) -> pd.DataFrame:
        """Derive daily S, E, I, R series from cumulative counts.

        I = confirmed - deaths - recovered (active cases)
        R = deaths + recovered
        E = confirmed cases expected over the next incubation_days (exposures)
        S = N - confirmed - E
        """
        if self.raw_data is None:
            raise ValueError("no data loaded; call load_raw_data first")
        total = float(population)
        if total <= 0:
            raise ValueError("population must be positive")
        lag = int(incubation_days)
        if lag < 1:
            raise ValueError("incubation_days must be at least 1")

        df = self.raw_data
        confirmed = df["cumulative_confirmed"].to_numpy(dtype=float)
        deaths = df["cumulative_deaths"].to_numpy(dtype=float)
        recovered = df["cumulative_recovered"].to_numpy(dtype=float)
        n = len(confirmed)

        future_idx = np.minimum(np.arange(n) + lag, n - 1)
        exposed = np.clip(confirmed[future_idx] - confirmed, 0.0, None)
        infectious = np.clip(confirmed - deaths - recovered, 0.0, None)
        removed = deaths + recovered
        susceptible = np.clip(total - confirmed - exposed, 0.0, None)
        daily_new = np.clip(np.diff(confirmed, prepend=confirmed[0]), 0.0, None)

        if np.max(confirmed) > total:
            self._note("Cumulative confirmed cases exceed the population", logging.WARNING)

        states = pd.DataFrame(
            {
                "date": df["date"].to_numpy(),
                "S": susceptible,
                "E": exposed,
                "I": infectious,
                "R": removed,
                "daily_new_cases": daily_new,
                "cumulative_confirmed": confirmed,
            }
        )
        for issue in check_mass_conservation(
            {k: states[k].to_numpy() for k in ("S", "E", "I", "R")}, total, rel_tol=1e-3
        ):
            self._note(issue, logging.WARNING)
        return states

    def save_processed_series(self, states: pd.DataFrame, output_dir: object) -> List[Path]:
        """Write s.txt, i.txt, r.txt and e.txt into output_dir."""
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        written: List[Path] = []
        for stem, column in (("s", "S"), ("i", "I"), ("r", "R"), ("e", "E")):
            path = out / f"{stem}.txt"
            with path.open("w", encoding="utf-8") as handle:
                handle.write(f"# index\tdate\t{column}\n")
                for idx, (date, value) in enumerate(zip(states["date"], states[column])):
                    handle.write(f"{idx}\t{pd.Timestamp(date):%Y-%m-%d}\t{value:.6f}\n")
            written.append(path)
            LOGGER.info("Wrote processed series %s", path)
        return written
