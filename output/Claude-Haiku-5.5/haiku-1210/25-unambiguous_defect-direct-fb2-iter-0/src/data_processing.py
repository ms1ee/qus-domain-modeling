"""Loading, field matching, preprocessing and export of Hubei COVID-19 data."""

import logging
from pathlib import Path

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

FIELD_ALIASES = {
    "date": ["date", "日期", "time", "report_date", "dt", "数据日期",
             "报告日期"],
    "cumulative_confirmed": [
        "cumulative_confirmed", "confirmed_cumulative", "total_confirmed",
        "cumulative_confirmed_cases", "累计确诊", "累计确诊病例", "确诊",
        "confirmed", "ljqz"],
    "cumulative_deaths": [
        "cumulative_deaths", "total_deaths", "deaths", "death",
        "累计死亡", "累计死亡病例", "死亡", "ljsw"],
    "cumulative_recovered": [
        "cumulative_recovered", "total_recovered", "recovered",
        "discharged", "cured", "累计出院", "累计治愈", "出院", "治愈"],
}

# Keywords used when no exact alias matches (fuzzy fallback).
FIELD_KEYWORDS = {
    "date": ("date", "日期", "time"),
    "cumulative_confirmed": ("confirm", "确诊"),
    "cumulative_deaths": ("death", "died", "decease", "死亡"),
    "cumulative_recovered": ("recover", "discharg", "cure", "出院", "治愈"),
}
# Columns containing these describe daily or derived values, not cumulative.
EXCLUDE_KEYWORDS = ("new", "daily", "increase", "新增", "当日", "本日",
                    "rate", "ratio", "率")
# Preferred markers of cumulative (running total) columns.
PREFER_KEYWORDS = ("cumul", "total", "累计", "ljq", "ljs", "ljr", "ljz")

NUMERIC_FIELDS = ("cumulative_confirmed", "cumulative_deaths",
                  "cumulative_recovered")
KEY_FIELDS = ("date",) + NUMERIC_FIELDS
_IGNORED_CHARS = " _-\t/()（）[]【】:：.,"


def _normalize_name(name):
    """Lower-case a column name and drop separators for matching."""
    return "".join(ch for ch in str(name).lower().strip()
                   if ch not in _IGNORED_CHARS)


