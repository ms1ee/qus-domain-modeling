"""Real-data loading, automatic column matching, preprocessing and state-file export.

Data source: Hubei Province COVID-19 table (Excel). Key fields are matched
automatically against many naming variants (Chinese/English, underscores/spaces,
case differences, abbreviations); every decision is written to the match log.
"""

import difflib
import re
from pathlib import Path

import numpy as np
import pandas as pd

from utils import check_positive, ensure_dir, get_logger

logger = get_logger(__name__)

HUBEI_POPULATION = 58_500_000
INCUBATION_DAYS = 5
MATCH_THRESHOLD = 0.6
NUMERIC_FIELDS = ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")

STANDARD_FIELDS = {
    "date": ["date", "日期", "time", "datetime", "report_date", "stat_date", "day"],
    "cumulative_confirmed": [
        "cumulative_confirmed", "cum_confirmed", "total_confirmed", "confirmed_cumulative",
        "累计确诊", "累计确诊病例", "确诊", "confirmed", "confirmed_cases",
    ],
    "cumulative_deaths": [
        "cumulative_deaths", "cum_deaths", "total_deaths", "deaths", "death",
        "累计死亡", "死亡", "dead",
    ],
    "cumulative_recovered": [
        "cumulative_recovered", "cum_recovered", "total_recovered", "recovered",
        "discharged", "cumulative_discharged", "cured", "累计治愈", "治愈", "出院", "累计出院",
    ],
}

_NEW_CASE_PATTERN = re.compile(r"new|daily|increase|increment|新增|每日")


def normalize_column_name(name):
    """Normalise a column name: lower case, separators unified to underscores."""
    text = str(name).strip().lower()
    text = re.sub(r"[\s\-\./\\]+", "_", text)
    text = re.sub(r"_+", "_", text).strip("_")
    return text


def _match_score(norm, field):
    """Similarity in [0, 1] between a normalised column name and a standard field."""
    if not norm:
        return 0.0
    if field != "date" and _NEW_CASE_PATTERN.search(norm):
        return 0.0  # daily increments are not cumulative fields
    best = 0.0
    for synonym in STANDARD_FIELDS[field]:
        syn = normalize_column_name(synonym)
        if norm == syn:
            return 1.0
        if syn and (syn in norm or norm in syn):
            best = max(best, 0.9)
        best = max(best, 0.85 * difflib.SequenceMatcher(None, norm, syn).ratio())
    return best


