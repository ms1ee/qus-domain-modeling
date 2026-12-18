"""Loading, field matching, preprocessing and export of Hubei COVID-19 data.

The Excel file is read with pandas/openpyxl. Column names vary between sources,
so each key field is matched first by normalised exact alias and then by
keyword. Every decision is written to the log and kept in ``match_log``.

Daily compartments are derived as follows (documented assumptions):
    I(t) = C(t) - (D(t) + R_c(t))          active confirmed cases
    R(t) = D(t) + R_c(t)                   removed (recovered + deceased)
    E(t) = C(t + k) - C(t)                 cases that will be confirmed within the
                                           incubation window k (exposed proxy)
    S(t) = N - S... = N - I(t) - E(t) - R(t)
where C is cumulative confirmed, D cumulative deaths, R_c cumulative recovered
and k the incubation period in days.
"""

from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Tuple, Union

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

STANDARD_FIELDS = ("date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
REQUIRED_FIELDS = ("date", "cumulative_confirmed")
NUMERIC_FIELDS = ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")

EXACT_ALIASES: Dict[str, List[str]] = {
    "date": ["date", "day", "datetime", "time", "日期", "报告日期", "时间"],
    "cumulative_confirmed": ["cumulativeconfirmed", "cumconfirmed", "totalconfirmed",
                             "confirmed", "confirmedcases", "累计确诊", "累计确诊病例"],
    "cumulative_deaths": ["cumulativedeaths", "cumdeaths", "totaldeaths", "deaths",
                          "death", "累计死亡", "死亡"],
    "cumulative_recovered": ["cumulativerecovered", "cumulativedischarged", "cumrecovered",
                             "totalrecovered", "recovered", "discharged", "discharges",
                             "累计出院", "出院", "累计治愈", "治愈"],
}

KEYWORDS: Dict[str, List[str]] = {
    "date": ["date", "日期"],
    "cumulative_confirmed": ["confirm", "确诊"],
    "cumulative_deaths": ["death", "dead", "died", "死亡"],
    "cumulative_recovered": ["recover", "discharg", "cure", "出院", "治愈"],
}

# Columns describing daily increments or rates must not be matched to cumulative fields.
EXCLUDE_KEYWORDS = ["new", "daily", "新增", "每日", "当日", "rate", "ratio", "增"]


def _normalize(name: Any) -> str:
    """Lower-case a column name and strip spaces, underscores and punctuation."""
    return re.sub(r"[\s_\-\.\(\)（）]+", "", str(name)).lower()


def match_columns(columns: List[Any]) -> Tuple[Dict[Any, str], List[str]]:
    """Map raw column names to standard field names.

    Returns the mapping {raw_column: standard_field} and a list of log messages.
    """
    mapping: Dict[Any, str] = {}
    log: List[str] = []
    used = set()
    normalized = {col: _normalize(col) for col in columns}
    for field in STANDARD_FIELDS:
        chosen, method = None, None
        for col in columns:
            if col not in used and normalized[col] in EXACT_ALIASES[field]:
                chosen, method = col, "exact alias"
                break
        if chosen is None:
            for col in columns:
                name = normalized[col]
                if col in used or any(word in name for word in EXCLUDE_KEYWORDS):
                    continue
                if any(word in name for word in KEYWORDS[field]):
                    chosen, method = col, "keyword"
                    break
        if chosen is not None:
            mapping[chosen] = field
            used.add(chosen)
            log.append(f"matched column '{chosen}' -> '{field}' ({method})")
        else:
            log.append(f"no column matched standard field '{field}'")
    return mapping, log


class DataProcessor:
    """Load, check and preprocess the epidemic data table."""

    def __init__(self) -> None:
        self.raw_data: Optional[pd.DataFrame] = None
        self.processed: Optional[pd.DataFrame] = None
        self.match_log: List[str] = []

    def load_raw_data(self, path: Union[str, Path]) -> bool:
        """Read the Excel file and standardise its key columns.

        Returns True on success. On failure (missing file, unreadable workbook,
        empty sheet or missing required fields) returns False and leaves
        ``raw_data`` as None.
        """
        self.raw_data = None
        try:
            frame = pd.read_excel(path, engine="openpyxl")
        except FileNotFoundError:
            logger.error("Data file not found: %s", path)
            return False
        except Exception as exc:  # pandas/openpyxl raise many exception types
            logger.error("Could not read Excel file %s: %s", path, exc)
            return False
        if frame.empty:
            logger.error("Data file %s contains no rows", path)
            return False

        mapping, log = match_columns(list(frame.columns))
        self.match_log = log
        for line in log:
            logger.info("Field matching: %s", line)
        present = set(mapping.values())
        missing = [field for field in REQUIRED_FIELDS if field not in present]
        if missing:
            logger.error("Required fields missing from data: %s", missing)
            return False
        for field in NUMERIC_FIELDS:
            if field not in present:
                logger.warning("Optional field '%s' not found; it will be treated as 0", field)

        frame = frame.rename(columns=mapping)
        keep = [col for col in frame.columns if col in STANDARD_FIELDS]
        frame = frame[keep].copy()
        frame["date"] = pd.to_datetime(frame["date"], errors="coerce")
        invalid = int(frame["date"].isna().sum())
        if invalid:
            logger.warning("Dropping %d rows with unparseable dates", invalid)
        frame = frame.dropna(subset=["date"])
        for field in NUMERIC_FIELDS:
            if field in frame.columns:
                frame[field] = pd.to_numeric(frame[field], errors="coerce")
        frame = frame.sort_values("date").reset_index(drop=True)
        if frame.empty:
            logger.error("No valid rows remain after date parsing")
            return False
        self.raw_data = frame
        logger.info("Loaded %d rows from %s", len(frame), path)
        return True

    def preprocess(self, population: float, incubation_days: int = 5) -> pd.DataFrame:
        """Compute daily S, E, I, R series on a continuous daily calendar."""
        if self.raw_data is None:
            raise ValueError("no raw data loaded; call load_raw_data first")
        if population <= 0:
            raise ValueError("population must be positive")
        frame = self.raw_data.drop_duplicates(subset="date", keep="last").set_index("date")
        calendar = pd.date_range(frame.index.min(), frame.index.max(), freq="D")
        frame = frame.reindex(calendar)
        for field in NUMERIC_FIELDS:
            if field not in frame.columns:
                frame[field] = 0.0
            series = pd.to_numeric(frame[field], errors="coerce")
            series = series.interpolate(limit_direction="both").fillna(0.0).clip(lower=0.0)
            frame[field] = np.maximum.accumulate(series.to_numpy())

        confirmed = frame["cumulative_confirmed"].to_numpy(dtype=float)
        removed = (frame["cumulative_deaths"].to_numpy(dtype=float)
                   + frame["cumulative_recovered"].to_numpy(dtype=float))
        infectious = np.clip(confirmed - removed, 0.0, None)
        k = max(int(incubation_days), 0)
        if k > 0:
            future = np.concatenate([confirmed[k:], np.full(k, confirmed[-1])])
        else:
            future = confirmed
        exposed = np.clip(future - confirmed, 0.0, None)
        susceptible = np.clip(population - infectious - removed - exposed, 0.0, None)

        if np.any(infectious + removed + exposed > population):
            logger.warning("Compartments exceed the assumed population %.0f on some days",
                           population)
        self.processed = pd.DataFrame({
            "date": calendar,
            "S": susceptible,
            "E": exposed,
            "I": infectious,
            "R": removed,
            "cumulative_confirmed": confirmed,
            "cumulative_deaths": frame["cumulative_deaths"].to_numpy(dtype=float),
            "cumulative_recovered": frame["cumulative_recovered"].to_numpy(dtype=float),
        })
        logger.info("Preprocessed %d daily records", len(self.processed))
        return self.processed

    def get_series(self) -> Dict[str, np.ndarray]:
        """Return the processed series as arrays: time (days from first date), S, E, I, R."""
        if self.processed is None:
            raise ValueError("call preprocess() before get_series()")
        return {
            "time": np.arange(len(self.processed), dtype=float),
            "S": self.processed["S"].to_numpy(dtype=float),
            "E": self.processed["E"].to_numpy(dtype=float),
            "I": self.processed["I"].to_numpy(dtype=float),
            "R": self.processed["R"].to_numpy(dtype=float),
        }

    def save_processed(self, output_dir: Union[str, Path]) -> Dict[str, Path]:
        """Write s.txt, i.txt, r.txt and e.txt (one value per line) into ``output_dir``."""
        if self.processed is None:
            raise ValueError("call preprocess() before save_processed()")
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        paths: Dict[str, Path] = {}
        for file_stem, column in (("s", "S"), ("i", "I"), ("r", "R"), ("e", "E")):
            path = output_dir / f"{file_stem}.txt"
            np.savetxt(path, self.processed[column].to_numpy(dtype=float), fmt="%.6f",
                       header=f"Daily {column} for Hubei Province, one value per day",
                       comments="# ")
            paths[file_stem] = path
        logger.info("Saved processed series to %s", output_dir)
        return paths
