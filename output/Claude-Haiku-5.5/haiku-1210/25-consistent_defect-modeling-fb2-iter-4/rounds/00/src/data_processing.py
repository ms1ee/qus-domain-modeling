"""Loading, column-name matching, cleaning and preprocessing of COVID-19 case data."""
from __future__ import annotations

import difflib
import logging
import re
from pathlib import Path

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

# Standard field -> accepted synonyms (case, separators, Chinese/English mixes are normalised)
STANDARD_FIELDS = {
    "date": ["date", "日期", "报告日期", "数据日期", "time", "report_date", "dt"],
    "cumulative_confirmed": [
        "cumulative_confirmed", "cumulativeconfirmed", "confirmed_cumulative",
        "total_confirmed", "累计确诊", "确诊累计", "累计确诊病例", "累计确诊人数",
    ],
    "cumulative_deaths": [
        "cumulative_deaths", "cumulativedeaths", "deaths_cumulative", "total_deaths",
        "累计死亡", "死亡累计", "累计死亡病例",
    ],
    "cumulative_recovered": [
        "cumulative_recovered", "cumulativerecovered", "cumulative_discharged",
        "cumulativedischarged", "累计出院", "出院累计", "累计治愈",
        "discharged_cumulative", "recovered_cumulative",
    ],
}
REQUIRED_FIELDS = ("date", "cumulative_confirmed")
NUMERIC_FIELDS = ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
EXPECTED_ROW_COUNT = 77
FUZZY_CUTOFF = 0.75
EXCLUDED_TOKENS = ("new", "daily", "increase", "新增", "当日", "每日")
STATE_FILE_NAMES = {"S": "s.txt", "E": "e.txt", "I": "i.txt", "R": "r.txt"}


def normalize_name(name) -> str:
    """Lower-case a column name and strip spaces, underscores, hyphens and punctuation."""
    text = str(name).strip().lower()
    return re.sub(r"[\s_\-./()（）:：]+", "", text)


def match_columns(columns) -> tuple[dict, list]:
    """Match source column names to standard fields.

    Strategy per field: exact synonym match, then substring match, then fuzzy match.
    Returns (mapping, log_lines). mapping: standard field -> {source, method, accuracy}.
    """
    normalized = {}
    for col in columns:
        normalized.setdefault(normalize_name(col), col)

    mapping = {}
    log = []
    used = set()
    for std, synonyms in STANDARD_FIELDS.items():
        keys = [normalize_name(s) for s in synonyms]
        keys.append(normalize_name(std))
        found = None
        for key in keys:
            col = normalized.get(key)
            if col is not None and col not in used:
                found = (col, "exact", 1.0)
                break
        if found is None:
            for norm, col in normalized.items():
                if col in used or any(token in norm for token in EXCLUDED_TOKENS):
                    continue
                if any(len(k) >= 4 and k in norm for k in keys):
                    found = (col, "substring", 0.9)
                    break
        if found is None:
            pool = [n for n, c in normalized.items() if c not in used]
            close = difflib.get_close_matches(normalize_name(std), pool, n=1, cutoff=FUZZY_CUTOFF)
            if close:
                ratio = difflib.SequenceMatcher(None, normalize_name(std), close[0]).ratio()
                found = (normalized[close[0]], "fuzzy", round(ratio, 3))
        if found is None:
            log.append(f"[UNMATCHED] standard field '{std}' has no matching column")
            continue
        col, method, accuracy = found
        used.add(col)
        mapping[std] = {"source": col, "method": method, "accuracy": accuracy}
        log.append(f"[MATCH:{method}] '{col}' -> '{std}' (accuracy={accuracy:.2f})")
    return mapping, log


