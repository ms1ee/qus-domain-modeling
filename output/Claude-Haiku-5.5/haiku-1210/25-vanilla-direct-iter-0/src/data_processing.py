"""Loading, column matching, cleaning and daily compartment derivation for COVID-19 data."""

import logging
import re
import unicodedata
from pathlib import Path

import numpy as np
import pandas as pd

from config import HUBEI_POPULATION

logger = logging.getLogger(__name__)

REQUIRED_FIELDS = ("date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
NUMERIC_FIELDS = REQUIRED_FIELDS[1:]
EXPECTED_SHAPE = (77, 10)
MATCH_THRESHOLD = 0.5

FIELD_ALIASES = {
    "date": ["date", "日期", "report date", "time", "datetime", "day", "stat date",
             "报告日期", "统计日期", "时间"],
    "cumulative_confirmed": ["cumulative confirmed", "confirmed cumulative",
                             "total confirmed", "cumulative cases",
                             "cumulative confirmed cases", "累计确诊", "累计确诊病例",
                             "累计病例", "确诊", "confirmed", "ljqz"],
    "cumulative_deaths": ["cumulative deaths", "deaths cumulative", "total deaths",
                          "cumulative death", "累计死亡", "累计死亡病例", "死亡",
                          "deaths", "death", "ljsw"],
    "cumulative_recovered": ["cumulative recovered", "recovered cumulative",
                             "cumulative discharged", "cumulative discharges",
                             "累计治愈", "累计出院", "治愈", "出院", "recovered",
                             "discharged", "discharges", "cured", "ljzy"],
}
# Columns describing daily increments must not be mapped to cumulative fields.
EXCLUDE_TOKENS = ("new", "daily", "increase", "新增", "每日", "当日")

STATE_FILES = {"S": "s.txt", "E": "e.txt", "I": "i.txt", "R": "r.txt"}


def normalize_column_name(name):
    """Normalise a column name: split camelCase, lower-case, unify separators.

    Underscores, hyphens, dots and slashes become spaces, punctuation is removed,
    and Chinese characters are kept.
    """
    text = unicodedata.normalize("NFKC", str(name))
    text = re.sub(r"([a-z])([A-Z])", r"\1 \2", text)
    text = text.lower()
    text = re.sub(r"[_\-./\\()\[\]:]+", " ", text)
    text = re.sub(r"[^\w\s\u4e00-\u9fff]", "", text)
    return re.sub(r"\s+", " ", text).strip()


def _match_score(normalized, aliases):
    """Score how well a normalised column name matches a list of aliases (0..1)."""
    if any(token in normalized for token in EXCLUDE_TOKENS):
        return 0.0
    best = 0.0
    for alias in aliases:
        if not alias:
            continue
        if normalized == alias:
            return 1.0
        ratio = len(alias) / max(len(normalized), 1)
        if re.search(r"(^| )" + re.escape(alias) + r"( |$)", normalized):
            best = max(best, 0.6 + 0.4 * ratio)
        elif alias in normalized:
            best = max(best, 0.5 + 0.4 * ratio)
    return best


class DataProcessor:
    """Load Hubei COVID-19 Excel data and derive daily S, E, I, R series."""

    def __init__(self):
        self.raw_data = None
        self.column_mapping = {}
        self.mapping_log = []
        self.mapping_accuracy = 0.0
        self.integrity_report = {}
        self.daily_data = None
        self.source_path = None

    def _log(self, message, level=logging.INFO):
        self.mapping_log.append(message)
        logger.log(level, message)

    def match_columns(self, columns):
        """Map raw column names onto the standard field names.

        Returns a dict {standard_field: raw_column}. Every decision is recorded
        in ``self.mapping_log``; ``self.mapping_accuracy`` is the fraction of
        required fields matched.
        """
        self.mapping_log = []
        columns = list(columns)
        normalized = {col: normalize_column_name(col) for col in columns}
        mapping = {}
        used = set()
        for field in REQUIRED_FIELDS:
            aliases = [normalize_column_name(a) for a in FIELD_ALIASES[field]]
            best_col, best_score = None, 0.0
            for col in columns:
                if col in used:
                    continue
                score = _match_score(normalized[col], aliases)
                if score > best_score:
                    best_col, best_score = col, score
            if best_col is not None and best_score >= MATCH_THRESHOLD:
                mapping[field] = best_col
                used.add(best_col)
                self._log(f"MATCH   '{field}' <- '{best_col}' "
                          f"(normalised '{normalized[best_col]}', score {best_score:.2f})")
            else:
                self._log(f"NO MATCH for required field '{field}'", logging.WARNING)
        self.mapping_accuracy = len(mapping) / len(REQUIRED_FIELDS)
        self._log(f"column mapping accuracy: {self.mapping_accuracy:.0%} "
                  f"({len(mapping)}/{len(REQUIRED_FIELDS)} fields)")
        self.column_mapping = mapping
        return mapping

    def load_raw_data(self, path):
        """Load the Excel file. Returns True on success; False leaves raw_data as None."""
        self.raw_data = None
        self.column_mapping = {}
        self.mapping_log = []
        self.mapping_accuracy = 0.0
        self.integrity_report = {}
        self.source_path = str(path)
        file_path = Path(path)
        try:
            if not file_path.is_file():
                self._log(f"raw data file not found: {file_path}", logging.ERROR)
                return False
            if file_path.suffix.lower() not in (".xlsx", ".xlsm"):
                self._log(f"unsupported raw data format '{file_path.suffix}' (expected .xlsx)",
                          logging.ERROR)
                return False
            frame = pd.read_excel(file_path, engine="openpyxl")
            if frame.empty:
                self._log("raw data file contains no rows", logging.ERROR)
                return False
            mapping = self.match_columns(frame.columns)
            missing = [f for f in REQUIRED_FIELDS if f not in mapping]
            if missing:
                self._log(f"missing required fields: {', '.join(missing)}", logging.ERROR)
                return False
            rename = {source: target for target, source in mapping.items()}
            frame = frame.rename(columns=rename)
            cleaned = self._clean(frame)
            if cleaned is None or cleaned.empty:
                return False
            self.raw_data = cleaned
            return True
        except Exception as exc:  # any read/parse problem must not crash the caller
            self._log(f"failed to load raw data: {exc}", logging.ERROR)
            self.raw_data = None
            return False

    def _clean(self, frame):
        """Parse dates, coerce numbers, repair gaps and enforce monotone cumulatives."""
        report = {"rows_raw": int(len(frame)), "columns_raw": int(frame.shape[1])}
        if tuple(frame.shape) != EXPECTED_SHAPE:
            self._log(f"data shape {frame.shape} differs from expected {EXPECTED_SHAPE}",
                      logging.WARNING)
        df = frame.copy()
        df["date"] = pd.to_datetime(df["date"], errors="coerce")
        report["invalid_dates"] = int(df["date"].isna().sum())
        df = df.dropna(subset=["date"]).drop_duplicates(subset="date", keep="last")
        df = df.sort_values("date").reset_index(drop=True)
        for col in NUMERIC_FIELDS:
            values = pd.to_numeric(df[col], errors="coerce").astype(float)
            report[f"{col}_missing"] = int(values.isna().sum())
            negative = values < 0
            report[f"{col}_negative"] = int(negative.sum())
            values = values.mask(negative)
            values = values.interpolate(limit_direction="both").fillna(0.0)
            report[f"{col}_decreases"] = int((values.diff() < 0).sum())
            df[col] = np.maximum.accumulate(values.to_numpy())
        if df.empty:
            self._log("no valid rows remain after cleaning", logging.ERROR)
            return None
        report["rows_clean"] = int(len(df))
        self.integrity_report = report
        for key, value in report.items():
            if isinstance(value, int) and value > 0 and key != "rows_raw" \
                    and key != "columns_raw" and key != "rows_clean":
                self._log(f"integrity: {key} = {value} (repaired)", logging.WARNING)
        return df

    def compute_daily_series(self, population=HUBEI_POPULATION, incubation_lag=5):
        """Derive daily S, E, I, R from the cumulative data.

        * R = cumulative deaths + cumulative recovered
        * I = cumulative confirmed - R (active infectious cases)
        * S = N - cumulative confirmed, so S + I + R = N
        * E ~ cases confirmed in the next `incubation_lag` days (exposed approximation)

        Returns and stores ``self.daily_data`` with columns date, S, E, I, R.
        """
        if self.raw_data is None:
            raise ValueError("no raw data loaded; call load_raw_data first")
        if population is None or population <= 0:
            raise ValueError("population must be a positive number")
        n_pop = float(population)
        confirmed = self.raw_data["cumulative_confirmed"].to_numpy(dtype=float)
        deaths = self.raw_data["cumulative_deaths"].to_numpy(dtype=float)
        recovered = self.raw_data["cumulative_recovered"].to_numpy(dtype=float)

        removed = deaths + recovered
        r_series = removed
        i_series = np.clip(confirmed - removed, 0.0, None)
        s_series = np.clip(n_pop - confirmed, 0.0, None)
        lag = max(1, int(incubation_lag))
        n_days = len(confirmed)
        idx = np.minimum(np.arange(n_days) + lag, n_days - 1)
        e_series = np.clip(confirmed[idx] - confirmed, 0.0, None)

        daily = pd.DataFrame({
            "date": self.raw_data["date"].to_numpy(),
            "S": s_series,
            "E": e_series,
            "I": i_series,
            "R": r_series,
        })
        deviation = float(np.max(np.abs(s_series + i_series + r_series - n_pop)))
        self.integrity_report["compartment_conservation_error"] = deviation
        if deviation > 1e-6 * n_pop:
            self._log(f"S+I+R deviates from N by up to {deviation:.4g}", logging.WARNING)
        self.daily_data = daily
        return daily

    def save_standard_files(self, output_dir):
        """Write s.txt, i.txt, r.txt and e.txt (date and daily value per line)."""
        if self.daily_data is None:
            raise ValueError("no daily data available; call compute_daily_series first")
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        paths = {}
        for key, filename in STATE_FILES.items():
            path = out / filename
            with path.open("w", encoding="utf-8") as handle:
                handle.write(f"# Daily {key} for Hubei Province (derived from cumulative data)\n")
                handle.write("# date\tvalue\n")
                for day, value in zip(self.daily_data["date"], self.daily_data[key]):
                    handle.write(f"{pd.Timestamp(day):%Y-%m-%d}\t{float(value):.4f}\n")
            paths[key] = str(path)
        return paths
