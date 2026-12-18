"""Load, clean and standardise the Hubei COVID-19 Excel data and derive S, E, I, R series."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

import validation
from models.common import check_non_negative, check_positive

logger = logging.getLogger(__name__)

STANDARD_FIELDS = ("date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
NUMERIC_FIELDS = ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")

# Accepted column names (English and Chinese), in priority order.
FIELD_ALIASES = {
    "date": ["date", "report_date", "day", "time", "日期"],
    "cumulative_confirmed": [
        "cumulative_confirmed", "cumulative_confirmed_cases", "total_confirmed",
        "confirmed", "confirmed_cases", "累计确诊", "确诊",
    ],
    "cumulative_deaths": [
        "cumulative_deaths", "total_deaths", "deaths", "death", "累计死亡", "死亡",
    ],
    "cumulative_recovered": [
        "cumulative_recovered", "cumulative_discharges", "total_recovered", "recovered",
        "discharges", "discharged", "cured", "累计出院", "出院", "治愈",
    ],
}

# Fuzzy matching ignores columns that describe daily increments.
FUZZY_EXCLUDE_TOKENS = ("new", "daily", "increase", "add", "新增")


@dataclass
class ColumnMapping:
    """Mapping from a standard field to the source column found in the file."""

    standard_field: str
    source_column: str
    matched: bool


def _normalise(name) -> str:
    """Normalise a column name for matching (lower case, separators unified)."""
    return re.sub(r"[\s\-\.]+", "_", str(name).strip().lower())


class DataProcessor:
    """Reads the Excel dataset and produces standardised daily compartment series."""

    def __init__(self):
        self.raw_data = None
        self.column_mapping = []
        self.validation_results = []
        self.daily_states = None
        self.population = None
        self.source_path = None

    def match_columns(self, columns) -> dict:
        """Match file columns to standard fields; log every decision.

        Returns:
            dict mapping standard field name -> source column name (matched fields only).
        """
        normalised = {col: _normalise(col) for col in columns}
        mapping = {}
        self.column_mapping = []
        for field, aliases in FIELD_ALIASES.items():
            chosen, how = None, ""
            for alias in aliases:
                alias_norm = _normalise(alias)
                for col, norm in normalised.items():
                    if norm == alias_norm:
                        chosen, how = col, "exact"
                        break
                if chosen is not None:
                    break
            if chosen is None:
                for alias in aliases:
                    alias_norm = _normalise(alias)
                    for col, norm in normalised.items():
                        if any(tok in norm for tok in FUZZY_EXCLUDE_TOKENS):
                            continue
                        if alias_norm in norm:
                            chosen, how = col, "fuzzy"
                            break
                    if chosen is not None:
                        break
            if chosen is None:
                logger.warning("Column match failed for standard field '%s'", field)
                self.column_mapping.append(ColumnMapping(field, "", False))
            else:
                logger.info("Matched standard field '%s' -> column '%s' (%s)", field, chosen, how)
                mapping[field] = chosen
                self.column_mapping.append(ColumnMapping(field, str(chosen), True))
        return mapping

    def load_raw_data(self, path) -> bool:
        """Load the Excel file into ``self.raw_data``.

        Returns:
            True on success; False (with ``raw_data`` set to None) if the file cannot be loaded
            or lacks required fields.
        """
        self.raw_data = None
        self.source_path = str(path)
        path = Path(path)
        if not path.exists():
            logger.error("Data file not found: %s", path)
            return False
        try:
            frame = pd.read_excel(path, engine="openpyxl")
        except Exception as exc:  # any loader failure is reported, not propagated
            logger.error("Cannot read Excel file %s: %s", path, exc)
            return False
        if frame.empty:
            logger.error("Excel file %s contains no rows", path)
            return False
        mapping = self.match_columns(list(frame.columns))
        missing = [f for f in STANDARD_FIELDS if f not in mapping]
        if missing:
            logger.error("Required fields missing from data: %s", missing)
            return False
        table = pd.DataFrame({f: frame[mapping[f]] for f in STANDARD_FIELDS})
        table = self._clean(table)
        if table.empty:
            logger.error("No valid rows remain after cleaning")
            return False
        self.validation_results = validation.check_dataset_integrity(table, STANDARD_FIELDS)
        validation.log_results(self.validation_results)
        self.raw_data = table
        logger.info("Loaded %d rows from %s", len(table), path)
        return True

    def _clean(self, table: pd.DataFrame) -> pd.DataFrame:
        """Parse dates, coerce numbers, sort, de-duplicate and enforce cumulative monotonicity."""
        table = table.copy()
        table["date"] = pd.to_datetime(table["date"], errors="coerce")
        bad_dates = int(table["date"].isna().sum())
        if bad_dates:
            logger.warning("Dropping %d row(s) with unparseable dates", bad_dates)
            table = table.dropna(subset=["date"])
        for col in NUMERIC_FIELDS:
            table[col] = pd.to_numeric(table[col], errors="coerce")
            n_missing = int(table[col].isna().sum())
            if n_missing:
                logger.warning("Column '%s' has %d missing/non-numeric value(s)", col, n_missing)
        table = table.sort_values("date")
        dups = int(table["date"].duplicated().sum())
        if dups:
            logger.warning("Dropping %d duplicated date row(s)", dups)
        table = table.drop_duplicates("date", keep="last").reset_index(drop=True)
        table[list(NUMERIC_FIELDS)] = table[list(NUMERIC_FIELDS)].interpolate(
            limit_direction="both"
        ).fillna(0.0)
        for col in NUMERIC_FIELDS:
            values = table[col].to_numpy(dtype=float)
            values = np.clip(values, 0.0, None)
            n_dec = int(np.sum(np.diff(values) < 0))
            if n_dec:
                logger.warning("Cumulative column '%s' decreases %d time(s); enforcing monotonicity",
                               col, n_dec)
                values = np.maximum.accumulate(values)
            table[col] = values
        return table

    def compute_daily_states(self, population: float, incubation_days: float = 7) -> pd.DataFrame:
        """Derive daily S, E, I, R from the cumulative series.

        E(t) = new confirmed cases over the next ``incubation_days`` days (estimate of
        unconfirmed exposures); I(t) = C - D - Recovered (active cases);
        R(t) = D + Recovered; S(t) = N - C - E (clipped at 0).

        Returns:
            DataFrame with columns date, S, E, I, R.
        """
        if self.raw_data is None:
            raise ValueError("no data loaded; call load_raw_data first")
        pop = check_positive("population", population)
        lag = int(check_non_negative("incubation_days", incubation_days))
        df = self.raw_data
        confirmed = df["cumulative_confirmed"].to_numpy(dtype=float)
        deaths = df["cumulative_deaths"].to_numpy(dtype=float)
        recovered = df["cumulative_recovered"].to_numpy(dtype=float)
        n = len(confirmed)
        idx = np.minimum(np.arange(n) + lag, n - 1)
        exposed = np.clip(confirmed[idx] - confirmed, 0.0, None)
        infectious = np.clip(confirmed - deaths - recovered, 0.0, None)
        removed = deaths + recovered
        susceptible = np.clip(pop - confirmed - exposed, 0.0, None)
        self.population = float(pop)
        self.daily_states = pd.DataFrame({
            "date": df["date"].to_numpy(),
            "S": susceptible,
            "E": exposed,
            "I": infectious,
            "R": removed,
        })
        total = susceptible + exposed + infectious + removed
        result = validation.check_consistency(pop, susceptible, exposed, infectious, removed)
        logger.info("Compartment consistency: %s", result.message)
        self.validation_results.append(result)
        return self.daily_states

    def get_series(self) -> dict:
        """Return the daily series as numpy arrays for model fitting."""
        if self.daily_states is None:
            raise ValueError("daily states not computed")
        df = self.daily_states
        return {
            "time": np.arange(len(df), dtype=float),
            "dates": df["date"].to_numpy(),
            "S": df["S"].to_numpy(dtype=float),
            "E": df["E"].to_numpy(dtype=float),
            "I": df["I"].to_numpy(dtype=float),
            "R": df["R"].to_numpy(dtype=float),
            "N": float(self.population),
        }

    def save_processed_files(self, output_dir) -> dict:
        """Write s.txt, i.txt, r.txt, e.txt (header line + 'YYYY-MM-DD value' rows).

        Returns:
            dict mapping compartment letter -> file path string.
        """
        if self.daily_states is None:
            raise ValueError("daily states not computed")
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        specs = (("S", "s.txt", "susceptible"), ("I", "i.txt", "infectious"),
                 ("R", "r.txt", "recovered"), ("E", "e.txt", "exposed"))
        paths = {}
        for key, filename, label in specs:
            path = out / filename
            with path.open("w", encoding="utf-8") as fh:
                fh.write(f"date {label}\n")
                for date, value in zip(self.daily_states["date"], self.daily_states[key]):
                    fh.write(f"{pd.Timestamp(date):%Y-%m-%d} {float(value):.4f}\n")
            paths[key] = str(path)
        logger.info("Saved processed compartment files to %s", out)
        return paths