class DataProcessor:
    """Loads Hubei COVID-19 case data and produces daily S, E, I, R series."""

    def __init__(self):
        self.raw_data = None          # cleaned DataFrame with standard column names
        self.original_data = None     # untouched table as read from file
        self.column_mappings = {}
        self.match_log = []
        self.integrity_issues = []
        self.mapping_accuracy = 0.0
        self.source_path = None

    # ------------------------------------------------------------------ loading
    @staticmethod
    def _read_file(path: Path) -> pd.DataFrame:
        if not path.exists():
            raise FileNotFoundError(f"file not found: {path}")
        suffix = path.suffix.lower()
        if suffix in (".xlsx", ".xlsm"):
            return pd.read_excel(path, engine="openpyxl")
        if suffix == ".csv":
            try:
                return pd.read_csv(path, encoding="utf-8-sig")
            except UnicodeDecodeError:
                return pd.read_csv(path, encoding="gbk")
        raise ValueError(f"unsupported file type '{suffix}' (use .xlsx or .csv)")

    def _issue(self, message: str) -> None:
        self.integrity_issues.append(message)
        logger.warning(message)

    def load_raw_data(self, path) -> bool:
        """Load and standardise the table. Returns False (raw_data stays None) on failure."""
        self.raw_data = None
        self.original_data = None
        self.match_log = []
        self.integrity_issues = []
        self.column_mappings = {}
        self.mapping_accuracy = 0.0
        path = Path(path)
        self.source_path = path
        try:
            df = self._read_file(path)
        except Exception as exc:  # noqa: BLE001 - any read failure is reported, not raised
            self._issue(f"Failed to load {path}: {exc}")
            return False
        if df is None or df.empty:
            self._issue(f"File {path} contains no data")
            return False

        self.original_data = df.copy()
        mapping, log = match_columns(df.columns)
        self.match_log.extend(log)
        missing = [f for f in REQUIRED_FIELDS if f not in mapping]
        if missing:
            self._issue(f"Required fields could not be matched: {missing}")
            return False

        self.mapping_accuracy = sum(m["accuracy"] for m in mapping.values()) / len(STANDARD_FIELDS)
        self.match_log.append(f"Mapping accuracy: {self.mapping_accuracy:.2%}")

        renamed = df.rename(columns={info["source"]: std for std, info in mapping.items()})
        for std in STANDARD_FIELDS:
            if std not in renamed.columns:
                renamed[std] = 0.0
                self._issue(f"optional field '{std}' not found; filled with zeros")
        table = renamed[list(STANDARD_FIELDS)]
        self.column_mappings = mapping
        self.raw_data = self._clean(table)
        return True

    # ----------------------------------------------------------------- cleaning
    def _clean(self, df: pd.DataFrame) -> pd.DataFrame:
        """Parse dates, coerce numbers, interpolate gaps, remove duplicates and enforce monotonic
        cumulative counts. Every correction is recorded in integrity_issues."""
        df = df.copy()
        n_raw = len(df)
        df["date"] = pd.to_datetime(df["date"], errors="coerce")
        bad_dates = int(df["date"].isna().sum())
        if bad_dates:
            self._issue(f"{bad_dates} rows with unreadable dates were dropped")
            df = df[df["date"].notna()]

        for col in NUMERIC_FIELDS:
            series = df[col]
            if series.dtype == object:
                series = series.astype(str).str.replace(",", "", regex=False).str.strip()
            series = pd.to_numeric(series, errors="coerce")
            n_missing = int(series.isna().sum())
            if n_missing:
                self._issue(f"{col}: {n_missing} missing/non-numeric values were interpolated")
            series = series.interpolate(limit_direction="both").fillna(0.0)
            n_negative = int((series < 0).sum())
            if n_negative:
                self._issue(f"{col}: {n_negative} negative values were clipped to 0")
                series = series.clip(lower=0.0)
            df[col] = series.astype(float)

        df = df.sort_values("date").drop_duplicates("date", keep="last").reset_index(drop=True)
        if len(df) != n_raw - bad_dates:
            self._issue(f"{n_raw - bad_dates - len(df)} duplicate dates were removed")

        for col in NUMERIC_FIELDS:
            values = df[col].to_numpy(dtype=float)
            violations = int(np.sum(np.diff(values) < 0))
            if violations:
                self._issue(f"{col}: {violations} decreases in a cumulative series were corrected")
                df[col] = np.maximum.accumulate(values)

        if len(df) != EXPECTED_ROW_COUNT:
            self._issue(f"expected {EXPECTED_ROW_COUNT} data rows, found {len(df)}")
        return df

    def integrity_report(self) -> list:
        """Return the list of input integrity findings from the last load."""
        return list(self.integrity_issues)

    def save_raw_csv(self, path) -> bool:
        """Save the untouched input table as CSV. Returns False if nothing is loaded."""
        if self.original_data is None:
            return False
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self.original_data.to_csv(path, index=False, encoding="utf-8-sig")
        return True

    # ------------------------------------------------------------ preprocessing
    def preprocess(self, population: float) -> dict:
        """Compute daily S, E, I, R series.

        S = N - C (susceptible = population minus cumulative confirmed),
        E = daily new confirmed cases (proxy for the exposed-to-detection flow),
        I = active cases C - D - Rc, R = cumulative deaths + recoveries.
        """
        if self.raw_data is None:
            raise RuntimeError("no data loaded; call load_raw_data first")
        if population <= 0:
            raise ValueError("population must be positive")
        confirmed = self.raw_data["cumulative_confirmed"].to_numpy(dtype=float)
        deaths = self.raw_data["cumulative_deaths"].to_numpy(dtype=float)
        recovered = self.raw_data["cumulative_recovered"].to_numpy(dtype=float)
        if np.any(confirmed > population):
            self._issue("cumulative confirmed cases exceed the population for some days")
        n = float(population)
        return {
            "S": np.clip(n - confirmed, 0.0, None),
            "E": np.clip(np.diff(confirmed, prepend=confirmed[0]), 0.0, None),
            "I": np.clip(confirmed - deaths - recovered, 0.0, None),
            "R": deaths + recovered,
            "dates": self.raw_data["date"].dt.strftime("%Y-%m-%d").tolist(),
        }

    @staticmethod
    def write_state_files(states: dict, output_dir) -> dict:
        """Write s.txt, e.txt, i.txt, r.txt (one value per line). Returns the paths."""
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        paths = {}
        for key, filename in STATE_FILE_NAMES.items():
            path = out / filename
            np.savetxt(path, np.asarray(states[key], dtype=float), fmt="%.4f")
            paths[key] = path
        return paths
