"""Loading, cleaning and preprocessing of the Hubei COVID-19 Excel data.

The raw table is standardised to the columns ``date``,
``cumulative_confirmed``, ``cumulative_deaths`` and ``cumulative_recovered``.
Daily compartments S, E, I and R are then derived and saved as plain text.
"""

import logging
import os

import numpy as np
import pandas as pd

from validation import check_positive, check_positive_int

logger = logging.getLogger(__name__)

HUBEI_POPULATION = 58500000
DEFAULT_LATENT_DAYS = 7
EXPECTED_RECORD_COUNT = 77
STANDARD_COLUMNS = ("date", "cumulative_confirmed", "cumulative_deaths",
                    "cumulative_recovered")
NUMERIC_COLUMNS = STANDARD_COLUMNS[1:]
COLUMN_KEYWORDS = {
    "date": ("date", "日期", "time"),
    "cumulative_confirmed": ("confirm", "确诊"),
    "cumulative_deaths": ("death", "died", "死亡"),
    "cumulative_recovered": ("recover", "discharg", "cure", "治愈", "出院"),
}
CUMULATIVE_MARKERS = ("cum", "total", "累计", "累积")
EXCLUDED_MARKERS = ("new", "daily", "新增", "当日", "incre")


def _normalize_name(name):
    """Return a lower-case, stripped version of a column name."""
    return str(name).strip().lower()


def _find_column(columns, keywords, used):
    """Find the best column whose name contains one of ``keywords``.

    Cumulative columns are preferred and daily-increment columns are skipped.
    Returns ``None`` if no suitable column exists.
    """
    candidates = []
    for position, column in enumerate(columns):
        if column in used:
            continue
        norm = _normalize_name(column)
        if any(marker in norm for marker in EXCLUDED_MARKERS):
            continue
        if not any(keyword.lower() in norm for keyword in keywords):
            continue
        priority = 0 if any(marker in norm for marker in CUMULATIVE_MARKERS) else 1
        candidates.append((priority, position, column))
    if not candidates:
        return None
    return min(candidates)[2]


