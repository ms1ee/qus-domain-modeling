"""Loading, column matching, preprocessing and SEIR compartment derivation
for the Hubei Province COVID-19 data set."""

from __future__ import annotations

import difflib
import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple, Union

import numpy as np
import pandas as pd

from config import write_text_file
from validation import handle_abnormal_values

logger = logging.getLogger(__name__)

PathLike = Union[str, Path]

STANDARD_FIELDS: Tuple[str, ...] = ("date", "cumulative_confirmed",
                                    "cumulative_deaths", "cumulative_recovered")
REQUIRED_FIELDS: Tuple[str, ...] = ("date", "cumulative_confirmed")
NUMERIC_FIELDS: Tuple[str, ...] = STANDARD_FIELDS[1:]

COLUMN_SYNONYMS: Dict[str, Tuple[str, ...]] = {
    "date": ("date", "day", "report_date", "reportdate", "time", "datetime",
             "日期", "统计日期", "报告日期"),
    "cumulative_confirmed": ("cumulative_confirmed", "cumulativeconfirmed",
                             "confirmed_cumulative", "total_confirmed",
                             "cumulative_cases", "累计确诊", "累计确诊病例",
                             "累计病例", "确诊累计"),
    "cumulative_deaths": ("cumulative_deaths", "cumulativedeaths", "total_deaths",
                          "deaths_cumulative", "cumulative_death", "deaths", "death",
                          "累计死亡", "累计死亡病例", "死亡累计", "死亡"),
    "cumulative_recovered": ("cumulative_recovered", "cumulativerecovered",
                             "cumulative_discharges", "cumulative_discharged",
                             "total_recovered", "recovered_cumulative", "recovered",
                             "discharges", "discharge", "累计治愈", "累计出院",
                             "累计出院病例", "出院累计", "出院", "治愈"),
}


def _normalise(text: object) -> str:
    """Lower-case a column name and strip separators for comparison."""
    return re.sub(r"[\s_\-.()（）\[\]:：/]+", "", str(text)).lower()


def _find_column(standard: str, columns: Sequence[str],
                 used: set) -> Tuple[Optional[str], str]:
    """Find the source column for a standard field.

    Matching order: exact synonym, substring, then fuzzy (difflib, cutoff 0.8).
    Returns (column name or None, description of the match for the log).
    """
    candidates = {col: _normalise(col) for col in columns if col not in used}
    synonyms = [_normalise(s) for s in COLUMN_SYNONYMS[standard]]

    for col, norm in candidates.items():
        if norm in synonyms:
            return col, "exact synonym match"
    for col, norm in candidates.items():
        if any(len(s) >= 4 and s in norm for s in synonyms):
            return col, "substring match"
    norm_to_col = {norm: col for col, norm in candidates.items()}
    for synonym in synonyms:
        close = difflib.get_close_matches(synonym, list(norm_to_col), n=1, cutoff=0.8)
        if close:
            return norm_to_col[close[0]], f"fuzzy match ('{close[0]}' ~ '{synonym}')"
    return None, "no matching column"


@dataclass
class ColumnMapping:
    """Mapping between a standard field and a source column of the Excel file."""

    standard_name: str
    source_column: str
    match_log: str


