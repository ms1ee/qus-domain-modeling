"""Hubei COVID-19 data loading, field matching, preprocessing and compartment derivation."""

from __future__ import annotations

import logging
import re
import shutil
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Union

import numpy as np
import pandas as pd

from validation import check_dataframe_integrity

logger = logging.getLogger(__name__)

STANDARD_FIELDS = ("date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
REQUIRED_FIELDS = ("date", "cumulative_confirmed")
FIELD_ALIASES: Dict[str, List[str]] = {
    "date": ["date", "日期", "time", "report_date", "datetime"],
    "cumulative_confirmed": [
        "cumulative_confirmed", "cumulative_cases", "confirmed_cumulative",
        "累计确诊", "ljqz", "total_confirmed", "confirmed",
    ],
    "cumulative_deaths": [
        "cumulative_deaths", "total_deaths", "deaths", "death", "累计死亡", "ljsw",
    ],
    "cumulative_recovered": [
        "cumulative_recovered", "discharges", "discharge", "recovered", "cured",
        "累计出院", "ljcy", "total_recovered", "discharged",
    ],
}
EXPECTED_ROWS = 77
EXPECTED_COLUMNS = 10


def normalize_name(name: object) -> str:
    """Normalize a column name for matching: lower case, no spaces, '_', '-' or '.'."""
    text = str(name).strip().lower()
    return re.sub(r"[\s_\-.]+", "", text)


def backup_raw_file(source: Union[str, Path], backup_dir: Union[str, Path]) -> Optional[Path]:
    """Copy the raw data file into a time-stamped backup directory."""
    source = Path(source)
    if not source.exists():
        logger.warning("Cannot back up missing file %s", source)
        return None
    backup_dir = Path(backup_dir)
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    target = backup_dir / f"{source.stem}_{stamp}{source.suffix}"
    shutil.copy2(source, target)
    logger.info("Raw data backed up to %s", target)
    return target


class DataProcessor:
    """Loads and preprocesses epidemic data and derives S, E, I, R series."""

    def __init__(self) -> None:
        self.raw_data: Optional[pd.DataFrame] = None
        self.cleaned_data: Optional[pd.DataFrame] = None
        self.compartments: Optional[pd.DataFrame] = None
        self.column_mapping: Dict[str, str] = {}
        self.match_log: List[str] = []
        self.source_path: Optional[Path] = None
        self.population: float = 58_500_000

    # ------------------------------------------------------------------
    # Loading and field matching
    # ------------------------------------------------------------------
    def match_columns(self, columns: List[object]) -> Dict[str, str]:
        """Map standard field names to source column names.

        Exact (normalized) matches are preferred; substring matches are used as a
        fallback. Every decision is appended to ``self.match_log``.
        """
        self.match_log = []
        available = [str(col) for col in columns]
        normalized = {col: normalize_name(col) for col in available}
        mapping: Dict[str, str] = {}
        used: set = set()
        for field in STANDARD_FIELDS:
            chosen: Optional[str] = None
            reason = ""
            for alias in FIELD_ALIASES[field]:
                target = normalize_name(alias)
                for col in available:
                    if col not in used and normalized[col] == target:
                        chosen, reason = col, f"exact match with alias '{alias}'"
                        break
                if chosen:
                    break
            if chosen is None:
                for alias in FIELD_ALIASES[field]:
                    target = normalize_name(alias)
                    for col in available:
                        if col not in used and len(normalized[col]) >= 3 and target in normalized[col]:
                            chosen, reason = col, f"substring match with alias '{alias}'"
                            break
                    if chosen:
                        break
            if chosen is None:
                message = f"field '{field}' NOT matched to any column"
            else:
                mapping[field] = chosen
                used.add(chosen)
                message = f"field '{field}' <- column '{chosen}' ({reason})"
            self.match_log.append(message)
            logger.info(message)
        return mapping

    def load_raw_data(self, path: Union[str, Path]) -> bool:
        """Load an Excel file into ``raw_data``.

        Returns False (and leaves ``raw_data`` as None) if the file cannot be read
        or the required fields cannot be matched.
        """
        self.raw_data = None
        path = Path(path)
        if not path.exists():
            logger.error("Raw data file not found: %s", path)
            return False
        try:
            frame = pd.read_excel(path, engine="openpyxl")
        except Exception as exc:  # pandas/openpyxl raise several exception types
            logger.error("Failed to read %s: %s", path, exc)
            return False
        if frame.empty:
            logger.error("Raw data file %s contains no rows", path)
            return False
        frame.columns = [str(col).strip() for col in frame.columns]
        mapping = self.match_columns(list(frame.columns))
        missing = [field for field in REQUIRED_FIELDS if field not in mapping]
        if missing:
            logger.error("Required fields missing from %s: %s", path, ", ".join(missing))
            return False
        data = frame.rename(columns={src: std for std, src in mapping.items()})
        key_columns = [field for field in STANDARD_FIELDS if field in mapping]
        other_columns = [col for col in data.columns if col not in key_columns]
        data = data[key_columns + other_columns]
        if data.shape[0] != EXPECTED_ROWS or data.shape[1] != EXPECTED_COLUMNS:
            logger.warning(
                "Data shape %s differs from the expected %dx%d",
                data.shape, EXPECTED_ROWS, EXPECTED_COLUMNS,
            )
        for issue in check_dataframe_integrity(data, key_columns):
            logger.warning("Data integrity: %s", issue)
        self.column_mapping = mapping
        self.source_path = path
        self.raw_data = data
        return True

    # ------------------------------------------------------------------
    # Preprocessing
    # ------------------------------------------------------------------
    def clean_data(self) -> pd.DataFrame:
        """Standardize types, drop invalid rows, fill gaps and enforce monotone totals."""
        if self.raw_data is None:
            raise RuntimeError("no raw data loaded; call load_raw_data() first")
        df = self.raw_data.copy()
        df["date"] = pd.to_datetime(df["date"], errors="coerce")
        invalid_dates = int(df["date"].isna().sum())
        if invalid_dates:
            logger.warning("Dropping %d row(s) with invalid dates", invalid_dates)
        df = df.dropna(subset=["date"])
        for field in STANDARD_FIELDS[1:]:
            if field not in df.columns:
                logger.warning("Field '%s' unavailable; assuming zero", field)
                df[field] = 0.0
                continue
            values = pd.to_numeric(df[field], errors="coerce")
            values = values.where(values >= 0)
            df[field] = values.interpolate(limit_direction="both").fillna(0.0)
        df = (
            df.drop_duplicates(subset="date", keep="last")
            .sort_values("date")
            .reset_index(drop=True)
        )
        for field in STANDARD_FIELDS[1:]:
            df[field] = np.round(df[field].to_numpy(dtype=float))
            df[field] = np.maximum.accumulate(df[field].to_numpy(dtype=float))
        self.cleaned_data = df
        return df

    def compute_compartments(
        self, population: Optional[float] = None, incubation_days: int = 5
    ) -> pd.DataFrame:
        """Derive daily S, E, I, R series.

        I = cumulative confirmed - deaths - recovered (active cases)
        R = deaths + recovered (removed)
        E = sum of new confirmed cases over the next ``incubation_days`` days
        S = N - cumulative confirmed - E
        """
        if self.cleaned_data is None:
            self.clean_data()
        if population is not None:
            self.population = float(population)
        if self.population <= 0:
            raise ValueError("population must be positive")
        df = self.cleaned_data
        confirmed = df["cumulative_confirmed"].to_numpy(dtype=float)
        deaths = df["cumulative_deaths"].to_numpy(dtype=float)
        recovered = df["cumulative_recovered"].to_numpy(dtype=float)
        new_cases = np.diff(confirmed, prepend=0.0)
        n = len(confirmed)
        exposed = np.zeros(n)
        for t in range(n):
            exposed[t] = new_cases[t + 1:t + 1 + int(incubation_days)].sum()
        infectious = np.clip(confirmed - deaths - recovered, 0.0, None)
        removed = deaths + recovered
        susceptible = np.clip(self.population - confirmed - exposed, 0.0, None)
        self.compartments = pd.DataFrame({
            "date": df["date"].to_numpy(),
            "S": susceptible,
            "E": exposed,
            "I": infectious,
            "R": removed,
            "new_confirmed": new_cases,
            "cumulative_confirmed": confirmed,
        })
        return self.compartments

    def write_compartment_files(self, output_dir: Union[str, Path]) -> Dict[str, Path]:
        """Write s.txt, i.txt, r.txt and e.txt (one 'date value' pair per line)."""
        if self.compartments is None:
            raise RuntimeError("compartments not computed")
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        paths: Dict[str, Path] = {}
        dates = pd.to_datetime(self.compartments["date"])
        for key, file_name in (("S", "s.txt"), ("I", "i.txt"), ("R", "r.txt"), ("E", "e.txt")):
            path = out / file_name
            with path.open("w", encoding="utf-8") as handle:
                handle.write("date\tvalue\n")
                for date, value in zip(dates, self.compartments[key].to_numpy(dtype=float)):
                    handle.write(f"{date:%Y-%m-%d}\t{value:.4f}\n")
            paths[key] = path
        return paths

    def get_observed_series(self) -> Dict[str, np.ndarray]:
        """Return observed series used for fitting and evaluation.

        Keys: days, C (cumulative confirmed), I (active), R (removed), E, S, dates.
        """
        if self.compartments is None:
            self.compute_compartments()
        comp = self.compartments
        return {
            "days": np.arange(len(comp), dtype=float),
            "C": comp["cumulative_confirmed"].to_numpy(dtype=float),
            "I": comp["I"].to_numpy(dtype=float),
            "R": comp["R"].to_numpy(dtype=float),
            "E": comp["E"].to_numpy(dtype=float),
            "S": comp["S"].to_numpy(dtype=float),
            "dates": pd.to_datetime(comp["date"]).dt.strftime("%Y-%m-%d").to_numpy(),
        }

    def run_pipeline(
        self,
        path: Union[str, Path],
        output_dir: Union[str, Path],
        population: float,
        incubation_days: int = 5,
    ) -> bool:
        """Load, clean, derive compartments and write standardized files."""
        if not self.load_raw_data(path):
            return False
        self.clean_data()
        self.compute_compartments(population, incubation_days)
        self.write_compartment_files(output_dir)
        return True
