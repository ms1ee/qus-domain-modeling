"""Loading, column matching, cleaning and preprocessing of Hubei COVID-19 data."""

import logging
import os
import re
from dataclasses import dataclass

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

# Standard field name -> accepted column name variants (normalised before matching).
STANDARD_FIELDS = {
    "date": ["date", "日期", "time", "report_date", "reportdate", "day"],
    "cumulative_confirmed": [
        "cumulative_confirmed", "cumulative confirmed", "total_confirmed",
        "confirmed", "confirmed_cases", "累计确诊", "累计确诊病例", "确诊",
    ],
    "cumulative_deaths": [
        "cumulative_deaths", "total_deaths", "deaths", "death", "累计死亡", "死亡",
    ],
    "cumulative_recovered": [
        "cumulative_recovered", "cumulative_discharges", "discharges", "discharge",
        "recovered", "cured", "累计出院", "出院", "累计治愈", "治愈",
    ],
}
REQUIRED_FIELDS = ("date", "cumulative_confirmed")
NUMERIC_FIELDS = ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
DEFAULT_POPULATION = 58_500_000


@dataclass
class ColumnMapping:
    """Record of how one standard field was matched to a source column."""

    standardName: str
    sourceColumnName: str
    matchLog: str


def _normalize(name):
    """Lower-case a column name and strip spaces, underscores and punctuation."""
    return re.sub(r"[\W_]+", "", str(name).strip().lower())


def _find_column(normalized, aliases, used):
    """Return (column, reason) for the first unused column matching an alias."""
    alias_norms = [_normalize(alias) for alias in aliases]
    for alias in alias_norms:
        for column, norm in normalized.items():
            if column not in used and norm == alias:
                return column, f"exact match on alias '{alias}'"
    for alias in alias_norms:
        if not alias:
            continue
        for column, norm in normalized.items():
            if column not in used and alias in norm:
                return column, f"partial match: alias '{alias}' found in '{norm}'"
    return None, "no matching column found"


