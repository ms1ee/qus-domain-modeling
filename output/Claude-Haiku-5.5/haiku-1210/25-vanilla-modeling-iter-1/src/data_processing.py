"""Real-data loading, column-name matching and preprocessing.

Hubei Province COVID-19 data (data/epidemic_data.xlsx) is read with pandas. The
column headers may be in Chinese or English, separated by underscores or spaces,
and in any letter case. The ColumnMatcher maps them to four standard fields and
logs every decision.
"""

import logging
import os
import re
from dataclasses import dataclass
from difflib import SequenceMatcher

import numpy as np
import pandas as pd

from config import EXPECTED_DATA_ROWS, HUBEI_POPULATION

logger = logging.getLogger(__name__)

STANDARD_FIELDS = {
    "date": ["date", "日期", "time", "report_date", "reportdate", "stat_date", "day"],
    "cumulative_confirmed": ["cumulative_confirmed", "cumulative confirmed", "total_confirmed",
                             "confirmed", "累计确诊", "累计确诊病例", "确诊病例"],
    "cumulative_deaths": ["cumulative_deaths", "cumulative deaths", "total_deaths", "deaths",
                          "death", "累计死亡", "累计死亡病例"],
    "cumulative_recovered": ["cumulative_recovered", "cumulative_discharged",
                             "cumulative discharged", "recovered", "discharged", "discharge",
                             "累计出院", "累计治愈", "出院", "治愈"],
}
REQUIRED_FIELDS = ("date", "cumulative_confirmed")
CUMULATIVE_FIELDS = ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
EXCLUDED_TOKENS = ("new", "daily", "increase", "新增", "每日")
FUZZY_CUTOFF = 0.8
CONTAINMENT_SCORE = 0.9


def normalize_name(name):
    """Lower-case, unify separators and drop punctuation from a column name."""
    text = str(name).strip().lower()
    text = re.sub(r"[\s\-./]+", "_", text)
    text = re.sub(r"[^0-9a-z_\u4e00-\u9fff]", "", text)
    text = re.sub(r"_+", "_", text).strip("_")
    return text


@dataclass
class ColumnMapping:
    """One matched column: source header, standard field and match score in [0, 1]."""
    source_column_name: str
    standard_field_name: str
    match_accuracy: float


class ColumnMatcher:
    """Matches raw column headers to standard fields using synonyms and similarity."""

    def __init__(self, synonyms=None, fuzzy_cutoff=FUZZY_CUTOFF):
        source = synonyms if synonyms is not None else STANDARD_FIELDS
        self.synonyms = {field: [normalize_name(name) for name in names]
                         for field, names in source.items()}
        self.fuzzy_cutoff = fuzzy_cutoff
        self.log = []

    def _log(self, message):
        self.log.append(message)
        logger.info(message)

    def score(self, column, field):
        """Similarity in [0, 1] between a raw column name and a standard field.

        1.0 = exact (ignoring case, separators), 0.9 = containment, otherwise the
        best SequenceMatcher ratio if it reaches the fuzzy cutoff, else 0.
        """
        col = normalize_name(column)
        if not col:
            return 0.0
        compact_col = col.replace("_", "")
        for syn in self.synonyms[field]:
            if col == syn or compact_col == syn.replace("_", ""):
                return 1.0
        if any(token in col for token in EXCLUDED_TOKENS):
            return 0.0
        best = 0.0
        for syn in self.synonyms[field]:
            if not syn:
                continue
            if min(len(syn), len(col)) >= 2 and (syn in col or col in syn):
                best = max(best, CONTAINMENT_SCORE)
            best = max(best, SequenceMatcher(None, col, syn).ratio())
        return best if best >= self.fuzzy_cutoff else 0.0

    def match(self, columns):
        """Return {standard_field: (source_column, score)} using greedy best-first assignment."""
        self.log = []
        candidates = []
        for field in self.synonyms:
            for column in columns:
                value = self.score(column, field)
                if value > 0:
                    candidates.append((value, field, column))
        candidates.sort(key=lambda item: item[0], reverse=True)
        mapping = {}
        used = set()
        for value, field, column in candidates:
            if field in mapping or column in used:
                continue
            mapping[field] = (column, value)
            used.add(column)
            self._log(f"Matched column '{column}' -> '{field}' (score {value:.2f})")
        for field in self.synonyms:
            if field not in mapping:
                self._log(f"No column matched standard field '{field}'")
        self._log(f"Mapping accuracy: {len(mapping)}/{len(self.synonyms)} "
                  f"= {len(mapping) / len(self.synonyms):.0%}")
        return mapping


