"""Loading, cleaning and preprocessing of the Hubei COVID-19 Excel data."""

import datetime
import logging
import os
import re
import shutil
from dataclasses import dataclass

import numpy as np
import pandas as pd

from models._common import require_integer, require_number

logger = logging.getLogger(__name__)

EXPECTED_ROWS = 77
EXPECTED_COLUMNS = 10
SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
REQUIRED_FIELDS = ("date", "cumulative_confirmed")
NUMERIC_FIELDS = ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")

# Candidate column names per standard field, in priority order.
STANDARD_FIELDS = {
    "date": ("date", "日期", "time", "report_date", "datetime", "day"),
    "cumulative_confirmed": (
        "cumulative_confirmed", "cumulativeconfirmed", "total_confirmed",
        "confirmed", "累计确诊", "累计确诊病例", "确诊", "累计确诊人数",
    ),
    "cumulative_deaths": (
        "cumulative_deaths", "cumulativedeaths", "total_deaths", "deaths",
        "death", "累计死亡", "死亡",
    ),
    "cumulative_recovered": (
        "cumulative_recovered", "cumulativerecovered", "total_recovered",
        "recovered", "discharges", "discharge", "cured", "累计出院", "出院",
        "累计治愈", "治愈",
    ),
}

# Column names containing these tokens describe daily increments, not totals.
EXCLUDED_TOKENS = ("new", "daily", "increase", "新增", "每日")

_NORMALIZE_PATTERN = re.compile(r"[\s_\-\(\)\[\]（）【】/\\.:]")


@dataclass
class DataFieldMapping:
    """Mapping of a standard field to the source column that supplied it."""

    standard_field: str
    source_column: str
    match_log: str


def _normalize(text):
    return _NORMALIZE_PATTERN.sub("", str(text)).lower()


