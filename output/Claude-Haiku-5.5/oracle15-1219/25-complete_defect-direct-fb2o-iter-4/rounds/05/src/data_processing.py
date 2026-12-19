"""Loading, validation and preprocessing of Hubei COVID-19 data.

The raw Excel table is mapped onto the key fields "date",
"cumulative_confirmed", "cumulative_deaths" and "cumulative_recovered".
Daily compartments are then derived:

  C = cumulative confirmed, D = cumulative deaths, Rc = cumulative recovered
  I(t) = C - D - Rc                     (active infectious cases)
  R(t) = D + Rc                         (removed cases)
  E(t) = C(t + L) - C(t)                (cases confirmed within the latent
                                         period L, i.e. recently exposed)
  S(t) = N - C(t) - E(t)                (remaining susceptible population)

With these definitions S + E + I + R = N whenever no clipping is needed.
"""

import logging
from pathlib import Path

import numpy as np
import pandas as pd

from validation import check_nonnegative, check_positive, sanitize_series

LOGGER = logging.getLogger("epidemic")

KEY_FIELDS = ("date", "cumulative_confirmed", "cumulative_deaths",
              "cumulative_recovered")
NUMERIC_FIELDS = KEY_FIELDS[1:]

_KEYWORDS = {
    "date": ("date", "日期"),
    "cumulative_confirmed": ("confirm", "确诊"),
    "cumulative_deaths": ("death", "死亡"),
    "cumulative_recovered": ("recover", "discharg", "cure", "出院", "治愈"),
}
_EXCLUDE = ("new", "新增", "daily", "每日", "当日", "rate", "率")

_SERIES_FILES = (("S", "s.txt"), ("I", "i.txt"), ("R", "r.txt"),
                 ("E", "e.txt"))


class DataProcessor:
    """Load, validate and transform the epidemic data table."""

    def __init__(self):
        self.raw_data = None
        self.column_map = {}
        self.messages = []

    def load_raw_data(self, path):
        """Load the Excel file and standardise the key columns.

        Returns True on success. On failure returns False and leaves
        ``raw_data`` as None.
        """
        self.raw_data = None
        self.column_map = {}
        self.messages = []
        try:
            frame = pd.read_excel(Path(path), engine="openpyxl")
        except Exception as exc:  # any read failure is reported, not raised
            LOGGER.error("cannot load %s: %s", path, exc)
            return False
        if frame is None or frame.empty:
            LOGGER.error("data file %s contains no rows", path)
            return False
        mapping = self._map_columns(frame.columns)
        if mapping is None:
            return False
        self.column_map = mapping
        table = frame[[mapping[field] for field in KEY_FIELDS]].copy()
        table.columns = list(KEY_FIELDS)
        table["date"] = pd.to_datetime(table["date"], errors="coerce")
        for field in NUMERIC_FIELDS:
            table[field] = pd.to_numeric(table[field], errors="coerce")
        table = self._check_integrity(table)
        if table.empty:
            LOGGER.error("no valid rows remain after integrity checks")
            return False
        self.raw_data = table.reset_index(drop=True)
        return True

    def _map_columns(self, columns):
        """Map key fields to the matching column names, or return None."""
        mapping = {}
        for field, keywords in _KEYWORDS.items():
            found = None
            for column in columns:
                name = str(column).lower()
                if column in mapping.values():
                    continue
                if field != "date" and any(e in name for e in _EXCLUDE):
                    continue
                if any(k in name for k in keywords):
                    found = column
                    break
            if found is None:
                LOGGER.error("required field '%s' not found in columns %s",
                             field, list(columns))
                return None
            mapping[field] = found
        return mapping

    def _check_integrity(self, table):
        """Drop invalid dates, fill gaps, enforce non-negative cumulatives."""
        before = len(table)
        table = table.dropna(subset=["date"])
        if len(table) < before:
            self.messages.append(
                f"dropped {before - len(table)} rows without a valid date")
        table = table.sort_values("date").drop_duplicates("date",
                                                          keep="last")
        for field in NUMERIC_FIELDS:
            missing = int(table[field].isna().sum())
            if missing:
                self.messages.append(
                    f"filled {missing} missing values in {field}")
            table[field] = table[field].ffill().bfill().fillna(0.0)
            negatives = int((table[field] < 0).sum())
            if negatives:
                self.messages.append(
                    f"clipped {negatives} negative values in {field}")
                table[field] = table[field].clip(lower=0.0)
            cummax = table[field].cummax()
            decreases = int((cummax != table[field]).sum())
            if decreases:
                self.messages.append(
                    f"enforced monotonic {field} at {decreases} points")
                table[field] = cummax
        for message in self.messages:
            LOGGER.warning("data check: %s", message)
        return table.reset_index(drop=True)

    def compute_compartments(self, population, latent_days=5):
        """Derive daily S, E, I, R series from the cumulative data.

        Returns a dict with "date", "S", "E", "I", "R" (arrays) and "N".
        """
        if self.raw_data is None:
            raise RuntimeError("no data loaded; call load_raw_data first")
        total = check_positive("population", population)
        lag = int(check_nonnegative("latent_days", latent_days))
        if lag < 1:
            raise ValueError("latent_days must be >= 1")
        cum_c = self.raw_data["cumulative_confirmed"].to_numpy(float)
        cum_d = self.raw_data["cumulative_deaths"].to_numpy(float)
        cum_r = self.raw_data["cumulative_recovered"].to_numpy(float)
        n_days = len(cum_c)
        idx = np.minimum(np.arange(n_days) + lag, n_days - 1)
        exposed = np.maximum(cum_c[idx] - cum_c, 0.0)
        infectious = np.maximum(cum_c - cum_d - cum_r, 0.0)
        removed = cum_d + cum_r
        susceptible = total - cum_c - exposed
        return {
            "date": self.raw_data["date"].to_numpy(),
            "N": total,
            "S": sanitize_series("S", susceptible),
            "E": sanitize_series("E", exposed),
            "I": sanitize_series("I", infectious),
            "R": sanitize_series("R", removed),
        }

    def save_processed_data(self, compartments, out_dir):
        """Write s.txt, i.txt, r.txt and e.txt (one value per line)."""
        out = Path(out_dir)
        out.mkdir(parents=True, exist_ok=True)
        written = []
        for name, filename in _SERIES_FILES:
            path = out / filename
            np.savetxt(path, np.asarray(compartments[name], dtype=float),
                       fmt="%.6f",
                       header=f"Daily {name} from Hubei cumulative data "
                              f"(one value per day)",
                       comments="# ")
            written.append(path)
        return written
