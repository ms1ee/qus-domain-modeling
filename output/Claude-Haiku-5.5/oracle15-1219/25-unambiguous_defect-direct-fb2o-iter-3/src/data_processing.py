"""Loading, cleaning and transforming the Hubei COVID-19 data set."""

import logging
import os
import re

import numpy as np
import pandas as pd

from file_utils import ensure_dir, write_lines

logger = logging.getLogger(__name__)

HUBEI_POPULATION = 58_500_000
INCUBATION_DAYS = 5
STANDARD_FIELDS = (
    "date",
    "cumulative_confirmed",
    "cumulative_deaths",
    "cumulative_recovered",
)
FIELD_ALIASES = {
    "date": ["date", "day", "time", "日期", "报告日期"],
    "cumulative_confirmed": [
        "cumulative_confirmed", "cumulative_confirmed_cases", "confirmed",
        "confirmed_cases", "total_confirmed", "cumconfirmed", "累计确诊",
        "累计确诊病例", "确诊", "确诊病例",
    ],
    "cumulative_deaths": [
        "cumulative_deaths", "deaths", "death", "total_deaths", "累计死亡",
        "死亡", "死亡病例",
    ],
    "cumulative_recovered": [
        "cumulative_recovered", "recovered", "discharged", "discharges",
        "cumulative_discharged", "total_recovered", "累计出院", "出院",
        "累计治愈", "治愈",
    ],
}
# Column names containing these words describe daily increments, not totals.
_EXCLUDED_WORDS = ("new", "daily", "increase", "increment", "today")


def _normalize_name(name):
    """Lower-case a column name and strip separators for comparison."""
    return re.sub(r"[\s_\-\.]+", "", str(name).strip().lower())


def match_columns(columns):
    """Map standard field names onto the table's column names.

    Exact (normalised) matches are preferred; substring matches are used as a
    fallback. Returns ``(mapping, log_lines)``.
    """
    normalized = {col: _normalize_name(col) for col in columns}
    mapping = {}
    log_lines = []
    for field in STANDARD_FIELDS:
        aliases = [_normalize_name(a) for a in FIELD_ALIASES[field]]
        used = set(mapping.values())
        chosen, how = None, ""
        for alias in aliases:
            for col, norm in normalized.items():
                if col not in used and norm == alias:
                    chosen, how = col, "exact"
                    break
            if chosen is not None:
                break
        if chosen is None:
            for alias in aliases:
                for col, norm in normalized.items():
                    if col in used or any(w in norm for w in _EXCLUDED_WORDS):
                        continue
                    if alias and alias in norm:
                        chosen, how = col, "substring"
                        break
                if chosen is not None:
                    break
        if chosen is not None:
            mapping[field] = chosen
            log_lines.append(f"matched '{field}' <- column '{chosen}' ({how})")
        else:
            log_lines.append(f"no column matched '{field}'")
    return mapping, log_lines


