"""Loading, column matching, validation and preprocessing of Hubei COVID-19 data."""

import logging
import re
from pathlib import Path

import numpy as np
import pandas as pd

from validation import require_nonnegative, require_positive

logger = logging.getLogger(__name__)

REQUIRED_FIELDS = ("date", "cumulative_confirmed")
NUMERIC_FIELDS = ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")

FIELD_ALIASES = {
    "date": ["date", "日期", "report_date", "time"],
    "cumulative_confirmed": ["cumulative_confirmed", "cumulative confirmed",
                             "total_confirmed", "confirmed", "累计确诊", "确诊病例"],
    "cumulative_deaths": ["cumulative_deaths", "cumulative deaths", "total_deaths",
                          "deaths", "death", "累计死亡", "死亡"],
    "cumulative_recovered": ["cumulative_recovered", "cumulative recovered",
                             "cumulative_discharges", "discharges", "discharge",
                             "recovered", "累计治愈", "累计出院", "出院", "治愈"],
}


def _normalize_name(name):
    """Lower-case a column name and drop separators for robust comparison."""
    return re.sub(r"[\s_\-\.]+", "", str(name)).lower()


class DataProcessor:
    """Loads the raw Excel table, standardises fields and derives S, E, I, R series."""

    def __init__(self):
        self.raw_data = None
        self.source_path = None
        self.column_mapping = {}
        self.match_log = []
        self.row_count = 0
        self.column_count = 0
        self.processed = None
        self.validation_results = []

    # ------------------------------------------------------------------ loading
    def match_columns(self, columns):
        """Map source column names onto standard field names.

        Exact (normalised) matches are preferred; a partial-containment match is
        used as a fallback. Every decision is appended to ``self.match_log``.
        """
        mapping = {}
        normalized = {col: _normalize_name(col) for col in columns}
        for field, aliases in FIELD_ALIASES.items():
            chosen, reason = None, None
            for alias in aliases:
                key = _normalize_name(alias)
                for col, norm in normalized.items():
                    if col not in mapping.values() and norm == key:
                        chosen, reason = col, "exact match"
                        break
                if chosen is not None:
                    break
            if chosen is None:
                for alias in aliases:
                    key = _normalize_name(alias)
                    if len(key) < 4:
                        continue
                    for col, norm in normalized.items():
                        if col not in mapping.values() and key in norm:
                            chosen, reason = col, "partial match"
                            break
                    if chosen is not None:
                        break
            if chosen is not None:
                mapping[field] = chosen
                message = f"{field} <- '{chosen}' ({reason})"
            else:
                message = f"{field}: no matching column found"
            self.match_log.append(message)
            logger.info("Column matching: %s", message)
        return mapping

    def load_raw_data(self, path):
        """Load the Excel file. Returns False (raw_data stays None) on failure."""
        self.raw_data = None
        self.match_log = []
        self.source_path = str(path)
        try:
            if not Path(path).is_file():
                raise FileNotFoundError(f"file not found: {path}")
            frame = pd.read_excel(path, engine="openpyxl")
        except Exception as exc:  # any I/O or parsing problem is reported, not raised
            logger.error("Cannot load raw data from %s: %s", path, exc)
            return False

        self.row_count, self.column_count = frame.shape
        logger.info("Loaded %d rows x %d columns from %s",
                    self.row_count, self.column_count, path)
        self.column_mapping = self.match_columns(frame.columns)
        missing = [f for f in REQUIRED_FIELDS if f not in self.column_mapping]
        if missing:
            logger.error("Required field(s) missing from data: %s", ", ".join(missing))
            return False
        try:
            table = self._standardize(frame, self.column_mapping)
        except Exception as exc:
            logger.error("Failed to standardise raw data: %s", exc)
            return False
        if table.empty:
            logger.error("No usable rows remain after cleaning")
            return False
        self.raw_data = table
        return True

    def _standardize(self, frame, mapping):
        """Build the standard table and apply basic integrity repairs."""
        table = pd.DataFrame()
        table["date"] = pd.to_datetime(frame[mapping["date"]], errors="coerce")
        bad_dates = int(table["date"].isna().sum())
        if bad_dates:
            logger.warning("%d row(s) with unparseable dates were dropped", bad_dates)
        for field in NUMERIC_FIELDS:
            if field in mapping:
                table[field] = pd.to_numeric(frame[mapping[field]], errors="coerce")
            else:
                logger.warning("%s not found in data; filled with zeros", field)
                self.match_log.append(f"{field}: filled with 0 (column absent)")
                table[field] = 0.0
        table = (table.dropna(subset=["date"])
                      .drop_duplicates(subset="date")
                      .sort_values("date")
                      .reset_index(drop=True))
        for field in NUMERIC_FIELDS:
            missing_count = int(table[field].isna().sum())
            if missing_count:
                logger.warning("%s has %d missing value(s); interpolated", field, missing_count)
            table[field] = table[field].interpolate(limit_direction="both").fillna(0.0)
        return table

    # --------------------------------------------------------------- validation
    def run_validation(self):
        """Run integrity and consistency rules; returns a list of rule dicts."""
        if self.raw_data is None:
            raise ValueError("no data loaded")
        df = self.raw_data
        rules = []

        def add(rule_type, description, passed):
            rules.append({"ruleType": rule_type, "description": description,
                          "passed": bool(passed)})

        add("integrity", "table has at least one row", len(df) > 0)
        add("integrity", "dates are unique and increasing",
            df["date"].is_monotonic_increasing and df["date"].is_unique)
        for field in NUMERIC_FIELDS:
            add("range", f"{field} is non-negative", bool((df[field] >= 0).all()))
        for field in ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered"):
            add("consistency", f"{field} is non-decreasing",
                bool((df[field].diff().dropna() >= 0).all()))
        add("consistency", "deaths + recovered <= confirmed",
            bool(((df["cumulative_deaths"] + df["cumulative_recovered"])
                  <= df["cumulative_confirmed"]).all()))
        self.validation_results = rules
        for rule in rules:
            level = logging.INFO if rule["passed"] else logging.WARNING
            logger.log(level, "Validation [%s] %s: %s", rule["ruleType"],
                       rule["description"], "passed" if rule["passed"] else "FAILED")
        return rules

    # ------------------------------------------------------------ preprocessing
    def compute_compartments(self, population, latent_days=7):
        """Derive daily S, E, I, R series from the cumulative counts.

        * R = cumulative deaths + cumulative recovered
        * I = cumulative confirmed - R (active cases)
        * E = cumulative confirmed at (t + latent_days) - cumulative confirmed at t,
          a proxy for infected-but-not-yet-detected individuals in the incubation period
        * S = N - E - I - R (clipped at zero)
        """
        if self.raw_data is None:
            raise ValueError("no data loaded")
        N = require_positive("population", population)
        lag = int(require_nonnegative("latent_days", latent_days))
        df = self.raw_data
        confirmed = df["cumulative_confirmed"].to_numpy(dtype=float)
        removed = (df["cumulative_deaths"] + df["cumulative_recovered"]).to_numpy(dtype=float)
        n = len(confirmed)
        infectious = np.clip(confirmed - removed, 0.0, None)
        lag_idx = np.minimum(np.arange(n) + lag, n - 1)
        exposed = np.clip(confirmed[lag_idx] - confirmed, 0.0, None)
        susceptible = np.clip(N - exposed - infectious - removed, 0.0, None)
        self.processed = pd.DataFrame({
            "date": df["date"].to_numpy(),
            "S": susceptible,
            "E": exposed,
            "I": infectious,
            "R": removed,
        })
        return self.processed

    def save_processed(self, output_dir):
        """Write s.txt, e.txt, i.txt, r.txt (one value per line) and return their paths."""
        if self.processed is None:
            raise ValueError("compute_compartments must be called first")
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        paths = {}
        for comp, fname in (("S", "s.txt"), ("E", "e.txt"), ("I", "i.txt"), ("R", "r.txt")):
            target = out / fname
            np.savetxt(target, self.processed[comp].to_numpy(dtype=float), fmt="%.6f")
            paths[comp] = str(target)
        return paths
