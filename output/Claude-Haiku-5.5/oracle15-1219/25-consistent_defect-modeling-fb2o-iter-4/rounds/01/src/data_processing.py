"""Loading, column matching, integrity checks and preprocessing of COVID-19 data."""

import logging
import os
import re
from difflib import SequenceMatcher

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

# Standard field -> accepted column name formats (Chinese, English, underscores,
# spaces, camel case, abbreviations).
STANDARD_FIELDS = {
    "date": ["date", "日期", "time", "report_date", "reportdate", "dt", "day"],
    "cumulative_confirmed": [
        "cumulative_confirmed", "cumulative confirmed", "累计确诊", "累计确诊病例",
        "确诊", "确诊病例", "confirmed", "confirmed_cases", "total_confirmed",
        "cum_confirmed", "ConfirmedCases", "CumulativeConfirmed",
    ],
    "cumulative_deaths": [
        "cumulative_deaths", "cumulative deaths", "累计死亡", "累计死亡病例",
        "死亡", "死亡病例", "deaths", "death", "total_deaths", "cum_deaths",
    ],
    "cumulative_recovered": [
        "cumulative_recovered", "cumulative recovered", "累计治愈", "累计出院",
        "治愈", "出院", "recovered", "discharged", "cured", "total_recovered",
        "cum_recovered",
    ],
}

NUMERIC_FIELDS = ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
MATCH_THRESHOLD = 0.7
CONTAINMENT_SCORE = 0.85
DAILY_MARKERS = ("新增", "每日", "daily", "new", "increase", "increment")
HUBEI_POPULATION = 58_500_000


def normalize_column_name(name):
    """Lower-case a column name and remove separators and punctuation."""
    text = str(name).strip().lower()
    return re.sub(r"[\s_\-./()\[\]:：（）]+", "", text)


def _has_cjk(text):
    return any("\u4e00" <= ch <= "\u9fff" for ch in text)


def score_column_match(column, synonym):
    """Similarity score in [0, 1] between a data column and a synonym.

    * 0 if the column is a daily-increment column while the synonym is cumulative.
    * 1.0 for identical normalised names.
    * 0.85 for substring containment (min length 4, or 2 for Chinese names).
    * Otherwise the sequence similarity if it reaches MATCH_THRESHOLD.
    """
    ncol = normalize_column_name(column)
    nsyn = normalize_column_name(synonym)
    if not ncol or not nsyn:
        return 0.0
    column_is_daily = any(marker in ncol for marker in DAILY_MARKERS)
    synonym_is_daily = any(marker in nsyn for marker in DAILY_MARKERS)
    if column_is_daily and not synonym_is_daily:
        return 0.0
    if ncol == nsyn:
        return 1.0
    min_len = 2 if (_has_cjk(ncol) and _has_cjk(nsyn)) else 4
    if min(len(ncol), len(nsyn)) >= min_len and (nsyn in ncol or ncol in nsyn):
        return CONTAINMENT_SCORE
    ratio = SequenceMatcher(None, ncol, nsyn).ratio()
    return ratio if ratio >= MATCH_THRESHOLD else 0.0


