"""Real-data loading and preprocessing for Hubei COVID-19 data.

The loader matches column names flexibly (case, spacing, separators and a set
of common aliases, including Chinese labels) and records every match decision
in ``match_log``. Cleaned data are converted to daily compartment values
S, E, I, R and written as plain-text files.
"""

import logging
import re
from pathlib import Path

import numpy as np
import pandas as pd

from models.common import check_nonnegative, check_positive

logger = logging.getLogger(__name__)

TARGET_FIELDS = ("date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
REQUIRED_FIELDS = ("date", "cumulative_confirmed")
NUMERIC_FIELDS = ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")

COLUMN_ALIASES = {
    "date": ["date", "dates", "day", "report_date", "time", "日期", "时间"],
    "cumulative_confirmed": [
        "cumulative_confirmed", "cum_confirmed", "cumconfirmed", "total_confirmed",
        "confirmed_total", "confirmed", "ljqz", "累计确诊", "确诊",
    ],
    "cumulative_deaths": [
        "cumulative_deaths", "cum_deaths", "total_deaths", "deaths", "death",
        "累计死亡", "死亡",
    ],
    "cumulative_recovered": [
        "cumulative_recovered", "cum_recovered", "total_recovered", "recovered",
        "discharged", "discharges", "cured", "累计治愈", "治愈", "累计出院", "出院",
    ],
}

# Column names containing these words are not cumulative totals.
EXCLUDED_PARTIAL_WORDS = ("new", "daily", "increase", "rate", "ratio")
EXCEL_SUFFIXES = (".xlsx", ".xlsm", ".xls")


def normalize_name(name):
    """Normalise a column name: lower case, separators replaced by underscores."""
    text = str(name).strip().lower()
    return re.sub(r"[\s\-\./]+", "_", text)


def match_columns(columns):
    """Map target field names to source column names.

    Matching first tries exact normalised aliases, then substring matches
    (excluding columns such as 'new_confirmed' that are not cumulative).

    Returns:
        (mapping, log): mapping is {target: source}; log lists every decision.
    """
    normalized = {}
    for col in columns:
        normalized.setdefault(normalize_name(col), col)

    mapping = {}
    log = []
    used = set()
    for target in TARGET_FIELDS:
        aliases = [normalize_name(a) for a in COLUMN_ALIASES[target]]
        source = None
        method = None
        for alias in aliases:
            if alias in normalized and normalized[alias] not in used:
                source, method = normalized[alias], "exact"
                break
        if source is None:
            for norm, original in normalized.items():
                if original in used or any(w in norm for w in EXCLUDED_PARTIAL_WORDS):
                    continue
                if any(len(a) >= 3 and a in norm for a in aliases):
                    source, method = original, "partial"
                    break
        if source is None:
            log.append(f"{target}: no matching column found")
        else:
            mapping[target] = source
            used.add(source)
            log.append(f"{target}: matched column '{source}' ({method})")
    return mapping, log


class DataProcessor:
    """Load, clean and convert Hubei COVID-19 cumulative data."""

    def __init__(self):
        self.raw_data = None
        self.match_log = []
        self.daily = None

    def load_raw_data(self, path):
        """Load an Excel (or CSV) file.

        Returns:
            True on success. False if the file cannot be loaded or the required
            fields cannot be identified; raw_data is then None.
        """
        self.raw_data = None
        self.match_log = []
        file_path = Path(path)

        try:
            table = self._read_table(file_path)
        except Exception as exc:  # any I/O or parsing failure is reported, not raised
            logger.error("Cannot load data file %s: %s", file_path, exc)
            return False

        if table is None or table.empty:
            logger.error("Data file %s contains no rows.", file_path)
            return False

        mapping, log = match_columns(table.columns)
        self.match_log = log
        for line in log:
            logger.info("Column match: %s", line)

        missing = [f for f in REQUIRED_FIELDS if f not in mapping]
        if missing:
            logger.error("Required fields not found: %s", ", ".join(missing))
            return False

        table = table.rename(columns={src: tgt for tgt, src in mapping.items()})
        table = table[[f for f in TARGET_FIELDS if f in table.columns]].copy()
        for field in TARGET_FIELDS:
            if field not in table.columns:
                logger.warning("Optional field '%s' not found; defaulting to 0.", field)
                self.match_log.append(f"{field}: not found, defaulted to 0")
                table[field] = 0.0

        cleaned = self._clean(table)
        if cleaned is None or cleaned.empty:
            logger.error("No usable rows remain after cleaning %s.", file_path)
            return False
        self.raw_data = cleaned
        logger.info("Loaded %d rows from %s.", len(cleaned), file_path)
        return True

    @staticmethod
    def _read_table(file_path):
        if not file_path.exists():
            raise FileNotFoundError(f"file not found: {file_path}")
        suffix = file_path.suffix.lower()
        if suffix in EXCEL_SUFFIXES:
            return pd.read_excel(file_path)
        if suffix == ".csv":
            return pd.read_csv(file_path)
        raise ValueError(f"unsupported file type: {suffix}")

    def _clean(self, table):
        """Clean dates and numbers; enforce non-negative, non-decreasing totals."""
        df = table.copy()
        df["date"] = pd.to_datetime(df["date"], errors="coerce")
        bad_dates = int(df["date"].isna().sum())
        if bad_dates:
            logger.warning("Dropping %d rows with unreadable dates.", bad_dates)
            df = df.dropna(subset=["date"])
        df = df.sort_values("date").drop_duplicates("date", keep="last")

        for col in NUMERIC_FIELDS:
            df[col] = pd.to_numeric(df[col], errors="coerce")
        missing_values = int(df[list(NUMERIC_FIELDS)].isna().sum().sum())
        if missing_values:
            logger.warning("Filling %d missing numeric values (forward fill, then 0).",
                           missing_values)
        df[list(NUMERIC_FIELDS)] = df[list(NUMERIC_FIELDS)].ffill().fillna(0.0)

        for col in NUMERIC_FIELDS:
            negatives = int((df[col] < 0).sum())
            if negatives:
                logger.warning("%s: %d negative values set to 0.", col, negatives)
                df.loc[df[col] < 0, col] = 0.0
            running_max = df[col].cummax()
            corrected = int((running_max != df[col]).sum())
            if corrected:
                logger.warning("%s: %d decreasing values corrected (cumulative max).",
                               col, corrected)
                df[col] = running_max
        return df.reset_index(drop=True)

    def compute_daily_compartments(self, population, latent_days=5.0):
        """Derive daily S, E, I, R from the cumulative data.

        Definitions:
            I = cumulative confirmed - deaths - recovered (active cases)
            R = deaths + recovered
            E = new confirmed cases per day * latent_days (Little's law estimate
                of the number of exposed individuals)
            S = N - E - I - R

        Returns:
            pandas.DataFrame with columns date, S, E, I, R (also stored in self.daily).
        """
        if self.raw_data is None:
            raise RuntimeError("no data loaded; call load_raw_data() first")
        n_pop = check_positive("population", population)
        latent = check_nonnegative("latent_days", latent_days)

        df = self.raw_data
        confirmed = df["cumulative_confirmed"].to_numpy(dtype=float)
        deaths = df["cumulative_deaths"].to_numpy(dtype=float)
        recovered = df["cumulative_recovered"].to_numpy(dtype=float)

        new_cases = np.clip(np.diff(confirmed, prepend=0.0), 0.0, None)
        infectious = np.clip(confirmed - deaths - recovered, 0.0, None)
        removed = deaths + recovered
        exposed = new_cases * latent
        susceptible = n_pop - exposed - infectious - removed
        if np.any(susceptible < 0):
            logger.warning("Susceptible count negative on %d days; clipped to 0.",
                           int(np.sum(susceptible < 0)))
            susceptible = np.clip(susceptible, 0.0, None)

        self.daily = pd.DataFrame({
            "date": df["date"].to_numpy(),
            "S": susceptible,
            "E": exposed,
            "I": infectious,
            "R": removed,
        })
        return self.daily

    def save_processed(self, output_dir):
        """Write s.txt, i.txt, r.txt and e.txt (one value per day) to output_dir.

        Returns:
            dict mapping compartment name to the written file path.
        """
        if self.daily is None:
            raise RuntimeError("no daily compartments; call compute_daily_compartments() first")
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        files = {}
        for key, filename in (("S", "s.txt"), ("I", "i.txt"), ("R", "r.txt"), ("E", "e.txt")):
            target = out / filename
            np.savetxt(target, self.daily[key].to_numpy(dtype=float), fmt="%.6f")
            files[key] = str(target)
        logger.info("Processed data written to %s.", out)
        return files
