"""Data loading, validation, cleaning and compartment computation.

Raw Hubei Province COVID-19 records are read from Excel (or CSV). The key
fields are located by keyword matching on the column names (Chinese or
English) and exposed as the standard columns ``date``,
``cumulative_confirmed``, ``cumulative_deaths`` and ``cumulative_recovered``.
Daily S, E, I and R compartments are then derived for the estimation modules.
"""

import logging
import os

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

KEY_FIELDS = ("date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
COUNT_FIELDS = KEY_FIELDS[1:]
COMPARTMENTS = ("S", "E", "I", "R")

_FIELD_KEYWORDS = {
    "date": ("date", "日期", "时间"),
    "cumulative_confirmed": ("confirm", "确诊"),
    "cumulative_deaths": ("death", "died", "死亡"),
    "cumulative_recovered": ("recover", "discharg", "cure", "出院", "治愈"),
}
_EXCLUDED_WORDS = ("新增", "new", "daily", "每日", "当日")
_CUMULATIVE_WORDS = ("cumul", "累计", "累积", "total")


def _match_column(columns, keywords, prefer_cumulative):
    """Return the column whose name contains one of ``keywords`` (or None)."""
    candidates = []
    for column in columns:
        text = str(column).lower()
        if not any(keyword in text for keyword in keywords):
            continue
        if any(word in text for word in _EXCLUDED_WORDS):
            continue
        candidates.append(column)
    if not candidates:
        return None
    if prefer_cumulative:
        for column in candidates:
            if any(word in str(column).lower() for word in _CUMULATIVE_WORDS):
                return column
    return candidates[0]


class DataProcessor:
    """Load, check, clean and transform the epidemic records."""

    def __init__(self):
        """Create an empty processor."""
        self.raw_data = None
        self.cleaned_data = None
        self.compartments = None
        self.issues = []

    def load_raw_data(self, path):
        """Load an Excel or CSV file and standardise the key columns.

        Args:
            path: file path (str or os.PathLike).

        Returns:
            True on success. False (with ``raw_data`` left as None) if the file
            cannot be found, read, or does not contain the required fields.
        """
        self.raw_data = None
        if path is None:
            logger.error("no data path given")
            return False
        file_path = os.fspath(path)
        if not os.path.isfile(file_path):
            logger.error("data file not found: %s", file_path)
            return False
        extension = os.path.splitext(file_path)[1].lower()
        try:
            if extension in (".xlsx", ".xlsm"):
                frame = pd.read_excel(file_path, engine="openpyxl")
            elif extension == ".csv":
                frame = pd.read_csv(file_path)
            else:
                logger.error("unsupported data format: %s", extension)
                return False
        except Exception as exc:  # pragma: no cover - depends on file content
            logger.error("cannot read %s: %s", file_path, exc)
            return False
        table = self._standardise(frame)
        if table is None:
            return False
        self.raw_data = table
        return True

    def _standardise(self, frame):
        """Rename key columns to standard names and coerce their types."""
        if frame is None or frame.empty:
            logger.error("data file contains no rows")
            return None
        frame = frame.copy()
        frame.columns = [str(column).strip() for column in frame.columns]
        rename = {}
        for field in KEY_FIELDS:
            available = [c for c in frame.columns if c not in rename]
            column = _match_column(available, _FIELD_KEYWORDS[field], field != "date")
            if column is None:
                logger.error("required field '%s' not found in columns %s",
                             field, list(frame.columns))
                return None
            rename[column] = field
        frame = frame.rename(columns=rename).dropna(how="all").reset_index(drop=True)
        frame["date"] = pd.to_datetime(frame["date"], errors="coerce")
        for field in COUNT_FIELDS:
            frame[field] = pd.to_numeric(frame[field], errors="coerce")
        return frame

    def validate_data(self, expected_rows=None):
        """Run integrity checks on the loaded table.

        Args:
            expected_rows: optional expected number of records.

        Returns:
            list of human-readable issue strings (empty if the data are clean).

        Raises:
            ValueError: if no raw data have been loaded.
        """
        if self.raw_data is None:
            raise ValueError("no raw data loaded")
        frame = self.raw_data
        issues = []
        missing = [field for field in KEY_FIELDS if field not in frame.columns]
        if missing:
            issues.append(f"missing fields: {missing}")
            self.issues = issues
            return list(issues)
        if frame.empty:
            issues.append("table has no rows")
        if expected_rows is not None and len(frame) != int(expected_rows):
            issues.append(f"row count {len(frame)} differs from expected {expected_rows}")
        bad_dates = int(frame["date"].isna().sum())
        if bad_dates:
            issues.append(f"{bad_dates} unparsable dates")
        if frame["date"].duplicated().any():
            issues.append("duplicate dates found")
        for field in COUNT_FIELDS:
            values = frame[field]
            n_missing = int(values.isna().sum())
            if n_missing:
                issues.append(f"{field}: {n_missing} missing values")
            n_negative = int((values < 0).sum())
            if n_negative:
                issues.append(f"{field}: {n_negative} negative values")
            n_decrease = int((values.diff() < 0).sum())
            if n_decrease:
                issues.append(f"{field}: {n_decrease} decreases in a cumulative series")
        inconsistent = int(
            (frame["cumulative_deaths"] + frame["cumulative_recovered"]
             > frame["cumulative_confirmed"]).sum()
        )
        if inconsistent:
            issues.append(f"{inconsistent} days with deaths + recoveries > confirmed")
        self.issues = issues
        return list(issues)

    def clean_data(self):
        """Handle abnormal values: sort by date, interpolate gaps, clip negatives,
        and enforce non-decreasing cumulative counts.

        Returns:
            cleaned pandas DataFrame (copy).

        Raises:
            ValueError: if no raw data are loaded or a field has no valid values.
        """
        if self.raw_data is None:
            raise ValueError("no raw data loaded")
        frame = self.raw_data.copy()
        frame = frame.dropna(subset=["date"]).sort_values("date", kind="stable")
        frame = frame.reset_index(drop=True)
        if frame.empty:
            raise ValueError("no valid dated records")
        for field in COUNT_FIELDS:
            values = frame[field].astype(float).interpolate(limit_direction="both")
            values = values.ffill().bfill()
            if values.isna().all():
                raise ValueError(f"field '{field}' has no valid values")
            values = values.clip(lower=0.0)
            frame[field] = np.maximum.accumulate(values.to_numpy(dtype=float))
        self.cleaned_data = frame
        return frame.copy()

    def compute_compartments(self, population, latent_days=5):
        """Compute daily S, E, I and R values.

        Definitions:
            I(t) = C(t) - D(t) - Rc(t)        active infectious (confirmed, not removed)
            R(t) = D(t) + Rc(t)               removed (deaths + recoveries)
            E(t) = C(t + L) - C(t)            infected awaiting confirmation (L = latent_days)
            S(t) = N - E(t) - I(t) - R(t)     susceptible

        Args:
            population: total population N (> 0).
            latent_days: lag L in days (>= 0).

        Returns:
            pandas DataFrame with columns date, S, E, I, R.
        """
        if population <= 0:
            raise ValueError("population must be positive")
        if latent_days < 0:
            raise ValueError("latent_days must be non-negative")
        frame = self.cleaned_data if self.cleaned_data is not None else self.clean_data()
        confirmed = frame["cumulative_confirmed"].to_numpy(dtype=float)
        deaths = frame["cumulative_deaths"].to_numpy(dtype=float)
        recovered = frame["cumulative_recovered"].to_numpy(dtype=float)
        n = confirmed.size
        infectious = np.clip(confirmed - deaths - recovered, 0.0, None)
        removed = deaths + recovered
        future_index = np.minimum(np.arange(n) + int(latent_days), n - 1)
        exposed = np.clip(confirmed[future_index] - confirmed, 0.0, None)
        susceptible = float(population) - exposed - infectious - removed
        clipped = int(np.sum(susceptible < 0))
        if clipped:
            logger.warning("%d days had negative S(t) and were clipped to zero", clipped)
        susceptible = np.clip(susceptible, 0.0, None)
        self.compartments = pd.DataFrame({
            "date": frame["date"].to_numpy(),
            "S": susceptible,
            "E": exposed,
            "I": infectious,
            "R": removed,
        })
        return self.compartments.copy()

    def get_arrays(self):
        """Return the S, E, I, R compartments as a dict of numpy arrays."""
        if self.compartments is None:
            raise ValueError("compartments have not been computed")
        return {name: self.compartments[name].to_numpy(dtype=float).copy() for name in COMPARTMENTS}

    def date_span(self):
        """Return (first_date, last_date) as ISO strings, or (None, None)."""
        if self.compartments is None or self.compartments.empty:
            return None, None
        dates = pd.to_datetime(self.compartments["date"], errors="coerce").dropna()
        if dates.empty:
            return None, None
        return dates.iloc[0].strftime("%Y-%m-%d"), dates.iloc[-1].strftime("%Y-%m-%d")

    def save_processed_data(self, directory):
        """Write s.txt, e.txt, i.txt and r.txt (one value per day) to ``directory``.

        Returns:
            list of written file paths.
        """
        arrays = self.get_arrays()
        directory = os.fspath(directory)
        os.makedirs(directory, exist_ok=True)
        written = []
        for name, values in arrays.items():
            path = os.path.join(directory, f"{name.lower()}.txt")
            np.savetxt(
                path,
                values,
                fmt="%.6f",
                header=f"Daily {name} compartment, Hubei Province ({values.size} days)",
                comments="# ",
            )
            written.append(path)
        return written
