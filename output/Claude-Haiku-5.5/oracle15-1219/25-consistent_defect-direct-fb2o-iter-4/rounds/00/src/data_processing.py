"""Loading, column matching, preprocessing and export of Hubei COVID-19 data.

Raw data are read from Excel (or CSV).  Column names are matched to the key
fields through normalisation (case, underscores, spaces, separators),
synonym lists (English and Chinese), substring containment and fuzzy matching.
Every decision is recorded in ``match_log``.
"""

from __future__ import annotations

import difflib
import re
from pathlib import Path

import numpy as np
import pandas as pd

from settings import (DATA_OUT_DIR, HUBEI_POPULATION, LATENT_WINDOW_DAYS,
                      get_logger, RAW_CSV_FILE)

logger = get_logger("data_processing")

KEY_FIELDS = ("date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
NUMERIC_FIELDS = KEY_FIELDS[1:]

FIELD_SYNONYMS = {
    "date": ["date", "day", "report_date", "time", "datetime", "日期", "报告日期", "时间"],
    "cumulative_confirmed": [
        "cumulative_confirmed", "total_confirmed", "confirmed_cumulative", "confirmed",
        "cum_confirmed", "cumulative_confirmed_cases", "confirmed_cases",
        "累计确诊", "累计确诊病例", "确诊累计",
    ],
    "cumulative_deaths": [
        "cumulative_deaths", "total_deaths", "deaths", "death", "cum_deaths",
        "cumulative_death", "累计死亡", "累计死亡病例", "死亡累计",
    ],
    "cumulative_recovered": [
        "cumulative_recovered", "total_recovered", "recovered", "cured",
        "cumulative_cured", "discharged", "cumulative_discharged",
        "累计治愈", "累计治愈病例", "累计出院", "治愈", "出院",
    ],
}

# Column names containing these words are daily increments, not cumulative totals.
_INCREMENT_HINTS = ("new", "daily", "increase", "delta", "today")


def normalize_column_name(name) -> str:
    """Normalise a column name: lower case, separators replaced by underscores."""
    text = str(name).strip().lower()
    text = re.sub(r"[\s\-./\\()\[\]]+", "_", text)
    text = re.sub(r"_+", "_", text).strip("_")
    return text


class DataProcessor:
    """Load, clean, match and preprocess the epidemic data set."""

    def __init__(self):
        self.raw_data = None
        self.source_path = None
        self.column_mapping = {}
        self.match_log = []
        self.mapping_accuracy = 0.0
        self.integrity_issues = []
        self.compartments = None

    # ----------------------------------------------------------- loading
    def load_raw_data(self, path) -> bool:
        """Load the data file and extract the key fields.

        Returns False (and leaves ``raw_data`` as None) if the file is missing,
        unreadable, has an unsupported format, or a key field cannot be matched.
        """
        self.raw_data = None
        path = Path(path)
        if not path.exists():
            logger.error("data file not found: %s", path)
            return False
        try:
            suffix = path.suffix.lower()
            if suffix in {".xlsx", ".xlsm", ".xls"}:
                frame = pd.read_excel(path)
            elif suffix == ".csv":
                frame = pd.read_csv(path)
            else:
                logger.error("unsupported data format: %s", suffix)
                return False
        except Exception as exc:  # pragma: no cover - depends on file content
            logger.error("failed to read %s: %s", path, exc)
            return False
        if frame.empty:
            logger.error("data file %s contains no rows", path)
            return False

        mapping = self.match_columns(frame.columns)
        missing = [key for key in KEY_FIELDS if key not in mapping]
        if missing:
            logger.error("unmatched key fields: %s", ", ".join(missing))
            return False

        key_frame = frame[[mapping[key] for key in KEY_FIELDS]].copy()
        key_frame.columns = list(KEY_FIELDS)
        cleaned = self._clean(key_frame)
        if cleaned.empty:
            logger.error("no valid rows remain after cleaning")
            return False
        self.raw_data = cleaned
        self.source_path = path
        return True

    def match_columns(self, columns) -> dict:
        """Map raw column labels to the key fields.

        Three passes are used: exact match after normalisation, substring
        containment, and fuzzy matching (difflib ratio >= 0.8).  Returns the
        mapping ``{key_field: raw_column_label}``.  ``mapping_accuracy`` is the
        percentage of key fields matched, and ``match_log`` lists every match.
        """
        columns = list(columns)
        normalized = {col: normalize_column_name(col) for col in columns}
        mapping: dict = {}
        used: set = set()
        log: list = []

        def accept(key: str, col, method: str) -> None:
            mapping[key] = col
            used.add(col)
            log.append(f"'{col}' -> '{key}' ({method})")

        # Pass 1: exact match after normalisation.
        for key in KEY_FIELDS:
            names = {normalize_column_name(s) for s in FIELD_SYNONYMS[key]}
            names.add(key)
            for col in columns:
                if col not in used and normalized[col] in names:
                    accept(key, col, "exact")
                    break

        # Pass 2: substring containment (skipping daily-increment columns).
        for key in KEY_FIELDS:
            if key in mapping:
                continue
            names = [normalize_column_name(s) for s in FIELD_SYNONYMS[key]]
            for col in columns:
                norm = normalized[col]
                if col in used or any(h in norm for h in _INCREMENT_HINTS):
                    continue
                if any(len(s) >= 3 and s in norm for s in names):
                    accept(key, col, "substring")
                    break

        # Pass 3: fuzzy matching against the remaining columns.
        for key in KEY_FIELDS:
            if key in mapping:
                continue
            pool = {normalized[c]: c for c in columns if c not in used}
            if not pool:
                break
            candidates = [normalize_column_name(s) for s in FIELD_SYNONYMS[key]] + [key]
            best = None
            for cand in candidates:
                hits = difflib.get_close_matches(cand, list(pool), n=1, cutoff=0.8)
                if hits:
                    ratio = difflib.SequenceMatcher(None, cand, hits[0]).ratio()
                    if best is None or ratio > best[0]:
                        best = (ratio, hits[0])
            if best is not None:
                accept(key, pool[best[1]], f"fuzzy {best[0]:.2f}")

        for key in KEY_FIELDS:
            if key not in mapping:
                log.append(f"'{key}' -> unmatched")

        self.column_mapping = mapping
        self.match_log = log
        self.mapping_accuracy = 100.0 * len(mapping) / len(KEY_FIELDS)
        for line in log:
            logger.info("column match: %s", line)
        logger.info("column mapping accuracy: %.1f%%", self.mapping_accuracy)
        return dict(mapping)

    # ---------------------------------------------------------- cleaning
    def _clean(self, frame: pd.DataFrame) -> pd.DataFrame:
        """Parse dates, coerce numbers, handle missing/negative/non-monotone data."""
        issues: list = []
        df = frame.copy()
        if pd.api.types.is_numeric_dtype(df["date"]):
            # Excel serial dates.
            df["date"] = pd.to_datetime(df["date"], unit="D", origin="1899-12-30",
                                        errors="coerce")
        else:
            df["date"] = pd.to_datetime(df["date"], errors="coerce")
        bad_dates = int(df["date"].isna().sum())
        if bad_dates:
            issues.append(f"{bad_dates} rows with unparseable dates were dropped")
        df = df[df["date"].notna()].copy()

        for col in NUMERIC_FIELDS:
            df[col] = pd.to_numeric(df[col], errors="coerce")
            missing = int(df[col].isna().sum())
            if missing:
                issues.append(f"{missing} missing values in '{col}' filled by forward fill / 0")
            df[col] = df[col].ffill().fillna(0.0)
            negative = int((df[col] < 0).sum())
            if negative:
                issues.append(f"{negative} negative values in '{col}' clipped to 0")
            df[col] = df[col].clip(lower=0.0)

        df = df.sort_values("date").drop_duplicates(subset="date", keep="last")
        df = df.reset_index(drop=True)
        for col in NUMERIC_FIELDS:
            values = df[col].to_numpy(dtype=float)
            monotone = np.maximum.accumulate(values)
            if not np.array_equal(monotone, values):
                issues.append(f"'{col}' is not monotonic; running maximum enforced")
                df[col] = monotone
        self.integrity_issues = issues
        for issue in issues:
            logger.warning("data integrity: %s", issue)
        return df

    # ------------------------------------------------------- preprocessing
    def compute_compartments(self, population: float = HUBEI_POPULATION,
                             latent_days: int = LATENT_WINDOW_DAYS) -> pd.DataFrame:
        """Compute daily S, E, I, R values.

        Definitions (cumulative confirmed C, deaths D, recovered G):

        * S = population - C (never infected)
        * R = D + G (removed)
        * E = cases confirmed in the last ``latent_days`` days, capped by active cases
          (proxy for cases still in the latent stage)
        * I = C - D - G - E (active infectious cases)

        Hence S + E + I + R = population on every day.
        """
        if self.raw_data is None:
            raise RuntimeError("raw data must be loaded before preprocessing")
        if population <= 0:
            raise ValueError("abnormal population value: population must be positive")
        if latent_days < 1:
            raise ValueError("incorrect parameter: latent_days must be >= 1")
        df = self.raw_data
        cum = df["cumulative_confirmed"].to_numpy(dtype=float)
        removed = (df["cumulative_deaths"].to_numpy(dtype=float)
                   + df["cumulative_recovered"].to_numpy(dtype=float))
        n = len(cum)
        idx = np.arange(n) - int(latent_days)
        previous = np.where(idx >= 0, cum[np.clip(idx, 0, None)], 0.0)
        recent = np.maximum(cum - previous, 0.0)
        active_total = np.maximum(cum - removed, 0.0)
        exposed = np.minimum(recent, active_total)
        infectious = active_total - exposed
        susceptible = np.maximum(population - cum, 0.0)
        self.compartments = pd.DataFrame({
            "date": df["date"].to_numpy(),
            "new_confirmed": np.diff(cum, prepend=cum[0]),
            "S": susceptible,
            "E": exposed,
            "I": infectious,
            "R": removed,
        })
        deviation = float(np.max(np.abs(
            self.compartments[["S", "E", "I", "R"]].sum(axis=1) - population)))
        if deviation > 1e-6 * population:
            logger.warning("compartment sums deviate from population by %.4f", deviation)
        return self.compartments

    # -------------------------------------------------------------- output
    def write_standard_files(self, output_dir=DATA_OUT_DIR) -> dict:
        """Write one value per day to s.txt, i.txt, r.txt and e.txt."""
        if self.compartments is None:
            raise RuntimeError("compartments must be computed before writing files")
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        paths = {}
        for name, column in (("s", "S"), ("i", "I"), ("r", "R"), ("e", "E")):
            path = output_dir / f"{name}.txt"
            np.savetxt(path, self.compartments[column].to_numpy(dtype=float), fmt="%.4f")
            paths[name] = path
        logger.info("standard data files written to %s", output_dir)
        return paths

    def save_raw_csv(self, path=RAW_CSV_FILE) -> Path:
        """Save the cleaned key-field table as CSV."""
        if self.raw_data is None:
            raise RuntimeError("no raw data to save")
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self.raw_data.to_csv(path, index=False)
        return path
