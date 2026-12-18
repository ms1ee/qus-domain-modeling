"""Loading, quality checks and preprocessing of Hubei COVID-19 data."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Dict, Optional, Union

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

NUMERIC_FIELDS = ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
REQUIRED_FIELDS = ("date",) + NUMERIC_FIELDS

FIELD_KEYWORDS: Dict[str, tuple] = {
    "date": ("date", "日期", "时间"),
    "cumulative_confirmed": ("confirm", "确诊"),
    "cumulative_deaths": ("death", "died", "死亡"),
    "cumulative_recovered": ("recover", "discharg", "cure", "出院", "治愈"),
}
CUMULATIVE_HINTS = ("cumul", "累计", "累积", "accumul", "total")
DAILY_HINTS = ("new", "daily", "新增", "每日", "当日")

PathLike = Union[str, Path]


class DataProcessor:
    """Load raw Excel data, standardise key fields and derive S, E, I, R series."""

    def __init__(self) -> None:
        self.raw_data: Optional[pd.DataFrame] = None
        self.source_path: Optional[str] = None
        self.column_mapping: Dict[str, str] = {}
        self.quality_report: Dict[str, object] = {}

    def load_raw_data(self, path: PathLike) -> bool:
        """Load the Excel file as a table.

        All rows and columns of the file are kept (in file order). The key fields are
        renamed to the standard names 'date', 'cumulative_confirmed',
        'cumulative_deaths' and 'cumulative_recovered'. Returns False (with raw_data
        left as None) if the file cannot be loaded or the key fields cannot be found.
        """
        self.raw_data = None
        self.source_path = str(path)
        try:
            frame = pd.read_excel(path, engine="openpyxl")
        except Exception as exc:  # pandas raises several exception types for I/O problems
            logger.error("Cannot load raw data from %s: %s", path, exc)
            return False
        if frame is None or frame.empty:
            logger.error("Raw data file %s is empty", path)
            return False
        mapping = self._map_columns(frame)
        missing = [field for field in REQUIRED_FIELDS if field not in mapping]
        if missing:
            logger.error("Required fields not found in %s: %s", path, missing)
            return False
        self.column_mapping = mapping
        try:
            standardized = self._standardize(frame, mapping)
        except (KeyError, ValueError, TypeError) as exc:
            logger.error("Could not standardise raw data: %s", exc)
            return False
        if standardized.empty:
            logger.error("No rows found in %s", path)
            return False
        self.raw_data = standardized
        return True

    def _map_columns(self, frame: pd.DataFrame) -> Dict[str, str]:
        """Identify the source column for each key field using keyword matching."""
        mapping: Dict[str, str] = {}
        used = set()
        for field, keywords in FIELD_KEYWORDS.items():
            candidates = []
            for column in frame.columns:
                if column in used:
                    continue
                name = str(column).lower()
                if any(keyword in name for keyword in keywords):
                    candidates.append(column)
            if field != "date" and candidates:
                cumulative = [c for c in candidates if any(h in str(c).lower() for h in CUMULATIVE_HINTS)]
                non_daily = [c for c in candidates if not any(h in str(c).lower() for h in DAILY_HINTS)]
                candidates = cumulative or non_daily
            if candidates:
                mapping[field] = candidates[0]
                used.add(candidates[0])
        return mapping

    def _standardize(self, frame: pd.DataFrame, mapping: Dict[str, str]) -> pd.DataFrame:
        """Rename key fields, convert types and record data quality statistics.

        Rows and the other columns are kept. Invalid entries become NaT/NaN and are
        handled during preprocessing.
        """
        rename = {original: field for field, original in mapping.items()}
        data = frame.copy().rename(columns=rename)
        data = data.loc[:, ~data.columns.duplicated(keep="first")]
        data["date"] = pd.to_datetime(data["date"], errors="coerce")
        for field in NUMERIC_FIELDS:
            data[field] = pd.to_numeric(data[field], errors="coerce")

        missing_values = {field: int(data[field].isna().sum()) for field in NUMERIC_FIELDS}
        negative_values = {field: int((data[field] < 0).sum()) for field in NUMERIC_FIELDS}
        non_monotone = {}
        for field in NUMERIC_FIELDS:
            values = data[field].to_numpy(dtype=float)
            valid = values[~np.isnan(values)]
            non_monotone[field] = int(np.sum(np.diff(valid) < 0)) if valid.size > 1 else 0
        self.quality_report = {
            "rows_read": len(data),
            "columns": len(data.columns),
            "invalid_dates": int(data["date"].isna().sum()),
            "missing_values": missing_values,
            "negative_values": negative_values,
            "non_monotone_steps": non_monotone,
        }
        for field, count in non_monotone.items():
            if count:
                logger.warning("%s decreases on %d day(s).", field, count)
        return data.reset_index(drop=True)

    def _clean_series(self) -> pd.DataFrame:
        """Return a sorted, de-duplicated, gap-filled copy of the raw data."""
        if self.raw_data is None:
            raise ValueError("no raw data loaded")
        data = self.raw_data.dropna(subset=["date"]).sort_values("date")
        data = data.drop_duplicates(subset="date", keep="last").reset_index(drop=True)
        if data.empty:
            raise ValueError("no valid dated rows in the raw data")
        for field in NUMERIC_FIELDS:
            data[field] = (
                data[field]
                .interpolate(limit_direction="both")
                .fillna(0.0)
                .clip(lower=0.0)
                .astype(float)
            )
        return data

    def compute_compartments(self, population: float, latent_window_days: int = 7) -> pd.DataFrame:
        """Derive daily S, E, I, R series.

        R = cumulative deaths + cumulative recovered.
        I = cumulative confirmed - R (active infectious cases).
        E = new confirmed cases in the following latent_window_days (cases still in the
            incubation stage that are expected to be confirmed soon).
        S = population - E - I - R (non-negative).
        """
        data = self._clean_series()
        n_pop = float(population)
        if not np.isfinite(n_pop) or n_pop <= 0:
            raise ValueError("population must be a positive number")
        window = int(latent_window_days)
        if window < 1:
            raise ValueError("latent_window_days must be >= 1")

        confirmed = np.maximum.accumulate(data["cumulative_confirmed"].to_numpy(dtype=float))
        deaths = np.maximum.accumulate(data["cumulative_deaths"].to_numpy(dtype=float))
        recovered = np.maximum.accumulate(data["cumulative_recovered"].to_numpy(dtype=float))
        removed = deaths + recovered
        if np.any(confirmed > n_pop):
            raise ValueError("cumulative confirmed cases exceed the population")
        infectious = np.clip(confirmed - removed, 0.0, None)
        new_cases = np.diff(confirmed, prepend=confirmed[0])
        n_days = confirmed.size
        exposed = np.zeros(n_days)
        for t in range(n_days):
            exposed[t] = new_cases[t + 1: t + 1 + window].sum()
        exposed = np.minimum(exposed, np.clip(n_pop - infectious - removed, 0.0, None))
        susceptible = np.clip(n_pop - exposed - infectious - removed, 0.0, None)

        return pd.DataFrame(
            {
                "date": data["date"].to_numpy(),
                "day": np.arange(n_days),
                "S": susceptible,
                "E": exposed,
                "I": infectious,
                "R": removed,
            }
        )

    def save_processed(self, compartments: pd.DataFrame, directory: PathLike) -> Dict[str, str]:
        """Write s.txt, i.txt, r.txt and e.txt (one value per line) into directory."""
        out_dir = Path(directory)
        out_dir.mkdir(parents=True, exist_ok=True)
        start = str(compartments["date"].iloc[0])[:10]
        end = str(compartments["date"].iloc[-1])[:10]
        paths: Dict[str, str] = {}
        for key, file_name in (("S", "s.txt"), ("I", "i.txt"), ("R", "r.txt"), ("E", "e.txt")):
            path = out_dir / file_name
            np.savetxt(
                path,
                compartments[key].to_numpy(dtype=float),
                fmt="%.6f",
                header=f"Daily {key} values, one per line, from {start} to {end}",
                comments="# ",
            )
            paths[key] = str(path)
        return paths