class DataProcessor:
    """Reads the epidemic Excel file and derives S, E, I, R series."""

    def __init__(self):
        self.raw_data = None
        self.source_path = None
        self.match_log = []
        self.compartments = None

    def load_raw_data(self, path):
        """Load and clean the Excel file.

        Returns True on success. On failure ``raw_data`` stays None and the
        function returns False.
        """
        self.raw_data = None
        self.match_log = []
        try:
            if not path or not os.path.isfile(path):
                raise FileNotFoundError(f"file not found: {path}")
            table = pd.read_excel(path, engine="openpyxl")
        except Exception as exc:  # pandas raises several exception types
            logger.error("Cannot load raw data from %s: %s", path, exc)
            return False
        if table.empty:
            logger.error("Raw data file %s contains no rows", path)
            return False
        mapping, log_lines = match_columns(table.columns)
        self.match_log = log_lines
        for line in log_lines:
            logger.info("field matching: %s", line)
        missing = [f for f in STANDARD_FIELDS if f not in mapping]
        if missing:
            logger.error("required fields not found: %s", missing)
            return False
        cleaned = self._clean_table(table, mapping)
        if cleaned is None or cleaned.empty:
            logger.error("cleaning produced no usable rows")
            return False
        self.raw_data = cleaned
        self.source_path = path
        logger.info("loaded %d rows from %s", len(cleaned), path)
        return True

    @staticmethod
    def _clean_table(table, mapping):
        """Select, type-convert and repair the key fields."""
        df = table[[mapping[f] for f in STANDARD_FIELDS]].copy()
        df.columns = list(STANDARD_FIELDS)
        df = df.dropna(how="all").reset_index(drop=True)
        df["date"] = pd.to_datetime(df["date"], errors="coerce")
        bad_dates = df["date"].isna()
        if bad_dates.any():
            logger.warning("dropping %d rows with invalid dates",
                           int(bad_dates.sum()))
            df = df.loc[~bad_dates]
        numeric = list(STANDARD_FIELDS[1:])
        for field in numeric:
            values = pd.to_numeric(df[field], errors="coerce").astype(float)
            n_invalid = int(values.isna().sum() + (values < 0).sum())
            if n_invalid:
                logger.warning("%d invalid/negative values in %s set to NaN",
                               n_invalid, field)
            df[field] = values.where(values >= 0)
        df = (df.sort_values("date", kind="mergesort")
                .drop_duplicates("date", keep="last")
                .reset_index(drop=True))
        df[numeric] = df[numeric].interpolate(limit_direction="both")
        if df[numeric].isna().any().any():
            logger.error("some key fields contain no valid values")
            return None
        for field in numeric:
            values = df[field].to_numpy(dtype=float)
            fixed = np.maximum.accumulate(values)
            n_fixed = int(np.sum(fixed != values))
            if n_fixed:
                logger.warning("%d non-monotonic points corrected in %s",
                               n_fixed, field)
                df[field] = fixed
        return df

    def build_compartments(self, population=HUBEI_POPULATION,
                           incubation_days=INCUBATION_DAYS):
        """Compute daily S, E, I, R values from the cumulative series.

        S = N - C, E = cases confirmed within the next ``incubation_days``
        days (estimated exposed), I = C - D - Rc, R = D + Rc.
        Returns a DataFrame with columns date, S, E, I, R, or None.
        """
        if self.raw_data is None:
            logger.error("no raw data loaded; cannot build compartments")
            return None
        if population <= 0 or incubation_days < 0:
            logger.error("invalid population or incubation period")
            return None
        df = self.raw_data
        confirmed = df["cumulative_confirmed"].to_numpy(dtype=float)
        deaths = df["cumulative_deaths"].to_numpy(dtype=float)
        recovered = df["cumulative_recovered"].to_numpy(dtype=float)
        n = len(confirmed)
        future_idx = np.minimum(np.arange(n) + int(incubation_days), n - 1)
        if confirmed.max() > population:
            logger.warning("cumulative cases exceed the population value")
        susceptible = np.clip(population - confirmed, 0.0, None)
        exposed = np.clip(confirmed[future_idx] - confirmed, 0.0, None)
        infected = np.clip(confirmed - deaths - recovered, 0.0, None)
        removed = deaths + recovered
        self.compartments = pd.DataFrame({
            "date": df["date"].to_numpy(),
            "S": susceptible,
            "E": exposed,
            "I": infected,
            "R": removed,
        })
        return self.compartments

    def save_processed_series(self, output_dir):
        """Write s.txt, i.txt, r.txt and e.txt. Returns a dict name->path."""
        if self.compartments is None and self.build_compartments() is None:
            return {}
        ensure_dir(output_dir)
        paths = {}
        comp = self.compartments
        for name, column in (("s", "S"), ("i", "I"), ("r", "R"), ("e", "E")):
            lines = [f"# date\t{column}"]
            for date, value in zip(comp["date"], comp[column]):
                stamp = pd.Timestamp(date).strftime("%Y-%m-%d")
                lines.append(f"{stamp}\t{float(value):.6f}")
            path = os.path.join(output_dir, f"{name}.txt")
            write_lines(path, lines)
            paths[name] = path
        return paths

    def save_raw_excel(self, path):
        """Store the cleaned raw table as an Excel file (openpyxl)."""
        if self.raw_data is None:
            logger.error("no raw data to save")
            return False
        try:
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            self.raw_data.to_excel(path, index=False, engine="openpyxl")
        except Exception as exc:
            logger.error("cannot save Excel backup %s: %s", path, exc)
            return False
        return True
