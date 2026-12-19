"""Data loading, column-name matching, preprocessing and export.

Handles Hubei COVID-19 cumulative data in Excel or CSV format. Column names are
matched to canonical fields with a two-stage strategy (normalised exact match,
then keyword containment), and every decision is recorded in ``match_log``.
"""

from __future__ import annotations

import logging
import re
import unicodedata
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple, Union

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

KEY_FIELDS: Tuple[str, ...] = ("date", "cumulative_confirmed",
                               "cumulative_deaths", "cumulative_recovered")

# Known spellings for each canonical field (Chinese, English, mixed formats).
FIELD_ALIASES: Dict[str, Tuple[str, ...]] = {
    "date": ("date", "dates", "日期", "时间", "report_date", "report date",
             "statistical_date", "stat_date", "datetime"),
    "cumulative_confirmed": ("cumulative_confirmed", "cumulative confirmed",
                             "cum_confirmed", "total_confirmed",
                             "confirmed_total", "累计确诊", "累计确诊病例",
                             "确诊病例累计", "确诊累计"),
    "cumulative_deaths": ("cumulative_deaths", "cumulative deaths",
                          "cum_deaths", "total_deaths", "累计死亡",
                          "累计死亡病例", "死亡累计"),
    "cumulative_recovered": ("cumulative_recovered", "cumulative recovered",
                             "cum_recovered", "total_recovered", "cured",
                             "discharged", "累计治愈", "累计治愈病例",
                             "累计出院", "治愈累计", "出院累计"),
}

# Keyword fallbacks, checked only if no exact match exists for a column.
FIELD_KEYWORDS: Dict[str, Tuple[str, ...]] = {
    "date": ("date", "日期", "时间"),
    "cumulative_confirmed": ("confirmed", "确诊"),
    "cumulative_deaths": ("death", "死亡"),
    "cumulative_recovered": ("recover", "cure", "discharg", "治愈", "出院"),
}

# Columns with these words describe daily increments, not cumulative totals.
EXCLUDED_WORDS: Tuple[str, ...] = ("new", "daily", "increase", "新增", "每日",
                                   "当日", "日增")


def _squash(text: str) -> str:
    """Normalise a column name: NFKC, lower case, no spaces/underscores/dashes."""
    norm = unicodedata.normalize("NFKC", str(text)).strip().lower()
    return re.sub(r"[\s_\-\.]+", "", norm)


_EXACT_INDEX: Dict[str, str] = {
    _squash(alias): field
    for field, aliases in FIELD_ALIASES.items() for alias in aliases
}


