"""Loading, cleaning, validation and SEIR state derivation for COVID-19 data."""

import logging
import shutil
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

from validation import require_positive

logger = logging.getLogger("epidemic.data")

STANDARD_FIELDS = ("date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
REQUIRED_FIELDS = ("date", "cumulative_confirmed")
NUMERIC_FIELDS = STANDARD_FIELDS[1:]

# Accepted column-name variants (English and Chinese). Matching ignores case,
# spaces, underscores and punctuation.
COLUMN_ALIASES = {
    "date": ["date", "day", "datetime", "time", "日期", "报告日期"],
    "cumulative_confirmed": ["cumulative_confirmed", "cumulative_confirmed_cases",
                             "confirmed", "confirmed_cases", "total_confirmed",
                             "cum_confirmed", "累计确诊", "确诊", "累计确诊病例"],
    "cumulative_deaths": ["cumulative_deaths", "deaths", "death", "total_deaths",
                          "cum_deaths", "累计死亡", "死亡", "累计死亡病例"],
    "cumulative_recovered": ["cumulative_recovered", "recovered", "discharged",
                             "cumulative_discharged", "cum_recovered", "total_recovered",
                             "累计治愈", "治愈", "累计出院", "出院"],
}

# Columns containing these tokens describe daily increments, not cumulative totals.
EXCLUDED_TOKENS = ("new", "daily", "increment", "新增", "每日", "增加")


def _normalize(name):
    """Lower-case a column name and keep only letters and digits."""
    return "".join(ch for ch in str(name).lower() if ch.isalnum())


class DataProcessor:
    """Reads the Hubei COVID-19 workbook and derives S, E, I, R series."""

    def __init__(self):
        self.raw_data = None
        self.match_log = []
        self.validation_issues = []
        self.series = None

    def _log(self, message):
        """Record a matching or cleaning message and log it."""
        self.match_log.append(message)
        logger.info(message)

    def match_columns(self, columns):
        """Map standard field names to the actual column names.

        Exact (normalised) matches are preferred over substring matches.
        Returns a dict ``{standard_field: original_column}``.
        """
        mapping = {}
        normalized = {col: _normalize(col) for col in columns}
        for field in STANDARD_FIELDS:
            aliases = [_normalize(alias) for alias in COLUMN_ALIASES[field]]
            chosen, how = None, None
            for col, norm in normalized.items():
                if col not in mapping.values() and norm in aliases:
                    chosen, how = col, "exact"
                    break
            if chosen is None:
                for col, norm in normalized.items():
                    if col in mapping.values() or not norm:
                        continue
                    if any(token in norm for token in EXCLUDED_TOKENS):
                        continue
                    if any(len(alias) >= 2 and alias in norm for alias in aliases):
                        chosen, how = col, "fuzzy"
                        break
            if chosen is None:
                self._log(f"{field}: no matching column found")
            else:
                mapping[field] = chosen
                self._log(f"{field}: matched column '{chosen}' ({how})")
        return mapping

    def load_raw_data(self, path):
        """Load and standardise the Excel workbook.

        Returns
        -------
        bool
            True on success. False (with ``raw_data`` left as None) if the file
            cannot be read or a required field is missing.
        """
        self.raw_data = None
        self.match_log = []
        self.validation_issues = []
        file_path = Path(path)
        if not file_path.is_file():
            logger.error("Data file not found: %s", file_path)
            return False
        try:
            frame = pd.read_excel(file_path, engine="openpyxl")
        except Exception as exc:  # any read failure must not crash the program
            logger.error("Cannot read Excel file %s: %s", file_path, exc)
            return False
        if frame.empty:
            logger.error("Excel file %s contains no rows", file_path)
            return False

        mapping = self.match_columns(list(frame.columns))
        missing = [field for field in REQUIRED_FIELDS if field not in mapping]
        if missing:
            logger.error("Required fields missing from %s: %s", file_path, missing)
            return False
        for field in STANDARD_FIELDS:
            if field not in mapping:
                self._log(f"{field}: not present, filled with 0")

        table = self._standardize(frame, mapping)
        if table is None:
            return False
        self.raw_data = table
        self.validation_issues = self.validate_integrity(table, len(frame))
        return True

    def _standardize(self, frame, mapping):
        """Build the standard table and clean dates and numeric fields."""
        data = {}
        for field in STANDARD_FIELDS:
            if field in mapping:
                data[field] = frame[mapping[field]].to_numpy()
            else:
                data[field] = np.zeros(len(frame))
        table = pd.DataFrame(data)

        table["date"] = pd.to_datetime(table["date"], errors="coerce")
        bad_dates = int(table["date"].isna().sum())
        if bad_dates:
            self._log(f"dropped {bad_dates} rows with unparseable dates")
        table = table.dropna(subset=["date"]).copy()

        for field in NUMERIC_FIELDS:
            values = pd.to_numeric(table[field], errors="coerce")
            n_missing = int(values.isna().sum())
            if n_missing:
                self._log(f"{field}: {n_missing} missing or non-numeric values interpolated")
            table[field] = values.interpolate(limit_direction="both").fillna(0.0).astype(float)

        table = (table.sort_values("date")
                 .drop_duplicates("date", keep="last")
                 .reset_index(drop=True))

        for field in NUMERIC_FIELDS:
            negatives = int((table[field] < 0).sum())
            if negatives:
                self._log(f"{field}: {negatives} negative values clipped to 0")
                table[field] = table[field].clip(lower=0.0)
            monotone = table[field].cummax()
            corrected = int((monotone != table[field]).sum())
            if corrected:
                self._log(f"{field}: {corrected} decreasing cumulative values corrected")
                table[field] = monotone

        if len(table) < 2:
            logger.error("At least two valid dated rows are required")
            return None
        return table

    def validate_integrity(self, table, original_rows):
        """Return a list of human-readable data integrity issues (may be empty)."""
        issues = []
        if original_rows != len(table):
            issues.append(f"{original_rows - len(table)} of {original_rows} rows removed "
                          "during cleaning")
        gaps = table["date"].diff().dropna().dt.days
        n_gaps = int((gaps != 1).sum())
        if n_gaps:
            issues.append(f"{n_gaps} date steps are not exactly one day")
        removed = table["cumulative_deaths"] + table["cumulative_recovered"]
        n_over = int((removed > table["cumulative_confirmed"]).sum())
        if n_over:
            issues.append(f"{n_over} rows where deaths + recoveries exceed confirmed cases")
        for issue in issues:
            logger.warning("Data integrity: %s", issue)
        return issues

    def compute_seir_series(self, population, latent_days=5):
        """Derive daily S, E, I, R values from the cumulative counts.

        Definitions (C = cumulative confirmed, D = deaths, Rv = recoveries):
            R = Rv + D                       removed individuals
            I = C - R                        active infectious (confirmed, not removed)
            E = C(t + L) - C(t)              exposed, confirmed within L latent days
            S = N - C - E                    everyone else; S + E + I + R = N

        Returns
        -------
        pandas.DataFrame
            Columns ``date``, ``S``, ``E``, ``I``, ``R``.
        """
        if self.raw_data is None:
            raise RuntimeError("no data loaded; call load_raw_data first")
        population = require_positive("population", population)
        latent = int(require_positive("latent_days", latent_days))

        table = self.raw_data
        confirmed = table["cumulative_confirmed"].to_numpy(dtype=float)
        removed = (table["cumulative_recovered"] + table["cumulative_deaths"]).to_numpy(dtype=float)
        n_rows = len(confirmed)
        look_ahead = np.minimum(np.arange(n_rows) + latent, n_rows - 1)

        exposed = np.clip(confirmed[look_ahead] - confirmed, 0.0, None)
        infected = np.clip(confirmed - removed, 0.0, None)
        recovered = removed.copy()
        susceptible = np.clip(population - confirmed - exposed, 0.0, None)

        self.series = pd.DataFrame({
            "date": table["date"].to_numpy(),
            "S": susceptible,
            "E": exposed,
            "I": infected,
            "R": recovered,
        })
        return self.series

    def write_standard_files(self, series=None, out_dir="output/data"):
        """Write s.txt, i.txt, r.txt and e.txt (one value per line).

        Returns the list of written file paths.
        """
        series = self.series if series is None else series
        if series is None:
            raise RuntimeError("no series available; call compute_seir_series first")
        out_path = Path(out_dir)
        out_path.mkdir(parents=True, exist_ok=True)
        written = []
        for file_name, column in (("s.txt", "S"), ("i.txt", "I"),
                                  ("r.txt", "R"), ("e.txt", "E")):
            target = out_path / file_name
            with open(target, "w", encoding="utf-8") as handle:
                for value in series[column].to_numpy(dtype=float):
                    handle.write(f"{value:.6f}\n")
            written.append(target)
        return written


def backup_raw_file(path, backup_dir):
    """Copy the raw data file into ``backup_dir`` with a timestamp suffix.

    Returns the backup path, or None when the source file does not exist.
    """
    source = Path(path)
    if not source.is_file():
        return None
    target_dir = Path(backup_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    target = target_dir / f"{source.stem}_{stamp}{source.suffix}"
    shutil.copy2(source, target)
    return target
