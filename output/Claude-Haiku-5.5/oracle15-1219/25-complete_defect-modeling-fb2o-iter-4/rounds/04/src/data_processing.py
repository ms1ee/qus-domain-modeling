"""Loading, cleaning and compartment derivation for Hubei COVID-19 data.

The Excel table is standardised to four key fields:
``date``, ``cumulative_confirmed``, ``cumulative_deaths`` and ``cumulative_recovered``.
Daily compartments are then derived:
    I(t) = confirmed(t) - deaths(t) - recovered(t)      (active infectious cases)
    R(t) = deaths(t) + recovered(t)                     (removed)
    E(t) = confirmed(t + L) - confirmed(t)              (cases confirmed within the
                                                         incubation window L days)
    S(t) = N - E(t) - I(t) - R(t)                       (susceptible)
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Dict, Optional, Sequence, Union

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

PathLike = Union[str, Path]


class DataProcessor:
    """Loads raw epidemic data and produces daily compartment series."""

    REQUIRED_FIELDS = (
        "date",
        "cumulative_confirmed",
        "cumulative_deaths",
        "cumulative_recovered",
    )

    _KEYWORDS = {
        "date": ("date", "日期"),
        "cumulative_confirmed": ("confirm", "确诊"),
        "cumulative_deaths": ("death", "died", "死亡"),
        "cumulative_recovered": ("discharg", "recover", "cure", "出院", "治愈"),
    }
    _CUMULATIVE_HINTS = ("cumulative", "cum", "累计", "累积", "total")
    _EXCLUDE_HINTS = ("new", "新增", "current", "现存", "现有", "remaining", "daily", "每日")

    def __init__(self) -> None:
        self.raw_data: Optional[pd.DataFrame] = None
        self.source_path: Optional[Path] = None
        self.compartments: Optional[pd.DataFrame] = None

    # ------------------------------------------------------------------
    # Loading and standardisation
    # ------------------------------------------------------------------
    def load_raw_data(self, path: PathLike) -> bool:
        """Load the Excel file and standardise the key fields.

        Returns:
            True on success; False (with ``raw_data`` set to None) on failure.
        """
        self.raw_data = None
        file_path = Path(path)
        try:
            frame = pd.read_excel(file_path, engine="openpyxl")
        except Exception as exc:  # any read/parse problem means the data is unusable
            logger.error("cannot load raw data from %s: %s", file_path, exc)
            return False
        if frame is None or frame.empty:
            logger.error("raw data file %s contains no rows", file_path)
            return False
        logger.info("loaded %d rows x %d columns from %s", frame.shape[0], frame.shape[1], file_path)

        standardised = self._standardise(frame)
        if standardised is None:
            return False
        cleaned = self.clean_data(standardised)
        if cleaned is None or cleaned.empty:
            logger.error("no valid records remain after cleaning %s", file_path)
            return False
        self.raw_data = cleaned
        self.source_path = file_path
        return True

    def _find_column(self, columns: Sequence, field: str) -> Optional[str]:
        """Locate the column that corresponds to a key field by keyword matching."""
        keywords = self._KEYWORDS[field]
        names = [str(c) for c in columns]
        candidates = [c for c in names if any(k in c.lower() for k in keywords)]
        if field != "date":
            filtered = [c for c in candidates if not any(h in c.lower() for h in self._EXCLUDE_HINTS)]
            if filtered:
                candidates = filtered
            cumulative = [c for c in candidates if any(h in c.lower() for h in self._CUMULATIVE_HINTS)]
            if cumulative:
                candidates = cumulative
        return candidates[0] if candidates else None

    def _standardise(self, frame: pd.DataFrame) -> Optional[pd.DataFrame]:
        """Select and rename the key fields."""
        mapping: Dict[str, str] = {}
        for field in self.REQUIRED_FIELDS:
            column = self._find_column(list(frame.columns), field)
            if column is None:
                logger.error("required field '%s' not found in columns %s", field, list(frame.columns))
                return None
            mapping[field] = column
        return pd.DataFrame({field: frame[column].to_numpy() for field, column in mapping.items()})

    def clean_data(self, frame: pd.DataFrame) -> Optional[pd.DataFrame]:
        """Handle abnormal data: parse dates, fill gaps, remove negatives, enforce monotonicity."""
        if frame is None or frame.empty:
            return None
        df = frame.copy()
        df["date"] = pd.to_datetime(df["date"], errors="coerce")
        bad_dates = int(df["date"].isna().sum())
        if bad_dates:
            logger.warning("dropping %d rows with invalid dates", bad_dates)
        df = df.dropna(subset=["date"]).sort_values("date").drop_duplicates(subset="date")
        df = df.reset_index(drop=True)
        if df.empty:
            return None
        for column in self.REQUIRED_FIELDS[1:]:
            values = pd.to_numeric(df[column], errors="coerce")
            missing = int(values.isna().sum())
            if missing:
                logger.warning("column %s has %d missing values; interpolating", column, missing)
            values = values.interpolate(limit_direction="both").fillna(0.0)
            values = values.clip(lower=0.0)
            df[column] = values.cummax()  # cumulative counts never decrease
        return df.reset_index(drop=True)

    # ------------------------------------------------------------------
    # Compartment derivation
    # ------------------------------------------------------------------
    def compute_compartments(self, population: float, incubation_days: int = 5) -> pd.DataFrame:
        """Derive daily S, E, I and R values from the cumulative data.

        Args:
            population: Total population N.
            incubation_days: Window L (days) used to estimate exposed individuals.

        Returns:
            DataFrame with columns ``date``, ``day``, ``S``, ``E``, ``I``, ``R``.
        """
        if self.raw_data is None:
            raise RuntimeError("no data loaded; call load_raw_data first")
        if population <= 0:
            raise ValueError("population must be positive")
        if incubation_days < 1:
            raise ValueError("incubation_days must be at least 1")

        raw = self.raw_data
        confirmed = raw["cumulative_confirmed"].to_numpy(dtype=float)
        deaths = raw["cumulative_deaths"].to_numpy(dtype=float)
        recovered = raw["cumulative_recovered"].to_numpy(dtype=float)
        n = len(confirmed)

        infectious = np.clip(confirmed - deaths - recovered, 0.0, None)
        removed = deaths + recovered
        exposed = np.zeros(n)
        for t in range(n):
            j = min(t + int(incubation_days), n - 1)
            exposed[t] = max(confirmed[j] - confirmed[t], 0.0)
        susceptible = np.clip(population - exposed - infectious - removed, 0.0, None)

        self.compartments = pd.DataFrame(
            {
                "date": raw["date"].to_numpy(),
                "day": np.arange(n),
                "S": susceptible,
                "E": exposed,
                "I": infectious,
                "R": removed,
            }
        )
        return self.compartments

    def save_processed(self, out_dir: PathLike) -> Dict[str, Path]:
        """Write s.txt, i.txt, r.txt and e.txt (one daily value per line)."""
        if self.compartments is None:
            raise RuntimeError("compartments not computed; call compute_compartments first")
        directory = Path(out_dir)
        directory.mkdir(parents=True, exist_ok=True)
        written: Dict[str, Path] = {}
        for column, file_name in (("S", "s.txt"), ("I", "i.txt"), ("R", "r.txt"), ("E", "e.txt")):
            path = directory / file_name
            try:
                with path.open("w", encoding="utf-8") as handle:
                    for value in self.compartments[column].to_numpy(dtype=float):
                        handle.write(f"{value:.6f}\n")
            except OSError as exc:
                raise OSError(f"cannot write processed file {path}: {exc}") from exc
            written[column] = path
        return written
