"""Loading, field matching, preprocessing and export of Hubei COVID-19 data."""

import difflib
import logging
import os
import re

import numpy as np
import pandas as pd

from config import HUBEI_POPULATION, INCUBATION_WINDOW_DAYS, PROCESSED_DATA_DIR

logger = logging.getLogger(__name__)

FIELD_ALIASES = {
    "date": (
        "date",
        "datetime",
        "report_date",
        "day",
        "time",
        "日期",
        "统计日期",
    ),
    "cumulative_confirmed": (
        "cumulative_confirmed",
        "total_confirmed",
        "confirmed",
        "confirmed_cases",
        "cum_confirmed",
        "累计确诊",
        "累计确诊病例",
        "确诊人数",
    ),
    "cumulative_deaths": (
        "cumulative_deaths",
        "total_deaths",
        "deaths",
        "death",
        "cum_deaths",
        "累计死亡",
        "死亡人数",
        "死亡",
    ),
    "cumulative_recovered": (
        "cumulative_recovered",
        "total_recovered",
        "recovered",
        "discharged",
        "discharges",
        "cured",
        "cum_recovered",
        "累计治愈",
        "累计出院",
        "出院人数",
        "治愈人数",
        "出院",
        "治愈",
    ),
}
REQUIRED_FIELDS = tuple(FIELD_ALIASES)
NUMERIC_FIELDS = ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
FUZZY_CUTOFF = 0.75
COMPARTMENTS = ("S", "E", "I", "R")


def _normalise(name):
    """Normalise a column name for matching: lower case, without separators."""
    return re.sub(r"[\s_\-.()（）]+", "", str(name)).lower()


def _parse_dates(series):
    """Convert a column to datetimes, accepting Excel serial numbers."""
    if pd.api.types.is_numeric_dtype(series):
        return pd.to_datetime(series, unit="D", origin="1899-12-30", errors="coerce")
    return pd.to_datetime(series, errors="coerce")


