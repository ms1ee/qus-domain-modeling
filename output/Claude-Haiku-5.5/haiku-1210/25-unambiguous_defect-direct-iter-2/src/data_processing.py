"""Loading, cleaning and preprocessing of the Hubei COVID-19 data set."""

import logging
import os
import re

import numpy as np
import pandas as pd

from config import HUBEI_POPULATION, LATENT_LOOKAHEAD_DAYS
from io_utils import write_array_lines

logger = logging.getLogger(__name__)

KEY_FIELDS = ("date", "cumulative_confirmed", "cumulative_deaths",
              "cumulative_recovered")
NUMERIC_FIELDS = KEY_FIELDS[1:]

# Accepted column names (English and Chinese) for every key field.
FIELD_ALIASES = {
    "date": ["date", "time", "day", "日期", "报告日期", "统计日期"],
    "cumulative_confirmed": ["cumulative_confirmed", "cumulativeconfirmed",
                             "total_confirmed", "confirmed", "累计确诊",
                             "累计确诊病例", "累计确诊人数", "确诊累计"],
    "cumulative_deaths": ["cumulative_deaths", "cumulative_death",
                          "total_deaths", "deaths", "death", "累计死亡",
                          "累计死亡人数", "死亡"],
    "cumulative_recovered": ["cumulative_recovered", "cumulative_discharged",
                             "total_recovered", "recovered", "discharged",
                             "discharge", "cured", "累计出院", "累计出院人数",
                             "累计治愈", "出院", "治愈"],
}


def _normalize(label):
    """Lower-case a column label and strip separators and spaces."""
    return re.sub(r"[\s_\-./()（）]+", "", str(label)).lower()


