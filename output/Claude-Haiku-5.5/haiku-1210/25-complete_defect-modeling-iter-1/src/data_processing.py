"""Loading, validating and preprocessing of the Hubei Province COVID-19 data.

The workbook is expected at data/epidemic_data.xlsx. Column names are matched
by keyword, because the workbook headers are not fixed by the PRD.
"""

import logging
from pathlib import Path

import numpy as np
import pandas as pd

from settings import HUBEI_POPULATION, INCUBATION_DAYS, PROCESSED_DIR, check_positive

logger = logging.getLogger(__name__)

REQUIRED_FIELDS = (
    "date",
    "cumulative_confirmed",
    "cumulative_deaths",
    "cumulative_recovered",
)

_FIELD_KEYWORDS = {
    "date": ("date", "日期", "time"),
    "cumulative_confirmed": ("confirm", "确诊"),
    "cumulative_deaths": ("death", "died", "死亡"),
    "cumulative_recovered": ("recover", "discharge", "cure", "出院", "治愈"),
}
# Columns containing these words are daily or rate figures, not cumulative counts.
_EXCLUDED_KEYWORDS = ("new", "新增", "daily", "suspect", "疑似", "rate", "率")
_CUMULATIVE_WORDS = ("cum", "累计", "累积", "total")


def _match_column(columns, keywords):
    """Return the column whose name matches one of ``keywords``, or None."""
    candidates = []
    for column in columns:
        name = str(column).strip().lower()
        if any(word in name for word in _EXCLUDED_KEYWORDS):
            continue
        if any(word in name for word in keywords):
            candidates.append((column, name))
    if not candidates:
        return None
    for column, name in candidates:
        if any(word in name for word in _CUMULATIVE_WORDS):
            return column
    return candidates[0][0]


def _clean_cumulative(values, name, issues):
    """Replace invalid values, enforce a non-decreasing series and round to int."""
    values = np.asarray(values, dtype=float).copy()
    invalid = ~np.isfinite(values) | (values < 0.0)
    if invalid.any():
        issues.append(
            f"{int(invalid.sum())} missing/negative value(s) in '{name}' replaced by interpolation"
        )
        values[invalid] = np.nan
        good = ~np.isnan(values)
        if not good.any():
            raise ValueError(f"'{name}' contains no valid values")
        idx = np.arange(values.size)
        values = np.interp(idx, idx[good], values[good])
    monotone = np.maximum.accumulate(values)
    changed = int(np.sum(monotone != values))
    if changed:
        issues.append(f"'{name}' decreased on {changed} day(s); cumulative counts were corrected")
    return np.round(monotone).astype(np.int64)


