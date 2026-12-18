"""Loading, column matching and preprocessing of Hubei COVID-19 data (PRD 2.2).

Daily compartments are derived from cumulative counts:
    I(t) = C(t) - D(t) - Rc(t)              active infections
    R(t) = D(t) + Rc(t)                     deaths plus discharges
    E(t) = C(t + Te) - C(t)                 cases confirmed within the latent
                                            period Te (exposed proxy)
    S(t) = N - C(t) - E(t)                  remaining susceptible population
where C, D, Rc are cumulative confirmed, deaths and recovered counts.
"""

import logging
import re
from pathlib import Path

import numpy as np
import pandas as pd

from config import HUBEI_POPULATION
from data_management import write_text_mirrored

LOGGER = logging.getLogger(__name__)

FIELD_CANDIDATES = {
    "date": ["date", "日期", "time", "datetime", "report_date",
             "reportdate", "day"],
    "cumulative_confirmed": ["cumulative_confirmed", "cumulativeconfirmed",
                             "total_confirmed", "confirmed",
                             "confirmed_cases", "累计确诊", "累计确诊病例",
                             "确诊病例"],
    "cumulative_deaths": ["cumulative_deaths", "cumulativedeaths",
                          "total_deaths", "deaths", "death",
                          "累计死亡", "累计死亡病例", "死亡"],
    "cumulative_recovered": ["cumulative_recovered", "cumulativerecovered",
                             "recovered", "cured", "discharged", "discharges",
                             "累计出院", "累计出院病例", "累计治愈",
                             "出院", "治愈"],
}
REQUIRED_FIELDS = ("date", "cumulative_confirmed")
ALL_FIELDS = tuple(FIELD_CANDIDATES)
# Columns containing these tokens hold daily or current values, not cumulative.
EXCLUDE_TOKENS = ("new", "新增", "daily", "current", "现有", "现存")


def normalize_name(name):
    """Lower-case a column name and strip separators and brackets."""
    text = str(name).strip().lower()
    return re.sub(r"[\s_\-./\\()（）\[\]【】:：]+", "", text)


