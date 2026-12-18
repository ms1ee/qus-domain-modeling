"""Loading, column matching, cleaning and preprocessing of Hubei COVID-19 data."""
import difflib
import logging
import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from config import INCUBATION_DAYS_FOR_EXPOSED_PROXY
from validation import is_valid_population

logger = logging.getLogger(__name__)

KEYWORD_ACCURACY = 0.9
FUZZY_CUTOFF = 0.75
MAX_HEADER_ROWS = 5

STANDARD_FIELDS = {
    "date": {
        "aliases": ["date", "report_date", "reportdate", "day", "日期", "报告日期", "时间"],
        "keywords": ["date", "日期"],
        "exclude": ["update"],
    },
    "cumulative_confirmed": {
        "aliases": ["cumulative_confirmed", "cumulative_confirmed_cases", "confirmed_cumulative",
                    "total_confirmed", "cum_confirmed", "累计确诊", "累计确诊病例"],
        "keywords": ["confirm", "确诊"],
        "exclude": ["new", "daily", "increase", "新增", "每日"],
    },
    "cumulative_deaths": {
        "aliases": ["cumulative_deaths", "deaths", "death_cumulative", "total_deaths",
                    "cum_deaths", "累计死亡", "累计死亡病例"],
        "keywords": ["death", "died", "死亡"],
        "exclude": ["new", "daily", "新增", "每日"],
    },
    "cumulative_recovered": {
        "aliases": ["cumulative_recovered", "cumulative_discharged", "cumulative_discharges",
                    "discharges", "recovered", "total_recovered", "累计治愈", "累计出院"],
        "keywords": ["recover", "discharg", "cure", "治愈", "出院"],
        "exclude": ["new", "daily", "新增", "每日"],
    },
}
NUMERIC_FIELDS = ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")


@dataclass
class ColumnMapping:
    """Mapping of one standard field to a source column."""
    standard_field: str
    source_column: object
    match_method: str
    match_accuracy: float


def normalize_name(name):
    """Normalise a column name: lower case, separators unified to underscores, punctuation removed."""
    text = str(name).strip().lower()
    text = re.sub(r"[\s\-\./]+", "_", text)
    text = re.sub(r"[^0-9a-z_\u4e00-\u9fff]", "", text)
    text = re.sub(r"_+", "_", text).strip("_")
    return text


def match_columns(columns):
    """Match source columns to the standard fields.

    Strategy per field: exact alias match (accuracy 1.0), keyword match with exclusion
    words (accuracy 0.9), then fuzzy similarity against aliases (accuracy = similarity).
    Returns one ColumnMapping per standard field; unmatched fields have source_column None.
    """
    mappings = []
    used = set()
    normalized = {col: normalize_name(col) for col in columns}
    for field, spec in STANDARD_FIELDS.items():
        aliases = [normalize_name(a) for a in spec["aliases"]]
        keywords = [normalize_name(k) for k in spec["keywords"]]
        excludes = [normalize_name(e) for e in spec["exclude"]]
        candidates = [c for c in columns if c not in used]
        chosen = None
        for col in candidates:
            if normalized[col] in aliases:
                chosen = ColumnMapping(field, col, "exact", 1.0)
                break
        if chosen is None:
            for col in candidates:
                name = normalized[col]
                if any(e and e in name for e in excludes):
                    continue
                if any(k and k in name for k in keywords):
                    chosen = ColumnMapping(field, col, "keyword", KEYWORD_ACCURACY)
                    break
        if chosen is None:
            best_col, best_ratio = None, 0.0
            for col in candidates:
                for alias in aliases:
                    ratio = difflib.SequenceMatcher(None, normalized[col], alias).ratio()
                    if ratio > best_ratio:
                        best_col, best_ratio = col, ratio
            if best_col is not None and best_ratio >= FUZZY_CUTOFF:
                chosen = ColumnMapping(field, best_col, "fuzzy", round(best_ratio, 3))
        if chosen is None:
            chosen = ColumnMapping(field, None, "unmatched", 0.0)
        else:
            used.add(chosen.source_column)
        mappings.append(chosen)
    return mappings


