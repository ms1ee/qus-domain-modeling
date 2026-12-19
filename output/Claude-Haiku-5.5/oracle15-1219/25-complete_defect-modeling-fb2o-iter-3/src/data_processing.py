"""Loading, cleaning and compartment derivation of the Hubei COVID-19 data.

The raw Excel table has 10 columns; the key fields are located by keyword
matching on the column headers and renamed to the standard names
``date``, ``cumulative_confirmed``, ``cumulative_deaths`` and
``cumulative_recovered``.
"""

import logging
from pathlib import Path

import numpy as np
import pandas as pd

from config import RAW_COLUMNS

LOGGER = logging.getLogger(__name__)

COLUMN_KEYWORDS = {
    "date": ("date", "日期"),
    "cumulative_confirmed": ("confirm", "确诊"),
    "cumulative_deaths": ("death", "died", "死亡"),
    "cumulative_recovered": ("recover", "discharg", "cure", "出院", "治愈"),
}
EXCLUDE_KEYWORDS = ("new", "daily", "新增", "每日", "当日")
PREFERRED_KEYWORDS = ("cumul", "total", "累计", "累积")
VALUE_COLUMNS = RAW_COLUMNS[1:]


def _match_columns(columns):
    """Map each standard field name to the matching source column name.

    Raises
    ------
    KeyError
        If a required field has no matching column.
    """
    mapping = {}
    used = set()
    for target, keywords in COLUMN_KEYWORDS.items():
        candidates = []
        for col in columns:
            if col in used:
                continue
            name = str(col).lower()
            if any(keyword in name for keyword in keywords):
                candidates.append((col, name))
        if target != "date":
            not_new = [c for c in candidates
                       if not any(x in c[1] for x in EXCLUDE_KEYWORDS)]
            candidates = not_new or candidates
            preferred = [c for c in candidates
                         if any(p in c[1] for p in PREFERRED_KEYWORDS)]
            candidates = preferred or candidates
        if not candidates:
            raise KeyError(f"no column matches the required field {target!r}")
        mapping[target] = candidates[0][0]
        used.add(candidates[0][0])
    return mapping


