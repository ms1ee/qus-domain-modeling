"""Real-data loading, automatic column matching, preprocessing and compartment computation.

Hubei COVID-19 data is read from Excel or CSV. Column names are matched to the
standard fields ``date``, ``cumulative_confirmed``, ``cumulative_deaths`` and
``cumulative_recovered`` using normalised names (case, spaces, underscores,
hyphens and punctuation are ignored) plus keyword lists in Chinese and English.
"""

import logging
import re
from pathlib import Path

import numpy as np
import pandas as pd

from data_management import check_data_integrity, save_series_txt
from project_config import HUBEI_POPULATION

logger = logging.getLogger(__name__)

REQUIRED_FIELDS = ("date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
CORE_FIELDS = ("date", "cumulative_confirmed")
NUMERIC_FIELDS = ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")

# Keywords are compared against normalised column names (lower case, no separators)
FIELD_KEYWORDS = {
    "date": ["date", "time", "日期", "报告日期", "时间"],
    "cumulative_confirmed": [
        "cumulativeconfirmed", "totalconfirmed", "cumconfirmed", "confirmedcumulative",
        "累计确诊", "累计确诊病例", "confirmed", "确诊",
    ],
    "cumulative_deaths": [
        "cumulativedeaths", "totaldeaths", "cumdeaths", "deaths", "death",
        "累计死亡", "死亡",
    ],
    "cumulative_recovered": [
        "cumulativerecovered", "cumulativedischarged", "cumulativecured", "cumrecovered",
        "recovered", "discharged", "discharge", "cured", "累计治愈", "治愈",
        "累计出院", "出院",
    ],
}

_SEPARATOR_PATTERN = re.compile(r"[\s_\-./()\[\]{}:：（）]+")


def normalize_column_name(name):
    """Lower-case a column name and remove separators, spaces and punctuation."""
    return _SEPARATOR_PATTERN.sub("", str(name).strip().lower())


class DataProcessor:
    """Load, standardise and preprocess epidemic time series."""

    def __init__(self):
        self.raw_data = None
        self.mapping = {}
        self.mapping_log = []
        self.mapping_accuracy = 0.0
        self.integrity_issues = []
        self.compartments = None
        self.population = None

    # ------------------------------------------------------------------ loading
    def load_raw_data(self, path):
        """Load a CSV or Excel file and standardise its key columns.

        Returns True on success. On failure returns False and leaves
        ``raw_data`` as None.
        """
        self.raw_data = None
        self.mapping = {}
        self.mapping_log = []
        self.mapping_accuracy = 0.0
        self.integrity_issues = []

        path = Path(path)
        if not path.is_file():
            logger.error("Data file not found: %s", path)
            return False
        try:
            table = self._read_table(path)
        except Exception as exc:  # file may be corrupt or unsupported
            logger.error("Cannot read %s: %s", path, exc)
            return False
        if table is None or table.empty:
            logger.error("Data file %s contains no rows", path)
            return False

        mapping = self.match_columns(table.columns)
        for line in self.mapping_log:
            logger.info("Column match: %s", line)
        logger.info("Column mapping accuracy: %.1f%%", self.mapping_accuracy * 100)

        missing_core = [field for field in CORE_FIELDS if field not in mapping]
        if missing_core:
            logger.error("Required fields could not be matched: %s", ", ".join(missing_core))
            return False

        standardized = self._standardize(table, mapping)
        if standardized is None or standardized.empty:
            logger.error("No valid rows remain after standardisation")
            return False

        self.integrity_issues = check_data_integrity(
            standardized, list(REQUIRED_FIELDS), list(NUMERIC_FIELDS))
        for issue in self.integrity_issues:
            logger.warning("Data integrity: %s", issue)

        self.raw_data = standardized
        return True

    @staticmethod
    def _read_table(path):
        """Read a CSV or Excel file into a DataFrame."""
        suffix = path.suffix.lower()
        if suffix == ".csv":
            try:
                return pd.read_csv(path, encoding="utf-8-sig")
            except UnicodeDecodeError:
                return pd.read_csv(path, encoding="gbk")
        if suffix in (".xlsx", ".xlsm"):
            return pd.read_excel(path, engine="openpyxl")
        if suffix == ".xls":
            return pd.read_excel(path)
        raise ValueError(f"Unsupported file type '{suffix}'")

    # ----------------------------------------------------------- column mapping
    def match_columns(self, columns):
        """Map raw column names to standard fields.

        Exact matches of normalised names score higher than keyword containment.
        Assignment is greedy by score so that each column and field is used once.
        Returns a dict ``{standard_field: raw_column_name}``.
        """
        candidates = []
        for column in columns:
            norm = normalize_column_name(column)
            for field, keywords in FIELD_KEYWORDS.items():
                for keyword in keywords:
                    if norm == keyword:
                        candidates.append((100 + len(keyword), field, column, "exact"))
                    elif keyword in norm:
                        candidates.append((len(keyword), field, column, "partial"))
        candidates.sort(key=lambda item: item[0], reverse=True)

        mapping = {}
        used_columns = set()
        self.mapping_log = []
        for score, field, column, how in candidates:
            if field in mapping or column in used_columns:
                continue
            mapping[field] = column
            used_columns.add(column)
            self.mapping_log.append(f"{column!r} -> {field} ({how} match, score {score})")
        for field in REQUIRED_FIELDS:
            if field not in mapping:
                self.mapping_log.append(f"{field} -> NO MATCH")
        matched = sum(1 for field in REQUIRED_FIELDS if field in mapping)
        self.mapping_accuracy = matched / len(REQUIRED_FIELDS)
        self.mapping = mapping
        return mapping

    # ------------------------------------------------------------ standardising
    def _standardize(self, table, mapping):
        """Build the standard table: parsed dates, numeric cumulative columns, sorted rows."""
        result = pd.DataFrame(index=table.index)
        result["date"] = pd.to_datetime(table[mapping["date"]], errors="coerce")
        for field in NUMERIC_FIELDS:
            if field in mapping:
                result[field] = pd.to_numeric(table[mapping[field]], errors="coerce")
            else:
                logger.warning("No column matched '%s'; it is filled with zeros", field)
                result[field] = np.nan

        n_bad_dates = int(result["date"].isna().sum())
        if n_bad_dates:
            logger.warning("Dropping %d rows with unparseable dates", n_bad_dates)
        result = result.dropna(subset=["date"]).sort_values("date")
        result = result.drop_duplicates("date", keep="last")
        result[list(NUMERIC_FIELDS)] = (
            result[list(NUMERIC_FIELDS)].interpolate(limit_direction="both").fillna(0.0))
        return result.reset_index(drop=True)

    # ----------------------------------------------------------- preprocessing
    def compute_compartments(self, population=HUBEI_POPULATION, incubation_days=5):
        """Compute daily S, E, I and R series from the loaded cumulative data.

        * I (active infectious) = cumulative confirmed - deaths - recovered
        * R (removed)           = cumulative deaths + recovered
        * E (exposed)           = new confirmed cases ``incubation_days`` days later
                                  (cases confirmed later were exposed earlier)
        * S                     = population - E - I - R (never negative)
        """
        if self.raw_data is None:
            raise RuntimeError("No data loaded; call load_raw_data() first")
        if population <= 0:
            raise ValueError("population must be positive")

        confirmed = self.raw_data["cumulative_confirmed"].to_numpy(dtype=float)
        deaths = self.raw_data["cumulative_deaths"].to_numpy(dtype=float)
        recovered = self.raw_data["cumulative_recovered"].to_numpy(dtype=float)
        n = confirmed.size

        removed = deaths + recovered
        active = np.maximum(confirmed - removed, 0.0)
        new_confirmed = np.maximum(np.diff(confirmed, prepend=confirmed[0]), 0.0)
        lead_index = np.minimum(np.arange(n) + int(incubation_days), n - 1)
        exposed = np.minimum(new_confirmed[lead_index], population)
        susceptible = np.maximum(population - exposed - active - removed, 0.0)

        self.population = float(population)
        self.compartments = {
            "time": np.arange(n, dtype=float),
            "S": susceptible,
            "E": exposed,
            "I": active,
            "R": removed,
            "new_confirmed": new_confirmed,
        }
        logger.info("Computed daily compartments for %d days", n)
        return self.compartments

    def save_compartment_files(self, output_dir):
        """Write s.txt, i.txt, r.txt and e.txt into ``output_dir``. Returns the paths."""
        if self.compartments is None:
            raise RuntimeError("Compartments not computed; call compute_compartments() first")
        output_dir = Path(output_dir)
        paths = {}
        for key, filename in (("S", "s.txt"), ("I", "i.txt"), ("R", "r.txt"), ("E", "e.txt")):
            paths[key] = save_series_txt(output_dir / filename, self.compartments[key], fmt="%.4f")
        return paths


def generate_synthetic_data(path, n_days=77, seed=2020):
    """Create a synthetic 77-day, 10-column Hubei-like CSV for use when the Excel file is absent.

    The table uses deliberately varied column names so the matching logic is exercised.
    """
    rng = np.random.default_rng(seed)
    t = np.arange(n_days, dtype=float)
    confirmed = 68000.0 / (1.0 + np.exp(-(t - 25.0) / 6.0))
    confirmed = confirmed * (1.0 + rng.normal(0.0, 0.005, n_days))
    confirmed = np.maximum.accumulate(np.round(confirmed))
    deaths = np.maximum.accumulate(np.round(confirmed * 0.04 * np.clip(t / 40.0, 0.0, 1.0)))
    recovered = np.maximum.accumulate(
        np.round(confirmed * 0.85 * np.clip((t - 15.0) / 45.0, 0.0, 1.0)))
    new_confirmed = np.diff(confirmed, prepend=0.0)
    daily_deaths = np.diff(deaths, prepend=0.0)
    daily_recovered = np.diff(recovered, prepend=0.0)
    table = pd.DataFrame({
        "Date": pd.date_range("2020-01-10", periods=n_days).strftime("%Y-%m-%d"),
        "Cumulative Confirmed": confirmed,
        "Cumulative_Deaths": deaths,
        "cumulative recovered": recovered,
        "新增确诊": new_confirmed,
        "Daily Deaths": daily_deaths,
        "Daily Recovered": daily_recovered,
        "Active_Cases": confirmed - deaths - recovered,
        "province": "Hubei",
        "Remarks": "synthetic stand-in data",
    })
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    table.to_csv(path, index=False, encoding="utf-8-sig")
    logger.info("Generated synthetic dataset at %s", path)
    return path
