"""Loading, validation, preprocessing and export of Hubei COVID-19 data."""

import logging
import re
from pathlib import Path

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

HUBEI_POPULATION = 58_500_000
LATENT_WINDOW_DAYS = 5

STANDARD_FIELDS = ("date", "cumulative_confirmed", "cumulative_deaths",
                   "cumulative_recovered")
REQUIRED_FIELDS = ("date", "cumulative_confirmed")
NUMERIC_FIELDS = ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
EXCLUDED_TOKENS = ("new", "daily", "新增", "每日", "率", "rate", "ratio", "percent")

FIELD_ALIASES = {
    "date": ["date", "day", "datetime", "time", "日期", "报告日期"],
    "cumulative_confirmed": ["cumulative_confirmed", "total_confirmed", "confirmed",
                             "confirmed_cases", "cumconfirmed", "累计确诊",
                             "累计确诊病例", "累计确诊人数", "确诊病例", "确诊"],
    "cumulative_deaths": ["cumulative_deaths", "total_deaths", "deaths", "death",
                          "累计死亡", "累计死亡病例", "累计死亡人数", "死亡病例", "死亡"],
    "cumulative_recovered": ["cumulative_recovered", "total_recovered", "recovered",
                             "discharged", "cured", "累计治愈", "累计治愈人数",
                             "累计出院", "累计出院人数", "治愈", "出院"],
}


def _normalize(name):
    """Lower-case a column name and strip separators and punctuation."""
    return re.sub(r"[\s_\-./()（）]+", "", str(name).strip().lower())


def _partial_alias_allowed(key):
    """Partial matching is allowed for long Latin aliases or multi-character CJK aliases."""
    if len(key) >= 5:
        return True
    return len(key) >= 2 and any("\u4e00" <= ch <= "\u9fff" for ch in key)


