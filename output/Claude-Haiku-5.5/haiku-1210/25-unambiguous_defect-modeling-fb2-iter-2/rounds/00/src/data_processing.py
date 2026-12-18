"""Data loading, column matching, preprocessing and export for Hubei COVID-19 data.

Daily compartment values are derived from the cumulative series:
    I(t) = confirmed(t) - deaths(t) - recovered(t)     (active infectious cases)
    R(t) = deaths(t) + recovered(t)                    (removed cases)
    E(t) = confirmed(t + L) - confirmed(t)             (cases confirmed within the
                                                        next L days, a proxy for
                                                        exposed individuals)
    S(t) = N - E(t) - I(t) - R(t)                      (remaining population)
"""

import difflib
import logging
import os

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

HUBEI_POPULATION = 58500000
DEFAULT_LATENT_DAYS = 5

FIELD_ALIASES = {
    "date": ("date", "day", "report_date", "time", "datetime", "日期"),
    "cumulative_confirmed": (
        "cumulative_confirmed", "confirmed", "confirmed_cases", "total_confirmed",
        "cum_confirmed", "cumulative_confirmed_cases", "累计确诊", "确诊",
    ),
    "cumulative_deaths": (
        "cumulative_deaths", "deaths", "death", "total_deaths", "cum_deaths",
        "cumulative_death", "累计死亡", "死亡",
    ),
    "cumulative_recovered": (
        "cumulative_recovered", "recovered", "discharges", "discharged", "discharge",
        "cured", "total_recovered", "cumulative_discharges", "cumulative_discharged",
        "累计治愈", "治愈", "出院", "累计出院",
    ),
}
REQUIRED_FIELDS = ("date", "cumulative_confirmed")
NUMERIC_FIELDS = ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")


def normalize_column_name(name):
    """Lower-case a column name and replace separators with underscores."""
    text = str(name).strip().lower()
    for separator in (" ", "-", "/", "."):
        text = text.replace(separator, "_")
    while "__" in text:
        text = text.replace("__", "_")
    return text.strip("_")


def match_columns(columns):
    """Map raw column names to standard field names.

    Exact alias matches are preferred; otherwise a fuzzy match (difflib ratio
    >= 0.8) is used.

    Returns:
        (mapping, log): mapping is {raw column: standard field}; log is a list
        of human-readable matching messages.
    """
    mapping = {}
    log = []
    for standard, aliases in FIELD_ALIASES.items():
        matched = False
        for column in columns:
            if column in mapping:
                continue
            if normalize_column_name(column) in aliases:
                mapping[column] = standard
                log.append(f"exact match: '{column}' -> '{standard}'")
                matched = True
                break
        if not matched:
            for column in columns:
                if column in mapping:
                    continue
                close = difflib.get_close_matches(
                    normalize_column_name(column), aliases, n=1, cutoff=0.8
                )
                if close:
                    mapping[column] = standard
                    log.append(
                        f"fuzzy match: '{column}' -> '{standard}' (alias '{close[0]}')"
                    )
                    matched = True
                    break
        if not matched:
            log.append(f"no column matched standard field '{standard}'")
    return mapping, log