class DataProcessor:
    """Load, clean and preprocess epidemic data."""

    def __init__(self) -> None:
        self.raw_data: Optional[pd.DataFrame] = None
        self.match_log: List[str] = []
        self.column_mapping: Dict[str, str] = {}
        self.mapping_accuracy: float = 0.0
        self.integrity_issues: List[str] = []
        self.compartments: Optional[pd.DataFrame] = None
        self.source_path: Optional[Path] = None

    # ----------------------------------------------------------- column match
    def _match_exact(self, column: str) -> Optional[str]:
        return _EXACT_INDEX.get(_squash(column))

    def _match_keyword(self, column: str) -> Optional[str]:
        norm = _squash(column)
        if any(_squash(word) in norm for word in EXCLUDED_WORDS):
            return None
        for field, keywords in FIELD_KEYWORDS.items():
            for keyword in keywords:
                key = _squash(keyword)
                if len(key) >= 2 and key in norm:
                    return field
        return None

    def map_columns(self, columns: Sequence[str]) -> Dict[str, str]:
        """Map original column names to canonical field names.

        Returns a dict ``{original_column: canonical_field}``. The matching
        decisions are appended to ``self.match_log`` and the fraction of the four
        key fields that were found is stored in ``self.mapping_accuracy``.
        """
        self.match_log = []
        columns = list(columns)
        mapping: Dict[str, str] = {}
        used: set = set()

        for col in columns:  # pass 1: exact (normalised) matches
            field = self._match_exact(col)
            if field and field not in used:
                mapping[col] = field
                used.add(field)
                self._log(f"EXACT   '{col}' -> {field}")

        for col in columns:  # pass 2: keyword matches for remaining columns
            if col in mapping:
                continue
            field = self._match_keyword(col)
            if field and field not in used:
                mapping[col] = field
                used.add(field)
                self._log(f"KEYWORD '{col}' -> {field}")

        for col in columns:
            if col not in mapping:
                self._log(f"UNMATCHED '{col}' (column ignored)")
        for field in KEY_FIELDS:
            if field not in used:
                self._log(f"MISSING field '{field}': no column matched")

        self.mapping_accuracy = len(used & set(KEY_FIELDS)) / len(KEY_FIELDS)
        self._log(f"Mapping accuracy: {self.mapping_accuracy:.0%} "
                  f"({len(used & set(KEY_FIELDS))}/{len(KEY_FIELDS)} key fields)")
        if self.mapping_accuracy < 0.9:
            logger.warning("Column mapping accuracy below 90%%: %.0f%%",
                           self.mapping_accuracy * 100)
        for line in self.match_log:
            logger.info(line)
        self.column_mapping = {col: field for col, field in mapping.items()}
        return mapping

    def _log(self, message: str) -> None:
        self.match_log.append(message)

    # ---------------------------------------------------------------- loading
    @staticmethod
    def _read_table(path: Path) -> pd.DataFrame:
        """Read an Excel or CSV file into a DataFrame."""
        if not path.exists():
            raise FileNotFoundError(f"File not found: {path}")
        suffix = path.suffix.lower()
        if suffix in (".xlsx", ".xlsm"):
            return pd.read_excel(path, engine="openpyxl")
        if suffix == ".xls":
            return pd.read_excel(path)
        if suffix == ".csv":
            last_error: Optional[Exception] = None
            for encoding in ("utf-8-sig", "gbk", "utf-8"):
                try:
                    return pd.read_csv(path, encoding=encoding)
                except UnicodeDecodeError as exc:
                    last_error = exc
            raise ValueError(f"Cannot decode CSV file {path}: {last_error}")
        raise ValueError(f"Unsupported file format: '{suffix}'")

    def load_raw_data(self, path: Union[str, Path]) -> bool:
        """Load the epidemic table and keep the key fields in ``raw_data``.

        Returns True on success. On any failure the error is logged, ``raw_data``
        stays None and False is returned.
        """
        self.raw_data = None
        self.source_path = Path(path)
        try:
            table = self._read_table(self.source_path)
        except Exception as exc:  # any read problem is reported, not raised
            logger.error("Failed to load '%s': %s", path, exc)
            return False
        if table is None or table.empty:
            logger.error("Input file '%s' contains no rows", path)
            return False

        mapping = self.map_columns(table.columns)
        missing = [f for f in KEY_FIELDS if f not in mapping.values()]
        if missing:
            logger.error("Required fields missing from '%s': %s", path, missing)
            return False

        selected = table[list(mapping.keys())].rename(columns=mapping)
        selected = selected[list(KEY_FIELDS)]
        try:
            cleaned = self._clean(selected)
        except Exception as exc:
            logger.error("Data cleaning failed: %s", exc)
            return False
        if cleaned.empty:
            logger.error("No valid rows remain after cleaning '%s'", path)
            return False
        self.raw_data = cleaned
        logger.info("Loaded %d rows from %s", len(cleaned), path)
        return True

    def _clean(self, table: pd.DataFrame) -> pd.DataFrame:
        """Integrity checks and abnormal-value handling.

        - invalid dates are dropped and duplicate dates keep the last value;
        - missing numbers are interpolated;
        - negative counts are set to zero;
        - cumulative series are forced to be non-decreasing.
        """
        issues: List[str] = []
        df = table.copy()
        df["date"] = pd.to_datetime(df["date"], errors="coerce")
        bad_dates = int(df["date"].isna().sum())
        if bad_dates:
            issues.append(f"{bad_dates} rows with invalid dates were dropped")
            df = df.dropna(subset=["date"])

        for col in KEY_FIELDS[1:]:
            numeric = pd.to_numeric(df[col], errors="coerce")
            n_missing = int(numeric.isna().sum())
            if n_missing:
                issues.append(f"{col}: {n_missing} missing/non-numeric values "
                              "interpolated")
            numeric = numeric.interpolate(limit_direction="both").fillna(0.0)
            n_negative = int((numeric < 0).sum())
            if n_negative:
                issues.append(f"{col}: {n_negative} negative values set to 0")
                numeric = numeric.clip(lower=0.0)
            monotone = numeric.cummax()
            n_fix = int((monotone != numeric).sum())
            if n_fix:
                issues.append(f"{col}: {n_fix} decreasing cumulative values "
                              "corrected")
            df[col] = monotone.astype(float)

        df = (df.sort_values("date").drop_duplicates("date", keep="last")
              .reset_index(drop=True))
        self.integrity_issues = issues
        for issue in issues:
            logger.warning("Data integrity: %s", issue)
        return df[list(KEY_FIELDS)]

    def check_integrity(self) -> List[str]:
        """Return the list of integrity issues found during loading."""
        return list(self.integrity_issues)

    def validate_integrity(self) -> bool:
        """True if data is loaded, has at least 3 rows and no missing values."""
        if self.raw_data is None or len(self.raw_data) < 3:
            return False
        return not bool(self.raw_data[list(KEY_FIELDS)].isna().any().any())

    # ----------------------------------------------------------- preprocessing
    def compute_compartments(self, population: float = 58_500_000,
                             incubation_days: int = 5) -> pd.DataFrame:
        """Compute daily S, E, I, R values from cumulative data.

        - S = population - cumulative confirmed
        - I = cumulative confirmed - deaths - recovered (active cases)
        - R = deaths + recovered
        - E = new confirmed cases ``incubation_days`` days later (exposed
          individuals who will be confirmed after the incubation period)
        """
        if self.raw_data is None:
            raise ValueError("No data loaded; call load_raw_data() first")
        if population <= 0:
            raise ValueError("population must be positive")
        if incubation_days < 0:
            raise ValueError("incubation_days must be non-negative")
        df = self.raw_data
        confirmed = df["cumulative_confirmed"].to_numpy(dtype=float)
        deaths = df["cumulative_deaths"].to_numpy(dtype=float)
        recovered = df["cumulative_recovered"].to_numpy(dtype=float)
        if confirmed.max() > population:
            raise ValueError("Population is smaller than the reported cases")

        n = len(df)
        removed = deaths + recovered
        active = np.clip(confirmed - removed, 0.0, None)
        susceptible = population - confirmed
        daily_new = np.clip(np.diff(confirmed, prepend=confirmed[0]), 0.0, None)
        exposed = np.zeros(n)
        if 0 <= incubation_days < n:
            exposed[: n - incubation_days] = daily_new[incubation_days:]

        self.compartments = pd.DataFrame({
            "date": df["date"].to_numpy(),
            "S": susceptible,
            "E": exposed,
            "I": active,
            "R": removed,
            "new_confirmed": daily_new,
        })
        return self.compartments

    # ------------------------------------------------------------------ export
    def save_raw_csv(self, path: Union[str, Path]) -> Path:
        """Save the key-field table in CSV format."""
        if self.raw_data is None:
            raise ValueError("No data loaded")
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self.raw_data.to_csv(path, index=False, encoding="utf-8-sig")
        return path

    def save_compartment_files(self, out_dir: Union[str, Path],
                               compartments: Optional[pd.DataFrame] = None
                               ) -> List[Path]:
        """Write s.txt, i.txt, r.txt and e.txt (one value per line)."""
        table = compartments if compartments is not None else self.compartments
        if table is None:
            raise ValueError("No compartment data to save")
        out_dir = Path(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        written = []
        for file_stem, column in (("s", "S"), ("i", "I"),
                                  ("r", "R"), ("e", "E")):
            path = out_dir / f"{file_stem}.txt"
            with path.open("w", encoding="utf-8") as handle:
                for value in table[column].to_numpy(dtype=float):
                    handle.write(f"{value:.6f}\n")
            written.append(path)
        return written
