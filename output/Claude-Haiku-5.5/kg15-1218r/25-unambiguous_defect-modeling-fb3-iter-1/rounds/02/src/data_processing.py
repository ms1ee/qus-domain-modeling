"""Loading, matching, preprocessing and export of Hubei COVID-19 data.

The raw Excel table is standardised to the columns ``date``,
``cumulative_confirmed``, ``cumulative_deaths`` and ``cumulative_recovered``.
Daily compartments S, E, I and R are derived from these cumulative series.
"""

import logging
import os
import re

import numpy as np
import pandas as pd

from io_utils import ensure_parent_dir
from validation import check_data_integrity

logger = logging.getLogger(__name__)

REQUIRED_FIELDS = ("date", "cumulative_confirmed")
NUMERIC_FIELDS = ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")

COLUMN_ALIASES = {
    "date": ["date", "日期", "时间", "time", "day", "report_date"],
    "cumulative_confirmed": ["cumulative_confirmed", "cumconfirmed", "confirmed",
                             "totalconfirmed", "累计确诊", "累计确诊病例", "确诊"],
    "cumulative_deaths": ["cumulative_deaths", "cumdeaths", "deaths", "death",
                          "totaldeaths", "累计死亡", "死亡"],
    "cumulative_recovered": ["cumulative_recovered", "cumrecovered", "recovered",
                             "recovery", "discharges", "discharge", "cured",
                             "累计治愈", "累计出院", "治愈", "出院"],
}

# Columns describing daily increments are never matched to cumulative fields.
EXCLUDED_KEYWORDS = ("new", "daily", "新增", "每日", "当日")


def _normalise(name):
    """Lower-case a column name and strip separators and brackets."""
    return re.sub(r"[\s_\-\(\)（）]", "", str(name)).lower()


