"""Real data loading, flexible column matching, cleaning and compartment reconstruction."""

import logging
import re
from pathlib import Path

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

STANDARD_FIELDS = {
    "date": ["date", "日期", "dt", "datetime", "time", "report_date"],
    "cumulative_confirmed": [
        "cumulative_confirmed", "累计确诊", "累计确诊病例", "total_confirmed",
        "cum_confirmed", "confirmed", "确诊",
    ],
    "cumulative_deaths": [
        "cumulative_deaths", "累计死亡", "累计死亡病例", "total_deaths",
        "cum_deaths", "deaths", "death", "死亡",
    ],
    "cumulative_recovered": [
        "cumulative_recovered", "累计治愈", "累计出院", "累计出院病例", "total_recovered",
        "recovered", "cured", "discharged", "治愈", "出院",
    ],
}
VALUE_FIELDS = ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
NEGATIVE_HINTS = ("new", "daily", "increase", "新增", "每日")


def normalize_column_name(name):
    """Lower-case a column name and unify separators (camel case, spaces, underscores)."""
    text = str(name).strip()
    text = re.sub(r"([a-z])([A-Z])", r"\1_\2", text)
    text = re.sub(r"[\s_\-./()（）]+", "_", text)
    return text.strip("_").lower()


def compact_key(name):
    """Key used for matching: normalised name without separators."""
    return normalize_column_name(name).replace("_", "")