class DataProcessor:
    """Loads the epidemic Excel file and derives S, E, I, R series."""

    def __init__(self):
        self.raw_data = None
        self.field_mapping = []
        self.match_log = []
        self.integrity_report = {}
        self.source_path = None

    # ------------------------------------------------------------------ #
    # Column matching
    # ------------------------------------------------------------------ #
    def match_fields(self, columns):
        """Match source columns to standard fields; return {field: column}.

        Exact normalized matches are preferred; otherwise a substring match
        is accepted (excluding daily-increment columns). Every decision is
        appended to ``self.match_log``.
        """
        mapping = {}
        used = set()
        self.field_mapping = []
        normalized = {col: _normalize(col) for col in columns}
        for std_field, aliases in STANDARD_FIELDS.items():
            chosen, how = None, None
            for alias in aliases:
                target = _normalize(alias)
                for col in columns:
                    if col not in used and normalized[col] == target:
                        chosen, how = col, "exact"
                        break
                if chosen is not None:
                    break
            if chosen is None:
                for alias in aliases:
                    target = _normalize(alias)
                    if len(target) < 2:
                        continue
                    for col in columns:
                        if col in used:
                            continue
                        if any(tok in normalized[col] for tok in EXCLUDED_TOKENS):
                            continue
                        if target in normalized[col]:
                            chosen, how = col, "partial"
                            break
                    if chosen is not None:
                        break
            if chosen is not None:
                used.add(chosen)
                mapping[std_field] = chosen
                message = f"{std_field} <- '{chosen}' ({how} match)"
            else:
                message = f"{std_field} <- no matching column"
            self.match_log.append(message)
            logger.info("column match: %s", message)
            self.field_mapping.append(
                DataFieldMapping(std_field, chosen if chosen is not None else "", message)
            )
        return mapping

    # ------------------------------------------------------------------ #
    # Loading and cleaning
    # ------------------------------------------------------------------ #
    def load_raw_data(self, path):
        """Load the Excel file. Returns False (raw_data stays None) on failure."""
        self.raw_data = None
        self.match_log = []
        self.field_mapping = []
        self.integrity_report = {}
        self.source_path = path

        if not path or not os.path.isfile(path):
            logger.error("data file not found: %s", path)
            return False
        if os.path.splitext(path)[1].lower() not in SUPPORTED_EXTENSIONS:
            logger.error("unsupported data file type: %s", path)
            return False
        try:
            table = pd.read_excel(path)
        except Exception as exc:  # any read failure must not crash the program
            logger.error("could not read %s: %s", path, exc)
            return False
        if table.empty:
            logger.error("data file %s contains no rows", path)
            return False

        rows, cols = table.shape
        self.integrity_report["raw_rows"] = int(rows)
        self.integrity_report["raw_columns"] = int(cols)
        if rows != EXPECTED_ROWS or cols != EXPECTED_COLUMNS:
            logger.warning("expected %d x %d table, found %d x %d",
                           EXPECTED_ROWS, EXPECTED_COLUMNS, rows, cols)

        mapping = self.match_fields(list(table.columns))
        missing = [f for f in REQUIRED_FIELDS if f not in mapping]
        if missing:
            logger.error("required fields not found: %s", missing)
            return False

        df = pd.DataFrame({"date": pd.to_datetime(table[mapping["date"]], errors="coerce")})
        for field in NUMERIC_FIELDS:
            if field in mapping:
                df[field] = pd.to_numeric(table[mapping[field]], errors="coerce")
            else:
                logger.warning("optional field %s not found; treated as missing", field)
                df[field] = np.nan

        cleaned = self._clean(df)
        if cleaned is None:
            return False
        self.raw_data = cleaned
        return True

    def _clean(self, df):
        """Drop invalid rows, fix missing and negative values, enforce monotonicity."""
        report = self.integrity_report
        bad_dates = int(df["date"].isna().sum())
        if bad_dates:
            logger.warning("dropping %d rows with invalid dates", bad_dates)
            report["invalid_dates_dropped"] = bad_dates
        df = df.dropna(subset=["date"])
        if df.empty:
            logger.error("no valid rows after date cleaning")
            return None
        df = df.sort_values("date").drop_duplicates("date", keep="last")
        df = df.reset_index(drop=True)

        for field in NUMERIC_FIELDS:
            col = df[field].astype(float)
            missing = int(col.isna().sum())
            if missing:
                logger.warning("%s has %d missing values; interpolated", field, missing)
                report[f"{field}_missing"] = missing
            col = col.interpolate(limit_direction="both").fillna(0.0)
            negative = int((col < 0).sum())
            if negative:
                logger.warning("%s has %d negative values; clipped to 0", field, negative)
                report[f"{field}_negative"] = negative
                col = col.clip(lower=0.0)
            if not col.is_monotonic_increasing:
                logger.warning("%s is not non-decreasing; enforcing cumulative maximum", field)
                report[f"{field}_non_monotonic"] = True
                col = pd.Series(np.maximum.accumulate(col.to_numpy()), index=col.index)
            df[field] = col.round()

        report["rows_after_cleaning"] = int(len(df))
        report["date_start"] = str(df["date"].iloc[0].date())
        report["date_end"] = str(df["date"].iloc[-1].date())
        if len(df) != EXPECTED_ROWS:
            logger.warning("cleaned table has %d rows (expected %d)", len(df), EXPECTED_ROWS)
        return df

    # ------------------------------------------------------------------ #
    # Preprocessing
    # ------------------------------------------------------------------ #
    def compute_compartments(self, population, latent_days=7):
        """Derive daily S, E, I, R series.

        * R = cumulative deaths + cumulative recovered (removed)
        * I = cumulative confirmed - deaths - recovered (active infections)
        * E = cases confirmed within the next ``latent_days`` days (an
          approximation of people exposed but not yet confirmed)
        * S = N - cumulative confirmed - E, so that S + E + I + R = N
        """
        if self.raw_data is None:
            raise ValueError("no data loaded; call load_raw_data first")
        population = require_number("population", population, 0, strict=True)
        latent = require_integer("latent_days", latent_days, 0)

        df = self.raw_data
        confirmed = df["cumulative_confirmed"].to_numpy(dtype=float)
        deaths = df["cumulative_deaths"].to_numpy(dtype=float)
        recovered = df["cumulative_recovered"].to_numpy(dtype=float)
        n = confirmed.size

        exposed = np.zeros(n)
        for t in range(n):
            j = min(n - 1, t + latent)
            if j > t:
                exposed[t] = max(0.0, confirmed[j] - confirmed[t])

        infectious = np.clip(confirmed - deaths - recovered, 0.0, None)
        removed = deaths + recovered
        susceptible = population - confirmed - exposed
        if np.any(susceptible < 0):
            logger.warning("susceptible count negative on some days; clipped to 0")
            susceptible = np.clip(susceptible, 0.0, None)
        new_confirmed = np.diff(confirmed, prepend=confirmed[0])

        return pd.DataFrame({
            "date": df["date"].dt.strftime("%Y-%m-%d").to_numpy(),
            "S": susceptible,
            "E": exposed,
            "I": infectious,
            "R": removed,
            "new_confirmed": new_confirmed,
        })

    def save_compartments(self, table, out_dir):
        """Write data/s.txt, i.txt, r.txt, e.txt as tab-separated text."""
        os.makedirs(out_dir, exist_ok=True)
        paths = {}
        for key, filename in (("S", "s.txt"), ("I", "i.txt"), ("R", "r.txt"), ("E", "e.txt")):
            path = os.path.join(out_dir, filename)
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("date\tvalue\n")
                for day, value in zip(table["date"], table[key]):
                    handle.write(f"{day}\t{float(value):.4f}\n")
            paths[key] = path
        logger.info("saved compartment files to %s", out_dir)
        return paths


def backup_file(path, backup_dir):
    """Copy ``path`` into ``backup_dir`` with a timestamp suffix."""
    if not path or not os.path.isfile(path):
        return None
    os.makedirs(backup_dir, exist_ok=True)
    stem, ext = os.path.splitext(os.path.basename(path))
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    target = os.path.join(backup_dir, f"{stem}_{stamp}{ext}")
    shutil.copy2(path, target)
    logger.info("backed up %s to %s", path, target)
    return target
