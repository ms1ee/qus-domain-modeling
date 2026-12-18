"""Real-data loading, column-name matching, preprocessing and standardized output.

Input: Hubei Province COVID-19 table (Excel or CSV).  Column names may be in
Chinese or English and may use underscores, spaces or different case.
"""

import difflib
import logging
import os
import re
from dataclasses import dataclass
from datetime import datetime

import numpy as np
import pandas as pd

from config import HUBEI_POPULATION

logger = logging.getLogger(__name__)

STANDARD_FIELDS = ("date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
MATCH_THRESHOLD = 0.6
KEYWORD_SCORE = 0.8

FIELD_SYNONYMS = {
    "date": ["date", "日期", "报告日期", "report_date", "report date", "time", "day"],
    "cumulative_confirmed": [
        "cumulative_confirmed", "cumulative confirmed", "累计确诊", "累计确诊病例",
        "confirmed_total", "total_confirmed", "cum_confirmed", "累积确诊", "确诊累计",
    ],
    "cumulative_deaths": [
        "cumulative_deaths", "cumulative deaths", "累计死亡", "累计死亡病例",
        "deaths_total", "total_deaths", "cum_deaths", "累积死亡",
    ],
    "cumulative_recovered": [
        "cumulative_recovered", "cumulative recovered", "累计治愈", "累计治愈病例",
        "累计出院", "cumulative_discharged", "recovered_total", "cured_total",
        "累积治愈", "discharged",
    ],
}

# Keywords that identify a field when the name is not an exact synonym.
FIELD_KEYWORDS = {
    "date": ["date", "日期"],
    "cumulative_confirmed": ["confirm", "确诊"],
    "cumulative_deaths": ["death", "decease", "死亡"],
    "cumulative_recovered": ["recover", "cure", "治愈", "出院", "discharg"],
}

# Names containing these words describe daily increments, not cumulative totals.
EXCLUDED_KEYWORDS = ["new", "daily", "increase", "新增", "每日", "当日", "新"]


@dataclass
class MatchLog:
    """One entry of the column-matching log."""

    entry: str
    timestamp: datetime


def normalize_column_name(name):
    """Lower-case a column name and strip separators, spaces and brackets."""
    text = str(name).strip().lower()
    return re.sub(r"[\s_\-./\\()（）:：]+", "", text)


def similarity(a, b):
    """Similarity score in [0, 1] between two normalized names."""
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    score = difflib.SequenceMatcher(None, a, b).ratio()
    shorter, longer = (a, b) if len(a) <= len(b) else (b, a)
    if len(shorter) >= 2 and shorter in longer:
        score = max(score, 0.85)
    return score


def keyword_similarity(norm, std):
    """Score a normalized column name against the keywords of a standard field.

    Returns KEYWORD_SCORE when a field keyword appears and the name does not
    describe a daily increment; otherwise 0.0.
    """
    if any(word in norm for word in EXCLUDED_KEYWORDS):
        return 0.0
    if any(word in norm for word in FIELD_KEYWORDS[std]):
        return KEYWORD_SCORE
    return 0.0


class DataProcessor:
    """Loads the epidemic table, standardizes it and derives S, E, I, R series."""

    def __init__(self, population=HUBEI_POPULATION):
        self.population = int(population)
        self.raw_data = None
        self.daily_states = None
        self.column_mapping = {}
        self.column_confidence = {}
        self.match_log = []
        self.source_path = None
        self.source_shape = None

    def _log(self, entry, level=logging.INFO):
        self.match_log.append(MatchLog(entry, datetime.now()))
        logger.log(level, entry)

    # ------------------------------------------------------------------
    # Column matching
    # ------------------------------------------------------------------
    def match_columns(self, columns):
        """Map source column names to standard fields.

        Each column is scored against the synonyms and keywords of every
        standard field.  Returns a dict {standard_field: source_column}.
        Confidence values are stored in self.column_confidence and every
        decision is logged.
        """
        candidates = []
        for col in columns:
            norm = normalize_column_name(col)
            for std, synonyms in FIELD_SYNONYMS.items():
                best = max(similarity(norm, normalize_column_name(s)) for s in synonyms)
                best = max(best, keyword_similarity(norm, std))
                candidates.append((best, std, str(col)))
        candidates.sort(key=lambda item: (-item[0], item[1], item[2]))

        mapping = {}
        used_columns = set()
        for score, std, col in candidates:
            if score < MATCH_THRESHOLD:
                break
            if std in mapping or col in used_columns:
                continue
            mapping[std] = (col, score)
            used_columns.add(col)
            self._log(f"matched source column '{col}' -> '{std}' (confidence {score:.2f})")

        for std in STANDARD_FIELDS:
            if std not in mapping:
                self._log(f"WARNING: no source column matched standard field '{std}'", logging.WARNING)
        accuracy = len(mapping) / len(STANDARD_FIELDS)
        self._log(f"column mapping accuracy: {accuracy:.0%} ({len(mapping)}/{len(STANDARD_FIELDS)} fields)")

        self.column_mapping = {std: col for std, (col, _) in mapping.items()}
        self.column_confidence = {std: score for std, (_, score) in mapping.items()}
        return dict(self.column_mapping)

    # ------------------------------------------------------------------
    # Loading and cleaning
    # ------------------------------------------------------------------
    def load_raw_data(self, path):
        """Load an Excel or CSV file.  Returns True on success, False otherwise.

        On failure raw_data stays None.
        """
        self.raw_data = None
        try:
            if not os.path.exists(path):
                raise FileNotFoundError(f"file not found: {path}")
            ext = os.path.splitext(path)[1].lower()
            if ext == ".csv":
                frame = pd.read_csv(path)
            elif ext in (".xlsx", ".xls"):
                frame = pd.read_excel(path)
            else:
                raise ValueError(f"unsupported file format '{ext}'")
        except Exception as exc:  # any I/O or parsing problem
            self._log(f"cannot load '{path}': {exc}", logging.ERROR)
            return False

        if frame.empty:
            self._log(f"file '{path}' contains no rows", logging.ERROR)
            return False

        self.source_path = path
        self.source_shape = frame.shape
        self._log(f"loaded '{path}' with {frame.shape[0]} rows and {frame.shape[1]} columns")

        mapping = self.match_columns(frame.columns)
        if "date" not in mapping or "cumulative_confirmed" not in mapping:
            self._log("cannot continue: date or cumulative_confirmed column missing", logging.ERROR)
            return False

        standard = pd.DataFrame()
        for field in STANDARD_FIELDS:
            if field in mapping:
                standard[field] = frame[mapping[field]].values
            else:
                standard[field] = 0.0
                self._log(f"field '{field}' missing, filled with zeros", logging.WARNING)

        cleaned = self._clean(standard)
        if cleaned is None:
            self._log("no valid rows after cleaning", logging.ERROR)
            return False
        self.raw_data = cleaned
        return True

    def _clean(self, frame):
        """Parse dates, sort, interpolate missing values and clip negatives.

        Every source row with a parseable date is kept.  Duplicate dates and
        non-monotonic cumulative values are reported in the log, not removed
        or overwritten.
        """
        out = frame.copy()
        out["date"] = pd.to_datetime(out["date"], errors="coerce")
        bad_dates = int(out["date"].isna().sum())
        if bad_dates:
            self._log(f"dropped {bad_dates} rows with unparseable dates", logging.WARNING)
        out = out.dropna(subset=["date"])
        duplicates = int(out["date"].duplicated().sum())
        if duplicates:
            self._log(f"{duplicates} duplicate dates kept as recorded", logging.WARNING)
        out = out.sort_values("date", kind="stable").reset_index(drop=True)

        for field in STANDARD_FIELDS[1:]:
            out[field] = pd.to_numeric(out[field], errors="coerce")
            missing = int(out[field].isna().sum())
            if missing:
                self._log(f"{field}: {missing} missing values interpolated", logging.WARNING)
            out[field] = out[field].interpolate(limit_direction="both").fillna(0.0)
            negatives = int((out[field] < 0).sum())
            if negatives:
                self._log(f"{field}: {negatives} negative values clipped to 0", logging.WARNING)
                out[field] = out[field].clip(lower=0.0)
            decreases = int((out[field].diff().dropna() < 0).sum())
            if decreases:
                self._log(f"{field}: {decreases} decreasing steps kept as recorded", logging.WARNING)
        if out.empty:
            return None
        return out.reset_index(drop=True)

    def check_integrity(self):
        """Return a list of data-quality issues (empty when the data are clean)."""
        if self.raw_data is None:
            return ["no data loaded"]
        issues = []
        frame = self.raw_data
        if frame["date"].duplicated().any():
            issues.append("duplicated dates found")
        gaps = frame["date"].diff().dt.days.dropna()
        irregular = int((gaps != 1).sum())
        if irregular:
            issues.append(f"{irregular} irregular date gaps")
        for field in STANDARD_FIELDS[1:]:
            if (frame[field].diff().dropna() < 0).any():
                issues.append(f"{field} decreases over time")
        if len(frame) < 2:
            issues.append("fewer than two observations")
        return issues

    # ------------------------------------------------------------------
    # Derived states
    # ------------------------------------------------------------------
    def compute_daily_states(self, latent_days=7):
        """Compute daily S, E, I, R counts.

        I = cumulative confirmed - deaths - recovered (active cases)
        R = deaths + recovered (removed)
        E = confirmed cases in the following latent_days days (proxy for the
            cases still in the latent period)
        S = N - E - I - R
        """
        if self.raw_data is None:
            raise RuntimeError("no data loaded; call load_raw_data() first")
        frame = self.raw_data
        confirmed = frame["cumulative_confirmed"].to_numpy(dtype=float)
        deaths = frame["cumulative_deaths"].to_numpy(dtype=float)
        recovered = frame["cumulative_recovered"].to_numpy(dtype=float)
        n = len(confirmed)
        lag = max(1, int(latent_days))

        removed = deaths + recovered
        active = np.clip(confirmed - removed, 0.0, None)
        extended = np.concatenate([confirmed, np.full(lag, confirmed[-1])])
        exposed = np.clip(extended[lag:lag + n] - confirmed, 0.0, None)
        susceptible = self.population - exposed - active - removed
        if (susceptible < 0).any():
            self._log("susceptible count negative on some days; clipped to 0", logging.WARNING)
            susceptible = np.clip(susceptible, 0.0, None)

        self.daily_states = pd.DataFrame({
            "date": frame["date"].values,
            "S": susceptible,
            "E": exposed,
            "I": active,
            "R": removed,
        })
        return self.daily_states

    def observations(self):
        """Return observed arrays used for fitting and comparison."""
        if self.daily_states is None:
            raise RuntimeError("daily states not computed; call compute_daily_states() first")
        states = self.daily_states
        return {
            "time": np.arange(len(states), dtype=float),
            "dates": states["date"].dt.strftime("%Y-%m-%d").tolist(),
            "S": states["S"].to_numpy(dtype=float),
            "E": states["E"].to_numpy(dtype=float),
            "I": states["I"].to_numpy(dtype=float),
            "R": states["R"].to_numpy(dtype=float),
            "N": self.population,
        }

    # ------------------------------------------------------------------
    # Output
    # ------------------------------------------------------------------
    def save_raw_csv(self, path):
        """Write the standardized raw table as CSV."""
        if self.raw_data is None:
            raise RuntimeError("no data loaded")
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        self.raw_data.to_csv(path, index=False)
        return path

    def save_processed(self, output_dir):
        """Write s.txt, i.txt, r.txt and e.txt (date and value per line)."""
        if self.daily_states is None:
            raise RuntimeError("daily states not computed")
        os.makedirs(output_dir, exist_ok=True)
        dates = self.daily_states["date"].dt.strftime("%Y-%m-%d").tolist()
        paths = {}
        for column, name in (("S", "s"), ("I", "i"), ("R", "r"), ("E", "e")):
            path = os.path.join(output_dir, f"{name}.txt")
            values = self.daily_states[column].to_numpy(dtype=float)
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(f"date\t{column}\n")
                for day, value in zip(dates, values):
                    handle.write(f"{day}\t{value:.4f}\n")
            paths[column] = path
        return paths

    def write_match_log(self, path):
        """Write the column-matching log with timestamps."""
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("Column matching log\n")
            for item in self.match_log:
                handle.write(f"{item.timestamp:%Y-%m-%d %H:%M:%S} {item.entry}\n")
        return path
