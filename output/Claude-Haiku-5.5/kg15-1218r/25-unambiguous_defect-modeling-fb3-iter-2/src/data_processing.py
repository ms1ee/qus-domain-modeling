"""Loading, validation and preprocessing of Hubei Province COVID-19 data.

The raw Excel table is matched to four standard fields (date, cumulative
confirmed cases, cumulative deaths and cumulative recovered/discharged cases)
using exact and then partial, case-insensitive name matching. Every match is
logged. Daily compartments are derived as:
    E(t) = new confirmed cases in the last ``latent_days`` days,
    I(t) = active confirmed cases - E(t),
    R(t) = cumulative deaths + cumulative recovered,
    S(t) = N - S... i.e. N - E - I - R.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

LOGGER = logging.getLogger(__name__)

STANDARD_FIELDS = ("date", "cumulative_confirmed", "cumulative_deaths",
                   "cumulative_recovered")
NUMERIC_FIELDS = STANDARD_FIELDS[1:]
EXPECTED_ROW_COUNT = 77

FIELD_ALIASES: Dict[str, List[str]] = {
    "date": ["date", "日期", "time", "day", "report_date", "dt"],
    "cumulative_confirmed": ["cumulative_confirmed", "cum_confirmed",
                             "cumconfirmed", "total_confirmed", "confirmed",
                             "累计确诊", "累计确诊病例", "确诊"],
    "cumulative_deaths": ["cumulative_deaths", "cum_deaths", "cumdeaths",
                          "total_deaths", "deaths", "death", "累计死亡", "死亡"],
    "cumulative_recovered": ["cumulative_recovered", "cum_recovered",
                             "cumrecovered", "total_recovered", "recovered",
                             "discharges", "discharge", "cured", "累计治愈",
                             "累计出院", "出院", "治愈"],
}


@dataclass
class ColumnMapping:
    """Records how a source column was matched to a standard field."""

    source_column: Optional[str]
    standard_field: str
    match_log: str


def _normalize(name) -> str:
    """Lower-case a column name and strip separators and punctuation."""
    return re.sub(r"[\s_\-\./\\()（）:：]+", "", str(name).strip().lower())


class DataProcessor:
    """Load, check and preprocess the epidemic data table."""

    def __init__(self):
        self.raw_data: Optional[pd.DataFrame] = None
        self.source_file: Optional[str] = None
        self.row_count = 0
        self.column_count = 0
        self.column_mappings: List[ColumnMapping] = []
        self.match_log: List[str] = []
        self.integrity_issues: List[str] = []
        self._source_by_field: Dict[str, Optional[str]] = {}

    # ------------------------------------------------------------------ loading
    def load_raw_data(self, path) -> bool:
        """Load an Excel (or CSV) file. Returns False if it cannot be loaded."""
        self.raw_data = None
        self.column_mappings = []
        self.match_log = []
        file_path = Path(path)
        if not file_path.is_file():
            LOGGER.error("Data file not found: %s", file_path)
            return False
        try:
            if file_path.suffix.lower() in (".xlsx", ".xlsm"):
                frame = pd.read_excel(file_path, engine="openpyxl")
            elif file_path.suffix.lower() == ".csv":
                frame = pd.read_csv(file_path)
            else:
                LOGGER.error("Unsupported data file type: %s", file_path.suffix)
                return False
        except Exception as exc:  # pandas raises several exception types
            LOGGER.error("Failed to read %s: %s", file_path, exc)
            return False
        if frame.empty:
            LOGGER.error("Data file %s contains no rows", file_path)
            return False

        self.source_file = str(file_path)
        self.row_count, self.column_count = frame.shape
        self.column_mappings = self.match_columns(list(frame.columns))
        self.raw_data = self._build_standard_table(frame)
        LOGGER.info("Loaded %d rows x %d columns from %s",
                    self.row_count, self.column_count, file_path)
        return True

    def match_columns(self, columns: List[str]) -> List[ColumnMapping]:
        """Match source column names to standard fields and log every decision."""
        normalized = {col: _normalize(col) for col in columns}
        used = set()
        mappings: List[ColumnMapping] = []
        self._source_by_field = {}
        for field in STANDARD_FIELDS:
            aliases = [_normalize(a) for a in FIELD_ALIASES[field]]
            chosen, reason = None, ""
            for alias in aliases:
                for col in columns:
                    if col not in used and normalized[col] == alias:
                        chosen, reason = col, f"exact match on alias '{alias}'"
                        break
                if chosen is not None:
                    break
            if chosen is None:
                for alias in aliases:
                    if not alias:
                        continue
                    for col in columns:
                        if col not in used and alias in normalized[col]:
                            chosen = col
                            reason = f"partial match on alias '{alias}'"
                            break
                    if chosen is not None:
                        break
            if chosen is None:
                message = f"{field}: no matching column found"
                LOGGER.warning(message)
            else:
                used.add(chosen)
                message = f"{field} <- '{chosen}' ({reason})"
                LOGGER.info(message)
            self._source_by_field[field] = chosen
            self.match_log.append(message)
            mappings.append(ColumnMapping(chosen, field, message))
        return mappings

    def _build_standard_table(self, frame: pd.DataFrame) -> pd.DataFrame:
        """Create the standard-field table, parsing dates and numbers."""
        table = pd.DataFrame(index=frame.index)
        for field in STANDARD_FIELDS:
            source = self._source_by_field.get(field)
            table[field] = frame[source] if source is not None else np.nan
        table["date"] = pd.to_datetime(table["date"], errors="coerce")
        for field in NUMERIC_FIELDS:
            table[field] = pd.to_numeric(table[field], errors="coerce")
        before = len(table)
        table = table.dropna(subset=["date"]).sort_values("date")
        table = table.drop_duplicates(subset="date", keep="last")
        table = table.reset_index(drop=True)
        dropped = before - len(table)
        if dropped:
            LOGGER.warning("Dropped %d row(s) with invalid or duplicate dates", dropped)
        return table

    # --------------------------------------------------------------- validation
    def validate_integrity(self) -> List[str]:
        """Check the loaded data and return a list of issue descriptions."""
        issues: List[str] = []
        if self.raw_data is None:
            issues.append("no data loaded")
            self.integrity_issues = issues
            return issues
        for mapping in self.column_mappings:
            if mapping.source_column is None:
                issues.append(f"missing field: {mapping.standard_field}")
        for field in STANDARD_FIELDS:
            missing = int(self.raw_data[field].isna().sum())
            if missing:
                issues.append(f"{field}: {missing} missing value(s)")
        for field in NUMERIC_FIELDS:
            negative = int((self.raw_data[field] < 0).sum())
            if negative:
                issues.append(f"{field}: {negative} negative value(s)")
            decreasing = int((np.diff(self.raw_data[field].dropna().to_numpy()) < 0).sum())
            if decreasing:
                issues.append(f"{field}: {decreasing} decrease(s) in a cumulative series")
        if len(self.raw_data) != EXPECTED_ROW_COUNT:
            issues.append(f"row count {len(self.raw_data)} differs from expected "
                          f"{EXPECTED_ROW_COUNT}")
        for issue in issues:
            LOGGER.warning("Data integrity: %s", issue)
        if not issues:
            LOGGER.info("Data integrity checks passed")
        self.integrity_issues = issues
        return issues

    def clean_data(self) -> pd.DataFrame:
        """Handle abnormal values: negatives become NaN, gaps are interpolated,
        and cumulative series are forced to be non-decreasing."""
        if self.raw_data is None or self.raw_data.empty:
            raise ValueError("no data loaded")
        df = self.raw_data.copy()
        for field in NUMERIC_FIELDS:
            if df[field].isna().all():
                raise ValueError(f"required field '{field}' has no valid values")
            negative = df[field] < 0
            if negative.any():
                LOGGER.warning("Replacing %d negative value(s) in %s",
                               int(negative.sum()), field)
                df.loc[negative, field] = np.nan
            filled = df[field].interpolate(limit_direction="both").astype(float)
            df[field] = np.maximum.accumulate(filled.to_numpy())
        return df

    # ------------------------------------------------------------ preprocessing
    def preprocess(self, population: float = 58500000, latent_days: int = 5) -> pd.DataFrame:
        """Derive daily S, E, I, R values from the cleaned cumulative series."""
        if population <= 0:
            raise ValueError("population must be positive")
        if latent_days < 1:
            raise ValueError("latent_days must be at least 1")
        cleaned = self.clean_data()
        confirmed = cleaned["cumulative_confirmed"].to_numpy(float)
        removed = (cleaned["cumulative_deaths"].to_numpy(float)
                   + cleaned["cumulative_recovered"].to_numpy(float))
        new_cases = np.clip(np.diff(confirmed, prepend=confirmed[0]), 0.0, None)
        exposed = pd.Series(new_cases).rolling(latent_days, min_periods=1).sum().to_numpy()
        active = np.clip(confirmed - removed, 0.0, None)
        infectious = np.clip(active - exposed, 0.0, None)
        susceptible = np.clip(population - exposed - infectious - removed, 0.0, None)
        processed = pd.DataFrame({
            "date": cleaned["date"],
            "S": susceptible,
            "E": exposed,
            "I": infectious,
            "R": removed,
        })
        self.processed_data = processed
        return processed

    def write_compartment_files(self, processed: pd.DataFrame, out_dir) -> List[Path]:
        """Write s.txt, e.txt, i.txt and r.txt as 'date value' text tables."""
        directory = Path(out_dir)
        directory.mkdir(parents=True, exist_ok=True)
        written = []
        for column, filename in (("S", "s.txt"), ("E", "e.txt"),
                                 ("I", "i.txt"), ("R", "r.txt")):
            path = directory / filename
            lines = ["# date value"]
            lines += [f"{d:%Y-%m-%d} {v:.4f}"
                      for d, v in zip(processed["date"], processed[column])]
            path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            written.append(path)
        return written
