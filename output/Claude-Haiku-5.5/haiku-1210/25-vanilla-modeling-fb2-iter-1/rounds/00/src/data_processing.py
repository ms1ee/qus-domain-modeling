"""Data loading, column-name matching and preprocessing for Hubei COVID-19 data."""

from __future__ import annotations

import difflib
import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Optional

import numpy as np
import pandas as pd

from project_config import HUBEI_POPULATION

logger = logging.getLogger("data_processing")

STANDARD_FIELDS = ("date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
NUMERIC_FIELDS = STANDARD_FIELDS[1:]
REQUIRED_FIELDS = ("date", "cumulative_confirmed")
FUZZY_CUTOFF = 0.8

SYNONYMS: Dict[str, List[str]] = {
    "date": ["date", "日期", "report_date", "report date", "data_date", "stat_date",
             "statistics_date", "day", "time", "统计日期", "报告日期"],
    "cumulative_confirmed": ["cumulative_confirmed", "cumulative confirmed",
                             "confirmed_cumulative", "confirmed", "total_confirmed",
                             "cum_confirmed", "累计确诊", "累计确诊病例", "确诊累计",
                             "累计病例", "ljqz"],
    "cumulative_deaths": ["cumulative_deaths", "cumulative deaths", "deaths", "death",
                          "total_deaths", "cum_deaths", "累计死亡", "累计死亡病例",
                          "死亡", "死亡累计"],
    "cumulative_recovered": ["cumulative_recovered", "cumulative recovered", "recovered",
                             "discharges", "discharged", "cumulative_discharged",
                             "cum_recovered", "累计治愈", "累计出院", "治愈", "出院",
                             "累计治愈出院"],
}


@dataclass
class ColumnMapping:
    """A mapping from a source column to a standard field."""

    sourceColumnName: str
    standardFieldName: str
    matchAccuracy: float


def normalize_column_name(name: object) -> str:
    """Normalise a column name: lowercase and drop separators/whitespace/brackets."""
    text = str(name).strip().lower()
    return re.sub(r"[\s_\-./\\()（）]+", "", text)


class DataProcessor:
    """Loads the epidemic Excel file, matches columns and computes daily S/E/I/R values."""

    def __init__(self) -> None:
        self.raw_data: Optional[pd.DataFrame] = None
        self.column_mappings: List[ColumnMapping] = []
        self.matching_log: List[str] = []
        self.issues: List[str] = []
        self.match_rate: float = 0.0

    def match_columns(self, columns: Iterable[object]) -> List[ColumnMapping]:
        """Match source column names to standard fields.

        Matching order per column: normalised exact match against standard names
        and known synonyms (mixed Chinese/English, underscores, spaces, case),
        then fuzzy matching with a similarity cutoff of 0.8.
        """
        lookup: Dict[str, str] = {}
        for standard, synonyms in SYNONYMS.items():
            lookup.setdefault(normalize_column_name(standard), standard)
            for synonym in synonyms:
                lookup.setdefault(normalize_column_name(synonym), standard)

        mappings: List[ColumnMapping] = []
        used: set = set()
        self.matching_log = []
        for column in columns:
            key = normalize_column_name(column)
            standard: Optional[str] = None
            accuracy = 0.0
            method = ""
            if key in lookup:
                standard, accuracy, method = lookup[key], 1.0, "exact/synonym"
            else:
                close = difflib.get_close_matches(key, list(lookup.keys()), n=1,
                                                  cutoff=FUZZY_CUTOFF)
                if close:
                    standard = lookup[close[0]]
                    accuracy = difflib.SequenceMatcher(None, key, close[0]).ratio()
                    method = "fuzzy"

            if standard is None:
                self.matching_log.append(f"UNMATCHED column '{column}'")
                continue
            if standard in used:
                self.matching_log.append(
                    f"SKIPPED column '{column}': field '{standard}' already matched")
                continue
            used.add(standard)
            mappings.append(ColumnMapping(str(column), standard, float(accuracy)))
            self.matching_log.append(
                f"MATCHED column '{column}' -> '{standard}' "
                f"(method={method}, accuracy={accuracy:.2f})")
            logger.info(self.matching_log[-1])

        self.column_mappings = mappings
        self.match_rate = len(used) / len(STANDARD_FIELDS)
        return mappings

    def load_raw_data(self, path) -> bool:
        """Load the Excel file, match columns and clean the key fields.

        Returns False (and leaves raw_data as None) when the file cannot be
        loaded or required fields are missing.
        """
        self.raw_data = None
        self.issues = []
        file_path = Path(path)
        if not file_path.is_file():
            logger.error("raw data file not found: %s", file_path)
            return False
        try:
            frame = pd.read_excel(file_path, engine="openpyxl")
        except Exception as exc:  # noqa: BLE001 - any read failure means "cannot load"
            logger.error("failed to read %s: %s", file_path, exc)
            return False
        if frame.empty:
            logger.error("raw data file %s contains no rows", file_path)
            return False

        mappings = self.match_columns(list(frame.columns))
        mapped = {m.standardFieldName: m.sourceColumnName for m in mappings}
        missing = [field for field in REQUIRED_FIELDS if field not in mapped]
        if missing:
            logger.error("required fields not found: %s", ", ".join(missing))
            return False

        table = pd.DataFrame(index=frame.index)
        table["date"] = pd.to_datetime(frame[mapped["date"]], errors="coerce")
        for field in NUMERIC_FIELDS:
            if field in mapped:
                table[field] = pd.to_numeric(frame[mapped[field]], errors="coerce")
            else:
                self.issues.append(f"field '{field}' not found; filled with 0")
                table[field] = 0.0

        bad_dates = table["date"].isna()
        if bad_dates.any():
            self.issues.append(f"{int(bad_dates.sum())} rows with invalid dates were dropped")
            table = table[~bad_dates].copy()

        for field in NUMERIC_FIELDS:
            missing_count = int(table[field].isna().sum())
            if missing_count:
                self.issues.append(f"{missing_count} missing values in '{field}' interpolated")
                table[field] = table[field].interpolate(limit_direction="both")
            table[field] = table[field].fillna(0.0).clip(lower=0.0)

        table = table.sort_values("date").drop_duplicates("date", keep="last")
        for field in NUMERIC_FIELDS:
            running = table[field].cummax()
            fixes = int((running != table[field]).sum())
            if fixes:
                self.issues.append(
                    f"'{field}' decreased {fixes} times (cumulative series); corrected")
                table[field] = running

        table[list(NUMERIC_FIELDS)] = table[list(NUMERIC_FIELDS)].round().astype(np.int64)
        table = table.reset_index(drop=True)
        if table.empty:
            logger.error("no valid rows remain after cleaning")
            return False

        self.raw_data = table[list(STANDARD_FIELDS)]
        for issue in self.issues:
            logger.warning("data issue: %s", issue)
        return True

    def compute_daily_values(self, population: float = HUBEI_POPULATION,
                             latent_days: int = 5) -> pd.DataFrame:
        """Compute daily S, E, I, R series from cumulative data.

        - I (active infectious) = confirmed - deaths - recovered
        - R (removed) = deaths + recovered
        - S (susceptible) = population - cumulative confirmed
        - E (exposed) = cases confirmed within the next ``latent_days`` days
        """
        if self.raw_data is None:
            raise RuntimeError("no data loaded; call load_raw_data first")
        if population <= 0:
            raise ValueError("population must be positive")
        if latent_days < 0:
            raise ValueError("latent_days must be non-negative")

        table = self.raw_data
        confirmed = table["cumulative_confirmed"].to_numpy(dtype=float)
        deaths = table["cumulative_deaths"].to_numpy(dtype=float)
        recovered = table["cumulative_recovered"].to_numpy(dtype=float)

        removed = deaths + recovered
        active = np.clip(confirmed - removed, 0.0, None)
        susceptible = np.clip(float(population) - confirmed, 0.0, None)
        if latent_days > 0:
            future = np.concatenate([confirmed[latent_days:],
                                     np.full(min(latent_days, confirmed.size), confirmed[-1])])
            future = future[:confirmed.size]
        else:
            future = confirmed
        exposed = np.clip(future - confirmed, 0.0, None)
        new_confirmed = np.clip(np.diff(confirmed, prepend=confirmed[0]), 0.0, None)

        return pd.DataFrame({
            "date": table["date"].to_numpy(),
            "S": susceptible,
            "E": exposed,
            "I": active,
            "R": removed,
            "new_confirmed": new_confirmed,
        })

    @staticmethod
    def write_standardized_files(daily: pd.DataFrame, output_dir) -> Dict[str, Path]:
        """Write s.txt, i.txt, r.txt and e.txt (tab separated: date and value)."""
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        written: Dict[str, Path] = {}
        for filename, column in (("s.txt", "S"), ("i.txt", "I"),
                                 ("r.txt", "R"), ("e.txt", "E")):
            path = out / filename
            with path.open("w", encoding="utf-8") as handle:
                handle.write("date\tvalue\n")
                for date, value in zip(daily["date"], daily[column]):
                    stamp = pd.Timestamp(date).strftime("%Y-%m-%d")
                    handle.write(f"{stamp}\t{float(value):.6f}\n")
            written[filename] = path
        return written
