"""Real-data loading, automatic column matching, preprocessing and export.

The raw Hubei COVID-19 table (data/epidemic_data.xlsx) is matched to four
canonical fields: date, cumulative_confirmed, cumulative_deaths and
cumulative_recovered. Column names are normalised (case, spaces, underscores,
punctuation removed) and matched by exact alias first and by alias containment
second. Every decision is written to a matching log.
"""

import logging
import os
import re

import numpy as np
import pandas as pd

import config
from validation import check_population

LOGGER = logging.getLogger(__name__)

REQUIRED_FIELDS = ("date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")

FIELD_ALIASES = {
    "date": [
        "date", "日期", "报告日期", "时间", "time", "report_date", "report date",
        "Date", "DATE", "report_time",
    ],
    "cumulative_confirmed": [
        "cumulative_confirmed", "Cumulative Confirmed", "Cumulative_Confirmed",
        "confirmed", "confirmed_cases", "total_confirmed", "累计确诊", "累计确诊病例",
        "确诊累计", "累积确诊", "ConfirmedCases",
    ],
    "cumulative_deaths": [
        "cumulative_deaths", "Cumulative Deaths", "Cumulative_Deaths", "deaths", "death",
        "total_deaths", "累计死亡", "累计死亡病例", "死亡累计", "累积死亡",
    ],
    "cumulative_recovered": [
        "cumulative_recovered", "Cumulative Recovered", "Cumulative_Recovered", "recovered",
        "cured", "discharged", "cumulative_discharged", "累计治愈", "累计出院",
        "治愈累计", "出院累计", "累积治愈",
    ],
}


def normalize_column_name(name):
    """Lower-case a column name and drop spaces, underscores and punctuation."""
    text = str(name).strip().lower()
    return re.sub(r"[\W_]+", "", text)


def match_columns(columns):
    """Map raw column names to the canonical fields.

    Returns ``(mapping, log_lines, accuracy)`` where mapping maps each
    canonical field to the matched raw column name (or None) and accuracy is the
    fraction of required fields that were matched.
    """
    log_lines = []
    columns = list(columns)
    normalized = {col: normalize_column_name(col) for col in columns}
    mapping = {field: None for field in REQUIRED_FIELDS}
    used = set()

    # Pass 1: exact match after normalisation.
    for field in REQUIRED_FIELDS:
        aliases = {normalize_column_name(a) for a in FIELD_ALIASES[field]}
        for col in columns:
            if col in used:
                continue
            if normalized[col] in aliases:
                mapping[field] = col
                used.add(col)
                log_lines.append(f"[exact]     '{col}' -> {field}")
                break

    # Pass 2: alias contained in the normalised column name (longest alias wins).
    for field in REQUIRED_FIELDS:
        if mapping[field] is not None:
            continue
        best_col, best_len = None, 0
        for col in columns:
            if col in used:
                continue
            for alias in FIELD_ALIASES[field]:
                norm_alias = normalize_column_name(alias)
                if len(norm_alias) >= 3 and norm_alias in normalized[col] and len(norm_alias) > best_len:
                    best_col, best_len = col, len(norm_alias)
        if best_col is not None:
            mapping[field] = best_col
            used.add(best_col)
            log_lines.append(f"[fuzzy]     '{best_col}' -> {field}")
        else:
            log_lines.append(f"[unmatched] no column found for {field}")

    matched = sum(1 for v in mapping.values() if v is not None)
    accuracy = matched / len(REQUIRED_FIELDS)
    log_lines.append(
        f"Mapping accuracy: {accuracy:.0%} ({matched}/{len(REQUIRED_FIELDS)} required fields)"
    )
    return mapping, log_lines, accuracy