class DataProcessor:
    """Load, validate, and transform the epidemic time series."""

    def __init__(self):
        self.raw_data = None
        self.processed_data = None
        self.integrity_report = {}
        self.source_path = None

    def load_raw_data(self, path):
        """Load an Excel (or CSV) file and keep the key fields.

        Returns
        -------
        bool
            True on success; False (with ``raw_data`` set to None) if the
            file cannot be read or the key fields cannot be found.
        """
        self.raw_data = None
        try:
            file_path = Path(path)
            if not file_path.is_file():
                raise FileNotFoundError(f"file not found: {file_path}")
            suffix = file_path.suffix.lower()
            if suffix in (".xlsx", ".xlsm"):
                frame = pd.read_excel(file_path, engine="openpyxl")
            elif suffix == ".csv":
                frame = pd.read_csv(file_path)
            else:
                raise ValueError(f"unsupported data format: {suffix}")
            mapping = _match_columns(list(frame.columns))
            selected = frame[[mapping[key] for key in RAW_COLUMNS]].copy()
            selected.columns = list(RAW_COLUMNS)
            self.raw_data = self._clean(selected)
            self.source_path = str(file_path)
            LOGGER.info("loaded %d raw rows from %s", len(self.raw_data), file_path)
            return True
        except Exception as exc:  # pylint: disable=broad-except
            LOGGER.error("failed to load raw data from %s: %s", path, exc)
            self.raw_data = None
            return False

    def _clean(self, frame):
        """Parse dates, coerce counts, fix abnormal values and sort by date."""
        frame = frame.copy()
        frame["date"] = pd.to_datetime(frame["date"], errors="coerce")
        bad_dates = int(frame["date"].isna().sum())
        frame = frame.dropna(subset=["date"]).sort_values("date")
        missing = {}
        for col in VALUE_COLUMNS:
            frame[col] = pd.to_numeric(frame[col], errors="coerce")
            missing[col] = int(frame[col].isna().sum())
        frame[list(VALUE_COLUMNS)] = frame[list(VALUE_COLUMNS)].ffill().fillna(0.0)
        duplicates = int(frame.duplicated(subset=["date"]).sum())
        frame = frame.drop_duplicates(subset=["date"], keep="last")
        non_monotonic = {}
        for col in VALUE_COLUMNS:
            non_monotonic[col] = int((frame[col].diff() < 0).sum())
            frame[col] = frame[col].clip(lower=0.0).cummax()
        frame[list(VALUE_COLUMNS)] = frame[list(VALUE_COLUMNS)].round().astype("int64")
        frame = frame.reset_index(drop=True)
        self.integrity_report = {
            "rows": int(len(frame)),
            "bad_dates_dropped": bad_dates,
            "missing_values_filled": missing,
            "duplicate_dates_removed": duplicates,
            "non_monotonic_corrected": non_monotonic,
        }
        for key, value in self.integrity_report.items():
            LOGGER.debug("integrity %s: %s", key, value)
        return frame

    def compute_compartments(self, population, incubation_days=5):
        """Derive daily S, E, I, R from the cumulative series.

        * S = population - cumulative confirmed
        * R = cumulative deaths + cumulative recovered
        * E = cases confirmed within the last ``incubation_days`` days (proxy)
        * I = active cases minus E

        Returns
        -------
        pandas.DataFrame
            Columns: ``date``, ``day``, ``S``, ``E``, ``I``, ``R``.
        """
        if self.raw_data is None:
            raise RuntimeError("no raw data loaded")
        population = float(population)
        if population <= 0:
            raise ValueError("population must be positive")
        lag = int(incubation_days)
        if lag < 0:
            raise ValueError("incubation_days must be >= 0")
        confirmed = self.raw_data["cumulative_confirmed"].to_numpy(dtype=float)
        removed = (self.raw_data["cumulative_deaths"].to_numpy(dtype=float)
                   + self.raw_data["cumulative_recovered"].to_numpy(dtype=float))
        if np.any(removed > confirmed):
            LOGGER.warning("deaths + recovered exceed confirmed cases on some days")
        active = np.clip(confirmed - removed, 0.0, None)
        shifted = np.zeros_like(confirmed)
        if lag < confirmed.size:
            shifted[lag:] = confirmed[:confirmed.size - lag]
        exposed = np.clip(confirmed - shifted, 0.0, active)
        infectious = active - exposed
        susceptible = np.clip(population - confirmed, 0.0, None)
        frame = pd.DataFrame({
            "date": self.raw_data["date"].to_numpy(),
            "day": np.arange(confirmed.size),
            "S": susceptible,
            "E": exposed,
            "I": infectious,
            "R": removed,
        })
        self.processed_data = frame
        return frame

    def observed_series(self):
        """Return observed daily arrays used for fitting and evaluation.

        Keys: ``S``, ``E``, ``I``, ``R`` and ``C`` (cumulative confirmed,
        equal to E + I + R).
        """
        if self.processed_data is None:
            raise RuntimeError("compute_compartments() has not been called")
        series = {key: self.processed_data[key].to_numpy(dtype=float)
                  for key in ("S", "E", "I", "R")}
        series["C"] = series["E"] + series["I"] + series["R"]
        return series

    def save_processed_files(self, out_dir):
        """Write s.txt, i.txt, r.txt and e.txt into ``out_dir``.

        Each file has a header and one ``date<TAB>value`` line per day.

        Returns
        -------
        dict
            Mapping from file name to written path.
        """
        if self.processed_data is None:
            raise RuntimeError("compute_compartments() has not been called")
        out_dir = Path(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        written = {}
        for file_stem, column in (("s", "S"), ("i", "I"), ("r", "R"), ("e", "E")):
            path = out_dir / f"{file_stem}.txt"
            try:
                with path.open("w", encoding="utf-8") as handle:
                    handle.write("# date\tvalue\n")
                    for date, value in zip(self.processed_data["date"],
                                           self.processed_data[column]):
                        date_text = pd.Timestamp(date).strftime("%Y-%m-%d")
                        handle.write(f"{date_text}\t{float(value):.4f}\n")
            except OSError as exc:
                raise ValueError(f"cannot write {path}: {exc}") from exc
            written[path.name] = str(path)
        return written