class DataProcessor:
    """Load raw epidemic data, validate it and derive S, E, I, R series."""

    def __init__(self):
        """Create an empty processor."""
        self.raw_data = None
        self.source_file = None
        self.integrity_issues = []
        self.compartments = None

    def load_raw_data(self, path):
        """Load and standardise an Excel file.

        Args:
            path: Path to the ``.xlsx`` file.

        Returns:
            bool: True on success; False (with ``raw_data`` left as None) if the
            file is missing, unreadable or lacks the required columns.
        """
        self.raw_data = None
        self.integrity_issues = []
        if not isinstance(path, (str, os.PathLike)) or not os.path.isfile(path):
            logger.error("data file not found: %s", path)
            return False
        try:
            table = pd.read_excel(path, engine="openpyxl")
        except Exception as exc:  # openpyxl/pandas raise many exception types
            logger.error("cannot read Excel file %s: %s", path, exc)
            return False
        try:
            standardized = self._standardize(table)
        except ValueError as exc:
            logger.error("cannot standardise data from %s: %s", path, exc)
            return False
        self.integrity_issues = self.check_integrity(standardized)
        self.raw_data = self._clean(standardized)
        self.source_file = str(path)
        return True

    @staticmethod
    def _standardize(table):
        """Map source columns to the standard names and coerce data types."""
        if table is None or table.empty:
            raise ValueError("the Excel sheet is empty")
        columns = list(table.columns)
        used = set()
        mapping = {}
        for standard_name in STANDARD_COLUMNS:
            found = _find_column(columns, COLUMN_KEYWORDS[standard_name], used)
            if found is None:
                raise ValueError(f"no column found for '{standard_name}'")
            mapping[standard_name] = found
            used.add(found)
        frame = pd.DataFrame({name: table[src].to_numpy()
                              for name, src in mapping.items()})
        frame["date"] = pd.to_datetime(frame["date"], errors="coerce")
        for column in NUMERIC_COLUMNS:
            frame[column] = pd.to_numeric(frame[column], errors="coerce")
        return frame

    @staticmethod
    def check_integrity(frame):
        """Return a list of human-readable data quality issues.

        The checks cover record count, invalid or duplicate dates, missing
        values, negative counts and decreasing cumulative counts.
        """
        issues = []
        if len(frame) != EXPECTED_RECORD_COUNT:
            issues.append(f"expected {EXPECTED_RECORD_COUNT} records, found {len(frame)}")
        invalid_dates = int(frame["date"].isna().sum())
        if invalid_dates:
            issues.append(f"{invalid_dates} rows have an invalid date")
        if frame["date"].dropna().duplicated().any():
            issues.append("duplicate dates found")
        for column in NUMERIC_COLUMNS:
            missing = int(frame[column].isna().sum())
            if missing:
                issues.append(f"{missing} missing values in '{column}'")
            values = frame[column]
            negative = int((values < 0).sum())
            if negative:
                issues.append(f"{negative} negative values in '{column}'")
            decreasing = int((values.diff() < 0).sum())
            if decreasing:
                issues.append(f"'{column}' decreases on {decreasing} days")
        return issues

    @staticmethod
    def _clean(frame):
        """Handle abnormal data: drop bad dates, interpolate gaps, enforce monotone counts."""
        cleaned = frame.dropna(subset=["date"]).sort_values("date").reset_index(drop=True)
        for column in NUMERIC_COLUMNS:
            series = cleaned[column].interpolate(limit_direction="both").fillna(0.0)
            series = series.clip(lower=0.0)
            monotone = np.maximum.accumulate(series.to_numpy(dtype=float))
            cleaned[column] = np.round(monotone).astype(np.int64)
        return cleaned

    def compute_compartments(self, population=HUBEI_POPULATION,
                             latent_days=DEFAULT_LATENT_DAYS):
        """Derive daily S, E, I and R values.

        Definitions:
            R = cumulative deaths + cumulative recovered
            I = cumulative confirmed - R, minus E
            E = new confirmed cases in the last ``latent_days`` days, capped at I
            S = N - S - E - I - R (the remainder)

        Args:
            population: Total population N.
            latent_days: Length of the latent window in days.

        Returns:
            pandas.DataFrame: Columns date, S, E, I, R (one row per record).

        Raises:
            ValueError: If no data is loaded or the population is inconsistent.
        """
        if self.raw_data is None:
            raise ValueError("no data loaded; call load_raw_data first")
        population = check_positive("population", population)
        latent_days = check_positive_int("latent_days", latent_days)
        frame = self.raw_data
        confirmed = frame["cumulative_confirmed"].to_numpy(dtype=float)
        removed = (frame["cumulative_deaths"].to_numpy(dtype=float)
                   + frame["cumulative_recovered"].to_numpy(dtype=float))
        if np.any(confirmed > population):
            raise ValueError("cumulative cases exceed the population size")

        active = np.maximum(confirmed - removed, 0.0)
        new_cases = np.maximum(np.diff(confirmed, prepend=confirmed[0]), 0.0)
        exposed = np.array([
            new_cases[max(0, t - latent_days + 1): t + 1].sum()
            for t in range(len(confirmed))
        ])
        exposed = np.minimum(exposed, active)
        infectious = active - exposed
        susceptible = population - exposed - infectious - removed
        susceptible = np.maximum(susceptible, 0.0)

        self.compartments = pd.DataFrame({
            "date": frame["date"].to_numpy(),
            "S": susceptible,
            "E": exposed,
            "I": infectious,
            "R": removed,
        })
        return self.compartments

    def save_processed(self, out_dir=None):
        """Write s.txt, e.txt, i.txt and r.txt (one value per line).

        Args:
            out_dir: Destination directory; defaults to ``output/data``.

        Returns:
            dict: Mapping from compartment letter to the written file path.

        Raises:
            ValueError: If compartments have not been computed.
        """
        if self.compartments is None:
            raise ValueError("no compartments computed; call compute_compartments first")
        if out_dir is None:
            from config import PROCESSED_DIR
            out_dir = PROCESSED_DIR
        os.makedirs(out_dir, exist_ok=True)
        paths = {}
        for letter, file_name in (("S", "s.txt"), ("I", "i.txt"),
                                  ("R", "r.txt"), ("E", "e.txt")):
            path = os.path.join(out_dir, file_name)
            np.savetxt(path, self.compartments[letter].to_numpy(dtype=float), fmt="%.4f")
            paths[letter] = path
        return paths