class DataProcessor:
    """Loads Hubei COVID-19 data and derives S, E, I, R series."""

    def __init__(self):
        self.raw_data = None
        self.compartments = None
        self.column_mapping = {}
        self.mapping_records = []
        self.mapping_accuracy = 0.0
        self.matching_log = []
        self.integrity_issues = []
        self.source_file = None

    def _log(self, message, level=logging.INFO):
        self.matching_log.append(f"[{logging.getLevelName(level)}] {message}")
        logger.log(level, message)

    def _read_file(self, path):
        ext = os.path.splitext(path)[1].lower()
        if ext in (".xlsx", ".xlsm"):
            return pd.read_excel(path, engine="openpyxl")
        if ext == ".csv":
            return pd.read_csv(path)
        raise ValueError(f"unsupported file extension '{ext}'")

    def match_columns(self, columns):
        """Map data columns to standard fields with a greedy best-score assignment.

        Returns:
            dict mapping standard field name -> source column name.
        """
        candidates = []
        for column in columns:
            for field, synonyms in STANDARD_FIELDS.items():
                best_score, best_syn = 0.0, None
                for syn in synonyms:
                    score = score_column_match(column, syn)
                    if score > best_score:
                        best_score, best_syn = score, syn
                if best_score > 0:
                    candidates.append((best_score, str(column), field, best_syn))

        candidates.sort(key=lambda c: (-c[0], c[1], c[2]))
        mapping, used_columns = {}, set()
        self.mapping_records = []
        for score, column, field, syn in candidates:
            if field in mapping or column in used_columns:
                continue
            mapping[field] = column
            used_columns.add(column)
            self.mapping_records.append({
                "source_column": column,
                "standard_field": field,
                "match_score": round(score, 3),
                "matched_synonym": syn,
            })
            self._log(f"MATCH '{column}' -> '{field}' (score={score:.2f}, synonym='{syn}')")

        for field in STANDARD_FIELDS:
            if field not in mapping:
                self._log(f"MISS no column matched standard field '{field}'", logging.WARNING)
        for column in columns:
            if str(column) not in used_columns:
                self._log(f"UNUSED column '{column}'")

        self.column_mapping = mapping
        self.mapping_accuracy = len(mapping) / len(STANDARD_FIELDS)
        return mapping

    def check_data_integrity(self, table):
        """Return a list of integrity problems found in the standardised table."""
        issues = []
        if table.empty:
            issues.append("the table contains no rows")
            return issues
        if table["date"].duplicated().any():
            issues.append("duplicate dates were found")
        for field in NUMERIC_FIELDS:
            if field not in table.columns:
                continue
            values = table[field].astype(float)
            if (values < 0).any():
                issues.append(f"{field} contains negative values")
            if (values.diff().dropna() < 0).any():
                issues.append(f"{field} is not non-decreasing (possible data revision)")
        return issues

    def load_raw_data(self, path):
        """Load an Excel or CSV file and standardise its columns.

        Returns:
            True on success; False (with raw_data left as None) if the file cannot be loaded
            or lacks the mandatory date and confirmed-case columns.
        """
        self.raw_data = None
        self.matching_log = []
        self.integrity_issues = []
        self.source_file = str(path)

        if not os.path.isfile(path):
            self._log(f"ERROR file not found: {path}", logging.ERROR)
            return False
        try:
            frame = self._read_file(path)
        except Exception as exc:  # any read failure is reported, not raised
            self._log(f"ERROR could not read '{path}': {exc}", logging.ERROR)
            return False
        if frame is None or frame.empty:
            self._log(f"ERROR file '{path}' contains no data", logging.ERROR)
            return False

        mapping = self.match_columns(list(frame.columns))
        if "date" not in mapping or "cumulative_confirmed" not in mapping:
            self._log("ERROR mandatory fields 'date' and 'cumulative_confirmed' not found",
                      logging.ERROR)
            return False

        table = pd.DataFrame(index=frame.index)
        for field in STANDARD_FIELDS:
            if field in mapping:
                table[field] = frame[mapping[field]]
            else:
                table[field] = np.nan
                if field not in ("date", "cumulative_confirmed"):
                    self._log(f"WARNING field '{field}' missing, treated as zero",
                              logging.WARNING)

        table["date"] = pd.to_datetime(table["date"], errors="coerce")
        invalid_dates = int(table["date"].isna().sum())
        if invalid_dates:
            self._log(f"WARNING dropped {invalid_dates} rows with unparseable dates",
                      logging.WARNING)
            table = table.dropna(subset=["date"])

        for field in NUMERIC_FIELDS:
            table[field] = pd.to_numeric(table[field], errors="coerce")
        table[list(NUMERIC_FIELDS)] = (
            table[list(NUMERIC_FIELDS)].ffill().fillna(0).round().astype(np.int64))

        table = table.sort_values("date", kind="mergesort").reset_index(drop=True)
        table = table[["date", *NUMERIC_FIELDS]]

        self.integrity_issues = self.check_data_integrity(table)
        for message in self.integrity_issues:
            self._log(f"WARNING integrity: {message}", logging.WARNING)

        self.raw_data = table
        self._log(f"LOADED {len(table)} rows, mapping accuracy {self.mapping_accuracy:.0%}")
        return True

    def write_matching_log(self, path):
        """Write the column matching log to a text file."""
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("Column matching log\n")
            handle.write("=" * 60 + "\n")
            handle.write("\n".join(self.matching_log) + "\n")
            handle.write(f"\nMapping accuracy: {self.mapping_accuracy:.2%}\n")
        return path

    def save_raw_csv(self, path):
        """Save the standardised raw data as CSV."""
        if self.raw_data is None:
            raise RuntimeError("no raw data loaded")
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        self.raw_data.to_csv(path, index=False, date_format="%Y-%m-%d")
        return path

    def compute_compartments(self, population=HUBEI_POPULATION, latent_days=5):
        """Derive daily S, E, I, R values from the cumulative data.

        I = cumulative confirmed - deaths - recovered (active cases).
        R = deaths + recovered.
        E = confirmed cases in the following ``latent_days`` (incubation period).
        S = N - cumulative confirmed - E, so that S + E + I + R = N.

        Returns:
            pandas.DataFrame with columns date, S, E, I, R.
        """
        if self.raw_data is None:
            raise RuntimeError("no raw data loaded")
        if population <= 0:
            raise ValueError("population must be positive")
        if latent_days < 1:
            raise ValueError("latent_days must be at least 1")
        df = self.raw_data
        cum_conf = df["cumulative_confirmed"].to_numpy(dtype=float)
        deaths = df["cumulative_deaths"].to_numpy(dtype=float)
        recovered = df["cumulative_recovered"].to_numpy(dtype=float)
        n = len(df)
        future_index = np.minimum(np.arange(n) + int(latent_days), n - 1)

        exposed = np.clip(cum_conf[future_index] - cum_conf, 0.0, None)
        infectious = np.clip(cum_conf - deaths - recovered, 0.0, None)
        removed = deaths + recovered
        susceptible = np.clip(population - cum_conf - exposed, 0.0, None)

        self.compartments = pd.DataFrame({
            "date": df["date"].to_numpy(),
            "S": susceptible,
            "E": exposed,
            "I": infectious,
            "R": removed,
        })
        return self.compartments

    def write_processed_files(self, output_dir, compartments=None):
        """Write s.txt, i.txt, r.txt and e.txt (tab-separated: date, value)."""
        table = compartments if compartments is not None else self.compartments
        if table is None:
            raise RuntimeError("compartments have not been computed")
        os.makedirs(output_dir, exist_ok=True)
        dates = pd.to_datetime(table["date"]).dt.strftime("%Y-%m-%d")
        written = []
        for column, file_name in (("S", "s.txt"), ("I", "i.txt"),
                                  ("R", "r.txt"), ("E", "e.txt")):
            path = os.path.join(output_dir, file_name)
            out = pd.DataFrame({"date": dates, "value": table[column].round(2)})
            out.to_csv(path, sep="\t", index=False)
            written.append(path)
        return written

    def series(self, name):
        """Return one derived compartment ('S', 'E', 'I' or 'R') as a numpy array."""
        if self.compartments is None:
            raise RuntimeError("compartments have not been computed")
        return self.compartments[name].to_numpy(dtype=float)
