"""Loading, column matching, validation and preprocessing of Hubei COVID-19 data."""
import difflib
import logging
import re
from pathlib import Path

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

FIELD_SYNONYMS = {
    "date": ["date", "日期", "report_date", "reportdate", "time", "day"],
    "cumulative_confirmed": ["cumulative_confirmed", "cumulative_confirmed_cases",
                             "confirmed_cumulative", "total_confirmed", "confirmed_total",
                             "confirmed", "累计确诊", "确诊累计", "累计确诊病例",
                             "ConfirmedTotal"],
    "cumulative_deaths": ["cumulative_deaths", "deaths_cumulative", "total_deaths",
                          "deaths_total", "deaths", "death", "累计死亡", "死亡累计",
                          "累计死亡病例"],
    "cumulative_recovered": ["cumulative_recovered", "recovered_cumulative",
                             "total_recovered", "recovered_total", "recovered",
                             "discharged", "discharges", "cured", "累计治愈", "治愈累计",
                             "累计出院", "出院累计"],
}
REQUIRED_FIELDS = ("date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
EXCLUDE_WORDS = ("new", "daily", "increase", "新增", "每日", "当日")
MATCH_THRESHOLD = 0.85


class DataProcessor:
    """Load raw epidemic data, match columns, validate and derive S, E, I, R."""

    def __init__(self):
        self.raw_data = None
        self.clean_data = None
        self.column_mapping = {}
        self.match_log = []
        self.match_accuracy = 0.0
        self.issues = []
        self.compartments = None

    @staticmethod
    def normalize_name(name):
        """Lower-case, unify separators to underscores and drop other punctuation."""
        text = str(name).strip().lower()
        text = re.sub(r"[\s\-./\\]+", "_", text)
        text = re.sub(r"[^0-9a-z_\u4e00-\u9fff]", "", text)
        text = re.sub(r"_+", "_", text).strip("_")
        return text

    @staticmethod
    def _is_cjk(text):
        return any("\u4e00" <= ch <= "\u9fff" for ch in text)

    def _score_column(self, compact, field, synonyms):
        """Return (score, reason) of the best synonym match for a column."""
        excluded = field != "date" and any(w in compact for w in EXCLUDE_WORDS)
        best = (0.0, "")
        for syn in synonyms:
            sc = self.normalize_name(syn).replace("_", "")
            if not sc:
                continue
            if compact == sc:
                cand = (1.0, "exact")
            elif (len(sc) >= 4 or self._is_cjk(sc)) and sc in compact and not excluded:
                cand = (0.9, "substring")
            else:
                ratio = difflib.SequenceMatcher(None, compact, sc).ratio()
                cand = (ratio, "fuzzy") if (ratio >= MATCH_THRESHOLD and not excluded) \
                    else (0.0, "")
            if cand[0] > best[0]:
                best = cand
        return best

    def match_columns(self, df):
        """Match DataFrame columns to the required fields; return {column: field}.

        Matching tries exact (after normalisation), substring and fuzzy matches
        against a synonym table covering English, Chinese, underscore, space and
        case variants. Every decision is appended to ``self.match_log``.
        """
        self.match_log = []
        best = {f: (0.0, None, "") for f in REQUIRED_FIELDS}
        for col in df.columns:
            norm = self.normalize_name(col)
            compact = norm.replace("_", "")
            for field, synonyms in FIELD_SYNONYMS.items():
                score, reason = self._score_column(compact, field, synonyms)
                if reason:
                    self.match_log.append(
                        f"candidate: column '{col}' ~ field '{field}' ({reason}, score {score:.2f})")
                if score > best[field][0]:
                    best[field] = (score, col, reason)

        mapping = {}
        matched = 0
        for field in REQUIRED_FIELDS:
            score, col, reason = best[field]
            if col is None or score < MATCH_THRESHOLD:
                self.match_log.append(f"UNMATCHED field '{field}'")
                continue
            if col in mapping:
                self.match_log.append(f"conflict: column '{col}' already used, field '{field}' skipped")
                continue
            mapping[col] = field
            matched += 1
            self.match_log.append(f"matched column '{col}' -> '{field}' ({reason}, score {score:.2f})")
        self.match_accuracy = 100.0 * matched / len(REQUIRED_FIELDS)
        self.match_log.append(f"mapping accuracy: {self.match_accuracy:.1f}% "
                              f"({matched}/{len(REQUIRED_FIELDS)} required fields)")
        for line in self.match_log:
            logger.debug(line)
        return mapping

    def load_raw_data(self, path):
        """Load an Excel file. Returns False (raw_data None) if it cannot be loaded."""
        self.raw_data = None
        try:
            if not Path(path).is_file():
                raise FileNotFoundError(f"file not found: {path}")
            df = pd.read_excel(path, engine="openpyxl")
        except Exception as exc:  # any load failure is reported, not raised
            logger.error("Failed to load raw data '%s': %s", path, exc)
            self.match_log = [f"load failed: {exc}"]
            return False
        if df is None or df.empty:
            logger.error("Raw data file '%s' contains no rows", path)
            self.match_log = ["load failed: empty table"]
            return False
        self.column_mapping = self.match_columns(df)
        self.raw_data = df.rename(columns=self.column_mapping)
        logger.info("Loaded %d rows x %d columns from %s", len(df), df.shape[1], path)
        return True

    def validate_data(self, expected_rows=None):
        """Integrity checks and abnormal-data handling.

        Checks required fields, unparsable dates, duplicates, missing and negative
        values, and non-monotonic cumulative counts. Problems are repaired where
        possible and listed in the returned issue list. Sets ``clean_data``.
        """
        self.issues = []
        self.clean_data = None
        if self.raw_data is None:
            self.issues.append("no raw data loaded")
            return self.issues
        df = self.raw_data.copy()
        missing = [f for f in REQUIRED_FIELDS if f not in df.columns]
        for f in missing:
            self.issues.append(f"missing required field '{f}'")
        if missing:
            return self.issues
        if expected_rows is not None and len(df) != expected_rows:
            self.issues.append(f"row count {len(df)} differs from expected {expected_rows}")

        df["date"] = pd.to_datetime(df["date"], errors="coerce")
        bad_dates = int(df["date"].isna().sum())
        if bad_dates:
            self.issues.append(f"{bad_dates} rows with invalid dates dropped")
            df = df.dropna(subset=["date"])
        df = df.sort_values("date")
        dups = int(df.duplicated("date").sum())
        if dups:
            self.issues.append(f"{dups} duplicated dates removed")
            df = df.drop_duplicates("date", keep="first")

        for f in REQUIRED_FIELDS[1:]:
            df[f] = pd.to_numeric(df[f], errors="coerce")
            n_nan = int(df[f].isna().sum())
            if n_nan:
                self.issues.append(f"{n_nan} missing or non-numeric values in '{f}' interpolated")
                df[f] = df[f].interpolate(limit_direction="both")
            df[f] = df[f].fillna(0.0)
            n_neg = int((df[f] < 0).sum())
            if n_neg:
                self.issues.append(f"{n_neg} negative values in '{f}' clipped to 0")
                df[f] = df[f].clip(lower=0.0)
            if not df[f].is_monotonic_increasing:
                self.issues.append(f"'{f}' is not monotonic; cumulative maximum applied")
                df[f] = df[f].cummax()

        df = df.reset_index(drop=True)
        if df.empty:
            self.issues.append("no valid rows remain after cleaning")
            return self.issues
        self.clean_data = df
        for issue in self.issues:
            logger.warning("Data issue: %s", issue)
        return self.issues

    def compute_compartments(self, population, sigma):
        """Derive daily S, E, I, R series.

        I = cumulative confirmed - cumulative deaths - cumulative recovered
        R = cumulative deaths + cumulative recovered
        E = daily new confirmed cases / sigma (incubation-based estimate)
        S = population - E - I - R (clipped at 0)
        """
        if population is None or not population > 0:
            raise ValueError(f"population must be positive, got {population!r}")
        if sigma is None or not sigma > 0:
            raise ValueError(f"sigma must be positive, got {sigma!r}")
        if self.clean_data is None:
            self.validate_data()
        if self.clean_data is None:
            raise ValueError("no clean data available to compute compartments")
        df = self.clean_data
        confirmed = df["cumulative_confirmed"].to_numpy(dtype=float)
        removed = (df["cumulative_deaths"] + df["cumulative_recovered"]).to_numpy(dtype=float)
        active = np.clip(confirmed - removed, 0.0, None)
        new_cases = np.clip(np.diff(confirmed, prepend=confirmed[0]), 0.0, None)
        exposed = new_cases / float(sigma)
        susceptible = np.clip(float(population) - exposed - active - removed, 0.0, None)
        self.compartments = pd.DataFrame({
            "date": df["date"].to_numpy(),
            "S": susceptible,
            "E": exposed,
            "I": active,
            "R": removed,
        })
        return self.compartments

    def save_compartments(self, out_dir):
        """Write s.txt, e.txt, i.txt, r.txt (one value per line). Returns the paths."""
        if self.compartments is None:
            raise ValueError("compute_compartments must be called before saving")
        out_dir = Path(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        paths = {}
        for name, col in (("s", "S"), ("e", "E"), ("i", "I"), ("r", "R")):
            path = out_dir / f"{name}.txt"
            with path.open("w", encoding="utf-8") as fh:
                for value in self.compartments[col].to_numpy(dtype=float):
                    fh.write(f"{value:.4f}\n")
            paths[name] = path
        return paths

    def save_matching_log(self, path):
        """Write the detailed column matching log."""
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8") as fh:
            fh.write("\n".join(self.match_log) + "\n")
        return path