class DataProcessor:
    """Loads the Excel data source and produces standardized daily series."""

    def __init__(self):
        self.raw_data = None
        self.source_path = None
        self.match_log = []
        self.row_count = 0
        self.column_count = 0

    def load_raw_data(self, path):
        """Load and standardize the Excel file.

        The resulting ``raw_data`` DataFrame has the columns "date",
        "cumulative_confirmed", "cumulative_deaths" and "cumulative_recovered".
        Missing optional fields are filled with zeros; missing values are
        forward-filled; negative values are clipped; cumulative series are
        forced to be non-decreasing.

        Returns:
            bool: False (raw_data stays None) if the file cannot be loaded.
        """
        self.raw_data = None
        self.match_log = []
        if not path or not os.path.isfile(path):
            message = f"data file not found: {path}"
            logger.error(message)
            self.match_log.append(message)
            return False
        try:
            frame = pd.read_excel(path, engine="openpyxl")
        except Exception as exc:  # any read failure must not crash the program
            logger.error("cannot read %s: %s", path, exc)
            self.match_log.append(f"cannot read {path}: {exc}")
            return False

        self.source_path = path
        self.row_count, self.column_count = frame.shape
        if frame.empty:
            logger.error("data file %s contains no rows", path)
            return False

        mapping, log = match_columns(list(frame.columns))
        self.match_log.extend(log)
        for line in log:
            logger.info(line)
        if not all(field in mapping.values() for field in REQUIRED_FIELDS):
            logger.error("required fields missing: %s", REQUIRED_FIELDS)
            self.match_log.append("required fields missing; load aborted")
            return False

        renamed = frame.rename(columns=mapping)
        table = pd.DataFrame(index=renamed.index)
        table["date"] = pd.to_datetime(renamed["date"], errors="coerce")
        for field in NUMERIC_FIELDS:
            if field in renamed.columns:
                table[field] = pd.to_numeric(renamed[field], errors="coerce")
            else:
                table[field] = np.nan
                message = f"optional field '{field}' not found; filled with zeros"
                logger.warning(message)
                self.match_log.append(message)

        bad_dates = int(table["date"].isna().sum())
        if bad_dates:
            message = f"dropped {bad_dates} rows with invalid dates"
            logger.warning(message)
            self.match_log.append(message)
        table = table.dropna(subset=["date"]).sort_values("date").reset_index(drop=True)
        if table.empty:
            return False

        for field in NUMERIC_FIELDS:
            missing = int(table[field].isna().sum())
            table[field] = table[field].ffill().fillna(0.0)
            negatives = int((table[field] < 0).sum())
            table[field] = table[field].clip(lower=0.0)
            cumulative = table[field].cummax()
            corrections = int((cumulative != table[field]).sum())
            table[field] = cumulative
            if missing or negatives or corrections:
                message = (f"'{field}': {missing} missing filled, {negatives} negative "
                           f"clipped, {corrections} non-monotone values corrected")
                logger.warning(message)
                self.match_log.append(message)

        self.raw_data = table
        return True

    def compute_daily_values(self, population=HUBEI_POPULATION,
                             latent_days=DEFAULT_LATENT_DAYS):
        """Compute daily S, E, I, R values.

        Args:
            population: total population N.
            latent_days: horizon L (days) used for the exposed proxy.

        Returns:
            pandas.DataFrame with columns date, S, E, I, R.

        Raises:
            RuntimeError: if no data has been loaded.
        """
        if self.raw_data is None:
            raise RuntimeError("no data loaded; call load_raw_data first")
        if population <= 0:
            raise ValueError("population must be positive")
        if latent_days < 0:
            raise ValueError("latent_days must be >= 0")
        df = self.raw_data
        confirmed = df["cumulative_confirmed"].to_numpy(dtype=float)
        deaths = df["cumulative_deaths"].to_numpy(dtype=float)
        recovered = df["cumulative_recovered"].to_numpy(dtype=float)
        n = len(confirmed)
        infectious = np.clip(confirmed - deaths - recovered, 0.0, None)
        removed = deaths + recovered
        horizon = int(latent_days)
        future = np.concatenate([confirmed[horizon:], np.repeat(confirmed[-1], horizon)])[:n]
        exposed = np.clip(future - confirmed, 0.0, None)
        susceptible = np.clip(population - exposed - infectious - removed, 0.0, None)
        return pd.DataFrame({
            "date": df["date"].to_numpy(),
            "S": susceptible,
            "E": exposed,
            "I": infectious,
            "R": removed,
        })

    @staticmethod
    def save_table(frame, path):
        """Save a DataFrame as xlsx, csv or tab-separated text (by extension)."""
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        extension = os.path.splitext(path)[1].lower()
        if extension == ".xlsx":
            frame.to_excel(path, index=False, engine="openpyxl")
        elif extension == ".csv":
            frame.to_csv(path, index=False)
        elif extension == ".txt":
            frame.to_csv(path, index=False, sep="\t")
        else:
            raise ValueError(f"unsupported table format: {extension}")
        return path

    def save_processed_data(self, daily, output_dir):
        """Write s.txt, i.txt, r.txt and e.txt (one value per day per line).

        Returns:
            dict mapping "s", "i", "r", "e" to the written file paths.
        """
        os.makedirs(output_dir, exist_ok=True)
        paths = {}
        for name, column in (("s", "S"), ("i", "I"), ("r", "R"), ("e", "E")):
            path = os.path.join(output_dir, f"{name}.txt")
            values = daily[column].to_numpy(dtype=float)
            with open(path, "w", encoding="utf-8") as handle:
                for value in values:
                    handle.write(f"{value:.2f}\n")
            paths[name] = path
        self.save_table(daily, os.path.join(output_dir, "daily_values.csv"))
        return paths
