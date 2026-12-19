"""Loading, column matching, preprocessing and export of Hubei COVID-19 data."""
from __future__ import annotations

import difflib
import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Sequence

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

# Standard field -> accepted column-name aliases (English and Chinese).
STANDARD_FIELDS: Dict[str, List[str]] = {
    "date": ["date", "日期", "time", "report_date", "datetime", "day"],
    "cumulative_confirmed": [
        "cumulative_confirmed", "total_confirmed", "confirmed_cumulative",
        "cum_confirmed", "累计确诊", "累计确诊病例", "确诊", "confirmed",
    ],
    "cumulative_deaths": [
        "cumulative_deaths", "total_deaths", "cum_deaths", "累计死亡",
        "死亡", "deaths", "death",
    ],
    "cumulative_recovered": [
        "cumulative_recovered", "cumulative_discharged", "cum_recovered",
        "累计治愈", "累计出院", "治愈", "出院", "recovered", "discharged",
        "discharges", "cured",
    ],
}
REQUIRED_FIELDS = tuple(STANDARD_FIELDS)
FUZZY_CUTOFF = 0.8
COMPARTMENT_FILES = {"S": "s.txt", "E": "e.txt", "I": "i.txt", "R": "r.txt"}


@dataclass
class DataFieldMapping:
    """Mapping from a standard field name to the source column in the Excel file."""

    standard_field_name: str
    source_column_name: str
    match_method: str


@dataclass
class ProcessedCompartmentData:
    """One exported daily compartment series."""

    compartment: str
    file_name: str
    values: List[float]


def _normalise(name: object) -> str:
    """Lower-case a column name and drop everything except letters/digits/CJK."""
    return re.sub(r"[^0-9a-z\u4e00-\u9fff]", "", str(name).strip().lower())


