"""Loading, validation and preprocessing of Hubei COVID-19 data."""

import logging
import os

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

STANDARD_COLUMNS = ("date", "cumulative_confirmed", "cumulative_deaths",
                    "cumulative_recovered")
NUMERIC_COLUMNS = STANDARD_COLUMNS[1:]

# Keywords used to recognise source columns (English and Chinese headers).
COLUMN_KEYWORDS = {
    "date": ("date", "日期", "time"),
    "cumulative_confirmed": ("confirm", "确诊"),
    "cumulative_deaths": ("death", "死亡", "died"),
    "cumulative_recovered": ("recover", "discharg", "出院", "cure", "治愈"),
}
CUMULATIVE_HINTS = ("cumulative", "累计", "累积", "total")
NON_CUMULATIVE_HINTS = ("new", "新增", "daily", "每日", "suspect", "疑似")

OUTPUT_FILES = {"S": "s.txt", "E": "e.txt", "I": "i.txt", "R": "r.txt"}


class DataProcessor:
    """Loads raw Excel data, validates it and derives S, E, I, R series."""

    def __init__(self):
        self.raw_data = None
        self.source_path = None
        self.validation_issues = []

    def _issue(self, message):
        """Record a data quality issue and log it."""
        logger.warning(message)
        self.validation_issues.append(message)

    def load_raw_data(self, path):
        """Load the Excel file and standardise the key columns.

        Returns True on success. Returns False (with raw_data left as None)
        if the file cannot be read or required fields are missing.
        """
        self.raw_data = None
        self.source_path = None
        self.validation_issues = []
        try:
            raw = pd.read_excel(path, engine="openpyxl")
        except Exception as exc:  # missing, corrupt or unreadable file
            self._issue(f"cannot load file {path}: {exc}")
            return False
        if not isinstance(raw, pd.DataFrame) or raw.empty:
            self._issue("input file contains no rows")
            return False

        mapping = self._map_columns(raw)
        if mapping is None:
            return False
        table = pd.DataFrame({std: raw[src].to_numpy() for std, src in mapping.items()})
        table = self._clean(table)
        if table is None:
            return False

        self.raw_data = table
        self.source_path = str(path)
        self.check_integrity()
        return True

    def _map_columns(self, raw):
        """Map standard field names to source columns. Returns None if any is missing."""
        mapping = {}
        for std, keywords in COLUMN_KEYWORDS.items():
            source = self._find_column(raw, keywords, cumulative=(std != "date"))
            if source is None:
                self._issue(f"required field '{std}' not found in input columns")
                return None
            mapping[std] = source
        return mapping

    @staticmethod
    def _find_column(raw, keywords, cumulative):
        """Find the best matching column name for the given keywords."""
        matches = [c for c in raw.columns
                   if any(k in str(c).lower() for k in keywords)]
        if not matches:
            return None
        if not cumulative:
            return matches[0]
        cumulative_matches = [c for c in matches
                              if any(h in str(c).lower() for h in CUMULATIVE_HINTS)]
        if cumulative_matches:
            return cumulative_matches[0]
        plain = [c for c in matches
                 if not any(h in str(c).lower() for h in NON_CUMULATIVE_HINTS)]
        return (plain or matches)[0]

    def _clean(self, table):
        """Parse dates, coerce numbers, fill gaps and enforce monotone cumulative counts."""
        table = table.copy()
        table["date"] = pd.to_datetime(table["date"], errors="coerce")
        bad_dates = int(table["date"].isna().sum())
        if bad_dates:
            self._issue(f"dropped {bad_dates} row(s) with invalid dates")
        table = table.dropna(subset=["date"])

        for col in NUMERIC_COLUMNS:
            values = pd.to_numeric(table[col], errors="coerce")
            missing = int(values.isna().sum())
            if missing:
                self._issue(f"'{col}' has {missing} non-numeric/missing value(s); interpolated")
            table[col] = values.astype(float)

        table = (table.sort_values("date")
                 .drop_duplicates("date", keep="last")
                 .reset_index(drop=True))
        if len(table) < 2:
            self._issue("fewer than two valid rows after cleaning")
            return None

        for col in NUMERIC_COLUMNS:
            table[col] = table[col].interpolate(limit_direction="both")
            table[col] = table[col].fillna(0.0)
            negatives = int((table[col] < 0).sum())
            if negatives:
                self._issue(f"'{col}' has {negatives} negative value(s); clipped to 0")
                table[col] = table[col].clip(lower=0.0)
            # Cumulative counts cannot decrease.
            table[col] = table[col].cummax()
        return table

    def check_integrity(self):
        """Run integrity and consistency checks on the loaded data.

        Returns a list of issue strings (empty when the data is consistent).
        """
        issues = []
        if self.raw_data is None:
            return ["no data loaded"]
        df = self.raw_data
        for col in STANDARD_COLUMNS:
            if col not in df.columns:
                issues.append(f"missing column {col}")
        if df[list(STANDARD_COLUMNS)].isna().any().any():
            issues.append("missing values present")
        if not df["date"].is_monotonic_increasing:
            issues.append("dates are not sorted")
        for col in NUMERIC_COLUMNS:
            if (df[col].diff().dropna() < 0).any():
                issues.append(f"'{col}' is not monotone non-decreasing")
        removed = df["cumulative_deaths"] + df["cumulative_recovered"]
        inconsistent = int((removed > df["cumulative_confirmed"]).sum())
        if inconsistent:
            issues.append(f"{inconsistent} day(s) with deaths+recoveries > confirmed cases")
        for issue in issues:
            self._issue(issue)
        return issues

    def compute_daily_values(self, population):
        """Derive daily S, E, I, R series from the cumulative data.

        - R = cumulative deaths + cumulative recoveries (removed population)
        - I = cumulative confirmed - R (active infections)
        - E = daily new confirmed cases (incidence proxy for exposure)
        - S = N - cumulative confirmed
        Returns a DataFrame with columns date, S, E, I, R.
        """
        if self.raw_data is None:
            raise ValueError("no raw data loaded")
        n = float(population)
        if not np.isfinite(n) or n <= 0:
            raise ValueError("population must be a positive number")
        df = self.raw_data
        confirmed = df["cumulative_confirmed"].to_numpy(dtype=float)
        removed = (df["cumulative_deaths"] + df["cumulative_recovered"]).to_numpy(dtype=float)
        if (confirmed > n).any():
            self._issue("cumulative confirmed cases exceed the population")
        infected = np.clip(confirmed - removed, 0.0, None)
        exposed = np.clip(np.diff(confirmed, prepend=confirmed[0]), 0.0, None)
        susceptible = np.clip(n - confirmed, 0.0, None)
        return pd.DataFrame({
            "date": df["date"].to_numpy(),
            "S": susceptible,
            "E": exposed,
            "I": infected,
            "R": removed,
        })

    def save_processed(self, daily, output_dir):
        """Write s.txt, e.txt, i.txt and r.txt (tab-separated date and value).

        Returns a dict mapping compartment name to the written file path.
        """
        os.makedirs(output_dir, exist_ok=True)
        paths = {}
        for key, filename in OUTPUT_FILES.items():
            path = os.path.join(output_dir, filename)
            with open(path, "w", encoding="utf-8") as fh:
                fh.write("# date\tvalue\n")
                for date, value in zip(daily["date"], daily[key]):
                    fh.write(f"{pd.Timestamp(date):%Y-%m-%d}\t{float(value):.6f}\n")
            paths[key] = path
        return paths


def write_text_file(path, text):
    """Write ``text`` to ``path``, creating parent directories as needed."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    return path
