"""Real-data loading, column matching, preprocessing and data storage.

Hubei COVID-19 data are read from Excel (or CSV).  Column names may be mixed
Chinese/English, use underscores or spaces, or differ in case; they are mapped
to canonical fields by normalised exact, partial and fuzzy matching, with a
detailed log of every decision.
"""

import difflib
import logging
import re
import unicodedata
from pathlib import Path

import numpy as np
import pandas as pd

from settings import HUBEI_POPULATION, INCUBATION_WINDOW_DAYS

logger = logging.getLogger(__name__)

CANONICAL_FIELDS = {
    "date": ["date", "日期", "time", "datetime", "report_date", "报告日期", "statistic_date"],
    "cumulative_confirmed": [
        "cumulative_confirmed", "cumulative confirmed", "confirmed_cumulative",
        "total_confirmed", "confirmed", "累计确诊", "累计确诊病例", "累计确诊人数", "确诊",
    ],
    "cumulative_deaths": [
        "cumulative_deaths", "cumulative death", "total_deaths", "deaths", "death",
        "累计死亡", "累计死亡病例", "死亡",
    ],
    "cumulative_recovered": [
        "cumulative_recovered", "cumulative recovered", "recovered", "cured",
        "discharged", "cumulative_discharged", "累计治愈", "累计出院", "治愈", "出院",
    ],
}