class DataProcessor:
    """Load, validate and convert epidemic data into S, E, I, R daily series."""

    def __init__(self, population=HUBEI_POPULATION, incubation_days=INCUBATION_DAYS):
        """Create a processor.

        population      : total population N used for the S/E/I/R split.
        incubation_days : lead (days) used to derive exposed counts from cases.
        """
        self.population = check_positive("population", population)
        if int(incubation_days) < 1:
            raise ValueError("incubation_days must be >= 1")
        self.incubation_days = int(incubation_days)
        self.raw_data = None
        self.daily_states = None
        self.issues = []
        self.last_error = None
        self.balance_error = None

    def load_raw_data(self, path):
        """Load and standardise the Excel workbook.

        Returns True on success. On failure returns False, keeps raw_data as
        None and stores the reason in ``last_error``.
        """
        self.raw_data = None
        self.issues = []
        self.last_error = None
        try:
            frame = pd.read_excel(Path(path), engine="openpyxl")
        except Exception as exc:  # noqa: BLE001 - any read failure is reported as False
            self.last_error = f"cannot read '{path}': {exc}"
            logger.error(self.last_error)
            return False
        try:
            self.raw_data = self._standardize(frame)
        except ValueError as exc:
            self.last_error = f"invalid data in '{path}': {exc}"
            logger.error(self.last_error)
            self.raw_data = None
            return False
        return True

    def _standardize(self, frame):
        """Select the key fields, clean them and return a standard DataFrame."""
        if frame is None or frame.empty:
            raise ValueError("the workbook contains no data rows")

        columns = {}
        for field_name, keywords in _FIELD_KEYWORDS.items():
            match = _match_column(list(frame.columns), keywords)
            if match is None:
                raise ValueError(
                    f"required field '{field_name}' not found; columns are {list(frame.columns)}"
                )
            columns[field_name] = match

        data = {
            "date": pd.to_datetime(
                pd.Series(frame[columns["date"]].to_numpy()), errors="coerce"
            )
        }
        for name in REQUIRED_FIELDS[1:]:
            data[name] = pd.to_numeric(
                pd.Series(frame[columns[name]].to_numpy()), errors="coerce"
            )
        df = pd.DataFrame(data)

        bad_dates = df["date"].isna()
        if bad_dates.any():
            self.issues.append(f"{int(bad_dates.sum())} row(s) with invalid dates were dropped")
            df = df.loc[~bad_dates]
        df = df.sort_values("date").reset_index(drop=True)
        if df.duplicated("date").any():
            self.issues.append("duplicate dates found; the last record for each date is kept")
            df = df.drop_duplicates("date", keep="last").reset_index(drop=True)

        for name in REQUIRED_FIELDS[1:]:
            df[name] = _clean_cumulative(df[name].to_numpy(), name, self.issues)

        if len(df) < 2:
            raise ValueError("at least two valid rows are required")
        return df[list(REQUIRED_FIELDS)]

    def validate_data(self):
        """Run integrity checks on the loaded data and return the issue list."""
        if self.raw_data is None:
            raise RuntimeError("no raw data loaded")
        df = self.raw_data
        issues = list(self.issues)
        if not df["date"].is_monotonic_increasing:
            issues.append("dates are not sorted")
        overflow = (df["cumulative_deaths"] + df["cumulative_recovered"]) > df["cumulative_confirmed"]
        if overflow.any():
            issues.append(
                f"{int(overflow.sum())} row(s) where deaths + recovered exceed confirmed cases"
            )
        if (df["cumulative_confirmed"] > self.population).any():
            issues.append("cumulative confirmed cases exceed the population size")
        issues.append(f"{len(df)} valid rows loaded")
        return issues

    def compute_daily_states(self):
        """Compute daily S, E, I, R values and store them in daily_states.

        I(t) = C(t) - D(t) - Rc(t)           currently infectious
        R(t) = D(t) + Rc(t)                  removed (dead or recovered)
        E(t) = C(t + L) - C(t)               cases confirmed within the incubation lead L
        S(t) = N - C(t + L)                  not yet infected
        so S + E + I + R = N (balance_error records any clipping deviation).
        """
        if self.raw_data is None:
            raise RuntimeError("no raw data loaded")
        df = self.raw_data
        confirmed = df["cumulative_confirmed"].to_numpy(dtype=float)
        deaths = df["cumulative_deaths"].to_numpy(dtype=float)
        recovered = df["cumulative_recovered"].to_numpy(dtype=float)
        n = confirmed.size
        lead_index = np.minimum(np.arange(n) + self.incubation_days, n - 1)
        confirmed_lead = confirmed[lead_index]

        infectious_raw = confirmed - deaths - recovered
        negative_days = int(np.sum(infectious_raw < 0))
        if negative_days:
            self.issues.append(
                f"{negative_days} day(s) with deaths + recovered above confirmed; infectious count clipped to 0"
            )
        infectious = np.maximum(infectious_raw, 0.0)
        removed = deaths + recovered
        exposed = np.maximum(confirmed_lead - confirmed, 0.0)
        susceptible_raw = self.population - confirmed_lead
        if np.any(susceptible_raw < 0):
            self.issues.append("cumulative cases exceed population in some days; S clipped to 0")
        susceptible = np.maximum(susceptible_raw, 0.0)

        states = pd.DataFrame(
            {
                "date": df["date"].to_numpy(),
                "S": susceptible,
                "E": exposed,
                "I": infectious,
                "R": removed,
            }
        )
        total = states[["S", "E", "I", "R"]].sum(axis=1).to_numpy()
        self.balance_error = float(np.max(np.abs(total - self.population)))
        self.daily_states = states
        return states

    def export_state_files(self, directory=PROCESSED_DIR):
        """Write s.txt, e.txt, i.txt and r.txt (tab-separated date and value).

        Returns a dict mapping "S", "E", "I", "R" to the written paths.
        """
        if self.daily_states is None:
            raise RuntimeError("call compute_daily_states() before exporting")
        directory = Path(directory)
        directory.mkdir(parents=True, exist_ok=True)
        paths = {}
        for key in ("S", "E", "I", "R"):
            path = directory / f"{key.lower()}.txt"
            try:
                with open(path, "w", encoding="utf-8") as handle:
                    handle.write("date\tvalue\n")
                    for date, value in zip(self.daily_states["date"], self.daily_states[key]):
                        handle.write(f"{pd.Timestamp(date):%Y-%m-%d}\t{value:.2f}\n")
            except OSError as exc:
                raise OSError(f"cannot write {path}: {exc}") from exc
            paths[key] = path
        return paths

    def observed_arrays(self):
        """Return numpy arrays "time", "S", "E", "I", "R" for model fitting."""
        if self.daily_states is None:
            raise RuntimeError("call compute_daily_states() first")
        arrays = {"time": np.arange(len(self.daily_states), dtype=float)}
        for key in ("S", "E", "I", "R"):
            arrays[key] = self.daily_states[key].to_numpy(dtype=float)
        return arrays
