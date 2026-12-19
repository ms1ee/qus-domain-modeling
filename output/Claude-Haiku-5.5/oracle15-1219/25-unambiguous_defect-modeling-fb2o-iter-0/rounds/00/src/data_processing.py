"""Loading, column matching, cleaning and preprocessing of epidemic data."""

from __future__ import annotations

import logging
import os
import re
from typing import Dict, Iterable, List, Optional, Tuple

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

HUBEI_POPULATION = 58500000
DEFAULT_LATENT_DAYS = 5

REQUIRED_FIELDS = ("date", "cumulative_confirmed")
NUMERIC_FIELDS = ("cumulative_confirmed", "cumulative_deaths",
                  "cumulative_recovered")

# Candidate column names (normalised before matching).
FIELD_ALIASES: Dict[str, List[str]] = {
    "date": ["date", "日期", "report_date", "time", "datetime"],
    "cumulative_confirmed": [
        "cumulative_confirmed", "cumulative confirmed", "total_confirmed",
        "confirmed_cumulative", "累计确诊", "确诊病例", "confirmed"],
    "cumulative_deaths": [
        "cumulative_deaths", "total_deaths", "deaths", "累计死亡", "死亡"],
    "cumulative_recovered": [
        "cumulative_recovered", "total_recovered", "recovered", "discharges",
        "discharge", "累计出院", "出院", "累计治愈", "治愈"],
}

# Column names containing these words are daily increments, never cumulative.
EXCLUDED_WORDS = ("new", "daily", "increase", "新增", "每日", "当日")

PROCESSED_FILES = {"S": "s.txt", "I": "i.txt", "R": "r.txt", "E": "e.txt"}


def normalise_name(name) -> str:
    """Lower-case a column name and replace whitespace/hyphens/dots."""
    return re.sub(r"[\s\-\.]+", "_", str(name).strip().lower())


