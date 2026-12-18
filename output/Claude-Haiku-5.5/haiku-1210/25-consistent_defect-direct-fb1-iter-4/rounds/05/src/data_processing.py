"""Data loading, column-name matching, integrity checks and preprocessing for COVID-19 data.

Pipeline: load_raw_data -> save_raw_csv -> compute_series -> save_series_txt.
"""

import difflib
import logging
import os
import re

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

# Project root is the parent of the src/ directory containing this file.
PROJECT_ROOT = os.path.abspath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir)
)

FIELD_ALIASES = {
    "date": [
        "date", "日期", "report_date", "time", "datetime", "statistic_date", "dt",
    ],
    "cumulative_confirmed": [
        "cumulative_confirmed", "cumulative confirmed", "cumulativeConfirmed",
        "confirmed", "confirmed_cases", "累计确诊", "累计确诊病例", "确诊",
        "ljqz", "total_confirmed", "cum_confirmed",
    ],
    "cumulative_deaths": [
        "cumulative_deaths", "cumulative death", "deaths", "death", "累计死亡",
        "累计死亡病例", "死亡", "ljsw", "total_deaths", "cum_deaths",
    ],
    "cumulative_recovered": [
        "cumulative_recovered", "cumulative recovered", "recovered", "cured",
        "discharged", "cumulative_discharged", "累计治愈", "累计出院", "治愈", "出院",
        "ljcy", "total_recovered", "cum_recovered",
    ],
}
NUMERIC_FIELDS = ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
FUZZY_CUTOFF = 0.85
DEFAULT_START_DATE = "2020-01-01"
# Words that mark a column as a non-cumulative (daily) quantity.
DAILY_WORDS = {"new", "daily", "increase", "increment", "add", "added"}


def normalize_column_name(name):
    """Lower-case a column name, unify separators and drop punctuation."""
    text = str(name).strip().lower()
    text = re.sub(r"[\s\-./]+", "_", text)
    text = re.sub(r"[^\w]", "", text)
    text = re.sub(r"_+", "_", text).strip("_")
    return text


def _compact(name):
    """Normalised name without separators (handles camelCase and spacing differences)."""
    return normalize_column_name(name).replace("_", "")


def _tokens(name):
    """Split a column name into lower-case words (camelCase, separators, spaces)."""
    text = re.sub(r"([a-z])([A-Z])", r"\1 \2", str(name).strip())
    return tuple(part for part in re.split(r"[\W_]+", text.lower()) if part)


def resolve_data_path(path):
    """Return an existing file path for ``path``, or None.

    Relative paths are tried as given, then relative to the project root, then
    inside the project's ``data/`` directory.
    """
    if not isinstance(path, str) or not path.strip():
        return None
    candidates = [path]
    if not os.path.isabs(path):
        candidates.append(os.path.join(PROJECT_ROOT, path))
        candidates.append(os.path.join(PROJECT_ROOT, "data", os.path.basename(path)))
    for candidate in candidates:
        if os.path.isfile(candidate):
            return candidate
    return None


