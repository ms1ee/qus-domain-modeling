"""Real-data loading, automatic column matching, preprocessing and export."""

import difflib
import logging
import os
import re

import numpy as np
import pandas as pd

from config import write_text_file

logger = logging.getLogger(__name__)

FIELD_ALIASES = {
    "date": ["date", "日期", "报告日期", "统计日期", "report_date", "reportdate",
             "datetime", "time", "day"],
    "cumulative_confirmed": ["cumulative_confirmed", "cumulative_confirmed_cases",
                             "confirmed_cumulative", "total_confirmed", "cum_confirmed",
                             "累计确诊", "累计确诊病例", "确诊累计"],
    "cumulative_deaths": ["cumulative_deaths", "cumulative_death", "total_deaths",
                          "cum_deaths", "deaths", "累计死亡", "累计死亡病例", "死亡累计"],
    "cumulative_recovered": ["cumulative_recovered", "cumulative_recovery", "total_recovered",
                             "cum_recovered", "recovered", "cumulative_discharged",
                             "discharged", "累计治愈", "累计出院", "累计治愈出院"],
}

NUMERIC_FIELDS = ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
FUZZY_CUTOFF = 0.75


def normalize_column_name(name):
    """Lower-case, trim and unify separators (space, '-', '.', brackets -> '_')."""
    text = str(name).strip().lower()
    text = re.sub(r"[\s\-\.\(\)\[\]/（）:：]+", "_", text)
    return re.sub(r"_+", "_", text).strip("_")


