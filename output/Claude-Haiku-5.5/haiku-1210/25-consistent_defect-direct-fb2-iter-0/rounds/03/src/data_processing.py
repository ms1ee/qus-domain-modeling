"""Real-data loading, automatic column matching, preprocessing and export.

The loader accepts Excel or CSV files whose column names may be written in
English, Chinese, with underscores, spaces, hyphens or different letter
cases. Each standard field is matched first by exact alias, then by keyword
scoring; every decision is logged in ``match_log``.
"""

import logging
import re
import unicodedata
from pathlib import Path

import numpy as np
import pandas as pd

from config import HUBEI_POPULATION, LATENT_DAYS
from utils import ensure_dir, write_text

logger = logging.getLogger(__name__)

STANDARD_FIELDS = (
    "date",
    "cumulative_confirmed",
    "cumulative_deaths",
    "cumulative_recovered",
)

ALIASES = {
    "date": ["date", "day", "report_date", "time", "datetime", "statistics_date",
             "日期", "数据日期", "报告日期", "统计日期"],
    "cumulative_confirmed": ["cumulative_confirmed", "cum_confirmed", "total_confirmed",
                             "confirmed_total", "cumulative_cases", "confirmed",
                             "累计确诊", "累计确诊病例", "确诊累计"],
    "cumulative_deaths": ["cumulative_deaths", "cum_deaths", "total_deaths",
                          "cumulative_death", "deaths", "death",
                          "累计死亡", "累计死亡病例", "死亡累计"],
    "cumulative_recovered": ["cumulative_recovered", "cum_recovered", "total_recovered",
                             "cumulative_cured", "cumulative_discharged", "recovered",
                             "cured", "discharged", "累计治愈", "累计出院", "累计治愈出院"],
}

KEYWORDS = {
    "date": ("date", "日期", "time"),
    "cumulative_confirmed": ("confirm", "确诊"),
    "cumulative_deaths": ("death", "decease", "死亡"),
    "cumulative_recovered": ("recover", "cure", "discharg", "治愈", "出院"),
}
CUM_HINTS = ("cum", "total", "accum", "累计", "累积")
NEW_HINTS = ("new", "daily", "increase", "increment", "新增", "每日", "当日")


def normalize_name(name):
    """Lower-case, NFKC-normalise and join words with underscores."""
    text = unicodedata.normalize("NFKC", str(name)).strip().lower()
    text = re.sub(r"[^0-9a-z\u4e00-\u9fff]+", "_", text)
    return text.strip("_")


def _squash(name):
    """Remove separators so 'cumulative_confirmed' equals 'cumulativeconfirmed'."""
    return name.replace("_", "")


def _keyword_score(field, norm):
    """Score how well a normalised column name matches a standard field."""
    if not any(k in norm for k in KEYWORDS[field]):
        return 0
    score = 2
    if field != "date" and any(h in norm for h in CUM_HINTS):
        score += 2
    if any(h in norm for h in NEW_HINTS):
        score -= 3
    return score


def _read_csv_any_encoding(path):
    """Read a CSV trying UTF-8 first, then GBK (common for Chinese files)."""
    try:
        return pd.read_csv(path, encoding="utf-8-sig")
    except UnicodeDecodeError:
        return pd.read_csv(path, encoding="gbk")


