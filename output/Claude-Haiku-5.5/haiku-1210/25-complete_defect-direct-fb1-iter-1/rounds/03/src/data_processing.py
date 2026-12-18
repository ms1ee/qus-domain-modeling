"""Hubei COVID-19 data loading, validation and S/E/I/R preprocessing."""

from __future__ import annotations

import logging
from pathlib import Path

import numpy as np
import pandas as pd

from validation import check_count, check_positive, validate_raw_dataframe

logger = logging.getLogger(__name__)

KEY_COLUMNS = ("date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
_NUMERIC_COLUMNS = KEY_COLUMNS[1:]
DEFAULT_POPULATION = 58_500_000

# Header keywords (English and Chinese) used to locate the key fields.
_KEYWORDS = {
    "date": ("date", "日期", "时间", "time"),
    "cumulative_confirmed": ("confirm", "确诊"),
    "cumulative_deaths": ("death", "dead", "死亡"),
    "cumulative_recovered": ("recover", "discharg", "cure", "出院", "治愈"),
}
_CUMULATIVE_HINTS = ("cumulative", "cum", "累计", "累积", "total")
_DAILY_HINTS = ("new", "daily", "新增", "当日", "increase")


class DataProcessor:
    """Load raw epidemic data and derive daily S, E, I, R series."""

    def __init__(self) -> None:
        self.raw_data: pd.DataFrame | None = None
        self.processed: pd.DataFrame | None = None
        self.column_map: dict[str, str] = {}
        self.warnings: list[str] = []

    # ------------------------------------------------------------- loading
    def _warn(self, message: str) -> None:
        self.warnings.append(message)
        logger.warning(message)

    @staticmethod
    def _find_column(columns, keywords, cumulative: bool = False):
        """Return the best matching column name for a set of keywords."""
        candidates = []
        for col in columns:
            name = str(col).lower()
            if not any(k.lower() in name for k in keywords):
                continue
            if any(h in name for h in _DAILY_HINTS):
                continue
            priority = 0
            if cumulative and not any(h in name for h in _CUMULATIVE_HINTS):
                priority = 1
            candidates.append((priority, col))
        if not candidates:
            return None
        candidates.sort(key=lambda item: item[0])
        return candidates[0][1]

    def _map_columns(self, table: pd.DataFrame) -> dict[str, str] | None:
        """Map each key field to a source column; None if any is missing."""
        mapping: dict[str, str] = {}
        for key in KEY_COLUMNS:
            col = self._find_column(
                table.columns, _KEYWORDS[key], cumulative=key != "date"
            )
            if col is None:
                self._warn(f"no column found for '{key}'")
                return None
            mapping[key] = col
        if len(set(mapping.values())) != len(mapping):
            self._warn("two key fields were matched to the same column")
            return None
        return mapping

    def load_raw_data(self, path) -> bool:
        """Load the Excel workbook and locate the key fields.

        Returns True on success. On failure returns False and leaves
        ``raw_data`` as None.
        """
        self.raw_data = None
        self.processed = None
        self.column_map = {}
        try:
            table = pd.read_excel(Path(path), engine="openpyxl")
        except FileNotFoundError:
            logger.error("data file not found: %s", path)
            return False
        except Exception as exc:  # noqa: BLE001 - any read failure is reported
            logger.error("cannot read data file %s: %s", path, exc)
            return False
        try:
            validate_raw_dataframe(table, [])
        except ValueError as exc:
            logger.error("invalid data file %s: %s", path, exc)
            return False
        mapping = self._map_columns(table)
        if mapping is None:
            return False
        self.column_map = mapping
        self.raw_data = table.rename(columns={src: key for key, src in mapping.items()})
        return True

    # -------------------------------------------------------- preprocessing
    def preprocess(
        self,
        population: float = DEFAULT_POPULATION,
        incubation_days: int = 7,
    ) -> pd.DataFrame:
        """Clean the raw table and compute daily S, E, I, R values.

        Definitions (cumulative counts C, deaths D, recovered Rc):
            R(t) = D(t) + Rc(t)                 removed population
            I(t) = C(t) - R(t)                  currently infectious
            E(t) = C(t + L) - C(t)              exposed, confirmed within L days
            S(t) = N - S... i.e. N - E - I - R  susceptible remainder

        Abnormal values are handled as follows: invalid dates are dropped,
        duplicate dates keep the last record, missing numbers are interpolated,
        negative values are clipped to zero and non-monotone cumulative series
        are corrected with a running maximum.
        """
        if self.raw_data is None:
            raise RuntimeError("no raw data loaded; call load_raw_data() first")
        population = check_positive("population", population)
        incubation_days = check_count("incubation_days", incubation_days, 1)

        df = self.raw_data.loc[:, list(KEY_COLUMNS)].copy()
        df["date"] = pd.to_datetime(df["date"], errors="coerce")
        bad_dates = int(df["date"].isna().sum())
        if bad_dates:
            self._warn(f"dropped {bad_dates} rows with invalid dates")
        df = df.dropna(subset=["date"])
        for col in _NUMERIC_COLUMNS:
            df[col] = pd.to_numeric(df[col], errors="coerce")
        df = (
            df.sort_values("date")
            .drop_duplicates(subset="date", keep="last")
            .reset_index(drop=True)
        )
        if len(df) < 2:
            raise ValueError("at least two dated rows are required for preprocessing")

        missing = int(df[list(_NUMERIC_COLUMNS)].isna().sum().sum())
        if missing:
            self._warn(f"{missing} missing numeric values were interpolated")
        df[list(_NUMERIC_COLUMNS)] = (
            df[list(_NUMERIC_COLUMNS)].interpolate(limit_direction="both").fillna(0.0)
        )

        negatives = int((df[list(_NUMERIC_COLUMNS)] < 0).sum().sum())
        if negatives:
            self._warn(f"{negatives} negative values were clipped to zero")
            df[list(_NUMERIC_COLUMNS)] = df[list(_NUMERIC_COLUMNS)].clip(lower=0.0)

        for col in _NUMERIC_COLUMNS:
            values = df[col].to_numpy(dtype=float)
            decreases = int((np.diff(values) < 0).sum())
            if decreases:
                self._warn(f"'{col}' decreased {decreases} times; running maximum applied")
            df[col] = np.maximum.accumulate(values)

        confirmed = df["cumulative_confirmed"].to_numpy(dtype=float)
        deaths = df["cumulative_deaths"].to_numpy(dtype=float)
        recovered = df["cumulative_recovered"].to_numpy(dtype=float)
        n = len(df)

        removed = deaths + recovered
        infectious = np.clip(confirmed - removed, 0.0, None)
        ahead = np.minimum(np.arange(n) + incubation_days, n - 1)
        exposed = np.clip(confirmed[ahead] - confirmed, 0.0, None)
        susceptible = population - exposed - infectious - removed
        if np.any(susceptible < 0):
            self._warn("susceptible count became negative and was clipped to zero")
            susceptible = np.clip(susceptible, 0.0, None)

        self.processed = pd.DataFrame(
            {
                "date": df["date"].to_numpy(),
                "S": susceptible,
                "E": exposed,
                "I": infectious,
                "R": removed,
            }
        )
        return self.processed.copy()

    def get_series(self) -> dict[str, np.ndarray]:
        """Return the processed S, E, I, R series as numpy arrays."""
        if self.processed is None:
            raise RuntimeError("no processed data; call preprocess() first")
        return {k: self.processed[k].to_numpy(dtype=float) for k in ("S", "E", "I", "R")}

    def save_compartments(self, output_dir) -> dict[str, Path]:
        """Write s.txt, e.txt, i.txt and r.txt (one value per line)."""
        if self.processed is None:
            raise RuntimeError("no processed data; call preprocess() first")
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        paths: dict[str, Path] = {}
        for key, filename in (("S", "s.txt"), ("E", "e.txt"), ("I", "i.txt"), ("R", "r.txt")):
            path = out / filename
            try:
                np.savetxt(path, self.processed[key].to_numpy(dtype=float), fmt="%.4f")
            except OSError as exc:
                raise OSError(f"cannot write {path}: {exc}") from exc
            paths[key] = path
        return paths