class DataProcessor:
    """Loads the epidemic table, maps columns, cleans data and derives S, E, I, R series."""

    def __init__(self):
        self.raw_data = None
        self.source_path = None
        self.row_count = 0
        self.column_count = 0
        self.column_mappings = []
        self.mapping_accuracy = 0.0
        self.match_log = []
        self.integrity_issues = []

    def _log(self, message, level=logging.INFO):
        self.match_log.append(message)
        logger.log(level, message)

    def _note_issue(self, message):
        self.integrity_issues.append(message)
        self._log(f"integrity check: {message}", logging.WARNING)

    def load_raw_data(self, path):
        """Load and standardise the epidemic table.

        Returns True on success. Returns False (raw_data stays None) if the file cannot be
        loaded or its columns cannot be matched.
        """
        self.raw_data = None
        self.match_log = []
        self.integrity_issues = []
        self.column_mappings = []
        self.mapping_accuracy = 0.0
        self.source_path = str(path)
        try:
            return self._load(Path(path))
        except Exception as exc:  # defensive: loading must never crash the caller
            self._log(f"unexpected error while loading {path}: {exc}", logging.ERROR)
            self.raw_data = None
            return False

    def _read_frame(self, path, suffix, header_row):
        if suffix == ".csv":
            return pd.read_csv(path, header=header_row)
        return pd.read_excel(path, engine="openpyxl", header=header_row)

    def _load(self, path):
        if not path.is_file():
            self._log(f"file not found: {path}", logging.ERROR)
            return False
        suffix = path.suffix.lower()
        if suffix not in (".xlsx", ".xlsm", ".csv"):
            self._log(f"unsupported file format '{suffix}' (expected .xlsx or .csv)", logging.ERROR)
            return False

        frame, mappings = None, None
        for header_row in range(MAX_HEADER_ROWS):
            candidate = self._read_frame(path, suffix, header_row)
            candidate_mappings = match_columns(list(candidate.columns))
            if all(m.source_column is not None for m in candidate_mappings):
                frame, mappings = candidate, candidate_mappings
                self._log(f"header detected at row {header_row}")
                break
        if frame is None:
            self._log("could not match all required fields to columns", logging.ERROR)
            return False

        for mapping in mappings:
            self._log(
                f"{mapping.standard_field} <- '{mapping.source_column}' "
                f"via {mapping.match_method} (accuracy {mapping.match_accuracy:.2f})"
            )
        self.column_mappings = mappings
        self.mapping_accuracy = sum(m.match_accuracy for m in mappings) / len(mappings)
        self._log(f"mapping accuracy: {self.mapping_accuracy:.1%}")

        self.row_count, self.column_count = frame.shape
        data = self._clean(frame, mappings)
        if data is None:
            return False
        self.raw_data = data
        self._log(f"loaded {len(data)} daily records from {path.name}")
        return True

    def _clean(self, frame, mappings):
        """Parse dates and numbers, repair gaps, enforce monotone cumulative counts."""
        source = {m.standard_field: m.source_column for m in mappings}
        data = pd.DataFrame()
        dates = pd.to_datetime(frame[source["date"]], errors="coerce")
        bad_dates = int(dates.isna().sum())
        if bad_dates:
            self._note_issue(f"{bad_dates} row(s) with invalid dates were dropped")
        data["date"] = dates
        for field in NUMERIC_FIELDS:
            values = pd.to_numeric(frame[source[field]], errors="coerce")
            missing = int(values.isna().sum())
            if missing:
                self._note_issue(f"{field}: {missing} missing value(s) interpolated")
                values = values.interpolate(limit_direction="both")
            values = values.fillna(0.0)
            negative = int((values < 0).sum())
            if negative:
                self._note_issue(f"{field}: {negative} negative value(s) set to 0")
                values = values.clip(lower=0)
            data[field] = values.to_numpy(dtype=float)

        data = data[data["date"].notna()].copy()
        data = data.sort_values("date").drop_duplicates("date", keep="last").reset_index(drop=True)
        if len(data) < 2:
            self._log("at least two valid daily records are required", logging.ERROR)
            return None

        for field in NUMERIC_FIELDS:
            arr = data[field].to_numpy(dtype=float)
            monotone = np.maximum.accumulate(arr)
            changed = int(np.sum(monotone != arr))
            if changed:
                self._note_issue(f"{field}: {changed} non-monotone value(s) corrected")
            data[field] = np.rint(monotone).astype(int)

        removed = data["cumulative_deaths"].to_numpy() + data["cumulative_recovered"].to_numpy()
        inconsistent = int(np.sum(removed > data["cumulative_confirmed"].to_numpy()))
        if inconsistent:
            self._note_issue(f"{inconsistent} day(s) where deaths+recovered exceed confirmed cases")
        return data

    def compute_daily_states(self, population, incubation_days=INCUBATION_DAYS_FOR_EXPOSED_PROXY):
        """Derive daily S, E, I, R series (S + E + I + R = population).

        I = confirmed - deaths - recovered; R = deaths + recovered;
        E = proxy: cases confirmed within the next `incubation_days` days;
        S = population - confirmed - E.
        """
        if self.raw_data is None:
            raise ValueError("no data loaded: call load_raw_data first")
        if not is_valid_population(population):
            raise ValueError(f"population must be a positive integer, got {population!r}")
        k = int(incubation_days)
        if k < 1:
            raise ValueError("incubation_days must be >= 1")
        confirmed = self.raw_data["cumulative_confirmed"].to_numpy(dtype=float)
        deaths = self.raw_data["cumulative_deaths"].to_numpy(dtype=float)
        recovered = self.raw_data["cumulative_recovered"].to_numpy(dtype=float)
        n = len(confirmed)
        future_idx = np.minimum(np.arange(n) + k, n - 1)
        exposed = np.maximum(confirmed[future_idx] - confirmed, 0.0)
        infectious_raw = confirmed - deaths - recovered
        if np.any(infectious_raw < 0):
            self._note_issue("negative active infections clipped to 0")
        infectious = np.maximum(infectious_raw, 0.0)
        removed = deaths + recovered
        susceptible = np.maximum(population - confirmed - exposed, 0.0)
        return pd.DataFrame({
            "date": self.raw_data["date"].to_numpy(),
            "S": susceptible,
            "E": exposed,
            "I": infectious,
            "R": removed,
        })

    def observed_series(self, population):
        """Return a dictionary of float arrays S, E, I, R plus the 'dates' array."""
        states = self.compute_daily_states(population)
        series = {key: states[key].to_numpy(dtype=float) for key in ("S", "E", "I", "R")}
        series["dates"] = states["date"].to_numpy()
        return series

    def export_standard_files(self, output_dir, population):
        """Write s.txt, i.txt, r.txt and e.txt (tab-separated date and value per line)."""
        states = self.compute_daily_states(population)
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        paths = {}
        for column, file_name in (("S", "s.txt"), ("I", "i.txt"), ("R", "r.txt"), ("E", "e.txt")):
            lines = [f"date\t{column}"]
            for date, value in zip(states["date"], states[column]):
                lines.append(f"{pd.Timestamp(date):%Y-%m-%d}\t{value:.0f}")
            path = out / file_name
            path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            paths[file_name] = str(path)
            logger.info("wrote %s", path)
        return paths

    def write_match_log(self, path):
        """Write the column-matching and integrity log to a text file."""
        lines = list(self.match_log)
        if self.integrity_issues:
            lines.append("")
            lines.append("Integrity issues:")
            lines.extend(f"- {issue}" for issue in self.integrity_issues)
        out = Path(path)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return str(out)