class DataProcessor:
    """Load, check, clean and convert epidemic data into S/E/I/R series."""

    def __init__(self, population=HUBEI_POPULATION, latent_days=LATENT_DAYS):
        self.population = float(population)
        self.latent_days = int(latent_days)
        self.raw_data = None
        self.raw_columns = []
        self.column_mapping = {}
        self.match_log = []
        self.mapping_accuracy = 0.0
        self.clean = None
        self.daily = None

    # ------------------------------------------------------------------ loading
    def match_columns(self, columns):
        """Map standard field names to the table's column names.

        Returns a dict {standard_field: column_name}. ``self.match_log`` and
        ``self.mapping_accuracy`` (matched fields / required fields) are updated.
        """
        columns = list(columns)
        norm = {col: normalize_name(col) for col in columns}
        mapping, used, log = {}, set(), []

        # Pass 1: exact alias match (ignoring case, separators and spaces).
        for field in STANDARD_FIELDS:
            aliases = {_squash(normalize_name(a)) for a in ALIASES[field]}
            for col in columns:
                if col in used:
                    continue
                if _squash(norm[col]) in aliases:
                    mapping[field] = col
                    used.add(col)
                    log.append(f"[exact] '{col}' -> {field}")
                    break

        # Pass 2: keyword scoring for the remaining fields.
        for field in STANDARD_FIELDS:
            if field in mapping:
                continue
            best_col, best_score = None, 0
            for col in columns:
                if col in used:
                    continue
                score = _keyword_score(field, norm[col])
                if score > best_score:
                    best_col, best_score = col, score
            if best_col is not None:
                mapping[field] = best_col
                used.add(best_col)
                log.append(f"[keyword score={best_score}] '{best_col}' -> {field}")
            else:
                log.append(f"[unmatched] no column found for {field}")

        self.match_log = log
        self.mapping_accuracy = len(mapping) / len(STANDARD_FIELDS)
        for line in log:
            logger.info("column matching: %s", line)
        if self.mapping_accuracy < 0.9:
            logger.warning("column mapping accuracy %.0f%% is below 90%%",
                           100 * self.mapping_accuracy)
        return mapping

    def load_raw_data(self, path):
        """Load an Excel or CSV table. Returns False if it cannot be loaded."""
        self.raw_data = None
        file_path = Path(path)
        if not file_path.exists():
            logger.error("data file not found: %s", file_path)
            return False
        try:
            suffix = file_path.suffix.lower()
            if suffix in (".xlsx", ".xlsm", ".xls"):
                table = pd.read_excel(file_path)
            elif suffix == ".csv":
                table = _read_csv_any_encoding(file_path)
            else:
                logger.error("unsupported data file type: %s", suffix)
                return False
        except Exception as exc:  # pandas/openpyxl raise many exception types
            logger.error("failed to load %s: %s", file_path, exc)
            return False
        if table is None or table.empty:
            logger.error("data file %s contains no rows", file_path)
            return False

        table.columns = [str(c).strip() for c in table.columns]
        self.raw_columns = list(table.columns)
        self.column_mapping = self.match_columns(table.columns)
        table = table.rename(columns={col: field for field, col in self.column_mapping.items()})
        self.raw_data = table
        logger.info("loaded %d rows x %d columns from %s", table.shape[0], table.shape[1], file_path)
        return True

    # --------------------------------------------------------- integrity/cleaning
    def check_integrity(self):
        """Return a list of data integrity issues (empty if none found)."""
        if self.raw_data is None:
            return ["no data loaded"]
        issues = []
        df = self.raw_data
        missing = [f for f in STANDARD_FIELDS if f not in df.columns]
        if missing:
            return [f"missing required fields: {missing}"]
        dates = pd.to_datetime(df["date"], errors="coerce")
        if dates.isna().any():
            issues.append(f"{int(dates.isna().sum())} rows have unparseable dates")
        if dates.dropna().duplicated().any():
            issues.append(f"{int(dates.dropna().duplicated().sum())} duplicated dates")
        for field in STANDARD_FIELDS[1:]:
            values = pd.to_numeric(df[field], errors="coerce")
            n_nan = int(values.isna().sum())
            if n_nan:
                issues.append(f"{field}: {n_nan} missing/non-numeric values")
            n_neg = int((values < 0).sum())
            if n_neg:
                issues.append(f"{field}: {n_neg} negative values")
            if values.dropna().diff().dropna().lt(0).any():
                issues.append(f"{field}: cumulative series decreases somewhere")
        return issues

    def clean_data(self):
        """Return a cleaned copy: parsed dates, sorted, deduplicated, filled and monotone."""
        if self.raw_data is None:
            raise ValueError("no raw data loaded")
        missing = [f for f in STANDARD_FIELDS if f not in self.raw_data.columns]
        if missing:
            raise ValueError(f"cannot clean data, missing fields: {missing}")
        df = self.raw_data[list(STANDARD_FIELDS)].copy()
        df["date"] = pd.to_datetime(df["date"], errors="coerce")
        df = (df.dropna(subset=["date"])
                .drop_duplicates(subset=["date"])
                .sort_values("date")
                .reset_index(drop=True))
        if df.empty:
            raise ValueError("no valid rows remain after date cleaning")
        for field in STANDARD_FIELDS[1:]:
            values = pd.to_numeric(df[field], errors="coerce").interpolate(limit_direction="both")
            values = values.fillna(0.0).clip(lower=0.0)
            # Cumulative counts cannot decrease; enforce this on abnormal data.
            df[field] = np.maximum.accumulate(values.to_numpy(dtype=float))
        self.clean = df
        return df

    # ------------------------------------------------------------ preprocessing
    def compute_compartments(self):
        """Compute daily S, E, I, R and store them in ``self.daily``.

        * R = cumulative deaths + cumulative recovered
        * I = cumulative confirmed - R (active cases)
        * E = cases newly confirmed within the latent period (LATENT_DAYS days)
        * S = N - E - I - R (clipped at zero)
        """
        df = self.clean_data()
        confirmed = df["cumulative_confirmed"].to_numpy(dtype=float)
        removed = (df["cumulative_deaths"].to_numpy(dtype=float)
                   + df["cumulative_recovered"].to_numpy(dtype=float))
        infectious = np.maximum(confirmed - removed, 0.0)
        new_cases = np.maximum(np.diff(confirmed, prepend=0.0), 0.0)
        exposed = pd.Series(new_cases).rolling(self.latent_days, min_periods=1).sum().to_numpy()
        susceptible = np.maximum(self.population - exposed - infectious - removed, 0.0)
        self.daily = pd.DataFrame({
            "date": df["date"],
            "S": susceptible,
            "E": exposed,
            "I": infectious,
            "R": removed,
            "new_confirmed": new_cases,
        })
        return self.daily

    def get_arrays(self):
        """Return the daily arrays needed for fitting: time, E, I, R, and N."""
        if self.daily is None:
            self.compute_compartments()
        return {
            "time": np.arange(len(self.daily), dtype=float),
            "dates": self.daily["date"],
            "S": self.daily["S"].to_numpy(dtype=float),
            "E": self.daily["E"].to_numpy(dtype=float),
            "I": self.daily["I"].to_numpy(dtype=float),
            "R": self.daily["R"].to_numpy(dtype=float),
            "N": self.population,
        }

    # ------------------------------------------------------------------- export
    def save_standard_files(self, out_dir):
        """Write s.txt, i.txt, r.txt and e.txt (date and value per line)."""
        if self.daily is None:
            self.compute_compartments()
        out = ensure_dir(out_dir)
        written = []
        for name, col in (("s", "S"), ("i", "I"), ("r", "R"), ("e", "E")):
            lines = [f"date\t{col}"]
            lines += [f"{d:%Y-%m-%d}\t{v:.4f}"
                      for d, v in zip(self.daily["date"], self.daily[col])]
            written.append(write_text(out / f"{name}.txt", "\n".join(lines) + "\n"))
        return written

    def save_raw_csv(self, path):
        """Save the loaded raw table as CSV (raw data in CSV format)."""
        if self.raw_data is None:
            raise ValueError("no raw data loaded")
        target = Path(path)
        ensure_dir(target.parent)
        self.raw_data.to_csv(target, index=False, encoding="utf-8-sig")
        return target
