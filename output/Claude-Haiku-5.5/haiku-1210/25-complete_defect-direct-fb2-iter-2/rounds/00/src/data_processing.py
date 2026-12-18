"""Loading, cleaning and daily-compartment computation for Hubei COVID-19 data."""

from __future__ import annotations

import logging
from pathlib import Path

import numpy as np
import pandas as pd

from validation import check_non_negative, check_positive

LOGGER = logging.getLogger(__name__)

NUMERIC_FIELDS = ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
STANDARD_FIELDS = ("date",) + NUMERIC_FIELDS

_FIELD_PATTERNS = {
    "date": {"keywords": ("date", "日期", "时间", "time"), "exclude": ()},
    "cumulative_confirmed": {
        "keywords": ("confirm", "确诊"),
        "exclude": ("新增", "new", "daily", "每日"),
    },
    "cumulative_deaths": {
        "keywords": ("death", "dead", "死亡"),
        "exclude": ("新增", "new", "daily", "每日"),
    },
    "cumulative_recovered": {
        "keywords": ("recover", "cure", "discharg", "治愈", "出院"),
        "exclude": ("新增", "new", "daily", "每日"),
    },
}
_CUMULATIVE_MARKERS = ("cumulative", "累计", "累积", "total", "cum")


class DataProcessor:
    """Load raw epidemic data, clean it and derive daily S, E, I, R series."""

    def __init__(self):
        self.raw_data = None
        self.compartments = None
        self.warnings = []

    def _warn(self, message: str) -> None:
        self.warnings.append(message)
        LOGGER.warning(message)

    @staticmethod
    def _find_column(columns, field: str):
        """Return the original column name matching a standard field, or None."""
        spec = _FIELD_PATTERNS[field]
        candidates = []
        for column in columns:
            name = str(column).strip().lower()
            if any(k in name for k in spec["keywords"]) and not any(
                e in name for e in spec["exclude"]
            ):
                candidates.append(column)
        if not candidates:
            return None
        for column in candidates:
            if any(marker in str(column).lower() for marker in _CUMULATIVE_MARKERS):
                return column
        return candidates[0]

    @staticmethod
    def _read_table(path: Path) -> pd.DataFrame:
        suffix = path.suffix.lower()
        if suffix in (".xlsx", ".xlsm", ".xls"):
            return pd.read_excel(path)
        if suffix == ".csv":
            return pd.read_csv(path)
        raise ValueError(f"unsupported file type: {suffix!r}")

    def load_raw_data(self, path) -> bool:
        """Load an Excel (or CSV) file and standardise the key fields.

        Returns
        -------
        bool
            True on success. False if the file cannot be read or required fields are missing;
            in that case ``raw_data`` stays None.
        """
        self.raw_data = None
        self.compartments = None
        self.warnings = []
        file_path = Path(path)
        try:
            if not file_path.is_file():
                raise FileNotFoundError(f"file not found: {file_path}")
            table = self._read_table(file_path)
        except Exception as exc:  # pandas/openpyxl raise several exception types
            LOGGER.error("cannot load %s: %s", file_path, exc)
            return False

        if table is None or table.empty:
            LOGGER.error("data file %s contains no rows", file_path)
            return False

        mapping = {}
        for field in STANDARD_FIELDS:
            column = self._find_column(table.columns, field)
            if column is None and field == "date" and len(table.columns) > 0:
                first = table.columns[0]
                parsed = pd.to_datetime(table[first], errors="coerce")
                if parsed.notna().mean() >= 0.5:
                    column = first
            if column is None:
                LOGGER.error(
                    "required field %r not found in columns %s", field, list(table.columns)
                )
                return False
            if column in mapping:
                LOGGER.error("column %r matches more than one required field", column)
                return False
            mapping[column] = field

        standardised = table.rename(columns=mapping)
        cleaned = self._clean(standardised)
        if cleaned is None:
            return False
        self.raw_data = cleaned
        return True

    def _clean(self, df: pd.DataFrame):
        """Handle missing dates, duplicates, abnormal values and non-monotone cumulative data."""
        df = df.copy()
        df["date"] = pd.to_datetime(df["date"], errors="coerce")
        invalid_dates = int(df["date"].isna().sum())
        if invalid_dates:
            self._warn(f"{invalid_dates} rows without a valid date were removed")
        df = df.loc[df["date"].notna()].sort_values("date").copy()
        duplicated = int(df["date"].duplicated(keep="last").sum())
        if duplicated:
            self._warn(f"{duplicated} duplicate dates were removed (last record kept)")
            df = df.loc[~df["date"].duplicated(keep="last")].copy()

        for field in NUMERIC_FIELDS:
            values = pd.to_numeric(df[field], errors="coerce").astype(float)
            abnormal = int((values.isna() | (values < 0)).sum())
            if abnormal:
                self._warn(f"{abnormal} missing or negative values in {field} were interpolated")
            values = values.mask(values < 0).interpolate(method="linear", limit_direction="both")
            if values.isna().any():
                LOGGER.error("field %s has no usable values", field)
                return None
            array = values.to_numpy(dtype=float)
            monotone = np.maximum.accumulate(array)
            fixed = int(np.sum(monotone != array))
            if fixed:
                self._warn(f"{fixed} decreasing values in {field} were raised to a running maximum")
            df[field] = monotone

        df = df.reset_index(drop=True)
        if len(df) < 2:
            LOGGER.error("fewer than two valid records remain after cleaning")
            return None
        return df

    def compute_daily_compartments(self, population: float, incubation_days: int = 5) -> pd.DataFrame:
        """Compute daily S, E, I and R.

        I = cumulative confirmed - deaths - recovered (active cases)
        R = deaths + recovered
        E = cases confirmed within the next ``incubation_days`` days (proxy for exposed)
        S = population - E - I - R

        Returns
        -------
        pandas.DataFrame
            Columns: date, S, E, I, R.
        """
        if self.raw_data is None:
            raise RuntimeError("no data loaded; call load_raw_data first")
        population = check_positive("population", population)
        incubation_days = int(check_positive("incubation_days", incubation_days))

        data = self.raw_data
        confirmed = data["cumulative_confirmed"].to_numpy(dtype=float)
        deaths = data["cumulative_deaths"].to_numpy(dtype=float)
        recovered = data["cumulative_recovered"].to_numpy(dtype=float)

        removed = deaths + recovered
        infectious = np.clip(confirmed - removed, 0.0, None)
        new_cases = np.clip(np.diff(confirmed, prepend=confirmed[0]), 0.0, None)
        n = confirmed.size
        exposed = np.zeros(n, dtype=float)
        for t in range(n):
            end = min(n, t + 1 + incubation_days)
            exposed[t] = new_cases[t + 1:end].sum()

        susceptible = population - exposed - infectious - removed
        if np.any(susceptible < 0):
            self._warn("population is insufficient for E+I+R on some days; S clipped at zero")
            susceptible = np.clip(susceptible, 0.0, None)

        self.compartments = pd.DataFrame(
            {
                "date": data["date"].to_numpy(),
                "S": susceptible,
                "E": exposed,
                "I": infectious,
                "R": removed,
            }
        )
        return self.compartments

    def get_series(self) -> dict:
        """Return the daily compartments as a dict of float arrays keyed S, E, I, R."""
        if self.compartments is None:
            raise RuntimeError("compartments not computed; call compute_daily_compartments first")
        return {
            column: self.compartments[column].to_numpy(dtype=float)
            for column in ("S", "E", "I", "R")
        }

    def get_dates(self) -> list:
        """Return the dates of the daily compartments as ISO strings."""
        if self.compartments is None:
            raise RuntimeError("compartments not computed")
        return [str(pd.Timestamp(d).date()) for d in self.compartments["date"]]

    def save_processed_data(self, output_dir) -> dict:
        """Write s.txt, i.txt, r.txt and e.txt (one value per line) to ``output_dir``.

        Returns
        -------
        dict
            Mapping compartment name -> written file path.
        """
        if self.compartments is None:
            raise RuntimeError("compartments not computed; nothing to save")
        out_dir = Path(output_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        dates = self.get_dates()
        description = f"{dates[0]} to {dates[-1]}"
        paths = {}
        for file_stem, column in (("s", "S"), ("i", "I"), ("r", "R"), ("e", "E")):
            path = out_dir / f"{file_stem}.txt"
            values = self.compartments[column].to_numpy(dtype=float)
            try:
                np.savetxt(
                    path,
                    values,
                    fmt="%.6f",
                    header=f"Daily {column} values, {description}, one value per line",
                )
            except OSError as exc:
                raise OSError(f"cannot write {path}: {exc}") from exc
            paths[column] = path
        return paths
