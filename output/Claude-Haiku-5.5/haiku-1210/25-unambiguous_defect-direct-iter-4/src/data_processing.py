"""Loading, cleaning and preprocessing of Hubei COVID-19 records."""

import logging
import re
from pathlib import Path

import numpy as np
import pandas as pd

from config import HUBEI_POPULATION, PROCESSED_DATA_DIR
from validation import REQUIRED_COLUMNS

logger = logging.getLogger(__name__)

# Accepted column-name variants for each key field (English and Chinese).
FIELD_ALIASES = {
    "date": ("date", "day", "report_date", "日期", "时间", "time"),
    "cumulative_confirmed": (
        "cumulative_confirmed", "cum_confirmed", "total_confirmed",
        "confirmed_cumulative", "累计确诊", "确诊累计", "ljqz", "confirmed",
    ),
    "cumulative_deaths": (
        "cumulative_deaths", "cum_deaths", "total_deaths", "deaths_cumulative",
        "累计死亡", "死亡累计", "ljsw", "deaths", "death",
    ),
    "cumulative_recovered": (
        "cumulative_recovered", "cum_recovered", "cumulative_discharged",
        "total_recovered", "累计治愈", "累计出院", "治愈累计", "出院累计",
        "ljzy", "recovered", "discharged", "discharges", "cured",
    ),
}

# Columns whose names contain these markers hold daily increments, not cumulative totals.
EXCLUDED_MARKERS = ("new", "daily", "新增", "increase", "incremental")


def _normalize(name):
    """Lower-case a column name and strip everything except letters, digits and CJK."""
    return re.sub(r"[^0-9a-z\u4e00-\u9fff]", "", str(name).lower())


