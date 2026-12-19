"""Loading, column matching, cleaning and preprocessing of Hubei COVID-19 data."""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from config import EXPECTED_DATA_COLUMNS, EXPECTED_DATA_ROWS, HUBEI_POPULATION
from validation import ValidationResult, check_column_count, check_data_integrity

logger = logging.getLogger(__name__)

REQUIRED_FIELDS = ("date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
NUMERIC_FIELDS = ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")

# Candidate source column names for each standard field (matched case- and
# separator-insensitively, both exactly and as substrings).
FIELD_ALIASES = {
    "date": ("date", "日期", "report_date", "报告日期", "time"),
    "cumulative_confirmed": ("cumulative_confirmed", "cumulative confirmed",
                             "total_confirmed", "累计确诊", "累计确诊病例",
                             "confirmed", "确诊"),
    "cumulative_deaths": ("cumulative_deaths", "cumulative deaths", "total_deaths",
                          "累计死亡", "deaths", "death", "死亡"),
    "cumulative_recovered": ("cumulative_recovered", "cumulative_discharges",
                             "discharges", "discharge", "recovered", "cured",
                             "累计治愈", "累计出院", "治愈", "出院"),
}

# Columns containing these tokens are daily increments, not cumulative totals.
INCREMENT_TOKENS = ("new", "daily", "increase", "新增", "每日", "当日")


@dataclass
class ColumnMapping:
    """Mapping from a standard field name to the source column it was matched to."""

    standard_name: str
    source_column_name: str
    match_log: str


def _normalise(text) -> str:
    """Lower-case a column label and strip spaces, underscores and punctuation."""
    return re.sub(r"[\s_\-()（）/]", "", str(text)).lower()


def _match_column(standard: str, aliases, columns) -> tuple[object | None, str]:
    """Find the source column for one standard field and describe the decision."""
    normalised = {col: _normalise(col) for col in columns}
    candidates = [_normalise(alias) for alias in aliases]
    for cand in candidates:
        for col, norm in normalised.items():
            if norm == cand:
                return col, f"{standard}: exact match with column '{col}'"
    for cand in candidates:
        if len(cand) < 3:
            continue
        for col, norm in normalised.items():
            if any(token in norm for token in INCREMENT_TOKENS):
                continue
            if cand in norm:
                return col, f"{standard}: partial match with column '{col}'"
    return None, f"{standard}: no matching column among {list(aliases)}"


class DataProcessor:
    """Loads Hubei COVID-19 data and derives daily S, E, I, R series."""

    def __init__(self, population: float = HUBEI_POPULATION, incubation_days: int = 5) -> None:
        if population <= 0:
            raise ValueError("population must be positive")
        if int(incubation_days) < 1:
            raise ValueError("incubation_days must be at least 1")
        self.population = float(population)
        self.incubation_days = int(incubation_days)
        self.raw_data: pd.DataFrame | None = None
        self.clean_frame: pd.DataFrame | None = None
        self.column_mappings: list[ColumnMapping] = []
        self.match_log: list[str] = []
        self.validation_results: list[ValidationResult] = []
        self.source_path: Path | None = None
        self.observed: dict | None = None
        self.processed_frame: pd.DataFrame | None = None

    # ------------------------------------------------------------------ loading
    def load_raw_data(self, path) -> bool:
        """Load the Excel table and standardise its column names.

        Returns False (with raw_data left as None) if the file cannot be loaded.
        """
        self.raw_data = None
        file_path = Path(path)
        if not file_path.is_file():
            logger.error("data file not found: %s", file_path)
            return False
        try:
            frame = pd.read_excel(file_path, engine="openpyxl")
        except Exception as exc:  # pandas/openpyxl raise several unrelated types
            logger.error("cannot load %s: %s", file_path, exc)
            return False
        if frame.empty:
            logger.error("data file %s contains no rows", file_path)
            return False
        self.source_path = file_path
        self.validation_results.append(
            check_column_count(frame.shape[1], EXPECTED_DATA_COLUMNS))
        self.raw_data = self._match_columns(frame)
        logger.info("loaded %d rows x %d columns from %s",
                    frame.shape[0], frame.shape[1], file_path)
        return True

    def _match_columns(self, frame: pd.DataFrame) -> pd.DataFrame:
        """Select and rename the key fields, recording every matching decision."""
        self.column_mappings = []
        self.match_log = []
        selected = {}
        for standard, aliases in FIELD_ALIASES.items():
            source, log = _match_column(standard, aliases, list(frame.columns))
            self.column_mappings.append(
                ColumnMapping(standard, "" if source is None else str(source), log))
            self.match_log.append(log)
            logger.info(log)
            if source is not None:
                selected[standard] = frame[source].reset_index(drop=True)
        return pd.DataFrame(selected)

    # ------------------------------------------------------------ preprocessing
    def clean_data(self) -> pd.DataFrame:
        """Validate and clean the standardised table.

        Unparsable dates are dropped, negative or non-numeric values become
        missing and are interpolated, duplicates are removed, and cumulative
        series are forced to be non-decreasing.
        """
        if self.raw_data is None:
            raise ValueError("no raw data loaded")
        frame = self.raw_data.copy()
        self.validation_results.extend(
            check_data_integrity(frame, EXPECTED_DATA_ROWS, REQUIRED_FIELDS))
        missing = [f for f in REQUIRED_FIELDS if f not in frame.columns]
        if missing:
            raise ValueError(f"required fields not found in data: {missing}")

        frame["date"] = pd.to_datetime(frame["date"], errors="coerce")
        bad_dates = int(frame["date"].isna().sum())
        if bad_dates:
            logger.warning("dropping %d rows with unparsable dates", bad_dates)
        frame = frame.dropna(subset=["date"]).copy()

        for field in NUMERIC_FIELDS:
            values = pd.to_numeric(frame[field], errors="coerce")
            n_bad = int((values.isna() | (values < 0)).sum())
            if n_bad:
                logger.warning("%s: %d missing or negative values replaced by interpolation",
                               field, n_bad)
            frame[field] = values.where(values >= 0)

        frame = frame.sort_values("date").drop_duplicates(subset="date", keep="last").copy()
        frame[list(NUMERIC_FIELDS)] = frame[list(NUMERIC_FIELDS)].interpolate(
            limit_direction="both")
        if frame[list(NUMERIC_FIELDS)].isna().any().any():
            raise ValueError("cannot clean data: a field has no valid values")
        for field in NUMERIC_FIELDS:
            frame[field] = np.maximum.accumulate(frame[field].to_numpy(dtype=float))
        frame = frame.reset_index(drop=True)
        if frame.empty:
            raise ValueError("no valid rows remain after cleaning")
        self.clean_frame = frame
        return frame

    def process(self) -> dict:
        """Compute daily S, E, I, R series from the cleaned cumulative data.

        Definitions (N = population, C = cumulative confirmed, D = deaths,
        Rc = discharges):
            R      = D + Rc                      (removed)
            active = C - D - Rc                  (currently confirmed)
            E      = min(new cases over the last incubation_days, active)
            I      = active - E                  (infectious, confirmed)
            S      = N - C                       (never confirmed)
        so that S + E + I + R = N on every day.
        """
        frame = self.clean_data()
        n_pop = self.population
        confirmed = frame["cumulative_confirmed"].to_numpy(dtype=float)
        deaths = frame["cumulative_deaths"].to_numpy(dtype=float)
        recovered = frame["cumulative_recovered"].to_numpy(dtype=float)
        if np.any(confirmed > n_pop):
            raise ValueError("cumulative confirmed cases exceed the population")

        removed = deaths + recovered
        active = np.clip(confirmed - removed, 0.0, None)
        daily_new = np.clip(np.diff(confirmed, prepend=confirmed[0]), 0.0, None)
        window = np.array([
            daily_new[max(0, t - self.incubation_days + 1): t + 1].sum()
            for t in range(daily_new.size)
        ])
        exposed = np.minimum(window, active)
        infectious = active - exposed
        susceptible = n_pop - confirmed

        dates = frame["date"].dt.strftime("%Y-%m-%d").to_numpy()
        self.observed = {
            "dates": dates,
            "S": susceptible,
            "E": exposed,
            "I": infectious,
            "R": removed,
            "confirmed": confirmed,
            "active": active,
        }
        self.processed_frame = pd.DataFrame({
            "date": dates, "S": susceptible, "E": exposed, "I": infectious,
            "R": removed, "cumulative_confirmed": confirmed,
        })
        logger.info("processed %d days of data", dates.size)
        return self.observed

    # ------------------------------------------------------------------ output
    def save_processed(self, directories) -> list[Path]:
        """Write s.txt, e.txt, i.txt and r.txt (one value per day) into each directory."""
        if self.observed is None:
            raise ValueError("process() must be called before saving")
        series = {
            "s.txt": ("S", "susceptible"),
            "e.txt": ("E", "exposed"),
            "i.txt": ("I", "infectious"),
            "r.txt": ("R", "removed (deaths + discharges)"),
        }
        dates = self.observed["dates"]
        written: list[Path] = []
        for directory in directories:
            directory = Path(directory)
            directory.mkdir(parents=True, exist_ok=True)
            for file_name, (key, label) in series.items():
                path = directory / file_name
                header = (f"Daily {label} count for Hubei Province, "
                          f"{len(dates)} values from {dates[0]} to {dates[-1]}")
                np.savetxt(path, self.observed[key], fmt="%.6f", header=header)
                written.append(path)
        return written

    def write_column_log(self, path) -> Path:
        """Write the column matching log and the validation results to a text file."""
        lines = [f"Source file: {self.source_path}", "", "Column matching log:"]
        lines += [f"  {line}" for line in self.match_log]
        lines += ["", "Validation results:"]
        for res in self.validation_results:
            status = "PASS" if res.passed else "FAIL"
            lines.append(f"  [{status}] {res.check_type}: {res.message}")
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return path
