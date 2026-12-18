"""Loading, column-name matching and preprocessing of Hubei COVID-19 data."""

import logging
import os
import re

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

CANONICAL_FIELDS = ("date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")

# Exact (normalised) synonyms: Chinese and English labels, underscore/space/case variants.
FIELD_SYNONYMS = {
    "date": ["date", "日期", "report_date", "report date", "time", "day"],
    "cumulative_confirmed": [
        "cumulative_confirmed", "cumulative confirmed", "confirmed_cumulative",
        "total_confirmed", "confirmed", "累计确诊", "累计确诊病例", "ljqz", "cum_confirmed",
    ],
    "cumulative_deaths": [
        "cumulative_deaths", "cumulative deaths", "total_deaths", "deaths", "death",
        "累计死亡", "累计死亡病例", "ljsw", "cum_deaths",
    ],
    "cumulative_recovered": [
        "cumulative_recovered", "cumulative recovered", "total_recovered", "recovered",
        "cured", "discharged", "累计治愈", "累计出院", "ljcy", "cum_recovered",
    ],
}

# Keyword fallback used when no exact synonym matches.
FIELD_KEYWORDS = {
    "date": ("date", "日期"),
    "cumulative_confirmed": ("confirm", "确诊"),
    "cumulative_deaths": ("death", "died", "dead", "死亡"),
    "cumulative_recovered": ("recover", "cure", "discharg", "治愈", "出院"),
}


def normalize_column_name(name) -> str:
    """Lower-case, strip, and unify spaces, hyphens and underscores to '_'."""
    text = str(name).strip().lower()
    text = re.sub(r"[\s\-_]+", "_", text)
    return text.strip("_")