class DataProcessor:
    """Loads the epidemic table, matches fields, cleans data and derives S, E, I, R."""

    def __init__(self):
        self.raw_data = None
        self.processed = None
        self.source_columns = []
        self.column_mapping = {}
        self.match_log = []
        self.match_accuracy = 0.0
        self.integrity_issues = []

    def match_columns(self, columns):
        """Map source columns to standard fields. Returns (mapping, accuracy)."""
        self.match_log = []
        candidates = []
        for col in columns:
            norm = normalize_column_name(col)
            for field in STANDARD_FIELDS:
                score = _match_score(norm, field)
                if score >= MATCH_THRESHOLD:
                    candidates.append((score, field, col))
        candidates.sort(key=lambda item: -item[0])

        mapping = {field: None for field in STANDARD_FIELDS}
        used = set()
        for score, field, col in candidates:
            if mapping[field] is None and col not in used:
                mapping[field] = col
                used.add(col)
                self.match_log.append(f"matched '{col}' -> '{field}' (score {score:.2f})")
        for field, col in mapping.items():
            if col is None:
                self.match_log.append(f"NO MATCH found for field '{field}'")
        accuracy = sum(col is not None for col in mapping.values()) / len(STANDARD_FIELDS)
        self.match_log.append(f"field mapping accuracy: {accuracy:.0%}")
        if accuracy < 0.9:
            self.match_log.append("WARNING: mapping accuracy below the 90% target")
        for line in self.match_log:
            logger.info(line)
        return mapping, accuracy

    def load_raw_data(self, path):
        """Load an Excel or CSV table. Returns False (raw_data stays None) on failure."""
        self.raw_data = None
        file_path = Path(path)
        try:
            if not file_path.is_file():
                raise FileNotFoundError(f"file not found: {file_path}")
            suffix = file_path.suffix.lower()
            if suffix in (".xlsx", ".xlsm", ".xls"):
                table = pd.read_excel(file_path)
            elif suffix == ".csv":
                table = pd.read_csv(file_path)
            else:
                raise ValueError(f"unsupported file type '{suffix}'")
        except Exception as exc:  # any read failure means the file cannot be loaded
            logger.error("cannot load %s: %s", file_path, exc)
            return False

        if table.empty:
            logger.error("%s contains no rows", file_path)
            return False

        self.source_columns = [str(c) for c in table.columns]
        mapping, accuracy = self.match_columns(table.columns)
        self.column_mapping = mapping
        self.match_accuracy = accuracy
        missing = [field for field, col in mapping.items() if col is None]
        if missing:
            logger.error("required fields not found: %s", ", ".join(missing))
            return False

        standard = pd.DataFrame({field: table[mapping[field]] for field in STANDARD_FIELDS})
        cleaned = self._clean(standard)
        if cleaned.empty:
            logger.error("no valid rows remain after cleaning %s", file_path)
            return False
        self.raw_data = cleaned
        logger.info("loaded %d valid rows from %s", len(cleaned), file_path)
        return True

    def _clean(self, df):
        """Integrity checks and cleaning: dates, missing values, negatives, monotonicity."""
        issues = []
        df = df.copy()
        df["date"] = pd.to_datetime(df["date"], errors="coerce")
        bad_dates = int(df["date"].isna().sum())
        if bad_dates:
            issues.append(f"{bad_dates} rows with invalid dates were dropped")
        df = df.dropna(subset=["date"])
        for col in NUMERIC_FIELDS:
            df[col] = pd.to_numeric(df[col], errors="coerce")
            missing = int(df[col].isna().sum())
            if missing:
                issues.append(f"{missing} missing values in '{col}' were interpolated")
                df[col] = df[col].interpolate(limit_direction="both").fillna(0.0)
            negatives = int((df[col] < 0).sum())
            if negatives:
                issues.append(f"{negatives} negative values in '{col}' were clipped to 0")
                df[col] = df[col].clip(lower=0.0)
        df = df.sort_values("date").drop_duplicates("date", keep="last").reset_index(drop=True)
        for col in NUMERIC_FIELDS:
            decreases = int((df[col].diff() < 0).sum())
            if decreases:
                issues.append(f"{decreases} decreases in cumulative '{col}' were corrected")
                df[col] = df[col].cummax()
        self.integrity_issues = issues
        for issue in issues:
            logger.warning(issue)
        return df.reset_index(drop=True)

    def preprocess(self, population=HUBEI_POPULATION):
        """Derive daily S, E, I, R counts from cumulative data.

        I = confirmed - deaths - recovered (active cases)
        R = deaths + recovered
        E = cases confirmed within the next INCUBATION_DAYS days (pending exposed)
        S = N - confirmed - E
        """
        if self.raw_data is None:
            raise ValueError("no data loaded; call load_raw_data() successfully first")
        n_pop = check_positive("population", population)
        df = self.raw_data
        confirmed = df["cumulative_confirmed"].to_numpy(dtype=float)
        deaths = df["cumulative_deaths"].to_numpy(dtype=float)
        recovered = df["cumulative_recovered"].to_numpy(dtype=float)
        if np.any(confirmed > n_pop):
            raise ValueError("cumulative confirmed cases exceed the population")

        n_days = len(confirmed)
        lookahead = np.minimum(np.arange(n_days) + INCUBATION_DAYS, n_days - 1)
        exposed = np.clip(confirmed[lookahead] - confirmed, 0.0, None)
        infected = np.clip(confirmed - deaths - recovered, 0.0, None)
        removed = deaths + recovered
        susceptible = np.clip(n_pop - confirmed - exposed, 0.0, None)
        new_confirmed = np.diff(confirmed, prepend=confirmed[0])

        self.processed = pd.DataFrame(
            {
                "date": df["date"].to_numpy(),
                "S": susceptible,
                "E": exposed,
                "I": infected,
                "R": removed,
                "new_confirmed": new_confirmed,
            }
        )
        return self.processed

    def write_state_files(self, out_dir):
        """Write s.txt, i.txt, r.txt and e.txt (one value per line). Returns the paths."""
        if self.processed is None:
            raise ValueError("preprocess() must be called before writing state files")
        directory = ensure_dir(out_dir)
        paths = {}
        for file_name, column in (("s.txt", "S"), ("i.txt", "I"), ("r.txt", "R"), ("e.txt", "E")):
            target = directory / file_name
            with open(target, "w", encoding="utf-8") as handle:
                for value in self.processed[column].to_numpy(dtype=float):
                    handle.write(f"{value:.2f}\n")
            paths[column] = target
            logger.info("wrote %s", target)
        return paths

    def save_raw_csv(self, path):
        """Save the cleaned raw table as CSV (raw data, CSV format)."""
        if self.raw_data is None:
            raise ValueError("no raw data to save")
        target = Path(path)
        ensure_dir(target.parent)
        self.raw_data.to_csv(target, index=False)
        return target