class DataProcessor:
    """Loads Hubei COVID-19 data and derives daily S, E, I, R compartments."""

    def __init__(self):
        self.raw_data = None
        self.column_mapping = {}
        self.match_log = []
        self.mapping_accuracy = 0.0
        self.integrity_issues = []
        self.compartments = None

    # ------------------------------------------------------------------ matching
    def match_columns(self, columns):
        """
        Map source columns to standard fields.

        Strategy per field: exact match on normalized names, then substring
        containment, then fuzzy similarity (difflib). Returns (mapping, log).
        mapping_accuracy is the fraction of standard fields that were matched.
        """
        mapping = {}
        log = []
        used = set()
        norm_cols = {col: normalize_column_name(col) for col in columns}

        for field, aliases in FIELD_ALIASES.items():
            norm_aliases = [normalize_column_name(a) for a in aliases]
            found, method = None, None

            for col, ncol in norm_cols.items():
                if col not in used and ncol in norm_aliases:
                    found, method = col, "exact"
                    break

            if found is None:
                for col, ncol in norm_cols.items():
                    if col in used or len(ncol) < 2:
                        continue
                    if any(len(a) >= 2 and (a in ncol or ncol in a) for a in norm_aliases):
                        found, method = col, "substring"
                        break

            if found is None:
                best_col, best_score = None, 0.0
                for col, ncol in norm_cols.items():
                    if col in used or not ncol:
                        continue
                    for alias in norm_aliases:
                        score = difflib.SequenceMatcher(None, ncol, alias).ratio()
                        if score > best_score:
                            best_col, best_score = col, score
                if best_col is not None and best_score >= FUZZY_CUTOFF:
                    found, method = best_col, f"fuzzy {best_score:.2f}"

            if found is not None:
                used.add(found)
                mapping[field] = found
                message = f"{field} <- '{found}' ({method})"
            else:
                mapping[field] = None
                message = f"{field} <- UNMATCHED (aliases: {', '.join(aliases[:3])}...)"
            log.append(message)
            logger.info("Column matching: %s", message)

        matched = sum(1 for col in mapping.values() if col is not None)
        self.mapping_accuracy = matched / len(FIELD_ALIASES)
        log.append(f"Mapping accuracy: {self.mapping_accuracy:.0%} "
                   f"({matched}/{len(FIELD_ALIASES)} fields)")
        logger.info(log[-1])
        return mapping, log

    # ------------------------------------------------------------------ loading
    @staticmethod
    def _read_table(path):
        extension = os.path.splitext(path)[1].lower()
        if extension in (".xlsx", ".xlsm", ".xls"):
            return pd.read_excel(path)
        if extension == ".csv":
            for encoding in ("utf-8-sig", "gbk"):
                try:
                    return pd.read_csv(path, encoding=encoding)
                except UnicodeDecodeError:
                    continue
            return None
        raise ValueError(f"Unsupported file type: {extension}")

    def load_raw_data(self, path):
        """
        Load an Excel or CSV file and store the standardized key fields in raw_data.

        Returns False (raw_data stays None) when the file cannot be read, a required
        field cannot be matched, or no valid rows remain.
        """
        self.raw_data = None
        self.match_log = []
        self.column_mapping = {}
        if not path or not os.path.isfile(path):
            logger.error("Data file not found: %s", path)
            return False
        try:
            table = self._read_table(path)
        except Exception as exc:  # any read/parse problem -> clean failure
            logger.error("Cannot read data file %s: %s", path, exc)
            return False
        if table is None or table.empty:
            logger.error("Data file %s is empty or unreadable", path)
            return False

        mapping, log = self.match_columns(list(table.columns))
        self.match_log = log
        self.column_mapping = mapping
        missing = [field for field, col in mapping.items() if col is None]
        if missing:
            logger.error("Required fields could not be matched: %s", ", ".join(missing))
            return False

        frame = table[[mapping[field] for field in FIELD_ALIASES]].copy()
        frame.columns = list(FIELD_ALIASES.keys())
        frame = self._clean(frame)
        if frame.empty:
            logger.error("No valid rows remain after cleaning")
            return False
        self.raw_data = frame
        return True

    def _clean(self, frame):
        """Parse dates, coerce numbers, fix negatives/missing values and enforce monotonicity."""
        issues = []
        frame["date"] = pd.to_datetime(frame["date"], errors="coerce")
        bad_dates = int(frame["date"].isna().sum())
        if bad_dates:
            issues.append(f"{bad_dates} rows with unparseable dates were dropped")
            frame = frame.dropna(subset=["date"])
        for col in NUMERIC_FIELDS:
            frame[col] = pd.to_numeric(frame[col], errors="coerce")
            missing = int(frame[col].isna().sum())
            if missing:
                issues.append(f"{missing} missing values in {col} were interpolated")
            frame[col] = frame[col].interpolate(limit_direction="both").fillna(0.0)
            negatives = int((frame[col] < 0).sum())
            if negatives:
                issues.append(f"{negatives} negative values in {col} were set to 0")
                frame.loc[frame[col] < 0, col] = 0.0
        frame = frame.sort_values("date").drop_duplicates("date", keep="last")
        frame = frame.reset_index(drop=True)
        for col in NUMERIC_FIELDS:
            if not frame[col].is_monotonic_increasing:
                issues.append(f"{col} was not monotonic; cumulative maximum applied")
                frame[col] = frame[col].cummax()
        self.integrity_issues = issues
        for issue in issues:
            logger.warning("Data integrity: %s", issue)
        return frame

    # ------------------------------------------------------------- preprocessing
    def compute_compartments(self, population, latent_window=5):
        """
        Derive daily S, E, I, R (stored in self.compartments and returned).

        - S = N - cumulative confirmed
        - R = cumulative recovered + cumulative deaths
        - E = new confirmed cases over the last latent_window days (exposed estimate)
        - I = active cases (confirmed - removed) minus E
        S + E + I + R = N on every day.
        """
        if self.raw_data is None:
            raise RuntimeError("No raw data loaded; call load_raw_data first")
        if population <= 0:
            raise ValueError(f"Population must be positive, got {population}")
        frame = self.raw_data
        confirmed = frame["cumulative_confirmed"].to_numpy(dtype=float)
        removed = (frame["cumulative_deaths"] + frame["cumulative_recovered"]).to_numpy(dtype=float)
        new_cases = np.diff(confirmed, prepend=confirmed[0])
        exposed = pd.Series(new_cases).rolling(window=latent_window, min_periods=1).sum().to_numpy()
        active = np.clip(confirmed - removed, 0.0, None)
        exposed = np.minimum(exposed, active)
        infected = active - exposed
        susceptible = np.clip(population - confirmed, 0.0, None)
        self.compartments = pd.DataFrame({
            "date": frame["date"].to_numpy(),
            "S": susceptible,
            "E": exposed,
            "I": infected,
            "R": removed,
        })
        return self.compartments

    def save_processed_files(self, out_dir):
        """Write s.txt, e.txt, i.txt, r.txt (one value per line) into out_dir."""
        if self.compartments is None:
            raise RuntimeError("Compartments not computed")
        paths = {}
        for column, filename in (("S", "s.txt"), ("E", "e.txt"),
                                 ("I", "i.txt"), ("R", "r.txt")):
            values = self.compartments[column].to_numpy(dtype=float)
            text = "\n".join(f"{v:.4f}" for v in values)
            paths[column] = write_text_file(text, os.path.join(out_dir, filename))
        return paths

    def save_raw_csv(self, path):
        """Export the standardized raw data as CSV."""
        if self.raw_data is None:
            raise RuntimeError("No raw data loaded")
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        self.raw_data.to_csv(path, index=False, encoding="utf-8-sig")
        return path