class DataProcessor:
    """Loads, cleans and converts the Hubei COVID-19 data to SEIR compartments."""

    def __init__(self):
        self.raw_data = None
        self.column_mapping = {}
        self.match_log = []
        self.mapping_accuracy = 0.0
        self.validation_messages = []
        self.processed = None

    def load_raw_data(self, path):
        """Load the Excel (or CSV) table.

        Returns True on success. Returns False and leaves ``raw_data`` as None if
        the file cannot be read, is empty, or a required field cannot be matched.
        """
        self.raw_data = None
        self.validation_messages = []
        try:
            path_str = os.fspath(path)
        except TypeError:
            LOGGER.error("Invalid data path: %r", path)
            return False
        if not os.path.isfile(path_str):
            LOGGER.error("Data file not found: %s", path_str)
            return False

        try:
            if path_str.lower().endswith(".csv"):
                df = pd.read_csv(path_str)
            else:
                df = pd.read_excel(path_str, engine="openpyxl")
        except Exception as exc:  # any read failure means "cannot be loaded"
            LOGGER.error("Failed to read %s: %s", path_str, exc)
            return False

        if df is None or df.empty:
            LOGGER.error("Data file %s contains no rows", path_str)
            return False

        mapping, log_lines, accuracy = match_columns(df.columns)
        self.column_mapping = mapping
        self.match_log = log_lines
        self.mapping_accuracy = accuracy
        for line in log_lines:
            LOGGER.info("Column matching: %s", line)

        missing = [f for f in REQUIRED_FIELDS if mapping[f] is None]
        if missing:
            LOGGER.error("Required fields not found in data: %s", ", ".join(missing))
            return False

        table = pd.DataFrame({f: df[mapping[f]].to_numpy() for f in REQUIRED_FIELDS})
        try:
            table = self._clean(table)
        except Exception as exc:
            LOGGER.error("Data cleaning failed: %s", exc)
            return False
        if table.empty:
            LOGGER.error("No valid rows remain after cleaning")
            return False

        self.raw_data = table
        for msg in self.validation_messages:
            LOGGER.warning("Data validation: %s", msg)
        return True

    def _clean(self, table):
        """Integrity checks and cleaning: dates, numeric values, duplicates, monotonicity."""
        table = table.copy()
        dates = pd.to_datetime(table["date"], errors="coerce")
        n_bad = int(dates.isna().sum())
        if n_bad:
            self.validation_messages.append(f"Dropped {n_bad} row(s) with unparseable dates")
        table["date"] = dates
        table = table.dropna(subset=["date"]).copy()

        for field in REQUIRED_FIELDS[1:]:
            values = pd.to_numeric(table[field], errors="coerce").astype(float)
            negative = values < 0
            if negative.any():
                self.validation_messages.append(
                    f"{field}: {int(negative.sum())} negative value(s) replaced by interpolation"
                )
                values = values.mask(negative)
            n_missing = int(values.isna().sum())
            if n_missing:
                self.validation_messages.append(
                    f"{field}: {n_missing} missing/non-numeric value(s) interpolated"
                )
            table[field] = values.interpolate(limit_direction="both").fillna(0.0)

        table = table.sort_values("date").drop_duplicates(subset="date", keep="last")
        table = table.reset_index(drop=True)

        for field in REQUIRED_FIELDS[1:]:
            original = table[field].to_numpy(dtype=float)
            fixed = np.maximum.accumulate(original)
            n_fix = int(np.sum(fixed != original))
            if n_fix:
                self.validation_messages.append(
                    f"{field}: {n_fix} non-monotonic cumulative value(s) corrected"
                )
            table[field] = fixed
        return table

    def compute_seir_series(self, population=None, latent_days=config.LATENT_DAYS):
        """Compute daily S, E, I, R series from the cumulative data.

        - I (active infectious) = cumulative confirmed - deaths - recovered
        - R (removed)           = deaths + recovered
        - E (exposed)           = cases confirmed within the next ``latent_days``
                                  days (cases still in the latent stage)
        - S (susceptible)       = N - cumulative confirmed - E

        Then S + E + I + R = N holds by construction (checked and logged).
        """
        if self.raw_data is None:
            raise RuntimeError("No data loaded; call load_raw_data() first")
        N = check_population(population if population is not None else config.HUBEI_POPULATION)
        L = int(latent_days)
        if L < 1:
            raise ValueError(f"latent_days must be >= 1, got {latent_days}")

        C = self.raw_data["cumulative_confirmed"].to_numpy(dtype=float)
        D = self.raw_data["cumulative_deaths"].to_numpy(dtype=float)
        Rc = self.raw_data["cumulative_recovered"].to_numpy(dtype=float)
        n = len(C)
        if n < 2:
            raise ValueError("At least two days of data are required")

        idx = np.minimum(np.arange(n) + L, n - 1)
        E = np.maximum(C[idx] - C, 0.0)
        I = np.maximum(C - D - Rc, 0.0)
        R = D + Rc
        S_raw = N - C - E
        if np.any(S_raw < 0):
            self.validation_messages.append("S clipped at zero on some days (data exceeds population)")
        S = np.maximum(S_raw, 0.0)

        deviation = float(np.max(np.abs(S + E + I + R - N)))
        if deviation > 1e-6 * N:
            self.validation_messages.append(
                f"S+E+I+R deviates from N by up to {deviation:.1f} (clipping occurred)"
            )

        self.processed = {
            "date": self.raw_data["date"].to_numpy(),
            "S": S,
            "E": E,
            "I": I,
            "R": R,
        }
        return self.processed

    def save_processed_data(self, out_dir=None):
        """Write s.txt, i.txt, r.txt and e.txt (one daily value per line)."""
        if self.processed is None:
            raise RuntimeError("No processed series; call compute_seir_series() first")
        out_dir = config.PROCESSED_DATA_DIR if out_dir is None else out_dir
        os.makedirs(out_dir, exist_ok=True)
        written = []
        for key, filename in (("S", "s.txt"), ("I", "i.txt"), ("R", "r.txt"), ("E", "e.txt")):
            path = os.path.join(out_dir, filename)
            np.savetxt(path, self.processed[key], fmt="%.4f")
            written.append(path)
        return written

    def write_match_log(self, path=None):
        """Write the column matching log and validation messages to a text file."""
        path = os.path.join(config.PROCESSED_DATA_DIR, "column_mapping_log.txt") if path is None else path
        os.makedirs(os.path.dirname(path), exist_ok=True)
        lines = ["Column matching log", "=" * 40] + self.match_log
        lines += ["", "Data validation messages", "=" * 40]
        lines += self.validation_messages or ["none"]
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("\n".join(lines) + "\n")
        return path