class DataProcessor:
    """Loads Hubei COVID-19 data and converts it into daily S/E/I/R series."""

    def __init__(self):
        self.raw_data = None
        self.column_mapping = {}
        self.mapping_accuracy = 0.0
        self.match_log = []
        self.integrity_report = {}

    # ------------------------------------------------------------------ loading
    def load_raw_data(self, path):
        """Load an Excel or CSV file. Returns False (and leaves ``raw_data`` None) on failure."""
        self.raw_data = None
        self.column_mapping = {}
        self.mapping_accuracy = 0.0
        resolved = resolve_data_path(path)
        if resolved is None:
            logger.error("Data file not found: %s", path)
            return False
        ext = os.path.splitext(resolved)[1].lower()
        try:
            if ext in (".xlsx", ".xlsm", ".xls"):
                table = pd.read_excel(resolved)
            elif ext == ".csv":
                table = self._read_csv(resolved)
            else:
                logger.error("Unsupported data format '%s' (use .xlsx or .csv).", ext)
                return False
        except Exception as exc:  # pragma: no cover - depends on file contents
            logger.error("Could not read '%s': %s", resolved, exc)
            return False
        if table is None or table.empty:
            logger.error("Data file '%s' contains no rows.", resolved)
            return False
        mapping = self.match_columns(list(table.columns))
        if "cumulative_confirmed" not in mapping:
            logger.error("Required field 'cumulative_confirmed' could not be matched.")
            return False
        self.column_mapping = mapping
        self.mapping_accuracy = len(mapping) / len(FIELD_ALIASES)
        self.raw_data = self._standardise(table, mapping)
        return True

    @staticmethod
    def _read_csv(path):
        for encoding in ("utf-8-sig", "gbk"):
            try:
                return pd.read_csv(path, encoding=encoding)
            except UnicodeDecodeError:
                continue
        return pd.read_csv(path)

    def match_columns(self, columns):
        """Map raw column names onto the canonical field names.

        Matching order per field: exact normalised alias, compact (separator-free)
        alias, order-insensitive word match, word-subset match for multi-word
        aliases, and finally fuzzy similarity. Every decision is written to
        ``match_log``.
        """
        self.match_log = []
        mapping = {}
        used = set()
        for field, aliases in FIELD_ALIASES.items():
            alias_norm = {normalize_column_name(alias) for alias in aliases}
            alias_compact = {_compact(alias) for alias in aliases}
            alias_tokens = [_tokens(alias) for alias in aliases]
            chosen, method = None, None
            for col in columns:
                if col not in used and normalize_column_name(col) in alias_norm:
                    chosen, method = col, "exact"
                    break
            if chosen is None:
                for col in columns:
                    if col not in used and _compact(col) in alias_compact:
                        chosen, method = col, "compact"
                        break
            if chosen is None:
                for col in columns:
                    col_tok = _tokens(col)
                    if col not in used and col_tok and any(
                        sorted(col_tok) == sorted(tok) for tok in alias_tokens
                    ):
                        chosen, method = col, "words"
                        break
            if chosen is None:
                for col in columns:
                    col_tok = set(_tokens(col))
                    if col in used or not col_tok or col_tok & DAILY_WORDS:
                        continue
                    if any(len(tok) >= 2 and set(tok) <= col_tok for tok in alias_tokens):
                        chosen, method = col, "subset"
                        break
            if chosen is None:
                candidates = {}
                for col in columns:
                    if col not in used:
                        candidates.setdefault(_compact(col), col)
                close = difflib.get_close_matches(
                    field.replace("_", ""), list(candidates), n=1, cutoff=FUZZY_CUTOFF
                )
                if close:
                    chosen, method = candidates[close[0]], "fuzzy"
            if chosen is None:
                self.match_log.append(f"[MISS] field '{field}': no matching column found")
            else:
                used.add(chosen)
                mapping[field] = chosen
                self.match_log.append(f"[{method.upper()}] column '{chosen}' -> field '{field}'")
        total = len(FIELD_ALIASES)
        self.match_log.append(
            f"Mapping accuracy: {len(mapping)}/{total} fields matched = {len(mapping) / total:.0%}"
        )
        for line in self.match_log:
            logger.info(line)
        return mapping

    def _standardise(self, table, mapping):
        """Build the canonical table and clean it (dates, negatives, missing, monotonic)."""
        n = len(table)
        out = pd.DataFrame(index=range(n))
        if "date" in mapping:
            out["date"] = table[mapping["date"]].to_numpy()
        else:
            logger.warning("No date column matched; assuming consecutive days from %s.", DEFAULT_START_DATE)
            out["date"] = pd.date_range(DEFAULT_START_DATE, periods=n, freq="D")
        for field in NUMERIC_FIELDS:
            if field in mapping:
                out[field] = table[mapping[field]].to_numpy()
            else:
                logger.warning("Field '%s' not found; filled with zeros.", field)
                out[field] = 0.0

        report = {
            "rows": n,
            "missing_values": {},
            "negative_values": {},
            "non_monotonic": {},
            "date_parse_failures": 0,
            "duplicate_dates": 0,
        }
        out["date"] = pd.to_datetime(out["date"], errors="coerce")
        report["date_parse_failures"] = int(out["date"].isna().sum())
        if out["date"].notna().all():
            report["duplicate_dates"] = int(out["date"].duplicated().sum())
            out = out.sort_values("date", kind="mergesort").reset_index(drop=True)

        for field in NUMERIC_FIELDS:
            values = pd.to_numeric(out[field], errors="coerce")
            report["missing_values"][field] = int(values.isna().sum())
            negative = values < 0
            report["negative_values"][field] = int(negative.sum())
            values = values.mask(negative).ffill().bfill().fillna(0.0)
            report["non_monotonic"][field] = int((values.diff().dropna() < 0).sum())
            out[field] = np.maximum.accumulate(values.to_numpy(dtype=float))

        self.integrity_report = report
        return out

    # ------------------------------------------------------------ validation
    def integrity_issues(self):
        """Return human-readable descriptions of data-quality problems found on load."""
        report = self.integrity_report
        if not report:
            return ["No data loaded."]
        issues = []
        for field, count in report["missing_values"].items():
            if count:
                issues.append(f"{count} missing value(s) in '{field}' filled by interpolation.")
        for field, count in report["negative_values"].items():
            if count:
                issues.append(f"{count} negative value(s) in '{field}' replaced by interpolation.")
        for field, count in report["non_monotonic"].items():
            if count:
                issues.append(
                    f"'{field}' decreased {count} time(s); enforced non-decreasing cumulative values."
                )
        if report["date_parse_failures"]:
            issues.append(f"{report['date_parse_failures']} date value(s) could not be parsed.")
        if report["duplicate_dates"]:
            issues.append(f"{report['duplicate_dates']} duplicated date(s) found.")
        if not issues:
            issues.append("All integrity checks passed.")
        return issues

    # ------------------------------------------------------------- outputs
    def save_raw_csv(self, path):
        """Save the standardised raw table as CSV."""
        if self.raw_data is None:
            raise ValueError("No data loaded: call load_raw_data() first.")
        parent = os.path.dirname(os.path.abspath(path))
        os.makedirs(parent, exist_ok=True)
        self.raw_data.to_csv(path, index=False)
        return path

    def compute_series(self, population, latent_days=5):
        """Compute daily S, E, I, R values from the cumulative data.

        * R = cumulative deaths + cumulative recovered (removed)
        * I = cumulative confirmed - R (active infectious cases)
        * E = daily new confirmed cases x ``latent_days`` (proxy for the exposed pool)
        * S = N - cumulative confirmed - E
        """
        if self.raw_data is None:
            raise ValueError("No data loaded: call load_raw_data() first.")
        N = float(population)
        if not np.isfinite(N) or N <= 0:
            raise ValueError(f"Abnormal population value: N={population}.")
        df = self.raw_data
        cum_conf = df["cumulative_confirmed"].to_numpy(dtype=float)
        removed = (
            df["cumulative_deaths"].to_numpy(dtype=float)
            + df["cumulative_recovered"].to_numpy(dtype=float)
        )
        daily_new = np.maximum(np.diff(cum_conf, prepend=0.0), 0.0)
        R = removed
        I = np.clip(cum_conf - removed, 0.0, None)
        E = np.minimum(daily_new * latent_days, np.clip(N - cum_conf, 0.0, None))
        S = np.clip(N - cum_conf - E, 0.0, None)
        return pd.DataFrame({
            "date": df["date"].to_numpy(),
            "daily_new": daily_new,
            "S": S,
            "E": E,
            "I": I,
            "R": R,
        })

    @staticmethod
    def save_series_txt(series, directory):
        """Write s.txt, e.txt, i.txt, r.txt (one daily value per line) into ``directory``."""
        os.makedirs(directory, exist_ok=True)
        paths = {}
        for column in ("S", "E", "I", "R"):
            path = os.path.join(directory, f"{column.lower()}.txt")
            np.savetxt(
                path,
                series[column].to_numpy(dtype=float),
                fmt="%.6f",
                header=f"Daily {column} values, one per line",
                comments="# ",
            )
            paths[column] = path
        return paths