class DataProcessor:
    """Loads raw epidemic data and derives daily S, E, I, R series."""

    def __init__(self):
        self.raw_data = None
        self.column_mapping = {}
        self.match_log = []
        self.mapping_accuracy = 0.0
        self.integrity_issues = []

    # ------------------------------------------------------------------ matching
    def match_columns(self, columns) -> dict:
        """Map original column names to canonical field names.

        Pass 1 uses normalised synonyms; pass 2 falls back to keywords.
        Every decision is appended to ``self.match_log``.

        Returns
        -------
        dict mapping original column name -> canonical field name.
        """
        log = []
        mapping = {}
        used = set()
        normalized = {col: normalize_column_name(col) for col in columns}

        for canonical in CANONICAL_FIELDS:
            synonyms = {normalize_column_name(s) for s in FIELD_SYNONYMS[canonical]}
            for col, norm in normalized.items():
                if col in used:
                    continue
                if norm in synonyms:
                    mapping[col] = canonical
                    used.add(col)
                    log.append(f"MATCH (synonym): '{col}' -> '{canonical}'")
                    break

        for canonical in CANONICAL_FIELDS:
            if canonical in mapping.values():
                continue
            for col, norm in normalized.items():
                if col in used:
                    continue
                if any(k in norm for k in FIELD_KEYWORDS[canonical]):
                    mapping[col] = canonical
                    used.add(col)
                    log.append(f"MATCH (keyword): '{col}' -> '{canonical}'")
                    break

        for canonical in CANONICAL_FIELDS:
            if canonical not in mapping.values():
                log.append(f"UNMATCHED: no column found for '{canonical}'")

        self.mapping_accuracy = len(set(mapping.values())) / len(CANONICAL_FIELDS)
        log.append(f"Column mapping accuracy: {self.mapping_accuracy:.0%}")
        if self.mapping_accuracy < 0.9:
            log.append("WARNING: mapping accuracy below the 90% target")
        self.match_log = log
        return mapping

    # ------------------------------------------------------------------ loading
    @staticmethod
    def _read_file(path):
        if not os.path.isfile(path):
            raise FileNotFoundError(f"file not found: {path}")
        ext = os.path.splitext(path)[1].lower()
        if ext in (".xlsx", ".xlsm"):
            return pd.read_excel(path, engine="openpyxl")
        if ext == ".xls":
            return pd.read_excel(path)
        if ext == ".csv":
            return pd.read_csv(path)
        raise ValueError(f"unsupported file type '{ext}'")

    def load_raw_data(self, path) -> bool:
        """Load the table and rename matched columns to canonical field names.

        The table keeps all of its rows and columns; unmatched columns are kept
        under their original names. Returns False (and leaves ``raw_data`` as
        None) if the file cannot be loaded or the confirmed-cases column cannot
        be identified.
        """
        self.raw_data = None
        self.column_mapping = {}
        self.match_log = []
        self.integrity_issues = []
        try:
            df = self._read_file(path)
        except Exception as exc:  # any I/O or parsing failure
            logger.error("Cannot load '%s': %s", path, exc)
            self.match_log.append(f"ERROR: cannot load '{path}': {exc}")
            return False

        if df.empty:
            logger.error("File '%s' contains no rows", path)
            self.match_log.append("ERROR: file contains no rows")
            return False

        mapping = self.match_columns(df.columns)
        self.column_mapping = mapping
        for line in self.match_log:
            logger.info(line)
        if "cumulative_confirmed" not in mapping.values():
            logger.error("Required field 'cumulative_confirmed' not found in '%s'", path)
            return False

        df = df.rename(columns=mapping).copy()
        if "date" in df.columns:
            df["date"] = pd.to_datetime(df["date"], errors="coerce")
            bad_dates = int(df["date"].isna().sum())
            if bad_dates:
                self.integrity_issues.append(f"{bad_dates} rows have unparseable dates")
        for canonical in CANONICAL_FIELDS[1:]:
            if canonical in df.columns:
                df[canonical] = pd.to_numeric(df[canonical], errors="coerce")
                n_missing = int(df[canonical].isna().sum())
                if n_missing:
                    self.integrity_issues.append(
                        f"{n_missing} missing/invalid values in '{canonical}'"
                    )

        self.raw_data = df.reset_index(drop=True)
        return True

    def save_raw_csv(self, path) -> str:
        """Store the standardised raw data as CSV."""
        if self.raw_data is None:
            raise ValueError("no data loaded; call load_raw_data() first")
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        self.raw_data.to_csv(path, index=False)
        return path

    # ------------------------------------------------------------ preprocessing
    @staticmethod
    def _enforce_monotone(values):
        """Cumulative counts must not decrease; return fixed series and number of fixes."""
        fixed = np.maximum.accumulate(values)
        return fixed, int(np.sum(fixed != values))

    @staticmethod
    def _clean_series(series, name, issues):
        """Forward-fill gaps in a cumulative series, zero-fill leading gaps."""
        n_missing = int(series.isna().sum())
        if n_missing:
            issues.append(f"{n_missing} missing values in '{name}' were filled")
        return series.ffill().fillna(0.0).to_numpy(dtype=float)

    def compute_daily_series(self, population) -> pd.DataFrame:
        """Derive daily compartment counts.

        * S = N - cumulative confirmed
        * I = cumulative confirmed - cumulative recovered - cumulative deaths
        * R = cumulative recovered + cumulative deaths
        * E = daily new confirmed cases (approximation of the cohort that
          becomes infectious during the incubation period)

        Returns
        -------
        DataFrame with columns date, S, E, I, R.
        """
        if self.raw_data is None:
            raise ValueError("no data loaded; call load_raw_data() first")
        N = check_population_size(population)
        df = self.raw_data
        if "date" in df.columns:
            df = df.sort_values("date", kind="stable", na_position="last").reset_index(drop=True)

        issues = []
        confirmed = self._clean_series(df["cumulative_confirmed"], "cumulative_confirmed", issues)
        n_series = len(confirmed)
        zeros = np.zeros(n_series)
        deaths = (self._clean_series(df["cumulative_deaths"], "cumulative_deaths", issues)
                  if "cumulative_deaths" in df.columns else zeros)
        recovered = (self._clean_series(df["cumulative_recovered"], "cumulative_recovered", issues)
                     if "cumulative_recovered" in df.columns else zeros)

        confirmed, fix_c = self._enforce_monotone(confirmed)
        deaths, fix_d = self._enforce_monotone(deaths)
        recovered, fix_r = self._enforce_monotone(recovered)
        fixes = fix_c + fix_d + fix_r
        if fixes:
            issues.append(f"{fixes} non-monotone cumulative values corrected")
        self.integrity_issues.extend(issues)

        removed = recovered + deaths
        I = np.clip(confirmed - removed, 0.0, None)
        R = removed
        S = np.clip(N - confirmed, 0.0, None)
        E = np.clip(np.diff(confirmed, prepend=confirmed[0]), 0.0, None)

        if "date" in df.columns:
            dates = df["date"].to_numpy()
        else:
            dates = np.arange(n_series)
        return pd.DataFrame({"date": dates, "S": S, "E": E, "I": I, "R": R})

    def write_processed_files(self, out_dir, daily: pd.DataFrame) -> list:
        """Write one value per line to s.txt, i.txt, r.txt and e.txt."""
        os.makedirs(out_dir, exist_ok=True)
        paths = []
        for filename, column in (("s.txt", "S"), ("i.txt", "I"), ("r.txt", "R"), ("e.txt", "E")):
            path = os.path.join(out_dir, filename)
            np.savetxt(path, daily[column].to_numpy(dtype=float), fmt="%.6f")
            paths.append(path)
        return paths


def check_population_size(population) -> float:
    """Validate the population used for the daily S computation."""
    try:
        value = float(population)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"population must be a number, got {population!r}") from exc
    if not np.isfinite(value) or value <= 0:
        raise ValueError(f"population must be a positive finite number, got {population!r}")
    return value