class DataProcessor:
    """Reads the COVID-19 workbook and derives daily S, E, I, R series."""

    def __init__(self) -> None:
        self.raw_data: Optional[pd.DataFrame] = None
        self.column_mappings: List[ColumnMapping] = []
        self.match_log: List[str] = []
        self.source_path: Optional[Path] = None
        self.seir_data: Optional[pd.DataFrame] = None

    # ------------------------------------------------------------------ loading
    def match_columns(self, columns: Sequence[str]) -> Dict[str, str]:
        """Match source columns to standard fields and record a match log."""
        self.column_mappings = []
        self.match_log = []
        mapping: Dict[str, str] = {}
        used: set = set()
        for standard in STANDARD_FIELDS:
            column, reason = _find_column(standard, columns, used)
            if column is None:
                message = f"{standard}: {reason}"
            else:
                mapping[standard] = column
                used.add(column)
                message = f"{standard} <- '{column}' ({reason})"
            logger.info("Column matching: %s", message)
            self.match_log.append(message)
            self.column_mappings.append(ColumnMapping(
                standard, column or "", message))
        return mapping

    def load_raw_data(self, path: PathLike) -> bool:
        """Load and standardise the Excel workbook.

        Returns False (and leaves raw_data as None) if the file cannot be loaded
        or required fields are missing.
        """
        self.raw_data = None
        file_path = Path(path)
        if not file_path.exists():
            logger.error("Data file not found: %s", file_path)
            return False
        try:
            frame = pd.read_excel(file_path, engine="openpyxl")
        except Exception as exc:  # pandas/openpyxl raise several exception types
            logger.error("Could not read %s: %s", file_path, exc)
            return False
        if frame.empty:
            logger.error("Data file %s contains no rows", file_path)
            return False
        try:
            table = self._standardise(frame)
        except ValueError as exc:
            logger.error("Data standardisation failed: %s", exc)
            return False
        self.source_path = file_path
        self.raw_data = table
        logger.info("Loaded %d rows from %s", len(table), file_path)
        return True

    def _standardise(self, frame: pd.DataFrame) -> pd.DataFrame:
        """Map columns, parse dates, coerce numbers and repair obvious problems."""
        frame = frame.copy()
        frame.columns = [str(col).strip() for col in frame.columns]
        mapping = self.match_columns(list(frame.columns))
        missing = [field for field in REQUIRED_FIELDS if field not in mapping]
        if missing:
            raise ValueError(f"required field(s) not found: {', '.join(missing)}")

        table = pd.DataFrame(index=frame.index)
        table["date"] = pd.to_datetime(frame[mapping["date"]], errors="coerce")
        for field in NUMERIC_FIELDS:
            if field in mapping:
                table[field] = pd.to_numeric(frame[mapping[field]], errors="coerce")
            else:
                logger.warning("Field '%s' not found; it is assumed to be zero", field)
                table[field] = 0.0

        invalid_dates = int(table["date"].isna().sum())
        if invalid_dates:
            logger.warning("Dropping %d rows with invalid dates", invalid_dates)
        table = table.dropna(subset=["date"])
        table = table.sort_values("date").drop_duplicates("date", keep="last")
        table = table.reset_index(drop=True)
        table = handle_abnormal_values(table, NUMERIC_FIELDS)
        for field in NUMERIC_FIELDS:
            decreasing = int((table[field].diff() < 0).sum())
            if decreasing:
                logger.warning("Field '%s' decreases on %d dates; applying running maximum",
                               field, decreasing)
                table[field] = table[field].cummax()
        return table[list(STANDARD_FIELDS)]

    # ------------------------------------------------------------ preprocessing
    def compute_compartments(self, population: float, incubation_days: int = 7) -> pd.DataFrame:
        """Derive daily S, E, I, R series.

        R = cumulative deaths + cumulative recovered (removed).
        I = cumulative confirmed - R (active cases).
        E = new confirmed cases over the next `incubation_days` days (cases still
            incubating that will be confirmed later).
        S = population - cumulative confirmed - E.
        """
        if self.raw_data is None:
            raise ValueError("no data loaded; call load_raw_data() first")
        if population <= 0:
            raise ValueError("population must be positive")
        window = int(incubation_days)
        if window < 1:
            raise ValueError("incubation_days must be at least 1")

        table = self.raw_data
        cumulative = table["cumulative_confirmed"].to_numpy(dtype=float)
        removed = (table["cumulative_deaths"].to_numpy(dtype=float)
                   + table["cumulative_recovered"].to_numpy(dtype=float))
        infectious = np.clip(cumulative - removed, 0.0, None)
        new_cases = np.clip(np.diff(cumulative, prepend=0.0), 0.0, None)

        n_days = len(cumulative)
        exposed = np.array([new_cases[t + 1:t + 1 + window].sum() for t in range(n_days)])
        susceptible = population - cumulative - exposed
        if np.any(susceptible < 0):
            logger.warning("Susceptible count became negative on %d dates; clipped to zero",
                           int(np.sum(susceptible < 0)))
        susceptible = np.clip(susceptible, 0.0, None)

        self.seir_data = pd.DataFrame({
            "date": table["date"].to_numpy(),
            "S": susceptible,
            "E": exposed,
            "I": infectious,
            "R": removed,
            "new_confirmed": new_cases,
        })
        return self.seir_data

    def export_compartments(self, output_dir: PathLike) -> Dict[str, Path]:
        """Write s.txt, e.txt, i.txt and r.txt (tab-separated: date and value)."""
        if self.seir_data is None:
            raise ValueError("compartments not computed; call compute_compartments() first")
        directory = Path(output_dir)
        directory.mkdir(parents=True, exist_ok=True)
        dates = pd.to_datetime(self.seir_data["date"]).dt.strftime("%Y-%m-%d")
        paths: Dict[str, Path] = {}
        for key, filename in (("S", "s.txt"), ("E", "e.txt"),
                              ("I", "i.txt"), ("R", "r.txt")):
            lines = ["date\tvalue"]
            lines.extend(f"{date}\t{value:.4f}"
                         for date, value in zip(dates, self.seir_data[key]))
            paths[key] = write_text_file(directory / filename, "\n".join(lines) + "\n")
        logger.info("Processed data written to %s", directory)
        return paths

    def get_observed_arrays(self) -> Dict[str, object]:
        """Return observed arrays used by parameter estimation and validation."""
        if self.seir_data is None or self.raw_data is None:
            raise ValueError("data not prepared")
        return {
            "S": self.seir_data["S"].to_numpy(dtype=float),
            "E": self.seir_data["E"].to_numpy(dtype=float),
            "I": self.seir_data["I"].to_numpy(dtype=float),
            "R": self.seir_data["R"].to_numpy(dtype=float),
            "cumulative_confirmed": self.raw_data["cumulative_confirmed"].to_numpy(dtype=float),
            "dates": pd.to_datetime(self.seir_data["date"]).dt.strftime("%Y-%m-%d").tolist(),
        }