class DataProcessor:
    """Load raw epidemic data and derive daily S, E, I, R compartments."""

    def __init__(self):
        self.raw_data = None
        self.match_log = []
        self.field_mapping = {}
        self.source_path = None

    # ------------------------------------------------------------------ loading
    def match_columns(self, columns):
        """Map standard field names to actual column names.

        Exact (normalised) matches are preferred; a partial-name fallback is used
        otherwise, skipping columns that describe daily ("new") values or rates.
        Each decision is logged and appended to ``self.match_log``.
        """
        normalized = {col: _normalize(col) for col in columns}
        mapping = {}
        used = set()
        for field in STANDARD_FIELDS:
            chosen, method = None, None
            for alias in FIELD_ALIASES[field]:
                key = _normalize(alias)
                for col, norm in normalized.items():
                    if col not in used and norm == key:
                        chosen, method = col, "exact"
                        break
                if chosen is not None:
                    break
            if chosen is None:
                for alias in FIELD_ALIASES[field]:
                    key = _normalize(alias)
                    if not _partial_alias_allowed(key):
                        continue
                    for col, norm in normalized.items():
                        if col in used or key not in norm:
                            continue
                        if any(token in norm for token in EXCLUDED_TOKENS):
                            continue
                        chosen, method = col, "partial"
                        break
                    if chosen is not None:
                        break
            if chosen is not None:
                used.add(chosen)
                message = f"{field}: matched column '{chosen}' ({method})"
                logger.info(message)
            else:
                message = f"{field}: no matching column found"
                logger.warning(message)
            mapping[field] = chosen
            self.match_log.append(message)
        return mapping

    def load_raw_data(self, path):
        """Load an Excel file and standardise its key fields.

        Returns True on success. Returns False (and leaves ``raw_data`` as None)
        if the file cannot be read or required fields cannot be matched.
        """
        self.raw_data = None
        self.match_log = []
        self.field_mapping = {}
        file_path = Path(path)
        self.source_path = file_path
        if not file_path.is_file():
            logger.error("Data file not found: %s", file_path)
            return False
        try:
            frame = pd.read_excel(file_path, engine="openpyxl")
        except Exception as exc:  # any read failure is reported, not raised
            logger.error("Cannot read Excel file %s: %s", file_path, exc)
            return False
        if frame.empty:
            logger.error("Data file %s contains no rows", file_path)
            return False

        mapping = self.match_columns(frame.columns)
        self.field_mapping = mapping
        missing = [field for field in REQUIRED_FIELDS if mapping[field] is None]
        if missing:
            logger.error("Required fields missing: %s", ", ".join(missing))
            return False

        table = pd.DataFrame({
            "date": pd.to_datetime(frame[mapping["date"]], errors="coerce"),
            "cumulative_confirmed": pd.to_numeric(
                frame[mapping["cumulative_confirmed"]], errors="coerce"),
        })
        for field in ("cumulative_deaths", "cumulative_recovered"):
            column = mapping[field]
            if column is None:
                logger.warning("%s not found; using zeros", field)
                table[field] = 0.0
            else:
                table[field] = pd.to_numeric(frame[column], errors="coerce")

        try:
            self.raw_data = self.clean_table(table)
        except ValueError as exc:
            logger.error("Data validation failed: %s", exc)
            self.raw_data = None
            return False
        self.check_integrity()
        return True

    # ---------------------------------------------------------------- validation
    def clean_table(self, table):
        """Clean the standardised table: dates, duplicates, gaps, negatives, monotonicity."""
        original_rows = len(table)
        table = table.dropna(subset=["date"]).copy()
        if len(table) < original_rows:
            logger.warning("Dropped %d rows with invalid dates", original_rows - len(table))
        table = table.sort_values("date")
        duplicates = int(table.duplicated(subset=["date"], keep="last").sum())
        if duplicates:
            logger.warning("Dropped %d duplicate dates", duplicates)
            table = table.drop_duplicates(subset=["date"], keep="last")
        table = table.reset_index(drop=True)
        if len(table) < 2:
            raise ValueError("at least two dated rows are required")

        for col in NUMERIC_FIELDS:
            values = table[col].astype(float)
            if values.isna().all():
                raise ValueError(f"column '{col}' contains no numeric values")
            missing = int(values.isna().sum())
            if missing:
                logger.warning("Interpolated %d missing values in %s", missing, col)
                values = values.interpolate(limit_direction="both")
            negative = int((values < 0).sum())
            if negative:
                logger.warning("Clipped %d negative values in %s", negative, col)
                values = values.clip(lower=0.0)
            monotone = values.cummax()
            corrected = int((monotone != values).sum())
            if corrected:
                logger.warning("Corrected %d decreasing cumulative values in %s",
                               corrected, col)
            table[col] = monotone.astype(float)
        return table

    def check_integrity(self):
        """Check that deaths plus recoveries never exceed confirmed cases."""
        issues = []
        if self.raw_data is None:
            return ["no data loaded"]
        removed = self.raw_data["cumulative_deaths"] + self.raw_data["cumulative_recovered"]
        bad = int((removed > self.raw_data["cumulative_confirmed"]).sum())
        if bad:
            issues.append(f"{bad} rows have deaths+recovered greater than confirmed cases")
        for issue in issues:
            logger.warning("Integrity check: %s", issue)
        if not issues:
            logger.info("Integrity check passed for %d rows", len(self.raw_data))
        return issues

    # ------------------------------------------------------------ preprocessing
    def compute_compartments(self, population=HUBEI_POPULATION,
                             latent_window=LATENT_WINDOW_DAYS):
        """Derive daily S, E, I, R (and new cases) from the cumulative data.

        Assumptions:
          * I = cumulative confirmed - cumulative deaths - cumulative recovered
          * R = cumulative deaths + cumulative recovered
          * E = cases that will be confirmed within the next ``latent_window`` days
            (proxy for individuals currently in the latent period)
          * S = population - E - I - R (clipped at zero)
        """
        if self.raw_data is None:
            raise ValueError("no data loaded; call load_raw_data() first")
        population = float(population)
        confirmed = self.raw_data["cumulative_confirmed"].to_numpy(float)
        deaths = self.raw_data["cumulative_deaths"].to_numpy(float)
        recovered = self.raw_data["cumulative_recovered"].to_numpy(float)
        n = confirmed.size

        new_cases = np.clip(np.diff(confirmed, prepend=confirmed[0]), 0.0, None)
        removed = deaths + recovered
        infectious = np.clip(confirmed - removed, 0.0, None)
        recovered_total = np.clip(removed, 0.0, None)

        cumsum = np.concatenate([[0.0], np.cumsum(new_cases)])
        idx = np.arange(n)
        lower = np.minimum(idx + 1, n)
        upper = np.minimum(idx + 1 + int(latent_window), n)
        exposed = cumsum[upper] - cumsum[lower]

        susceptible = np.clip(population - exposed - infectious - recovered_total, 0.0, None)
        return pd.DataFrame({
            "date": self.raw_data["date"].to_numpy(),
            "S": susceptible,
            "E": exposed,
            "I": infectious,
            "R": recovered_total,
            "new_cases": new_cases,
        })

    def check_consistency(self, compartments, population=HUBEI_POPULATION):
        """Return a list of consistency issues for the compartment table."""
        issues = []
        for col in ("S", "E", "I", "R"):
            if (compartments[col] < 0).any():
                issues.append(f"negative values found in {col}")
        total = compartments[["S", "E", "I", "R"]].sum(axis=1)
        if (total > population * (1.0 + 1e-6)).any():
            issues.append("S+E+I+R exceeds the population for some days")
        for issue in issues:
            logger.warning("Consistency check: %s", issue)
        return issues

    def save_text_outputs(self, compartments, output_dir):
        """Write s.txt, e.txt, i.txt and r.txt (one value per line)."""
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        paths = {}
        for col in ("S", "E", "I", "R"):
            path = out / f"{col.lower()}.txt"
            np.savetxt(path, compartments[col].to_numpy(float), fmt="%.6f",
                       header=f"Daily {col} values, {len(compartments)} days",
                       comments="# ")
            paths[col] = path
        return paths