class DataProcessor:
    """Loads an epidemic table, matches its columns and derives daily SEIR compartments."""

    def __init__(self):
        self.raw_data = None
        self.clean_data = None
        self.column_mapping = {}
        self.mapping_accuracy = 0.0
        self.match_log = []

    def _log(self, message, level=logging.INFO):
        """Record a message in the matching log and emit it through logging."""
        self.match_log.append(message)
        logger.log(level, message)

    def load_raw_data(self, path):
        """Load an Excel (or CSV) table and map its columns to the standard field names.

        Returns False (and leaves ``raw_data`` as None) if the file cannot be loaded.
        """
        path = Path(path)
        try:
            if not path.exists():
                raise FileNotFoundError(f"file not found: {path}")
            if path.suffix.lower() == ".csv":
                frame = pd.read_csv(path)
            else:
                frame = pd.read_excel(path, engine="openpyxl")
        except Exception as exc:  # noqa: BLE001 - any loading failure is reported
            logger.error("could not load %s: %s", path, exc)
            self.raw_data = None
            return False
        if frame.empty:
            logger.error("table %s contains no rows", path)
            self.raw_data = None
            return False
        mapping = self.match_columns(list(frame.columns))
        frame = frame.rename(columns={col: field for field, col in mapping.items()})
        self.raw_data = frame
        self._log(f"loaded {len(frame)} rows x {frame.shape[1]} columns from {path.name}")
        return True

    def match_columns(self, columns):
        """Match raw column names to standard fields.

        Pass 1 accepts normalised exact matches (case, underscore, space and Chinese
        variants).  Pass 2 accepts keyword containment for remaining fields, skipping
        columns that describe daily increments.  Returns ``{field: column}``.
        """
        self.match_log = []
        mapping = {}
        used = set()
        keys = {col: compact_key(col) for col in columns}

        for field, synonyms in STANDARD_FIELDS.items():
            syn_keys = {compact_key(s) for s in synonyms}
            for col in columns:
                if col not in used and keys[col] in syn_keys:
                    mapping[field] = col
                    used.add(col)
                    self._log(f"[exact] '{col}' -> {field}")
                    break

        for field, synonyms in STANDARD_FIELDS.items():
            if field in mapping:
                continue
            syn_keys = [compact_key(s) for s in synonyms]
            for col in columns:
                if col in used:
                    continue
                key = keys[col]
                if any(hint in key for hint in NEGATIVE_HINTS):
                    continue
                if any(len(s) >= 3 and s in key for s in syn_keys):
                    mapping[field] = col
                    used.add(col)
                    self._log(f"[partial] '{col}' -> {field}")
                    break

        missing = [f for f in STANDARD_FIELDS if f not in mapping]
        if missing:
            self._log(f"unmatched standard fields: {missing}", logging.WARNING)
        self.column_mapping = mapping
        self.mapping_accuracy = len(mapping) / len(STANDARD_FIELDS)
        self._log(f"column mapping accuracy: {self.mapping_accuracy:.0%}")
        return mapping

    def check_integrity(self):
        """Input integrity checks; returns a list of issue strings (empty when clean)."""
        if self.raw_data is None:
            return ["no raw data loaded"]
        frame = self.raw_data
        issues = []
        for field in STANDARD_FIELDS:
            if field not in frame.columns:
                issues.append(f"missing required field '{field}'")
        if len(frame) == 0:
            issues.append("table has no rows")
        for field in VALUE_FIELDS:
            if field not in frame.columns:
                continue
            values = pd.to_numeric(frame[field], errors="coerce")
            n_nan = int(values.isna().sum())
            if n_nan:
                issues.append(f"{field}: {n_nan} missing or non-numeric values")
            n_neg = int((values < 0).sum())
            if n_neg:
                issues.append(f"{field}: {n_neg} negative values")
            if values.notna().sum() > 1 and (values.diff().dropna() < 0).any():
                issues.append(f"{field}: cumulative series decreases in places")
        if "date" in frame.columns and frame["date"].duplicated().any():
            issues.append("duplicate dates present")
        for issue in issues:
            self._log(f"integrity check: {issue}", logging.WARNING)
        return issues

    def clean_data_frame(self):
        """Clean the loaded table: parse dates, sort, fill gaps and enforce monotonic totals."""
        if self.raw_data is None:
            raise ValueError("no raw data loaded; call load_raw_data() first")
        frame = self.raw_data.copy()
        if "date" not in frame.columns:
            self._log("date column not matched; generating dates from 2020-01-01", logging.WARNING)
            frame["date"] = pd.date_range("2020-01-01", periods=len(frame), freq="D")
        frame["date"] = pd.to_datetime(frame["date"], errors="coerce")
        bad_dates = int(frame["date"].isna().sum())
        if bad_dates:
            self._log(f"dropped {bad_dates} rows with unparseable dates", logging.WARNING)
        frame = frame.dropna(subset=["date"])
        frame = frame.sort_values("date").drop_duplicates(subset="date", keep="last")
        frame = frame.reset_index(drop=True)
        if frame.empty:
            raise ValueError("no valid rows remain after date cleaning")

        cleaned = pd.DataFrame({"date": frame["date"]})
        for field in VALUE_FIELDS:
            if field not in frame.columns:
                self._log(f"field '{field}' missing; filled with zeros", logging.WARNING)
                values = pd.Series(np.zeros(len(frame)))
            else:
                values = pd.to_numeric(frame[field], errors="coerce")
            n_missing = int(values.isna().sum())
            if n_missing:
                self._log(f"{field}: interpolating {n_missing} missing values")
                values = values.interpolate(limit_direction="both")
            arr = np.clip(values.fillna(0.0).to_numpy(dtype=float), 0.0, None)
            if np.any(np.diff(arr) < 0):
                self._log(f"{field}: non-monotonic totals corrected by running maximum",
                          logging.WARNING)
                arr = np.maximum.accumulate(arr)
            cleaned[field] = arr
        self.clean_data = cleaned.reset_index(drop=True)
        return self.clean_data

    def build_daily_series(self, population, latent_days=5):
        """Compute daily S, E, I, R from the cleaned cumulative counts.

        * R = cumulative deaths + cumulative recovered (removed)
        * I = cumulative confirmed - R (active infectious)
        * E = sum of new confirmed cases over the next ``latent_days`` days
        * S = population - cumulative confirmed - E (clipped at zero)
        """
        if self.clean_data is None:
            self.clean_data_frame()
        if population <= 0:
            raise ValueError("population must be positive")
        frame = self.clean_data
        cum_confirmed = frame["cumulative_confirmed"].to_numpy(dtype=float)
        removed = (frame["cumulative_deaths"].to_numpy(dtype=float)
                   + frame["cumulative_recovered"].to_numpy(dtype=float))
        infectious = np.clip(cum_confirmed - removed, 0.0, None)
        new_cases = np.clip(np.diff(cum_confirmed, prepend=cum_confirmed[0]), 0.0, None)
        n = len(cum_confirmed)
        exposed = np.zeros(n)
        for t in range(n):
            exposed[t] = new_cases[t + 1:t + 1 + latent_days].sum()
        susceptible = np.clip(population - cum_confirmed - exposed, 0.0, None)
        return pd.DataFrame({
            "date": frame["date"].to_numpy(),
            "S": susceptible,
            "E": exposed,
            "I": infectious,
            "R": removed,
            "new_cases": new_cases,
        })

    def save_processed_series(self, series, out_dir):
        """Write s.txt, e.txt, i.txt and r.txt (one 'date value' pair per line)."""
        out_dir = Path(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        dates = pd.to_datetime(series["date"]).dt.strftime("%Y-%m-%d").tolist()
        paths = {}
        for key, filename in (("S", "s.txt"), ("E", "e.txt"), ("I", "i.txt"), ("R", "r.txt")):
            path = out_dir / filename
            lines = [f"{d} {v:.4f}" for d, v in zip(dates, series[key])]
            path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            paths[key] = path
        return paths

    def save_match_log(self, path):
        """Write the column-matching log to a text file."""
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join(self.match_log) + "\n", encoding="utf-8")
        return path
