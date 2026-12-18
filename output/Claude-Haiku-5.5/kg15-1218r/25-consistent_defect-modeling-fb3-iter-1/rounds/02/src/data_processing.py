"""Hubei COVID-19 data loading, column-name matching, integrity checks and preprocessing."""

import logging
import os
import re

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

STANDARD_FIELDS = ("date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
NUMERIC_FIELDS = STANDARD_FIELDS[1:]

# Matching rules per standard field.
#   aliases   : normalised names that match exactly (confidence 1.0)
#   keywords  : groups of substrings that must all occur (confidence 0.8)
#   forbidden : substrings that exclude a column (e.g. daily new cases)
FIELD_RULES = {
    "date": {
        "aliases": {"date", "day", "time", "reportdate", "日期", "时间", "报告日期"},
        "keywords": [("date",), ("日期",), ("时间",)],
        "forbidden": (),
    },
    "cumulative_confirmed": {
        "aliases": {"cumulativeconfirmed", "confirmedcumulative", "totalconfirmed",
                    "cumconfirmed", "confirmedcases", "cumulativecases",
                    "累计确诊", "累计确诊病例", "确诊累计"},
        "keywords": [("confirm",), ("确诊",)],
        "forbidden": ("new", "daily", "新增", "每日", "death", "死亡",
                      "recover", "治愈", "discharg", "出院"),
    },
    "cumulative_deaths": {
        "aliases": {"cumulativedeaths", "totaldeaths", "cumdeaths", "deaths", "death",
                    "累计死亡", "累计死亡病例", "死亡"},
        "keywords": [("death",), ("死亡",)],
        "forbidden": ("new", "daily", "新增", "每日"),
    },
    "cumulative_recovered": {
        "aliases": {"cumulativerecovered", "totalrecovered", "cumrecovered", "recovered",
                    "discharged", "cumulativedischarged", "累计治愈", "累计出院", "治愈", "出院"},
        "keywords": [("recover",), ("discharg",), ("治愈",), ("出院",)],
        "forbidden": ("new", "daily", "新增", "每日"),
    },
}

_SEPARATORS = re.compile(r"[\s_\-./\\()（）:：]+")


def normalize_column_name(name):
    """Lower-case a column name and remove separators (spaces, underscores, dashes, dots)."""
    return _SEPARATORS.sub("", str(name).strip().lower())


class ColumnMapper:
    """Maps raw column names onto standard field names and logs every decision."""

    def __init__(self, logPath=None):
        self.logPath = logPath
        self.mappingAccuracy = 0.0
        self.confidence = {}
        self.mapping = {}
        self.log_lines = []

    def _log(self, line):
        self.log_lines.append(line)
        logger.debug(line)

    def match_column(self, raw_name):
        """Return (standard_name, confidence) for one raw column, or (None, 0.0)."""
        key = normalize_column_name(raw_name)
        if not key:
            return None, 0.0
        best_field, best_conf = None, 0.0
        for field, rule in FIELD_RULES.items():
            if any(bad in key for bad in rule["forbidden"]):
                continue
            conf = 0.0
            if key in rule["aliases"]:
                conf = 1.0
            elif any(all(token in key for token in group) for group in rule["keywords"]):
                conf = 0.8
            if conf > best_conf:
                best_field, best_conf = field, conf
        return best_field, best_conf

    def map_columns(self, columns):
        """Map raw column names; returns a dict raw_name -> standard_name."""
        self.log_lines = []
        best = {}
        self.confidence = {}
        for raw in columns:
            std, conf = self.match_column(raw)
            if std is None:
                self._log(f"UNMATCHED  '{raw}' kept under its original name")
                continue
            if std in best and best[std][1] >= conf:
                self._log(f"DUPLICATE  '{raw}' ignored, '{best[std][0]}' already maps to {std}")
                continue
            if std in best:
                self._log(f"DUPLICATE  '{best[std][0]}' replaced by higher-confidence '{raw}'")
            self._log(f"MATCHED    '{raw}' -> {std} (confidence {conf:.2f})")
            best[std] = (raw, conf)

        self.mapping = {}
        for std, (raw, conf) in best.items():
            self.mapping[raw] = std
            self.confidence[raw] = conf
        found = [f for f in STANDARD_FIELDS if f in best]
        self.mappingAccuracy = len(found) / float(len(STANDARD_FIELDS))
        for field in STANDARD_FIELDS:
            if field not in best:
                self._log(f"MISSING    standard field '{field}' was not found")
        self._log(f"SUMMARY    mapping accuracy = {self.mappingAccuracy:.0%}")
        self._write_log()
        return dict(self.mapping)

    def _write_log(self):
        if not self.logPath:
            return
        directory = os.path.dirname(os.path.abspath(self.logPath))
        os.makedirs(directory, exist_ok=True)
        with open(self.logPath, "w", encoding="utf-8") as fh:
            fh.write("\n".join(self.log_lines) + "\n")


class DataProcessor:
    """Loads epidemic tables, checks their integrity and produces S, E, I, R series."""

    def __init__(self, log_path=None):
        self.raw_data = None
        self.column_mapper = ColumnMapper(log_path)
        self.integrity_issues = []
        self.processed = None
        self.source_path = None

    # ------------------------------------------------------------------
    # Loading
    # ------------------------------------------------------------------
    @staticmethod
    def _read_table(path):
        if not os.path.isfile(path):
            raise FileNotFoundError(f"file not found: {path}")
        ext = os.path.splitext(path)[1].lower()
        if ext in (".xlsx", ".xlsm"):
            return pd.read_excel(path, engine="openpyxl")
        if ext == ".xls":
            return pd.read_excel(path)
        if ext == ".csv":
            try:
                return pd.read_csv(path, encoding="utf-8-sig")
            except UnicodeDecodeError:
                return pd.read_csv(path, encoding="gbk")
        raise ValueError(f"unsupported file type '{ext}'")

    def load_raw_data(self, path):
        """Load a table, map its columns and store it in self.raw_data.

        Returns False (with raw_data left as None) when the file cannot be
        loaded or the key fields cannot be found.
        """
        self.raw_data = None
        self.integrity_issues = []
        try:
            table = self._read_table(path)
        except Exception as exc:
            logger.error("Cannot load %s: %s", path, exc)
            return False
        if table is None or table.empty:
            logger.error("Table %s is empty", path)
            return False

        mapping = self.column_mapper.map_columns(list(table.columns))
        table = table.rename(columns=mapping)
        missing = [f for f in STANDARD_FIELDS if f not in table.columns]
        if missing:
            logger.error("Key fields missing from %s: %s", path, ", ".join(missing))
            return False

        table = table.loc[:, ~table.columns.duplicated()].copy()
        table["date"] = pd.to_datetime(table["date"], errors="coerce")
        for field in NUMERIC_FIELDS:
            table[field] = pd.to_numeric(table[field], errors="coerce")

        self.integrity_issues = self.check_integrity(table)
        for issue in self.integrity_issues:
            logger.warning("Data integrity: %s", issue)
        self.raw_data = self._repair(table)
        self.source_path = path
        return True

    # ------------------------------------------------------------------
    # Integrity checks and repair
    # ------------------------------------------------------------------
    @staticmethod
    def check_integrity(table):
        """Return a list of human-readable integrity issues (empty when clean)."""
        issues = []
        if table.empty:
            return ["table has no rows"]
        unparsed = int(table["date"].isna().sum())
        if unparsed:
            issues.append(f"{unparsed} row(s) with unparseable date")
        duplicated = int(table["date"].dropna().duplicated().sum())
        if duplicated:
            issues.append(f"{duplicated} duplicated date(s)")
        valid = table.dropna(subset=["date"]).sort_values("date")
        for field in NUMERIC_FIELDS:
            column = table[field]
            missing = int(column.isna().sum())
            if missing:
                issues.append(f"'{field}' has {missing} missing value(s)")
            negative = int((column < 0).sum())
            if negative:
                issues.append(f"'{field}' has {negative} negative value(s)")
            drops = int((valid[field].diff() < 0).sum())
            if drops:
                issues.append(f"'{field}' decreases on {drops} day(s); cumulative series must be monotone")
        return issues

    @staticmethod
    def _repair(table):
        """Drop rows without dates, sort, fill gaps and enforce non-negative monotone totals."""
        table = table.dropna(subset=["date"]).sort_values("date")
        table = table.drop_duplicates("date", keep="last").copy()
        for field in NUMERIC_FIELDS:
            table[field] = table[field].ffill().fillna(0.0).clip(lower=0.0).cummax()
        return table.reset_index(drop=True)

    def save_raw_csv(self, path):
        """Write the loaded (standardised) raw table as CSV."""
        if self.raw_data is None:
            raise ValueError("no raw data loaded")
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        self.raw_data.to_csv(path, index=False, encoding="utf-8-sig")
        return path

    # ------------------------------------------------------------------
    # Preprocessing
    # ------------------------------------------------------------------
    def preprocess(self, population, incubation_days=5):
        """Compute daily S, E, I, R series.

        I : active confirmed cases = cumulative confirmed - deaths - recovered
        R : removed cases = deaths + recovered
        E : exposed individuals that are confirmed within the incubation period
            (new cases over the next ``incubation_days`` days)
        S : population - E - I - R (clipped at zero)

        Returns a DataFrame with columns date, S, E, I, R and stores it in self.processed.
        """
        if self.raw_data is None:
            raise ValueError("no data loaded: call load_raw_data() first")
        if population <= 0:
            raise ValueError("population must be positive")
        if incubation_days < 1:
            raise ValueError("incubation_days must be at least 1")

        df = self.raw_data
        confirmed = df["cumulative_confirmed"].to_numpy(dtype=float)
        deaths = df["cumulative_deaths"].to_numpy(dtype=float)
        recovered = df["cumulative_recovered"].to_numpy(dtype=float)
        n = len(df)
        if n == 0:
            raise ValueError("no rows available for preprocessing")

        removed = deaths + recovered
        active = np.clip(confirmed - removed, 0.0, None)
        new_cases = np.clip(np.diff(confirmed, prepend=confirmed[0]), 0.0, None)
        cumulative_new = np.cumsum(new_cases)
        t = np.arange(n)
        horizon = np.minimum(t + int(incubation_days), n - 1)
        exposed = np.clip(cumulative_new[horizon] - cumulative_new[t], 0.0, None)
        susceptible = np.clip(population - exposed - active - removed, 0.0, None)

        self.processed = pd.DataFrame({
            "date": df["date"].to_numpy(),
            "S": np.rint(susceptible).astype(np.int64),
            "E": np.rint(exposed).astype(np.int64),
            "I": np.rint(active).astype(np.int64),
            "R": np.rint(removed).astype(np.int64),
        })
        return self.processed

    def save_processed(self, output_dir):
        """Write s.txt, i.txt, r.txt and e.txt (one 'date value' line per day)."""
        if self.processed is None:
            raise ValueError("no processed series: call preprocess() first")
        os.makedirs(output_dir, exist_ok=True)
        dates = pd.to_datetime(self.processed["date"]).dt.strftime("%Y-%m-%d")
        paths = []
        for file_stem, column in (("s", "S"), ("i", "I"), ("r", "R"), ("e", "E")):
            path = os.path.join(output_dir, f"{file_stem}.txt")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write("# date value\n")
                for day, value in zip(dates, self.processed[column]):
                    fh.write(f"{day} {int(value)}\n")
            paths.append(path)
        return paths
