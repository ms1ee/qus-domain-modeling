"""Loading, validating and preprocessing Hubei COVID-19 data."""
from __future__ import annotations

import logging
from pathlib import Path

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

KEY_FIELDS = ("date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
CUMULATIVE_FIELDS = KEY_FIELDS[1:]
EXPECTED_ROWS = 77

# (keywords that must appear in the column name, keywords that exclude it)
_SEARCH_RULES = {
    "date": (("date", "日期"), ()),
    "cumulative_confirmed": (("confirm", "确诊"), ("新增", "new", "daily", "疑似", "suspect")),
    "cumulative_deaths": (("death", "死亡"), ("新增", "new", "daily")),
    "cumulative_recovered": (("recover", "discharg", "cure", "出院", "治愈"),
                             ("新增", "new", "daily")),
}


def _find_column(columns, includes, excludes=()):
    """Return the first column whose lower-case name matches the keywords."""
    for col in columns:
        name = str(col).lower()
        if any(key in name for key in includes) and not any(key in name for key in excludes):
            return col
    return None


class DataProcessor:
    """Reads the Excel case data and derives daily S, E, I, R series."""

    def __init__(self):
        self.raw_data = None
        self.series = None
        self.population = None
        self.integrity_issues = []

    def load_raw_data(self, path) -> bool:
        """Load and clean the raw Excel table.

        Returns:
            True on success; False (with raw_data None) if the file cannot be
            loaded or required columns are missing.
        """
        self.raw_data = None
        self.integrity_issues = []
        path = Path(path)
        if not path.exists():
            logger.error("data file not found: %s", path)
            return False
        try:
            frame = pd.read_excel(path)
        except Exception as exc:  # pandas/openpyxl raise several exception types
            logger.error("cannot read %s: %s", path, exc)
            return False
        if frame.empty:
            logger.error("data file %s contains no rows", path)
            return False
        if len(frame) != EXPECTED_ROWS:
            self.integrity_issues.append(
                f"expected {EXPECTED_ROWS} rows, found {len(frame)}")

        mapping = {}
        for field, (includes, excludes) in _SEARCH_RULES.items():
            column = _find_column(frame.columns, includes, excludes)
            if column is None:
                logger.error("required column for '%s' not found", field)
                return False
            mapping[field] = column

        data = pd.DataFrame({"date": pd.to_datetime(frame[mapping["date"]], errors="coerce")})
        for field in CUMULATIVE_FIELDS:
            data[field] = pd.to_numeric(frame[mapping[field]], errors="coerce")

        invalid = data.isna().any(axis=1)
        if invalid.any():
            self.integrity_issues.append(
                f"{int(invalid.sum())} row(s) with missing or invalid values removed")
            data = data[~invalid]
        data = data.sort_values("date").drop_duplicates("date").reset_index(drop=True)
        if data.empty:
            logger.error("no valid rows remain after cleaning")
            return False

        for field in CUMULATIVE_FIELDS:
            negative = data[field] < 0
            if negative.any():
                self.integrity_issues.append(f"{field}: negative values set to 0")
                data.loc[negative, field] = 0.0
            if (data[field].diff() < 0).any():
                self.integrity_issues.append(f"{field}: non-monotone values corrected")
                data[field] = data[field].cummax()
            data[field] = data[field].round().astype("int64")

        self.raw_data = data
        logger.info("loaded %d valid rows from %s", len(data), path)
        return True

    def compute_compartments(self, population: float, incubation_days: int = 5) -> pd.DataFrame:
        """Derive daily S, E, I, R values.

        I = active cases (confirmed - deaths - recovered); R = deaths + recovered;
        E = new confirmed cases shifted forward by the incubation period (proxy
        for the exposed flow); S = population - E - I - R.
        """
        if self.raw_data is None:
            raise RuntimeError("no raw data loaded")
        if population <= 0:
            raise ValueError("population must be positive")
        if incubation_days < 0:
            raise ValueError("incubation_days must be non-negative")
        data = self.raw_data
        confirmed = data["cumulative_confirmed"].to_numpy(dtype=float)
        removed = (data["cumulative_deaths"] + data["cumulative_recovered"]).to_numpy(float)
        new_cases = np.clip(np.diff(confirmed, prepend=confirmed[0]), 0, None)
        infectious = np.clip(confirmed - removed, 0, None)
        exposed = (pd.Series(new_cases).shift(-int(incubation_days))
                   .ffill().fillna(0.0).to_numpy())
        susceptible = np.clip(population - exposed - infectious - removed, 0, None)
        self.population = float(population)
        self.series = pd.DataFrame({
            "date": data["date"].to_numpy(),
            "S": susceptible, "E": exposed, "I": infectious, "R": removed,
        })
        return self.series

    def check_consistency(self) -> list:
        """Return a list of consistency problems in the derived series."""
        issues = []
        if self.series is None:
            return ["no processed series available"]
        for name in ("S", "E", "I", "R"):
            if (self.series[name] < 0).any():
                issues.append(f"{name} contains negative values")
        total = self.series[["S", "E", "I", "R"]].sum(axis=1)
        if np.max(np.abs(total - self.population)) > 1e-3 * self.population:
            issues.append("S + E + I + R deviates from the population size")
        return issues

    def save_processed_series(self, directory) -> dict:
        """Write s.txt, e.txt, i.txt, r.txt to ``directory``."""
        if self.series is None:
            raise RuntimeError("compute_compartments must run first")
        directory = Path(directory)
        directory.mkdir(parents=True, exist_ok=True)
        paths = {}
        dates = [pd.Timestamp(d).strftime("%Y-%m-%d") for d in self.series["date"]]
        for name, column in (("s", "S"), ("e", "E"), ("i", "I"), ("r", "R")):
            path = directory / f"{name}.txt"
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(f"# date\t{column}\n")
                for day, value in zip(dates, self.series[column].to_numpy()):
                    handle.write(f"{day}\t{value:.6f}\n")
            paths[column] = path
        return paths

    def get_arrays(self) -> dict:
        """Return time index and S, E, I, R arrays for model fitting."""
        if self.series is None:
            raise RuntimeError("compute_compartments must run first")
        return {
            "t": np.arange(len(self.series), dtype=float),
            "S": self.series["S"].to_numpy(float),
            "E": self.series["E"].to_numpy(float),
            "I": self.series["I"].to_numpy(float),
            "R": self.series["R"].to_numpy(float),
        }
