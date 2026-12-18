"""Hubei Province COVID-19 data: loading, cleaning and compartment derivation.

Raw data are read from an Excel workbook. Key fields are located by keyword
(date, cumulative confirmed, cumulative deaths, cumulative recovered /
discharged) so that differently named columns are supported. The daily
compartments are derived as follows (N = population):

    I(t) = cumulative confirmed - deaths - recovered      (active cases)
    R(t) = deaths + recovered                              (removed)
    E(t) = confirmed cases during the next ``latent_days`` days (exposed)
    S(t) = N - cumulative confirmed - E(t)                 (susceptible)

so that S + E + I + R = N on every day.
"""

from __future__ import annotations

import logging
from pathlib import Path

import numpy as np
import pandas as pd

LOGGER = logging.getLogger(__name__)

STANDARD_FIELDS = ("cumulative_confirmed", "cumulative_deaths",
                   "cumulative_recovered")

FIELD_KEYWORDS = {
    "date": ("date", "日期"),
    "cumulative_confirmed": ("confirm", "确诊"),
    "cumulative_deaths": ("death", "死亡"),
    "cumulative_recovered": ("recover", "discharg", "cure", "出院", "治愈"),
}
EXCLUDE_KEYWORDS = ("new", "daily", "新增", "每日")
CUMULATIVE_HINTS = ("cum", "total", "累计", "累积")


class DataProcessor:
    """Load, clean and convert the epidemic data into compartments."""

    def __init__(self):
        """Create an empty processor."""
        self.raw_data = None
        self.processed_data = None
        self.compartments = None

    @staticmethod
    def _find_column(columns, keywords):
        """Return the column whose name matches one of ``keywords``.

        Columns that look like daily (new) counts are excluded. Columns that
        look cumulative are preferred when several candidates exist.
        """
        lowered = [(col, str(col).strip().lower()) for col in columns]
        candidates = [
            col for col, low in lowered
            if any(k in low for k in keywords)
            and not any(e in low for e in EXCLUDE_KEYWORDS)
        ]
        if not candidates:
            return None
        preferred = [col for col in candidates
                     if any(h in str(col).lower() for h in CUMULATIVE_HINTS)]
        return (preferred or candidates)[0]

    def _map_columns(self, columns) -> dict:
        """Map standard field names to the original column names."""
        mapping = {}
        for std_name, keywords in FIELD_KEYWORDS.items():
            found = self._find_column(columns, keywords)
            if found is not None:
                mapping[std_name] = found
        return mapping

    def load_raw_data(self, path) -> bool:
        """Load the raw Excel workbook.

        Args:
            path: Path to the .xlsx file.

        Returns:
            True on success. False if the file is missing, unreadable, empty
            or lacks a required field; in that case ``raw_data`` is None.
        """
        self.raw_data = None
        path = Path(path)
        if not path.exists():
            LOGGER.error("raw data file not found: %s", path)
            return False
        try:
            table = pd.read_excel(path, engine="openpyxl")
        except Exception as exc:  # pylint: disable=broad-except
            LOGGER.error("cannot read %s: %s", path, exc)
            return False
        if table.empty:
            LOGGER.error("raw data file %s is empty", path)
            return False

        mapping = self._map_columns(table.columns)
        missing = [name for name in ("date",) + STANDARD_FIELDS
                   if name not in mapping]
        if missing:
            LOGGER.error("required fields missing from %s: %s", path, missing)
            return False

        rename = {original: std for std, original in mapping.items()}
        data = table.rename(columns=rename)
        data = data.loc[:, ~data.columns.duplicated()].copy()
        data["date"] = pd.to_datetime(data["date"], errors="coerce")
        for name in STANDARD_FIELDS:
            data[name] = pd.to_numeric(data[name], errors="coerce")
        data = data.sort_values("date", kind="stable").reset_index(drop=True)
        self.raw_data = data
        LOGGER.info("loaded %d raw rows from %s", len(data), path)
        return True

    def clean_data(self) -> pd.DataFrame:
        """Clean the raw data.

        Rows without a valid date are dropped, duplicate dates keep the last
        record, missing numbers are interpolated, negatives are clipped to 0
        and cumulative series are forced to be non-decreasing.

        Returns:
            The cleaned DataFrame (also stored in ``processed_data``).

        Raises:
            ValueError: If no raw data are loaded.
        """
        if self.raw_data is None:
            raise ValueError("no raw data loaded; call load_raw_data first")
        df = self.raw_data[["date", *STANDARD_FIELDS]].copy()
        n_before = len(df)
        df = df[df["date"].notna()]
        df = df.drop_duplicates(subset="date", keep="last")
        df = df.sort_values("date").reset_index(drop=True)
        for name in STANDARD_FIELDS:
            series = (df[name].astype(float)
                      .interpolate(limit_direction="both")
                      .fillna(0.0)
                      .clip(lower=0.0))
            df[name] = np.maximum.accumulate(series.to_numpy())
        if len(df) != n_before:
            LOGGER.warning("dropped %d invalid or duplicate rows",
                           n_before - len(df))
        self.processed_data = df
        return df

    def compute_compartments(self, population: float,
                             latent_days: int = 7) -> pd.DataFrame:
        """Derive the daily S, E, I, R compartments.

        Args:
            population: Total population N of the region.
            latent_days: Length of the window (days) used to estimate the
                exposed compartment.

        Returns:
            DataFrame with columns "date", "S", "E", "I", "R".

        Raises:
            ValueError: If the population is not positive.
        """
        if population is None or not population > 0:
            raise ValueError("population must be a positive number")
        if self.processed_data is None:
            self.clean_data()
        df = self.processed_data
        conf = df["cumulative_confirmed"].to_numpy(dtype=float)
        deaths = df["cumulative_deaths"].to_numpy(dtype=float)
        recovered = df["cumulative_recovered"].to_numpy(dtype=float)
        n_rows = len(conf)

        lag = max(1, int(latent_days))
        future_idx = np.minimum(np.arange(n_rows) + lag, n_rows - 1)
        exposed = np.clip(conf[future_idx] - conf, 0.0, None)
        infectious = np.clip(conf - deaths - recovered, 0.0, None)
        removed = deaths + recovered
        susceptible = np.clip(population - conf - exposed, 0.0, None)

        self.compartments = pd.DataFrame({
            "date": df["date"].to_numpy(),
            "S": susceptible,
            "E": exposed,
            "I": infectious,
            "R": removed,
        })
        return self.compartments

    def save_standardized(self, output_dir) -> dict:
        """Write s.txt, i.txt, r.txt and e.txt (one value per day).

        Args:
            output_dir: Directory to write into (created if needed).

        Returns:
            dict mapping compartment letter to the written file path.

        Raises:
            ValueError: If the compartments have not been computed.
        """
        if self.compartments is None:
            raise ValueError("compartments not computed")
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        written = {}
        for key, filename in (("S", "s.txt"), ("I", "i.txt"),
                              ("R", "r.txt"), ("E", "e.txt")):
            path = out / filename
            np.savetxt(path, self.compartments[key].to_numpy(dtype=float),
                       fmt="%.6f",
                       header=f"Daily {key} values, Hubei Province",
                       comments="# ")
            written[key] = path
        return written