class DataProcessor:
    """Loads the epidemic Excel table and derives daily S, E, I, R series."""

    def __init__(self, population: float = 58_500_000, latent_window: int = 5) -> None:
        if population <= 0:
            raise ValueError("population must be positive")
        if int(latent_window) < 1:
            raise ValueError("latent_window must be at least 1 day")
        self.population = float(population)
        self.latent_window = int(latent_window)
        self.raw_data: Optional[pd.DataFrame] = None
        self.field_mappings: List[DataFieldMapping] = []
        self.source_column_count = 0
        self.compartments: Optional[Dict[str, np.ndarray]] = None
        self.dates: List[pd.Timestamp] = []
        self.processed: List[ProcessedCompartmentData] = []

    # ------------------------------------------------------------ matching
    def match_columns(self, columns: Sequence[object]) -> List[DataFieldMapping]:
        """Match source columns to standard fields (exact first, then fuzzy).

        Every decision is logged. A column is used for at most one field.
        """
        normalised: Dict[str, object] = {}
        for column in columns:
            key = _normalise(column)
            if key and key not in normalised:
                normalised[key] = column
        used: set = set()
        mappings: List[DataFieldMapping] = []
        for standard, aliases in STANDARD_FIELDS.items():
            match = None
            method = ""
            for alias in aliases:
                key = _normalise(alias)
                if key in normalised and normalised[key] not in used:
                    match, method = normalised[key], "exact"
                    break
            if match is None:
                candidates = [k for k, c in normalised.items() if c not in used]
                for alias in aliases:
                    close = difflib.get_close_matches(
                        _normalise(alias), candidates, n=1, cutoff=FUZZY_CUTOFF)
                    if close:
                        match, method = normalised[close[0]], f"fuzzy (alias '{alias}')"
                        break
            if match is None:
                logger.error("No source column matched standard field '%s'", standard)
                continue
            used.add(match)
            mappings.append(DataFieldMapping(standard, str(match), method))
            logger.info("Matched standard field '%s' to column '%s' (%s)",
                        standard, match, method)
        return mappings

    # ------------------------------------------------------------- loading
    def load_raw_data(self, path) -> bool:
        """Load the Excel file. Returns False (raw_data stays None) on failure."""
        self.raw_data = None
        file_path = Path(path)
        if not file_path.is_file():
            logger.error("Raw data file not found: %s", file_path)
            return False
        try:
            table = pd.read_excel(file_path, engine="openpyxl")
        except Exception as exc:  # any read/parse problem is reported, not raised
            logger.error("Could not read %s: %s", file_path, exc)
            return False
        if table.empty:
            logger.error("Raw data file %s contains no rows", file_path)
            return False
        self.source_column_count = int(table.shape[1])
        logger.info("Loaded %d rows x %d columns from %s",
                    table.shape[0], table.shape[1], file_path)
        self.field_mappings = self.match_columns(list(table.columns))
        found = {m.standard_field_name for m in self.field_mappings}
        missing = [f for f in REQUIRED_FIELDS if f not in found]
        if missing:
            logger.error("Missing required fields: %s", ", ".join(missing))
            return False
        rename = {m.source_column_name: m.standard_field_name for m in self.field_mappings}
        data = table.rename(columns=rename)[list(REQUIRED_FIELDS)].copy()
        try:
            self.raw_data = self._clean(data)
        except Exception as exc:
            logger.error("Could not preprocess raw data: %s", exc)
            self.raw_data = None
            return False
        if self.raw_data.empty:
            logger.error("No valid records remain after cleaning")
            self.raw_data = None
            return False
        return True

    def _clean(self, data: pd.DataFrame) -> pd.DataFrame:
        """Parse dates, coerce numbers, sort and handle abnormal values."""
        data["date"] = pd.to_datetime(data["date"], errors="coerce")
        invalid_dates = int(data["date"].isna().sum())
        if invalid_dates:
            logger.warning("Dropping %d rows with invalid dates", invalid_dates)
        data = data.dropna(subset=["date"]).sort_values("date")
        data = data.drop_duplicates(subset="date", keep="last").reset_index(drop=True)
        for column in REQUIRED_FIELDS[1:]:
            data[column] = pd.to_numeric(data[column], errors="coerce")
            bad = int(data[column].isna().sum())
            if bad:
                logger.warning("Column '%s': %d missing/invalid values filled forward", column, bad)
            data[column] = data[column].ffill().fillna(0.0).astype(float)
            decreases = int((np.diff(data[column].to_numpy()) < 0).sum())
            if decreases:
                logger.warning("Column '%s' is not monotonic (%d decreases)", column, decreases)
            negatives = int((data[column] < 0).sum())
            if negatives:
                logger.warning("Column '%s' has %d negative values; clipped to 0", column, negatives)
                data[column] = data[column].clip(lower=0.0)
        return data.reset_index(drop=True)

    # ------------------------------------------------------- preprocessing
    def compute_compartments(self, population: Optional[float] = None) -> Dict[str, np.ndarray]:
        """Derive daily S, E, I, R arrays.

        I = confirmed - deaths - recovered (active cases)
        R = deaths + recovered (removed)
        E = new confirmed cases over the next ``latent_window`` days
        S = N - E - I - R
        """
        if self.raw_data is None:
            raise ValueError("no data loaded; call load_raw_data() first")
        n_pop = float(population) if population is not None else self.population
        if n_pop <= 0:
            raise ValueError("population must be positive")
        data = self.raw_data
        confirmed = data["cumulative_confirmed"].to_numpy(dtype=float)
        deaths = data["cumulative_deaths"].to_numpy(dtype=float)
        recovered = data["cumulative_recovered"].to_numpy(dtype=float)
        n = len(confirmed)

        daily_new = np.diff(confirmed, prepend=0.0)
        if np.any(daily_new < 0):
            logger.warning("Negative daily increments detected; clipped to 0")
            daily_new = np.clip(daily_new, 0.0, None)
        cumulative = np.concatenate([[0.0], np.cumsum(daily_new)])
        idx = np.arange(n)
        start = np.minimum(idx + 1, n)
        end = np.minimum(idx + 1 + self.latent_window, n)
        exposed = cumulative[end] - cumulative[start]

        infectious = confirmed - deaths - recovered
        if np.any(infectious < 0):
            logger.warning("Active case count negative on %d days; clipped to 0",
                           int(np.sum(infectious < 0)))
            infectious = np.clip(infectious, 0.0, None)
        removed = deaths + recovered
        susceptible = n_pop - exposed - infectious - removed
        if np.any(susceptible < 0):
            logger.warning("Susceptible count negative on %d days; clipped to 0",
                           int(np.sum(susceptible < 0)))
            susceptible = np.clip(susceptible, 0.0, None)
        self.compartments = {"S": susceptible, "E": exposed, "I": infectious, "R": removed}
        self.dates = list(data["date"])
        logger.info("Computed daily compartments for %d days", n)
        return self.compartments

    def save_processed(self, output_dir) -> List[ProcessedCompartmentData]:
        """Write s.txt, e.txt, i.txt, r.txt (one daily value per line)."""
        if self.compartments is None:
            self.compute_compartments()
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        self.processed = []
        for key, file_name in COMPARTMENT_FILES.items():
            values = [float(v) for v in self.compartments[key]]
            text = "\n".join(f"{v:.4f}" for v in values) + "\n"
            (out / file_name).write_text(text, encoding="utf-8")
            self.processed.append(ProcessedCompartmentData(key, file_name, values))
            logger.info("Wrote %s (%d values)", out / file_name, len(values))
        return self.processed