class DataProcessor:
    """Reads the epidemic workbook and derives daily S, E, I, R values."""

    def __init__(self):
        self.raw_data = None
        self.column_mapping = {}
        self.match_log = []
        self.daily_data = None

    def _log(self, message, warning=False):
        """Record a matching message both in memory and in the logger."""
        self.match_log.append(message)
        if warning:
            LOGGER.warning(message)
        else:
            LOGGER.info(message)

    def match_columns(self, columns):
        """Map standard field names to the workbook's column names.

        Exact (normalised) matches are tried first, then fuzzy substring
        matches. Returns a dict {standard_field: original_column}.
        """
        self.match_log = []
        mapping = {}
        normalized = {str(col): normalize_name(col) for col in columns}
        for field, candidates in FIELD_CANDIDATES.items():
            cands = [normalize_name(c) for c in candidates]
            found, method = None, ""
            for col, norm in normalized.items():
                if col in mapping.values():
                    continue
                if norm in cands:
                    found, method = col, "exact"
                    break
            if found is None:
                for col, norm in normalized.items():
                    if col in mapping.values() or not norm:
                        continue
                    if any(token in norm for token in EXCLUDE_TOKENS):
                        continue
                    if any(c and (c in norm or (len(norm) >= 3 and norm in c))
                           for c in cands):
                        found, method = col, "fuzzy"
                        break
            if found is None:
                self._log(f"no column matched field '{field}'", warning=True)
            else:
                mapping[field] = found
                self._log(f"matched field '{field}' <- column '{found}' ({method})")
        return mapping

    def load_raw_data(self, path):
        """Load the Excel workbook into ``raw_data``.

        Returns False (with raw_data left as None) when the file cannot be
        read or required fields are missing.
        """
        self.raw_data = None
        source = Path(path)
        if not source.exists():
            LOGGER.error("Raw data file not found: %s", source)
            return False
        try:
            frame = pd.read_excel(source, engine="openpyxl")
        except Exception as exc:  # pandas raises many exception types
            LOGGER.error("Cannot read %s: %s", source, exc)
            return False
        if frame.empty:
            LOGGER.error("Raw data file %s contains no rows", source)
            return False

        mapping = self.match_columns(frame.columns)
        missing = [f for f in REQUIRED_FIELDS if f not in mapping]
        if missing:
            LOGGER.error("Required fields missing from %s: %s", source, missing)
            return False

        table = pd.DataFrame(index=frame.index)
        for field in ALL_FIELDS:
            if field in mapping:
                table[field] = frame[mapping[field]]
            else:
                self._log(f"field '{field}' absent; filled with zeros", warning=True)
                table[field] = np.nan

        table["date"] = pd.to_datetime(table["date"], errors="coerce")
        for field in ALL_FIELDS[1:]:
            table[field] = pd.to_numeric(table[field], errors="coerce")
        bad_dates = int(table["date"].isna().sum())
        if bad_dates:
            LOGGER.warning("Dropping %d rows with invalid dates", bad_dates)
        table = table.dropna(subset=["date"])
        table = table.drop_duplicates(subset="date", keep="last")
        table = table.sort_values("date").reset_index(drop=True)
        if table.empty:
            LOGGER.error("No valid rows remain after date parsing")
            return False
        for field in ALL_FIELDS[1:]:
            table[field] = table[field].ffill().fillna(0.0)

        self.column_mapping = mapping
        self.raw_data = table
        LOGGER.info("Loaded %d rows from %s", len(table), source)
        return True

    def compute_daily_values(self, population=HUBEI_POPULATION, latent_days=5):
        """Derive daily S, E, I, R from the cumulative counts.

        Cumulative series are forced to be non-decreasing with a running
        maximum so that small reporting corrections do not produce negative
        daily values. Returns and stores the daily DataFrame.
        """
        if self.raw_data is None:
            raise ValueError("no raw data loaded")
        population = float(population)
        if not np.isfinite(population) or population <= 0:
            raise ValueError(f"population must be > 0, got {population}")
        latent_days = int(latent_days)
        if latent_days < 1:
            raise ValueError("latent_days must be >= 1")

        table = self.raw_data
        confirmed = np.maximum.accumulate(
            table["cumulative_confirmed"].to_numpy(dtype=float))
        deaths = np.maximum.accumulate(
            table["cumulative_deaths"].to_numpy(dtype=float))
        recovered = np.maximum.accumulate(
            table["cumulative_recovered"].to_numpy(dtype=float))

        n = confirmed.size
        ahead = np.minimum(np.arange(n) + latent_days, n - 1)
        exposed = np.maximum(confirmed[ahead] - confirmed, 0.0)
        infectious = np.maximum(confirmed - deaths - recovered, 0.0)
        removed = deaths + recovered
        susceptible = np.maximum(population - confirmed - exposed, 0.0)

        self.daily_data = pd.DataFrame({
            "date": table["date"].to_numpy(),
            "cumulative_confirmed": confirmed,
            "S": susceptible,
            "E": exposed,
            "I": infectious,
            "R": removed,
        })
        return self.daily_data

    def get_observations(self):
        """Return the daily arrays S, E, I, R and cumulative_confirmed."""
        if self.daily_data is None:
            raise ValueError("daily values have not been computed")
        keys = ("S", "E", "I", "R", "cumulative_confirmed")
        return {key: self.daily_data[key].to_numpy(dtype=float) for key in keys}

    def save_processed_data(self, directories):
        """Write s.txt, i.txt, r.txt, e.txt into every directory given."""
        if self.daily_data is None:
            raise ValueError("daily values have not been computed")
        dates = self.daily_data["date"].dt.strftime("%Y-%m-%d").tolist()
        written = []
        for filename, key in (("s.txt", "S"), ("i.txt", "I"),
                              ("r.txt", "R"), ("e.txt", "E")):
            lines = [f"date\t{key}"]
            lines += [f"{d}\t{v:.4f}" for d, v in zip(dates, self.daily_data[key])]
            text = "\n".join(lines) + "\n"
            paths = [Path(directory) / filename for directory in directories]
            written.extend(write_text_mirrored(text, paths))
        return written