class DataProcessor:
    """Reads the epidemic Excel file and derives daily S, E, I, R compartments."""

    def __init__(self):
        """Create an empty processor."""
        self.raw_data = None
        self.daily_data = None
        self.column_mapping = {}

    def load_raw_data(self, path):
        """Load the Excel table and match its columns to the standard field names.

        Returns:
            True when the file was loaded, False (with raw_data left as None) otherwise.
        """
        if not path or not os.path.isfile(path):
            logger.error("Raw data file not found: %s", path)
            self.raw_data = None
            return False
        try:
            table = pd.read_excel(path, engine="openpyxl")
        except Exception as exc:  # any read failure is reported, not raised
            logger.error("Could not read %s: %s", path, exc)
            self.raw_data = None
            return False
        if table.empty:
            logger.error("Raw data file %s contains no rows", path)
            self.raw_data = None
            return False
        logger.info(
            "Loaded %d rows x %d columns from %s", table.shape[0], table.shape[1], path
        )
        table = self._match_columns(table)
        self.raw_data = self._check_integrity(table)
        return True

    def _match_columns(self, table):
        """Rename columns to standard field names using aliases and fuzzy matching."""
        normalised = {}
        for column in table.columns:
            normalised.setdefault(_normalise(column), column)
        used = set()
        mapping = {}
        for field, aliases in FIELD_ALIASES.items():
            chosen = None
            method = ""
            for alias in aliases:
                column = normalised.get(_normalise(alias))
                if column is not None and column not in used:
                    chosen, method = column, f"alias '{alias}'"
                    break
            if chosen is None:
                candidates = [key for key, col in normalised.items() if col not in used]
                close = difflib.get_close_matches(
                    _normalise(field), candidates, n=1, cutoff=FUZZY_CUTOFF
                )
                if close:
                    chosen, method = normalised[close[0]], f"fuzzy match '{close[0]}'"
            if chosen is None:
                logger.warning("No column matched required field '%s'", field)
                continue
            used.add(chosen)
            mapping[chosen] = field
            logger.info("Field match: column '%s' -> '%s' via %s", chosen, field, method)
        self.column_mapping = {field: column for column, field in mapping.items()}
        return table.rename(columns=mapping)

    def _check_integrity(self, table):
        """Clean the table: drop empty rows, parse dates, repair numeric fields."""
        initial_rows = len(table)
        table = table.dropna(how="all").copy()
        if len(table) != initial_rows:
            logger.warning("Dropped %d completely empty rows", initial_rows - len(table))
        if "date" in table.columns:
            table["date"] = _parse_dates(table["date"])
            bad_dates = int(table["date"].isna().sum())
            if bad_dates:
                logger.warning("%d rows have unreadable dates and were dropped", bad_dates)
            table = table.dropna(subset=["date"])
            table = table.sort_values("date").drop_duplicates("date", keep="last")
        else:
            logger.error("Required field 'date' is missing")
        for field in NUMERIC_FIELDS:
            if field not in table.columns:
                logger.error("Required field '%s' is missing", field)
                continue
            values = pd.to_numeric(table[field], errors="coerce")
            bad = int((values.isna() & table[field].notna()).sum())
            if bad:
                logger.warning("%d non-numeric values in '%s' were interpolated", bad, field)
            values = values.interpolate(limit_direction="both").fillna(0.0)
            decreases = int((values.diff() < 0).sum())
            if decreases:
                logger.warning(
                    "'%s' decreases on %d days; cumulative maximum enforced", field, decreases
                )
                values = values.cummax()
            table[field] = values
        table = table.reset_index(drop=True)
        logger.info("Integrity check complete: %d usable rows", len(table))
        return table

    def compute_daily_series(
        self, population=HUBEI_POPULATION, incubation_days=INCUBATION_WINDOW_DAYS
    ):
        """Compute the daily S, E, I, R series.

        Definitions:
            I = cumulative confirmed - deaths - recovered (active cases)
            R = deaths + recovered (removed)
            E = confirmations expected in the next `incubation_days` days (proxy)
            S = N - E - I - R (clipped at zero, with a warning when clipping occurs)

        Returns:
            pandas.DataFrame with columns date, S, E, I, R, new_confirmed.

        Raises:
            ValueError: when no data is loaded or required fields are missing.
        """
        if self.raw_data is None:
            raise ValueError("no raw data loaded")
        missing = [field for field in REQUIRED_FIELDS if field not in self.raw_data.columns]
        if missing:
            raise ValueError(f"missing required fields: {missing}")
        if population <= 0:
            raise ValueError("population must be positive")
        window = int(incubation_days)
        if window < 1:
            raise ValueError("incubation_days must be at least 1")

        confirmed = self.raw_data["cumulative_confirmed"].to_numpy(dtype=float)
        deaths = self.raw_data["cumulative_deaths"].to_numpy(dtype=float)
        recovered = self.raw_data["cumulative_recovered"].to_numpy(dtype=float)
        n_days = len(confirmed)
        new_cases = np.clip(np.diff(confirmed, prepend=confirmed[0]), 0.0, None)
        removed = deaths + recovered
        active = np.clip(confirmed - removed, 0.0, None)
        exposed = np.zeros(n_days)
        for day in range(n_days):
            exposed[day] = new_cases[day + 1: day + 1 + window].sum()
        susceptible = population - exposed - active - removed
        negative = int((susceptible < 0).sum())
        if negative:
            logger.warning("Susceptible count was negative on %d days and clipped", negative)
        susceptible = np.clip(susceptible, 0.0, None)

        self.daily_data = pd.DataFrame(
            {
                "date": self.raw_data["date"].to_numpy(),
                "S": susceptible,
                "E": exposed,
                "I": active,
                "R": removed,
                "new_confirmed": new_cases,
            }
        )
        logger.info("Computed daily S/E/I/R series for %d days", n_days)
        return self.daily_data

    def check_consistency(self, population=HUBEI_POPULATION):
        """Check that S+E+I+R equals N on every day and no value is negative.

        Returns:
            True when the daily series is consistent, False otherwise.
        """
        if self.daily_data is None:
            logger.error("Daily series has not been computed")
            return False
        values = self.daily_data[list(COMPARTMENTS)].to_numpy(dtype=float)
        deviation = np.max(np.abs(values.sum(axis=1) - population))
        non_negative = bool(np.all(values >= 0.0))
        consistent = bool(deviation <= 1e-6 * population) and non_negative
        if consistent:
            logger.info("Consistency check passed: S+E+I+R = N on every day")
        else:
            logger.warning(
                "Consistency check failed: max deviation %.3f, non-negative=%s",
                deviation,
                non_negative,
            )
        return consistent

    def export_text(self, output_dir=PROCESSED_DATA_DIR):
        """Write s.txt, e.txt, i.txt and r.txt (one 'date value' line per day).

        Returns:
            dict mapping compartment name to the written file path.

        Raises:
            ValueError: when the daily series has not been computed.
        """
        if self.daily_data is None:
            raise ValueError("compute_daily_series must run before export_text")
        os.makedirs(output_dir, exist_ok=True)
        dates = pd.to_datetime(self.daily_data["date"]).dt.strftime("%Y-%m-%d").tolist()
        paths = {}
        for compartment in COMPARTMENTS:
            path = os.path.join(output_dir, f"{compartment.lower()}.txt")
            values = self.daily_data[compartment].to_numpy(dtype=float)
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(f"# {compartment} daily values: date value\n")
                for date_label, value in zip(dates, values):
                    handle.write(f"{date_label} {value:.4f}\n")
            paths[compartment] = path
            logger.info("Wrote %s", path)
        return paths