class DataProcessor:
    """Reads the Excel data, matches columns and derives S/E/I/R series.

    Derived compartments (for N = population, L = latent look-ahead days,
    C = cumulative confirmed, D = removed = deaths + recovered):

    * S(t) = N - C(t + L)     (not yet confirmed by t + L)
    * E(t) = C(t + L) - C(t)  (confirmed within the latent window)
    * I(t) = C(t) - D(t)      (active infections)
    * R(t) = D(t)             (removed)

    so that S + E + I + R = N at every day.
    """

    def __init__(self):
        self.raw_data = None
        self.processed_data = None
        self.column_mapping = {}
        self.match_log = []
        self.integrity_messages = []

    # ------------------------------------------------------------------ input
    def load_raw_data(self, path):
        """Load the Excel file at ``path``.

        Returns True on success.  On failure returns False and leaves
        ``raw_data`` as None.
        """
        self.raw_data = None
        self.match_log = []
        self.integrity_messages = []
        if not path or not os.path.isfile(path):
            logger.error("Raw data file not found: %s", path)
            return False
        try:
            frame = pd.read_excel(path, engine="openpyxl")
        except Exception as exc:  # pandas/openpyxl raise many exception types
            logger.error("Cannot read Excel file %s: %s", path, exc)
            return False
        if frame.empty:
            logger.error("Excel file %s contains no data", path)
            return False
        matched = self._match_columns(frame)
        cleaned = self._clean(matched)
        if cleaned.empty:
            logger.error("No usable rows remain after cleaning %s", path)
            return False
        self.raw_data = cleaned
        logger.info("Loaded %d rows from %s", len(cleaned), path)
        return True

    def _note(self, message):
        """Record and log an integrity message."""
        self.integrity_messages.append(message)
        logger.warning(message)

    def _match_columns(self, frame):
        """Map arbitrary column names onto the key fields.

        Exact matches (after normalisation) are preferred; otherwise a
        column whose normalised name contains an alias is used.  Every match
        is logged in ``self.match_log``.
        """
        normalized = {col: _normalize(col) for col in frame.columns}
        used = set()
        mapping = {}
        for field, aliases in FIELD_ALIASES.items():
            norm_aliases = [_normalize(alias) for alias in aliases]
            match, method = None, ""
            for alias in norm_aliases:
                for col, norm in normalized.items():
                    if col not in used and norm == alias:
                        match, method = col, "exact"
                        break
                if match is not None:
                    break
            if match is None:
                for alias in norm_aliases:
                    for col, norm in normalized.items():
                        if col not in used and alias and alias in norm:
                            match, method = col, "partial"
                            break
                    if match is not None:
                        break
            if match is None:
                message = f"no column matches field '{field}'"
                self.match_log.append(message)
                logger.warning(message)
                continue
            used.add(match)
            mapping[field] = match
            message = f"field '{field}' <- column '{match}' ({method} match)"
            self.match_log.append(message)
            logger.info(message)
        self.column_mapping = mapping

        renamed = frame.rename(columns={col: field
                                        for field, col in mapping.items()})
        result = pd.DataFrame(index=renamed.index)
        for field in KEY_FIELDS:
            if field in renamed.columns:
                result[field] = renamed[field]
            else:
                result[field] = np.nan
        return result

    def _clean(self, frame):
        """Parse dates, coerce numbers, repair gaps and enforce monotonicity."""
        df = frame.dropna(how="all").copy()
        df["date"] = pd.to_datetime(df["date"], errors="coerce")
        bad_dates = int(df["date"].isna().sum())
        if bad_dates:
            self._note(f"dropped {bad_dates} rows with unparseable dates")
        df = df[df["date"].notna()].copy()

        for field in NUMERIC_FIELDS:
            df[field] = pd.to_numeric(df[field], errors="coerce").astype(float)
            negatives = df[field] < 0
            if negatives.any():
                self._note(f"{field}: {int(negatives.sum())} negative values "
                           "treated as missing")
                df.loc[negatives, field] = np.nan
            missing = int(df[field].isna().sum())
            if missing:
                self._note(f"{field}: {missing} missing values interpolated")

        df = df.sort_values("date")
        duplicates = int(df.duplicated("date", keep="last").sum())
        if duplicates:
            self._note(f"dropped {duplicates} duplicated dates")
        df = df.drop_duplicates("date", keep="last").reset_index(drop=True)
        if df.empty:
            return df[list(KEY_FIELDS)]

        for field in NUMERIC_FIELDS:
            df[field] = df[field].interpolate(limit_direction="both").fillna(0.0)
            values = df[field].to_numpy(dtype=float)
            fixed = np.maximum.accumulate(values)
            changed = int(np.sum(fixed != values))
            if changed:
                self._note(f"{field}: {changed} non-monotonic values corrected")
            df[field] = fixed
        return df[list(KEY_FIELDS)]

    # ----------------------------------------------------------- processing
    def preprocess(self, population=HUBEI_POPULATION,
                   lookahead=LATENT_LOOKAHEAD_DAYS):
        """Derive daily S, E, I and R values from the cumulative counts.

        Returns the DataFrame (columns: date, S, E, I, R) and stores it in
        ``self.processed_data``.
        """
        if self.raw_data is None:
            raise ValueError("no raw data loaded; call load_raw_data() first")
        if population <= 0:
            raise ValueError("population must be positive")
        if lookahead < 0:
            raise ValueError("lookahead must be non-negative")
        df = self.raw_data
        n = len(df)
        if n < 2:
            raise ValueError("at least two days of data are required")

        confirmed = df["cumulative_confirmed"].to_numpy(dtype=float)
        removed = (df["cumulative_deaths"]
                   + df["cumulative_recovered"]).to_numpy(dtype=float)
        future_index = np.minimum(np.arange(n) + lookahead, n - 1)
        future = confirmed[future_index]

        susceptible = population - future
        exposed = future - confirmed
        infected = confirmed - removed
        if np.any(susceptible < 0):
            self._note("S became negative and was clipped to zero")
        if np.any(infected < 0):
            self._note(f"{int(np.sum(infected < 0))} days with removed > "
                       "confirmed were clipped to I = 0")
        if np.any(exposed < 0):
            self._note("negative E values were clipped to zero")

        self.processed_data = pd.DataFrame({
            "date": df["date"].to_numpy(),
            "S": np.clip(susceptible, 0.0, None),
            "E": np.clip(exposed, 0.0, None),
            "I": np.clip(infected, 0.0, None),
            "R": np.clip(removed, 0.0, None),
        })
        return self.processed_data

    def processed_arrays(self):
        """Return the processed S, E, I, R series as numpy arrays."""
        if self.processed_data is None:
            raise ValueError("preprocess() has not been run")
        return {name: self.processed_data[name].to_numpy(dtype=float)
                for name in ("S", "E", "I", "R")}

    def save_processed(self, output_dir):
        """Write s.txt, i.txt, r.txt and e.txt (one value per day)."""
        if self.processed_data is None:
            raise ValueError("preprocess() has not been run")
        arrays = self.processed_arrays()
        first = pd.Timestamp(self.processed_data["date"].iloc[0]).date()
        last = pd.Timestamp(self.processed_data["date"].iloc[-1]).date()
        n_days = len(self.processed_data)
        paths = {}
        for name, filename in (("S", "s.txt"), ("I", "i.txt"),
                               ("R", "r.txt"), ("E", "e.txt")):
            header = (f"Daily {name} values, {n_days} days, "
                      f"{first} to {last}")
            paths[name] = write_array_lines(
                os.path.join(output_dir, filename), arrays[name],
                fmt="%.4f", header=header)
        return paths