class DataProcessor:
    """Loads and preprocesses the epidemic Excel file."""

    def __init__(self):
        self.raw_data = None
        self.column_mappings = []
        self.source_path = None
        self.source_shape = (0, 0)

    def load_raw_data(self, path):
        """Load the Excel file and standardise its key fields.

        Returns True on success. On failure the function logs the reason,
        leaves raw_data as None and returns False.
        """
        self.raw_data = None
        self.column_mappings = []
        if not path or not os.path.isfile(path):
            logger.error("Data file not found: %s", path)
            return False
        try:
            table = pd.read_excel(path, engine="openpyxl")
        except Exception as exc:  # any read problem must not crash the program
            logger.error("Cannot read Excel file %s: %s", path, exc)
            return False
        if table.empty:
            logger.error("Excel file %s contains no data", path)
            return False

        self.source_path = path
        self.source_shape = table.shape
        logger.info("Loaded %d rows x %d columns from %s", table.shape[0], table.shape[1], path)

        mapping = self.match_columns(table)
        missing = [field for field in REQUIRED_FIELDS if field not in mapping]
        if missing:
            logger.error("Required fields not found in data: %s", ", ".join(missing))
            return False
        try:
            cleaned = self._standardize(table, mapping)
        except Exception as exc:
            logger.error("Data cleaning failed: %s", exc)
            return False
        if cleaned is None or cleaned.empty:
            logger.error("No valid rows remain after cleaning")
            return False
        self.raw_data = cleaned
        logger.info("Standardised data holds %d daily records", len(cleaned))
        return True

    def match_columns(self, table):
        """Match source columns to standard fields and log every decision.

        Returns a dict {standard field: source column}. Details are stored in
        self.column_mappings as ColumnMapping records.
        """
        self.column_mappings = []
        mapping = {}
        used = set()
        normalized = {column: _normalize(column) for column in table.columns}
        for standard, aliases in STANDARD_FIELDS.items():
            column, reason = _find_column(normalized, aliases, used)
            if column is None:
                log = f"{standard}: {reason}"
                logger.warning(log)
                self.column_mappings.append(ColumnMapping(standard, "", log))
                continue
            used.add(column)
            mapping[standard] = column
            log = f"{standard} <- '{column}' ({reason})"
            logger.info(log)
            self.column_mappings.append(ColumnMapping(standard, str(column), log))
        return mapping

    def _standardize(self, table, mapping):
        """Build the standard table with cleaned, monotone cumulative counts."""
        frame = pd.DataFrame(index=table.index)
        frame["date"] = pd.to_datetime(table[mapping["date"]], errors="coerce")
        for field in NUMERIC_FIELDS:
            if field in mapping:
                frame[field] = pd.to_numeric(table[mapping[field]], errors="coerce")
            else:
                logger.warning("Field '%s' not found; it is treated as zero", field)
                frame[field] = np.nan

        invalid_dates = int(frame["date"].isna().sum())
        if invalid_dates:
            logger.warning("Dropping %d rows with unparseable dates", invalid_dates)
        frame = frame.dropna(subset=["date"]).sort_values("date")
        frame = frame.drop_duplicates(subset="date", keep="last").reset_index(drop=True)
        if frame.empty:
            return None

        for field in NUMERIC_FIELDS:
            missing = int(frame[field].isna().sum())
            if missing:
                logger.warning("%d missing values in '%s' interpolated/filled", missing, field)
            frame[field] = frame[field].interpolate(limit_direction="both").fillna(0.0)
            negatives = int((frame[field] < 0).sum())
            if negatives:
                logger.warning("%d negative values in '%s' set to zero", negatives, field)
                frame[field] = frame[field].clip(lower=0.0)
            if not frame[field].is_monotonic_increasing:
                logger.warning("Cumulative series '%s' decreases; applying running maximum", field)
                frame[field] = frame[field].cummax()
        return frame

    def compute_daily_states(self, population=DEFAULT_POPULATION, sigma=0.1):
        """Derive daily S, E, I, R values from the cumulative counts.

        * R = cumulative recovered + cumulative deaths (removed individuals)
        * I = cumulative confirmed - R (active infections)
        * new_cases = daily increase of cumulative confirmed cases
        * E = new_cases / sigma (exposed individuals, using the flow sigma * E = incidence)
        * S = population - E - I - R (clipped at zero)

        Returns a pandas DataFrame with columns date, S, E, I, R, new_cases.
        """
        if self.raw_data is None:
            raise ValueError("no data loaded; call load_raw_data first")
        if population <= 0 or sigma <= 0:
            raise ValueError("population and sigma must be positive")
        frame = self.raw_data
        confirmed = frame["cumulative_confirmed"].to_numpy(dtype=float)
        removed = (frame["cumulative_recovered"].to_numpy(dtype=float)
                   + frame["cumulative_deaths"].to_numpy(dtype=float))
        infected = np.clip(confirmed - removed, 0.0, None)
        new_cases = np.clip(np.diff(confirmed, prepend=0.0), 0.0, None)
        exposed = new_cases / sigma
        susceptible = population - exposed - infected - removed
        if (susceptible < 0).any():
            logger.warning("Susceptible estimate became negative on %d days; clipped to zero",
                           int((susceptible < 0).sum()))
        susceptible = np.clip(susceptible, 0.0, None)
        return pd.DataFrame({
            "date": frame["date"].to_numpy(),
            "S": susceptible,
            "E": exposed,
            "I": infected,
            "R": removed,
            "new_cases": new_cases,
        })

    def save_processed_files(self, daily, out_dir):
        """Write s.txt, i.txt, r.txt and e.txt (date and value per line)."""
        os.makedirs(out_dir, exist_ok=True)
        written = []
        for column, file_name in (("S", "s.txt"), ("I", "i.txt"),
                                  ("R", "r.txt"), ("E", "e.txt")):
            path = os.path.join(out_dir, file_name)
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("# date\tvalue\n")
                for date, value in zip(daily["date"], daily[column]):
                    handle.write(f"{pd.Timestamp(date):%Y-%m-%d}\t{float(value):.6f}\n")
            written.append(path)
        logger.info("Processed data written to %s", out_dir)
        return written