class DataProcessor:
    """Loads the Hubei COVID-19 Excel file and derives daily S, E, I, R series."""

    def __init__(self):
        self.raw_data = None          # pandas.DataFrame with standard columns
        self.daily_data = None        # pandas.DataFrame with dailyS/E/I/R
        self.column_mappings = []
        self.match_log = []
        self.match_accuracy = 0.0
        self.integrity_issues = []
        self.source_path = None
        self.region = "Hubei"
        self.row_count = 0
        self.column_count = 0

    def _reset(self):
        self.raw_data = None
        self.daily_data = None
        self.column_mappings = []
        self.match_log = []
        self.match_accuracy = 0.0
        self.integrity_issues = []
        self.row_count = 0
        self.column_count = 0

    def _issue(self, message):
        self.integrity_issues.append(message)
        logger.warning(message)

    def load_raw_data(self, path):
        """Load the Excel file. Returns False (raw_data stays None) if it cannot be loaded."""
        self._reset()
        self.source_path = str(path)
        if not os.path.isfile(self.source_path):
            self._issue(f"Data file not found: {self.source_path}")
            return False
        try:
            frame = pd.read_excel(self.source_path, engine="openpyxl")
        except Exception as exc:  # corrupted file, missing engine, permission error, ...
            self._issue(f"Cannot read Excel file {self.source_path}: {exc}")
            return False
        self.column_count = frame.shape[1]
        if frame.empty:
            self._issue("Data file contains no rows")
            return False

        matcher = ColumnMatcher()
        mapping = matcher.match(list(frame.columns))
        self.match_log = list(matcher.log)
        self.match_accuracy = len(mapping) / len(STANDARD_FIELDS)

        missing = [field for field in REQUIRED_FIELDS if field not in mapping]
        if missing:
            self._issue(f"Required field(s) not found in the data file: {', '.join(missing)}")
            return False
        for field in CUMULATIVE_FIELDS:
            if field not in mapping:
                self._issue(f"Optional field '{field}' not found; it is set to 0")

        self.column_mappings = [ColumnMapping(mapping[f][0], f, mapping[f][1])
                                for f in STANDARD_FIELDS if f in mapping]
        cleaned = self._clean(frame, mapping)
        if cleaned.empty:
            self._issue("No valid rows remain after cleaning")
            return False
        self.raw_data = cleaned
        self.row_count = len(cleaned)
        if self.row_count != EXPECTED_DATA_ROWS:
            self._issue(f"Expected {EXPECTED_DATA_ROWS} data rows, found {self.row_count}")
        self.integrity_issues.extend(self.check_integrity())
        return True

    def _clean(self, frame, mapping):
        """Convert columns to standard types, sort by date and enforce cumulative monotonicity."""
        out = pd.DataFrame(index=frame.index)
        raw_dates = frame[mapping["date"][0]]
        if pd.api.types.is_numeric_dtype(raw_dates):
            dates = pd.to_datetime(raw_dates, unit="D", origin="1899-12-30", errors="coerce")
        else:
            dates = pd.to_datetime(raw_dates, errors="coerce")
        bad_dates = int(dates.isna().sum())
        if bad_dates:
            self._issue(f"{bad_dates} row(s) with unparseable dates were dropped")
        out["date"] = dates
        for field in CUMULATIVE_FIELDS:
            if field in mapping:
                values = pd.to_numeric(frame[mapping[field][0]], errors="coerce")
                missing = int(values.isna().sum())
                if missing:
                    self._issue(f"'{field}' has {missing} missing value(s); interpolated")
            else:
                values = pd.Series(0.0, index=frame.index)
            out[field] = values.to_numpy(dtype=float)

        out = (out.dropna(subset=["date"])
                  .drop_duplicates("date", keep="last")
                  .sort_values("date")
                  .reset_index(drop=True))
        for field in CUMULATIVE_FIELDS:
            series = pd.Series(out[field].to_numpy(dtype=float))
            values = series.interpolate(limit_direction="both").fillna(0.0).clip(lower=0.0)
            values = values.to_numpy(dtype=float)
            fixed = np.maximum.accumulate(values)
            if np.any(fixed != values):
                self._issue(f"'{field}' was not monotone; corrected with a running maximum")
            out[field] = np.round(fixed).astype(np.int64)
        return out

    def check_integrity(self):
        """Return a list of integrity problems found in the cleaned data."""
        issues = []
        if self.raw_data is None:
            return ["no data loaded"]
        df = self.raw_data
        if df["date"].duplicated().any():
            issues.append("duplicated dates found")
        removed = df["cumulative_deaths"] + df["cumulative_recovered"]
        if (removed > df["cumulative_confirmed"]).any():
            issues.append("deaths + recovered exceed confirmed cases on some dates")
        return issues

    def compute_daily_states(self, population=HUBEI_POPULATION):
        """Compute daily S, E, I, R values and store them in `daily_data`.

        S = N - cumulative confirmed (never infected so far),
        E = daily new confirmed cases (proxy for the exposed stage),
        I = cumulative confirmed - cumulative deaths - cumulative recovered (active cases),
        R = cumulative deaths + cumulative recovered.
        """
        if self.raw_data is None:
            raise RuntimeError("No data loaded; call load_raw_data() first")
        if population <= 0:
            raise ValueError("population must be positive")
        df = self.raw_data
        confirmed = df["cumulative_confirmed"].to_numpy(dtype=float)
        removed = (df["cumulative_deaths"] + df["cumulative_recovered"]).to_numpy(dtype=float)
        new_cases = np.diff(confirmed, prepend=0.0)
        self.daily_data = pd.DataFrame({
            "date": df["date"].dt.strftime("%Y-%m-%d"),
            "dailyS": np.clip(population - confirmed, 0.0, None),
            "dailyE": np.clip(new_cases, 0.0, None),
            "dailyI": np.clip(confirmed - removed, 0.0, None),
            "dailyR": np.clip(removed, 0.0, None),
        })
        return self.daily_data

    def get_daily_array(self, column):
        """Return one daily column ('dailyS', 'dailyE', 'dailyI' or 'dailyR') as a numpy array."""
        if self.daily_data is None:
            raise RuntimeError("Daily states not computed; call compute_daily_states() first")
        return self.daily_data[column].to_numpy(dtype=float)

    def write_standard_files(self, output_dir):
        """Write s.txt, i.txt, r.txt and e.txt (one daily value per line)."""
        os.makedirs(output_dir, exist_ok=True)
        paths = {}
        for letter, column in (("s", "dailyS"), ("i", "dailyI"),
                               ("r", "dailyR"), ("e", "dailyE")):
            path = os.path.join(output_dir, f"{letter}.txt")
            np.savetxt(path, self.get_daily_array(column), fmt="%.6f")
            paths[letter] = path
        return paths