class DataProcessor:
    """Load raw epidemic data, clean it and derive daily S, E, I, R series."""

    def __init__(self):
        self.raw_data = None
        self.daily_data = None
        self.match_log = []

    # ------------------------------------------------------------------
    # Loading
    # ------------------------------------------------------------------
    def _match_columns(self, columns):
        """Map key fields to the actual column names, logging every decision."""
        normalized = {col: _normalize(col) for col in columns}
        mapping = {}
        for field, aliases in FIELD_ALIASES.items():
            found = None
            # 1) exact match on the normalized name
            for alias in aliases:
                target = _normalize(alias)
                for col, norm in normalized.items():
                    if col not in mapping.values() and norm == target:
                        found = col
                        break
                if found is not None:
                    break
            # 2) substring match, ignoring daily-increment columns
            if found is None:
                for alias in aliases:
                    target = _normalize(alias)
                    for col, norm in normalized.items():
                        if col in mapping.values() or not target:
                            continue
                        if any(marker in norm for marker in EXCLUDED_MARKERS):
                            continue
                        if target in norm:
                            found = col
                            break
                    if found is not None:
                        break
            if found is not None:
                mapping[field] = found
                message = f"field '{field}' matched column '{found}'"
            else:
                message = f"field '{field}' has no matching column"
            self.match_log.append(message)
            logger.info(message)
        return mapping

    def load_raw_data(self, path):
        """Load the Excel file, match key fields and store a cleaned table.

        Returns False (leaving ``raw_data`` as None) if the file cannot be loaded
        or the required fields cannot be identified.
        """
        self.raw_data = None
        self.match_log = []
        path = Path(path)
        if not path.exists():
            logger.warning("data file not found: %s", path)
            return False
        try:
            frame = pd.read_excel(path, engine="openpyxl")
        except Exception as exc:  # any read failure must not crash the program
            logger.error("cannot read %s: %s", path, exc)
            return False
        if frame.empty:
            logger.error("data file %s contains no rows", path)
            return False
        mapping = self._match_columns(frame.columns)
        missing = [field for field in REQUIRED_COLUMNS if field not in mapping]
        if missing:
            logger.error("required fields not found in data: %s", missing)
            return False
        table = frame[[mapping[field] for field in REQUIRED_COLUMNS]].copy()
        table.columns = list(REQUIRED_COLUMNS)
        table = self._clean(table)
        if table.empty:
            logger.error("no valid rows remain after cleaning")
            return False
        self.raw_data = table
        logger.info("loaded %d rows of raw data from %s", len(table), path)
        return True

    def _clean(self, table):
        """Fix dates, coerce numbers, handle abnormal values and enforce monotonicity."""
        table = table.copy()
        table["date"] = pd.to_datetime(table["date"], errors="coerce")
        bad_dates = int(table["date"].isna().sum())
        if bad_dates:
            logger.warning("dropping %d rows with invalid dates", bad_dates)
        table = table.dropna(subset=["date"])
        for col in REQUIRED_COLUMNS[1:]:
            values = pd.to_numeric(table[col], errors="coerce").astype(float)
            negatives = int((values < 0).sum())
            if negatives:
                logger.warning("treating %d negative values in %s as missing", negatives, col)
                values[values < 0] = np.nan
            table[col] = values
        table = table.sort_values("date").drop_duplicates("date").reset_index(drop=True)
        for col in REQUIRED_COLUMNS[1:]:
            filled = table[col].interpolate(limit_direction="both").fillna(0.0)
            # cumulative counts can never decrease
            table[col] = np.maximum.accumulate(filled.to_numpy(dtype=float))
        return table

    # ------------------------------------------------------------------
    # Preprocessing
    # ------------------------------------------------------------------
    def compute_daily_series(self, population=HUBEI_POPULATION, incubation_days=5):
        """Derive daily S, E, I, R so that S + E + I + R = population.

        * S: population not yet confirmed (N - cumulative confirmed)
        * E: cases confirmed within the last ``incubation_days`` days (exposure proxy)
        * I: active cases that are not in the E window (confirmed - removed - E)
        * R: removed cases (cumulative deaths + cumulative recovered)
        """
        if self.raw_data is None:
            raise RuntimeError("no data loaded; call load_raw_data first")
        if population <= 0:
            raise ValueError("population must be positive")
        if incubation_days < 1:
            raise ValueError("incubation_days must be at least 1")
        frame = self.raw_data
        conf = frame["cumulative_confirmed"].to_numpy(dtype=float)
        removed = (frame["cumulative_deaths"] + frame["cumulative_recovered"]).to_numpy(dtype=float)
        n_rows = len(frame)
        lag = int(incubation_days)
        lagged = np.full(n_rows, conf[0])
        if lag < n_rows:
            lagged[lag:] = conf[:-lag]
        active_total = np.maximum(conf - removed, 0.0)
        recent = np.clip(conf - lagged, 0.0, None)
        exposed = np.minimum(recent, active_total)
        infectious = active_total - exposed
        recovered = conf - active_total
        susceptible = np.maximum(population - conf, 0.0)
        daily = pd.DataFrame({
            "date": frame["date"].to_numpy(),
            "S": susceptible,
            "E": exposed,
            "I": infectious,
            "R": recovered,
        })
        self.daily_data = daily
        return daily

    def write_text_outputs(self, daily=None, out_dir=PROCESSED_DATA_DIR):
        """Write s.txt, i.txt, r.txt and e.txt (one value per day)."""
        daily = self.daily_data if daily is None else daily
        if daily is None:
            raise RuntimeError("no daily series available")
        out_dir = Path(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        start = pd.Timestamp(daily["date"].min()).date()
        end = pd.Timestamp(daily["date"].max()).date()
        paths = []
        for column, filename in (("S", "s.txt"), ("I", "i.txt"), ("R", "r.txt"), ("E", "e.txt")):
            path = out_dir / filename
            np.savetxt(
                path,
                daily[column].to_numpy(dtype=float),
                fmt="%.4f",
                header=f"Daily {column} (one value per day), {start} to {end}, {len(daily)} rows",
            )
            paths.append(path)
        logger.info("wrote processed series to %s", out_dir)
        return paths
