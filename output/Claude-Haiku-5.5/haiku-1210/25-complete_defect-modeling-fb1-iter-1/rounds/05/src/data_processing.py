"""Loading, cleaning and preprocessing of the Hubei COVID-19 Excel data."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

LOGGER = logging.getLogger(__name__)

REQUIRED_FIELDS = ("date", "cumulative_confirmed")
NUMERIC_FIELDS = ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")

# Keywords (English and Chinese) used to recognise the key columns of the Excel file.
COLUMN_KEYWORDS = {
    "date": ("date", "日期", "时间"),
    "cumulative_confirmed": ("confirm", "确诊"),
    "cumulative_deaths": ("death", "died", "死亡"),
    "cumulative_recovered": ("discharg", "recover", "cure", "出院", "治愈"),
}
# Columns with these markers are preferred when several columns match a field.
PREFERRED_MARKERS = ("cum", "累计", "total")


def _normalize(name) -> str:
    return str(name).strip().lower()


def map_columns(columns) -> Dict[str, str]:
    """Map standard field names to the actual column names of the table."""
    mapping: Dict[str, str] = {}
    used = set()
    for field, keywords in COLUMN_KEYWORDS.items():
        candidates = [
            col for col in columns
            if col not in used and any(key in _normalize(col) for key in keywords)
        ]
        if not candidates:
            continue
        preferred = [
            col for col in candidates
            if any(marker in _normalize(col) for marker in PREFERRED_MARKERS)
        ]
        chosen = (preferred or candidates)[0]
        mapping[field] = chosen
        used.add(chosen)
    return mapping


class DataProcessor:
    """Reads the epidemic Excel file and derives daily S, E, I, R counts."""

    def __init__(self) -> None:
        self.raw_data: Optional[pd.DataFrame] = None
        self.compartments: Optional[pd.DataFrame] = None
        self.source_path: Optional[Path] = None
        self.column_mapping: Dict[str, str] = {}
        self.issues: List[str] = []

    def load_raw_data(self, path) -> bool:
        """Load the Excel file as ``raw_data``.

        ``raw_data`` is the loaded table with all of its rows and columns in the
        original order. The key fields are added as columns "date",
        "cumulative_confirmed", "cumulative_deaths" and "cumulative_recovered"
        (an original column is replaced by its standardised version). Only
        missing values are filled.

        Returns False (and leaves ``raw_data`` as None) if the file is missing,
        cannot be read, or lacks the required fields.
        """
        self.raw_data = None
        self.compartments = None
        self.issues = []
        try:
            file_path = Path(path)
        except TypeError:
            LOGGER.error("Invalid data path: %r", path)
            return False
        if not file_path.is_file():
            LOGGER.error("Data file not found: %s", file_path)
            return False
        try:
            table = pd.read_excel(file_path, engine="openpyxl")
        except Exception as exc:  # pandas/openpyxl raise many different error types
            LOGGER.error("Cannot read Excel file %s: %s", file_path, exc)
            return False
        extracted = self._extract_key_fields(table)
        if extracted is None:
            return False
        self.raw_data = extracted
        self.source_path = file_path
        return True

    def _extract_key_fields(self, table: pd.DataFrame) -> Optional[pd.DataFrame]:
        """Add standardised key-field columns to the loaded table, keeping every row."""
        if table is None or table.empty:
            LOGGER.error("Excel file contains no data rows")
            return None
        mapping = map_columns(list(table.columns))
        missing = [field for field in REQUIRED_FIELDS if field not in mapping]
        if missing:
            LOGGER.error("Required field(s) not found in the data: %s", ", ".join(missing))
            return None
        self.column_mapping = mapping

        df = table.copy().reset_index(drop=True)
        parsed_dates = pd.to_datetime(table[mapping["date"]], errors="coerce").reset_index(drop=True)
        bad_dates = int(parsed_dates.isna().sum())
        if bad_dates:
            self.issues.append(f"{bad_dates} row(s) with invalid dates")
        df["date"] = parsed_dates

        for field in NUMERIC_FIELDS:
            if field in mapping:
                values = pd.to_numeric(table[mapping[field]], errors="coerce").reset_index(drop=True)
            else:
                LOGGER.warning("Optional field %s not found; assuming zero", field)
                self.issues.append(f"field {field} missing; assumed 0")
                values = pd.Series(0.0, index=df.index)
            numeric_missing = int(values.isna().sum())
            if numeric_missing:
                self.issues.append(f"{numeric_missing} missing {field} value(s) filled")
            df[field] = values.ffill().bfill().fillna(0.0)
        return df

    def compute_compartments(self, population, incubation_days: int = 7) -> pd.DataFrame:
        """Derive daily S, E, I and R counts from the cumulative data.

        Rows are processed in date order. Cumulative counts are made
        non-decreasing (reporting corrections are treated as noise).

        R (removed) = cumulative deaths + cumulative discharges.
        I (active infectious) = cumulative confirmed - R.
        E (exposed, latent proxy) = cases confirmed within the next
        ``incubation_days`` days.
        S = N - E - I - R, clipped at zero (negative values are reported as issues).
        """
        if self.raw_data is None:
            raise RuntimeError("load_raw_data must succeed before computing compartments")
        n_pop = float(population)
        if not np.isfinite(n_pop) or n_pop <= 0:
            raise ValueError("population must be a positive number")
        lag = int(incubation_days)
        if lag < 1:
            raise ValueError("incubation_days must be at least 1")

        df = self.raw_data.dropna(subset=["date"]).sort_values("date").drop_duplicates(
            subset="date", keep="last"
        )
        if len(df) < 3:
            raise ValueError("at least three valid dated rows are required")

        confirmed = np.maximum.accumulate(
            np.maximum(df["cumulative_confirmed"].to_numpy(dtype=float), 0.0)
        )
        deaths = np.maximum.accumulate(
            np.maximum(df["cumulative_deaths"].to_numpy(dtype=float), 0.0)
        )
        recovered = np.maximum.accumulate(
            np.maximum(df["cumulative_recovered"].to_numpy(dtype=float), 0.0)
        )
        removed = deaths + recovered
        n_rows = confirmed.size
        infectious = np.maximum(confirmed - removed, 0.0)
        future_index = np.minimum(np.arange(n_rows) + lag, n_rows - 1)
        exposed = np.maximum(confirmed[future_index] - confirmed, 0.0)
        susceptible = n_pop - exposed - infectious - removed

        negative_s = int((susceptible < 0).sum())
        if negative_s:
            self.issues.append(f"{negative_s} day(s) with negative S clipped to 0")
            susceptible = np.maximum(susceptible, 0.0)

        self.compartments = pd.DataFrame(
            {
                "date": df["date"].to_numpy(),
                "S": susceptible,
                "E": exposed,
                "I": infectious,
                "R": removed,
            }
        )
        return self.compartments

    def get_series(self, name: str) -> np.ndarray:
        """Return one compartment ("S", "E", "I" or "R") as a numpy array."""
        if self.compartments is None:
            raise RuntimeError("compartments have not been computed")
        if name not in ("S", "E", "I", "R"):
            raise KeyError(f"unknown compartment {name!r}")
        return self.compartments[name].to_numpy(dtype=float)

    def save_compartments(self, output_dir) -> Dict[str, Path]:
        """Write s.txt, i.txt, r.txt and e.txt (one value per day) to ``output_dir``."""
        if self.compartments is None:
            raise RuntimeError("compartments have not been computed")
        out_dir = Path(output_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        start = pd.Timestamp(self.compartments["date"].iloc[0]).date()
        end = pd.Timestamp(self.compartments["date"].iloc[-1]).date()
        paths: Dict[str, Path] = {}
        for name, filename in (("S", "s.txt"), ("I", "i.txt"), ("R", "r.txt"), ("E", "e.txt")):
            path = out_dir / filename
            np.savetxt(
                path,
                self.get_series(name),
                fmt="%.4f",
                header=f"Daily {name} count from {start} to {end}, one value per day",
            )
            paths[name] = path
        return paths