class DataProcessor:
    """Loads the Hubei COVID-19 Excel table and derives S, E, I, R series.

    Derived definitions (per day):
        R = cumulative deaths + cumulative recovered (discharges)
        I = cumulative confirmed - R (active cases, floored at 0)
        E = confirmed cases in the next ``latent_days`` days (floored at 0)
        S = population - E - I - R (floored at 0)
    """

    def __init__(self) -> None:
        self.raw_data: Optional[pd.DataFrame] = None
        self.processed: Optional[pd.DataFrame] = None
        self.column_mapping: Dict[str, str] = {}
        self.match_log: List[str] = []

    def _log(self, message: str, level: int = logging.INFO) -> None:
        """Log a message and keep it in ``match_log``."""
        self.match_log.append(message)
        logger.log(level, message)

    def match_columns(self, columns: Iterable) -> Dict[str, str]:
        """Map standard field names to the actual column names.

        Exact (normalised) matches are preferred; otherwise a substring match
        is used, ignoring columns that describe daily increments.

        Returns:
            dict from standard field name to the original column name.
        """
        normalised: Dict[str, object] = {}
        for column in columns:
            normalised.setdefault(normalise_name(column), column)

        mapping: Dict[str, str] = {}
        for field, aliases in FIELD_ALIASES.items():
            match: Optional[Tuple[object, str]] = None
            for alias in aliases:
                key = normalise_name(alias)
                if key in normalised:
                    match = (normalised[key], "exact match")
                    break
            if match is None:
                match = self._partial_match(aliases, normalised)
            if match is None:
                self._log(f"no column matched field '{field}'",
                          logging.WARNING)
            else:
                mapping[field] = str(match[0])
                self._log(f"field '{field}' <- column '{match[0]}' "
                          f"({match[1]})")
        return mapping

    @staticmethod
    def _partial_match(aliases: List[str],
                       normalised: Dict[str, object]
                       ) -> Optional[Tuple[object, str]]:
        """Substring match of aliases against normalised column names."""
        for alias in aliases:
            key = normalise_name(alias)
            if len(key) < 2:
                continue
            for norm, original in normalised.items():
                if key in norm and not any(w in norm
                                           for w in EXCLUDED_WORDS):
                    return original, f"partial match on '{alias}'"
        return None

    def load_raw_data(self, path) -> bool:
        """Load the Excel file and standardise its key fields.

        Args:
            path: path to the .xlsx file.

        Returns:
            True on success. False if the file is missing, unreadable or lacks
            required fields; in that case ``raw_data`` stays None.
        """
        self.raw_data = None
        self.match_log = []
        if not path or not os.path.isfile(str(path)):
            self._log(f"data file not found: {path}", logging.ERROR)
            return False
        try:
            frame = pd.read_excel(path, engine="openpyxl")
        except Exception as exc:  # pylint: disable=broad-except
            self._log(f"cannot read Excel file {path}: {exc}", logging.ERROR)
            return False
        if frame.empty:
            self._log("the Excel table is empty", logging.ERROR)
            return False

        self.column_mapping = self.match_columns(frame.columns)
        missing = [f for f in REQUIRED_FIELDS
                   if f not in self.column_mapping]
        if missing:
            self._log(f"required fields missing: {missing}", logging.ERROR)
            return False
        try:
            cleaned = self._standardise(frame)
        except Exception as exc:  # pylint: disable=broad-except
            self._log(f"cannot standardise data: {exc}", logging.ERROR)
            return False
        if cleaned.empty:
            self._log("no valid rows after cleaning", logging.ERROR)
            return False
        self.raw_data = cleaned
        self._log(f"loaded {len(cleaned)} rows x {cleaned.shape[1]} columns")
        return True

    def _standardise(self, frame: pd.DataFrame) -> pd.DataFrame:
        """Build the standard table and repair abnormal values."""
        mapping = self.column_mapping
        out = pd.DataFrame(index=frame.index)
        out["date"] = pd.to_datetime(frame[mapping["date"]], errors="coerce")
        for field in NUMERIC_FIELDS:
            if field in mapping:
                values = pd.to_numeric(frame[mapping[field]], errors="coerce")
            else:
                self._log(f"field '{field}' missing; filled with zeros",
                          logging.WARNING)
                values = pd.Series(0.0, index=frame.index)
            out[field] = values.astype(float)

        bad_dates = int(out["date"].isna().sum())
        if bad_dates:
            self._log(f"dropping {bad_dates} rows with invalid dates",
                      logging.WARNING)
        out = out.dropna(subset=["date"])
        out = (out.sort_values("date")
               .drop_duplicates("date", keep="last")
               .reset_index(drop=True))

        for field in NUMERIC_FIELDS:
            n_missing = int(out[field].isna().sum())
            if n_missing:
                self._log(f"{n_missing} missing values in '{field}' filled "
                          "forward", logging.WARNING)
                out[field] = out[field].ffill().fillna(0.0)
            n_negative = int((out[field] < 0).sum())
            if n_negative:
                self._log(f"{n_negative} negative values in '{field}' "
                          "clipped to 0", logging.WARNING)
                out[field] = out[field].clip(lower=0.0)
            n_decrease = int((out[field].diff() < 0).sum())
            if n_decrease:
                self._log(f"{n_decrease} decreases in cumulative '{field}' "
                          "corrected with a running maximum", logging.WARNING)
                out[field] = out[field].cummax()
        return out

    def preprocess(self, population: float = HUBEI_POPULATION,
                   latent_days: int = DEFAULT_LATENT_DAYS) -> pd.DataFrame:
        """Compute the daily S, E, I, R series.

        Args:
            population: total population N.
            latent_days: look-ahead window (days) used for the E series.

        Returns:
            DataFrame with columns date, S, E, I, R.
        """
        if self.raw_data is None:
            raise ValueError("no raw data loaded; call load_raw_data first")
        population = float(population)
        if not population > 0:
            raise ValueError(f"population must be positive, got {population}")
        latent_days = int(latent_days)
        if latent_days < 0:
            raise ValueError("latent_days must be non-negative")

        df = self.raw_data
        confirmed = df["cumulative_confirmed"].to_numpy(dtype=float)
        removed = (df["cumulative_deaths"]
                   + df["cumulative_recovered"]).to_numpy(dtype=float)
        n = confirmed.size
        future = np.minimum(np.arange(n) + latent_days, n - 1)

        exposed = np.clip(confirmed[future] - confirmed, 0.0, None)
        infectious = np.clip(confirmed - removed, 0.0, None)
        recovered = removed
        susceptible = population - exposed - infectious - recovered
        n_negative = int((susceptible < 0).sum())
        if n_negative:
            self._log(f"{n_negative} days with S < 0 clipped to 0",
                      logging.WARNING)
            susceptible = np.clip(susceptible, 0.0, None)

        self.processed = pd.DataFrame({
            "date": df["date"].to_numpy(),
            "S": susceptible,
            "E": exposed,
            "I": infectious,
            "R": recovered,
        })
        return self.processed

    def get_series(self) -> Dict[str, np.ndarray]:
        """Return the processed S, E, I, R arrays keyed by name."""
        if self.processed is None:
            raise ValueError("no processed data; call preprocess first")
        return {key: self.processed[key].to_numpy(dtype=float)
                for key in ("S", "E", "I", "R")}

    def save_processed(self, output_dir: str) -> List[str]:
        """Write s.txt, i.txt, r.txt and e.txt (one value per line).

        Returns:
            list of written file paths.
        """
        if self.processed is None:
            raise ValueError("no processed data; call preprocess first")
        os.makedirs(output_dir, exist_ok=True)
        paths = []
        for column, filename in PROCESSED_FILES.items():
            path = os.path.join(output_dir, filename)
            values = self.processed[column].to_numpy(dtype=float)
            np.savetxt(path, values, fmt="%.6f",
                       header=f"Daily {column} values, {values.size} lines")
            paths.append(path)
            logger.info("wrote %s", path)
        return paths