class DataProcessor:
    """Loads the raw epidemic Excel file and derives S, E, I and R series."""

    def __init__(self):
        self.raw_data = None
        self.field_mapping = {}
        self.anomalies = []

    def match_fields(self, columns):
        """Map standard field names to the file's column names.

        Pass 1 matches normalised aliases exactly (case, spaces, underscores
        and hyphens ignored). Pass 2 falls back to keyword matching, skipping
        daily/new-case columns and columns that fit more than one field.
        Each source column is used at most once. Every match and miss is
        logged.
        """
        columns = list(columns)
        normalized = {}
        for column in columns:
            normalized.setdefault(_normalize_name(column), column)

        mapping = {}
        used = set()
        # Pass 1: exact alias matches.
        for standard, aliases in FIELD_ALIASES.items():
            for alias in aliases:
                column = normalized.get(_normalize_name(alias))
                if column is not None and column not in used:
                    mapping[standard] = column
                    used.add(column)
                    logger.info("Matched field '%s' to column '%s' (alias)",
                                standard, column)
                    break

        # Pass 2: keyword fallback for fields still unmatched.
        for standard, keywords in FIELD_KEYWORDS.items():
            if standard in mapping:
                continue
            candidates = []
            for index, column in enumerate(columns):
                if column in used:
                    continue
                norm = _normalize_name(column)
                if any(word in norm for word in EXCLUDE_KEYWORDS):
                    continue
                if not any(word in norm for word in keywords):
                    continue
                other_fields = [
                    other for other, words in FIELD_KEYWORDS.items()
                    if other != standard and any(w in norm for w in words)]
                if other_fields:
                    continue
                prefer = any(word in norm for word in PREFER_KEYWORDS)
                candidates.append((0 if prefer else 1, index, column))
            if candidates:
                _, _, column = min(candidates)
                mapping[standard] = column
                used.add(column)
                logger.info("Matched field '%s' to column '%s' (keyword)",
                            standard, column)
            else:
                logger.warning("No column matched field '%s'", standard)

        self.field_mapping = mapping
        return mapping

    def load_raw_data(self, path):
        """Load the Excel file. Returns False and leaves raw_data None
        when the file cannot be read or required fields are missing.
        """
        self.raw_data = None
        path = Path(path)
        if not path.exists():
            logger.error("Data file not found: %s", path)
            return False
        try:
            df = pd.read_excel(path, engine="openpyxl")
        except Exception as exc:  # pylint: disable=broad-except
            logger.error("Cannot read Excel file %s: %s", path, exc)
            return False
        if df.empty:
            logger.error("Excel file %s contains no rows", path)
            return False
        logger.info("Loaded %d rows x %d columns from %s",
                    df.shape[0], df.shape[1], path)
        if df.shape[1] != 10:
            logger.warning("Expected 10 columns, found %d", df.shape[1])

        mapping = self.match_fields(df.columns)
        if "date" not in mapping or "cumulative_confirmed" not in mapping:
            logger.error("Required fields 'date' and "
                         "'cumulative_confirmed' could not be matched")
            return False
        df = df.rename(columns={col: std for std, col in mapping.items()})
        for missing in NUMERIC_FIELDS:
            if missing not in df.columns:
                logger.warning("Field '%s' missing; assuming zeros", missing)
                df[missing] = 0.0

        df["date"] = pd.to_datetime(df["date"], errors="coerce")
        bad_dates = int(df["date"].isna().sum())
        if bad_dates:
            logger.warning("Dropping %d rows with invalid dates", bad_dates)
            df = df.dropna(subset=["date"])
        for col in NUMERIC_FIELDS:
            df[col] = pd.to_numeric(df[col], errors="coerce")
            n_nan = int(df[col].isna().sum())
            if n_nan:
                logger.warning("Column '%s' has %d invalid values; "
                               "filled from previous day", col, n_nan)
            df[col] = df[col].ffill().fillna(0.0)
        if df.empty:
            logger.error("No valid rows remain after cleaning")
            return False

        df = df.sort_values("date").reset_index(drop=True)
        self.anomalies = []
        for col in NUMERIC_FIELDS:
            decreases = int((df[col].diff() < 0).sum())
            if decreases:
                message = (f"'{col}' decreases on {decreases} day(s); "
                           "replaced by its running maximum")
                logger.warning(message)
                self.anomalies.append(message)
                df[col] = df[col].cummax()
        self.raw_data = df
        return True

    def compute_daily_compartments(self, population, incubation_days=5):
        """Derive daily S, E, I and R counts.

        R = cumulative deaths + cumulative recovered.
        I = cumulative confirmed - R (active cases).
        E = new confirmed cases over the next ``incubation_days`` days.
        S = population - E - I - R (clipped at zero).
        """
        if self.raw_data is None:
            raise ValueError("no data loaded; call load_raw_data() first")
        population = float(population)
        if population <= 0:
            raise ValueError("population must be positive")
        k = int(incubation_days)
        if k < 1:
            raise ValueError("incubation_days must be at least 1")

        df = self.raw_data
        confirmed = df["cumulative_confirmed"].to_numpy(dtype=float)
        removed = (df["cumulative_deaths"].to_numpy(dtype=float)
                   + df["cumulative_recovered"].to_numpy(dtype=float))
        infectious = np.clip(confirmed - removed, 0.0, None)
        new_cases = np.clip(np.concatenate(([confirmed[0]],
                                            np.diff(confirmed))), 0.0, None)
        n = len(confirmed)
        exposed = np.zeros(n)
        for t in range(n):
            exposed[t] = new_cases[t + 1:t + 1 + k].sum()
        exposed = np.minimum(exposed,
                             np.clip(population - removed - infectious,
                                     0.0, None))
        susceptible = np.clip(population - exposed - infectious - removed,
                              0.0, None)
        daily = pd.DataFrame({
            "date": df["date"].to_numpy(),
            "S": susceptible,
            "E": exposed,
            "I": infectious,
            "R": removed,
        })
        return daily

    def save_processed_data(self, daily, output_dir):
        """Write s.txt, i.txt, r.txt and e.txt; returns their paths."""
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        paths = {}
        for column, filename in (("S", "s.txt"), ("I", "i.txt"),
                                 ("R", "r.txt"), ("E", "e.txt")):
            path = output_dir / filename
            values = daily[column].to_numpy(dtype=float)
            header = (f"Daily {column} compartment (Hubei COVID-19), "
                      f"{len(values)} days, one value per line")
            np.savetxt(path, values, fmt="%.4f", header=header)
            paths[column] = path
            logger.info("Wrote %s", path)
        return paths