class DataProcessor:
    """Load raw epidemic data and derive daily S, E, I, R series."""

    def __init__(self):
        self.raw_data = None
        self.match_log = []

    def _match_columns(self, columns):
        """Map standard field names to the actual column names in the file.

        Exact (normalised) matches are preferred; otherwise a containment match
        is used, excluding columns that describe daily increments.
        """
        mapping = {}
        used = set()
        normalised = {col: _normalise(col) for col in columns}
        for field, aliases in COLUMN_ALIASES.items():
            chosen = None
            reason = ""
            for alias in aliases:
                for col, norm in normalised.items():
                    if col not in used and norm == _normalise(alias):
                        chosen, reason = col, f"exact match with alias '{alias}'"
                        break
                if chosen:
                    break
            if chosen is None:
                for alias in aliases:
                    alias_norm = _normalise(alias)
                    if len(alias_norm) < 2:
                        continue
                    for col, norm in normalised.items():
                        if col in used or any(k in norm for k in EXCLUDED_KEYWORDS):
                            continue
                        if alias_norm in norm:
                            chosen, reason = col, f"partial match with alias '{alias}'"
                            break
                    if chosen:
                        break
            if chosen is not None:
                mapping[field] = chosen
                used.add(chosen)
                message = f"field '{field}' <- column '{chosen}' ({reason})"
                self.match_log.append(message)
                logger.info("Column matching: %s", message)
            else:
                message = f"field '{field}' not found among columns {list(columns)}"
                self.match_log.append(message)
                logger.warning("Column matching: %s", message)
        return mapping

    def load_raw_data(self, path):
        """Load the Excel file and standardise its columns.

        Returns
        -------
        bool
            True on success. False (with ``raw_data`` left as None) if the file
            cannot be read or the required fields are missing.
        """
        self.raw_data = None
        self.match_log = []
        if not path or not os.path.isfile(path):
            logger.error("Data file not found: %s", path)
            return False
        try:
            frame = pd.read_excel(path, engine="openpyxl")
        except Exception as exc:  # any read failure must not crash the program
            logger.error("Could not read Excel file %s: %s", path, exc)
            return False
        if frame.empty:
            logger.error("Excel file %s contains no rows", path)
            return False
        frame.columns = [str(col) for col in frame.columns]
        mapping = self._match_columns(list(frame.columns))
        missing = [field for field in REQUIRED_FIELDS if field not in mapping]
        if missing:
            logger.error("Required fields missing from data: %s", missing)
            return False

        standard = pd.DataFrame()
        standard["date"] = pd.to_datetime(frame[mapping["date"]], errors="coerce")
        for field in NUMERIC_FIELDS:
            if field in mapping:
                standard[field] = pd.to_numeric(frame[mapping[field]], errors="coerce")
            else:
                logger.warning("Field '%s' missing; filled with zeros", field)
                standard[field] = np.nan

        invalid_dates = int(standard["date"].isna().sum())
        if invalid_dates:
            logger.warning("Dropping %d rows with invalid dates", invalid_dates)
        standard = standard.dropna(subset=["date"])
        if standard.empty:
            logger.error("No valid rows remain after date parsing")
            return False

        for field in NUMERIC_FIELDS:
            missing_values = int(standard[field].isna().sum())
            if missing_values:
                logger.warning("Field '%s' has %d missing values; forward-filled", field, missing_values)
            standard[field] = standard[field].ffill().fillna(0.0)
            negatives = int((standard[field] < 0).sum())
            if negatives:
                logger.warning("Field '%s' has %d negative values; clipped to 0", field, negatives)
                standard[field] = standard[field].clip(lower=0.0)

        standard = standard.sort_values("date").drop_duplicates("date").reset_index(drop=True)
        for issue in check_data_integrity(standard, list(REQUIRED_FIELDS)):
            logger.warning("Data integrity: %s", issue)
        self.raw_data = standard
        logger.info("Loaded %d rows of epidemic data from %s", len(standard), path)
        return True

    def compute_daily_seir(self, population, incubation_days=5):
        """Derive daily S, E, I, R series from the cumulative data.

        Definitions:
            R = cumulative deaths + cumulative recovered (removed population)
            I = cumulative confirmed - R (active cases)
            E = confirmed cases that appear within the next ``incubation_days``
                days (approximation of people infected but not yet detected)
            S = population - E - I - R (clipped at zero)

        Returns
        -------
        pandas.DataFrame
            Columns: date, S, E, I, R, new_cases.
        """
        if self.raw_data is None:
            raise ValueError("no data loaded; call load_raw_data() first")
        if population <= 0:
            raise ValueError("population must be positive")
        if incubation_days < 0:
            raise ValueError("incubation_days must be >= 0")
        frame = self.raw_data
        confirmed = np.maximum.accumulate(frame["cumulative_confirmed"].to_numpy(dtype=float))
        removed = (frame["cumulative_deaths"].to_numpy(dtype=float)
                   + frame["cumulative_recovered"].to_numpy(dtype=float))
        removed = np.minimum(removed, confirmed)
        infectious = np.clip(confirmed - removed, 0.0, None)
        new_cases = np.diff(confirmed, prepend=0.0)
        cumulative_new = np.concatenate([[0.0], np.cumsum(new_cases)])
        n = len(confirmed)
        exposed = np.zeros(n)
        for t in range(n):
            lo = min(t + 1, n)
            hi = min(t + 1 + int(incubation_days), n)
            exposed[t] = cumulative_new[hi] - cumulative_new[lo]
        susceptible = np.clip(population - exposed - infectious - removed, 0.0, None)
        daily = pd.DataFrame({
            "date": frame["date"].to_numpy(),
            "S": susceptible,
            "E": exposed,
            "I": infectious,
            "R": removed,
            "new_cases": new_cases,
        })
        return daily

    def save_processed_series(self, daily, out_dir):
        """Write s.txt, i.txt, r.txt and e.txt (one value per day) to ``out_dir``.

        Returns
        -------
        dict
            Mapping of compartment name to written file path.
        """
        os.makedirs(out_dir, exist_ok=True)
        paths = {}
        first = pd.Timestamp(daily["date"].iloc[0]).date()
        last = pd.Timestamp(daily["date"].iloc[-1]).date()
        for file_stem, column in (("s", "S"), ("i", "I"), ("r", "R"), ("e", "E")):
            path = os.path.join(out_dir, f"{file_stem}.txt")
            ensure_parent_dir(path)
            header = f"Daily {column} values, Hubei Province, {first} to {last}, one value per line"
            np.savetxt(path, daily[column].to_numpy(dtype=float), fmt="%.6f", header=header)
            paths[column] = path
            logger.info("Saved processed series %s", path)
        return paths

    def save_raw_excel(self, path):
        """Store the standardised raw table as an Excel file."""
        if self.raw_data is None:
            raise ValueError("no data loaded")
        ensure_parent_dir(path)
        self.raw_data.to_excel(path, index=False, engine="openpyxl")
        return path