REQUIRED_FIELDS = ("date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
NUMERIC_FIELDS = ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")


def normalize_name(name):
    """Lower-case, NFKC-normalise and strip separators from a column name."""
    text = unicodedata.normalize("NFKC", str(name)).strip().lower()
    return re.sub(r"[\s_\-\./\\()\[\]:]+", "", text)


def match_columns(columns, min_score=0.75):
    """Map raw column names to canonical fields.

    Scoring per (field, column) pair: exact normalised match = 1.0,
    partial (one name contained in the other) = 0.9, otherwise the
    difflib similarity ratio if it reaches ``min_score``.  Pairs are then
    assigned greedily from highest score to lowest.

    Returns ``(mapping, log_lines)`` where ``mapping`` maps canonical field to
    the original column name.
    """
    norm_cols = {col: normalize_name(col) for col in columns}
    candidates = []
    for field, aliases in CANONICAL_FIELDS.items():
        alias_norms = [normalize_name(a) for a in aliases]
        for col in columns:
            name = norm_cols[col]
            if not name:
                continue
            best, method = 0.0, "none"
            for alias in alias_norms:
                if name == alias:
                    best, method = 1.0, "exact"
                    break
                if min(len(alias), len(name)) >= 4 and (alias in name or name in alias):
                    if 0.9 > best:
                        best, method = 0.9, "partial"
                ratio = difflib.SequenceMatcher(None, alias, name).ratio()
                if ratio >= min_score and ratio > best:
                    best, method = ratio, "fuzzy"
            if best >= min_score:
                candidates.append((best, field, col, method))

    candidates.sort(key=lambda item: -item[0])
    mapping, used, log = {}, set(), []
    for score, field, col, method in candidates:
        if field in mapping or col in used:
            continue
        mapping[field] = col
        used.add(col)
        log.append(f"[MATCH] '{col}' -> {field} ({method}, score={score:.2f})")
    for field in CANONICAL_FIELDS:
        if field not in mapping:
            log.append(f"[NO MATCH] no column found for field '{field}'")
    for col in columns:
        if col not in used:
            log.append(f"[UNUSED] column '{col}' was not used")
    return mapping, log


def _parse_dates(series):
    """Parse dates, including Chinese year/month/day formats."""
    text = series.astype(str).str.strip()
    text = (
        text.str.replace("年", "-", regex=False)
        .str.replace("月", "-", regex=False)
        .str.replace("日", "", regex=False)
    )
    return pd.to_datetime(text, errors="coerce")


def _detect_date_column(df):
    """Return the first non-numeric column whose values mostly parse as dates."""
    for col in df.columns:
        if pd.api.types.is_numeric_dtype(df[col]):
            continue
        if _parse_dates(df[col]).notna().mean() >= 0.9:
            return col
    return None


def check_integrity(df):
    """Return a list of integrity issues found in a standardised table."""
    issues = []
    for field in REQUIRED_FIELDS:
        missing = int(df[field].isna().sum())
        if missing:
            issues.append(f"{field}: {missing} missing value(s)")
    if df["date"].duplicated().any():
        issues.append("date: duplicated dates present")
    for field in NUMERIC_FIELDS:
        values = df[field].to_numpy(dtype=float)
        valid = values[~np.isnan(values)]
        if valid.size > 1:
            decreases = int(np.sum(np.diff(valid) < 0))
            if decreases:
                issues.append(f"{field}: cumulative value decreases on {decreases} day(s)")
        if np.any(valid < 0):
            issues.append(f"{field}: negative values present")
    return issues


class DataProcessor:
    """Load, standardise and convert epidemic data into compartment series."""

    def __init__(self):
        self.raw_data = None
        self.column_mapping = {}
        self.match_log = []
        self.match_accuracy = 0.0
        self.integrity_issues = []
        self.daily = None

    def load_raw_data(self, path):
        """Load an Excel/CSV file.  Returns False (raw_data unchanged) on failure."""
        path = Path(path)
        if not path.exists():
            logger.error("data file not found: %s", path)
            return False
        suffix = path.suffix.lower()
        try:
            if suffix in (".xlsx", ".xlsm"):
                df = pd.read_excel(path, engine="openpyxl")
            elif suffix == ".xls":
                df = pd.read_excel(path)
            elif suffix == ".csv":
                df = pd.read_csv(path)
            else:
                logger.error("unsupported data file type: %s", suffix)
                return False
        except Exception as exc:  # pragma: no cover - depends on file content
            logger.error("failed to read %s: %s", path, exc)
            return False
        try:
            standardized = self.standardize(df)
        except Exception as exc:  # pragma: no cover - defensive
            logger.error("failed to standardise data: %s", exc)
            return False
        if standardized is None:
            return False
        self.raw_data = standardized
        return True

    def standardize(self, df):
        """Match columns and build the standard table.  Returns None on failure."""
        if df is None or df.empty or len(df.columns) == 0:
            logger.error("input table is empty")
            return None
        df = df.copy()
        df.columns = [str(c) for c in df.columns]

        mapping, log = match_columns(list(df.columns))
        if "date" not in mapping:
            detected = _detect_date_column(df)
            if detected is not None:
                mapping["date"] = detected
                log.append(f"[FALLBACK] date column detected from contents: '{detected}'")

        self.column_mapping = dict(mapping)
        self.match_log = log
        matched = sum(1 for f in REQUIRED_FIELDS if f in mapping)
        self.match_accuracy = matched / len(REQUIRED_FIELDS)
        for line in log:
            logger.info(line)
        logger.info("column matching accuracy: %.0f%%", self.match_accuracy * 100)

        if "date" not in mapping or "cumulative_confirmed" not in mapping:
            logger.error("required fields 'date' and 'cumulative_confirmed' could not be matched")
            return None

        out = pd.DataFrame()
        out["date"] = _parse_dates(df[mapping["date"]])
        for field in NUMERIC_FIELDS:
            if field in mapping:
                out[field] = pd.to_numeric(df[mapping[field]], errors="coerce")
            else:
                out[field] = np.nan
                logger.warning("field %s missing; filled with NaN", field)

        out = (
            out.dropna(subset=["date"])
            .sort_values("date")
            .drop_duplicates("date", keep="last")
            .reset_index(drop=True)
        )
        if out.empty:
            logger.error("no valid rows after date parsing")
            return None

        self.integrity_issues = check_integrity(out)
        for issue in self.integrity_issues:
            logger.warning("integrity issue: %s", issue)

        for field in NUMERIC_FIELDS:
            values = out[field].interpolate(limit_direction="both").fillna(0.0)
            values = values.clip(lower=0.0).to_numpy(dtype=float)
            corrected = np.maximum.accumulate(values)
            changed = int(np.sum(corrected != values))
            if changed:
                logger.warning("%s: %d value(s) corrected to remain non-decreasing", field, changed)
            out[field] = corrected
        return out

    def check_integrity(self):
        """Return integrity issues for the loaded table (empty list if none)."""
        if self.raw_data is None:
            return ["no data loaded"]
        return check_integrity(self.raw_data)

    def save_raw_csv(self, path):
        """Store the standardised raw table as CSV."""
        if self.raw_data is None:
            raise RuntimeError("no raw data loaded")
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self.raw_data.to_csv(path, index=False)
        return path

    def compute_compartments(self, population=HUBEI_POPULATION,
                             incubation_days=INCUBATION_WINDOW_DAYS):
        """Compute daily S, E, I, R series and store them in ``self.daily``.

        * S = N - cumulative confirmed
        * I = cumulative confirmed - (cumulative deaths + cumulative recovered)
        * R = cumulative deaths + cumulative recovered
        * E = approximation: new confirmed cases over the next
          ``incubation_days`` days (cases still incubating today).
        """
        if self.raw_data is None:
            logger.error("cannot compute compartments: no data loaded")
            return None
        df = self.raw_data
        N = float(population)
        confirmed = df["cumulative_confirmed"].to_numpy(dtype=float)
        removed = (df["cumulative_deaths"].to_numpy(dtype=float)
                   + df["cumulative_recovered"].to_numpy(dtype=float))
        S = np.clip(N - confirmed, 0.0, None)
        R = np.clip(removed, 0.0, None)
        I = np.clip(confirmed - removed, 0.0, None)
        new_cases = np.maximum(np.diff(confirmed, prepend=0.0), 0.0)

        n = confirmed.size
        L = max(int(incubation_days), 1)
        cumsum = np.concatenate(([0.0], np.cumsum(new_cases)))
        E = np.zeros(n)
        for t in range(n):
            end = min(n - 1, t + L)
            E[t] = cumsum[end + 1] - cumsum[t + 1]

        self.daily = pd.DataFrame({
            "date": df["date"].to_numpy(),
            "S": S,
            "E": E,
            "I": I,
            "R": R,
            "new_confirmed": new_cases,
        })
        return self.daily

    def get_series(self, name):
        """Return a daily compartment series (e.g. 'I') as a numpy array."""
        if self.daily is None:
            raise RuntimeError("compartments not computed")
        return self.daily[name].to_numpy(dtype=float)

    def save_compartment_files(self, out_dir):
        """Write s.txt, i.txt, r.txt and e.txt (one value per line)."""
        if self.daily is None:
            raise RuntimeError("compartments not computed")
        out_dir = Path(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        paths = []
        for name, column in (("s", "S"), ("i", "I"), ("r", "R"), ("e", "E")):
            path = out_dir / f"{name}.txt"
            np.savetxt(path, self.daily[column].to_numpy(dtype=float), fmt="%.4f")
            paths.append(path)
        return paths

    def save_daily_csv(self, path):
        """Store the daily compartment table as CSV."""
        if self.daily is None:
            raise RuntimeError("compartments not computed")
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self.daily.to_csv(path, index=False)
        return path
