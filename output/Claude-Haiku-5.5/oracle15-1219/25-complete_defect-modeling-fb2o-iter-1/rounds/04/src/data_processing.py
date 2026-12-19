"""Loading, cleaning and standardisation of Hubei COVID-19 data.

The Excel file is read with pandas. Key fields are located by keyword matching
on the column headers (English or Chinese), so that the standard columns
``date``, ``cumulative_confirmed``, ``cumulative_deaths`` and
``cumulative_recovered`` are available to the rest of the program.
"""

import os

import numpy as np
import pandas as pd

DATE_COLUMN = "date"
CONFIRMED_COLUMN = "cumulative_confirmed"
DEATHS_COLUMN = "cumulative_deaths"
RECOVERED_COLUMN = "cumulative_recovered"
NUMERIC_COLUMNS = (CONFIRMED_COLUMN, DEATHS_COLUMN, RECOVERED_COLUMN)
REQUIRED_COLUMNS = (DATE_COLUMN,) + NUMERIC_COLUMNS
EXPECTED_SHAPE = (77, 10)

# standard field -> (keywords that must appear, keywords that must not appear)
COLUMN_RULES = {
    DATE_COLUMN: (("date", "日期", "time"), ()),
    CONFIRMED_COLUMN: (("confirm", "确诊"), ("new", "daily", "新增", "每日", "疑似", "suspect")),
    DEATHS_COLUMN: (("death", "died", "decease", "死亡"), ("new", "daily", "新增", "每日")),
    RECOVERED_COLUMN: (("recover", "discharg", "cure", "出院", "治愈"),
                       ("new", "daily", "新增", "每日", "current", "现有", "active")),
}
CUMULATIVE_HINTS = ("cumul", "累计", "累积", "total")


def find_column(columns, include, exclude):
    """Return the best column whose name matches ``include`` and not ``exclude``.

    Columns that also contain a cumulative hint are preferred. Returns None if
    no column matches.
    """
    matches = []
    for column in columns:
        label = str(column).lower()
        if any(word in label for word in include) and not any(word in label for word in exclude):
            matches.append(column)
    if not matches:
        return None
    preferred = [c for c in matches if any(h in str(c).lower() for h in CUMULATIVE_HINTS)]
    return (preferred or matches)[0]


class DataProcessor:
    """Load, clean and convert Hubei COVID-19 data into S, E, I, R series."""

    def __init__(self, population=58_500_000, incubation_days=7):
        if population <= 0:
            raise ValueError("population must be positive")
        if incubation_days < 1:
            raise ValueError("incubation_days must be at least 1")
        self.population = float(population)
        self.incubation_days = int(incubation_days)
        self.raw_data = None
        self.raw_shape = None
        self.daily_states = None
        self.column_mapping = {}
        self.last_error = None
        self.cleaning_notes = []

    def load_raw_data(self, path):
        """Load the Excel file and standardise its key fields.

        Returns:
            True on success. False (with ``raw_data`` left as None and the
            reason in ``last_error``) if the file cannot be loaded.
        """
        self.raw_data = None
        self.daily_states = None
        self.last_error = None
        self.cleaning_notes = []
        self.column_mapping = {}
        if not path or not os.path.isfile(path):
            self.last_error = f"data file not found: {path}"
            return False
        try:
            frame = pd.read_excel(path, engine="openpyxl")
        except Exception as exc:  # any read failure means the file cannot be loaded
            self.last_error = f"cannot read {path}: {exc}"
            return False
        if frame.empty:
            self.last_error = f"data file {path} contains no rows"
            return False

        self.raw_shape = frame.shape
        if frame.shape != EXPECTED_SHAPE:
            self.cleaning_notes.append(
                f"unexpected table shape {frame.shape}, expected {EXPECTED_SHAPE}")

        mapping = {}
        for key, (include, exclude) in COLUMN_RULES.items():
            column = find_column(frame.columns, include, exclude)
            if column is None:
                self.last_error = (f"required field '{key}' not found in columns "
                                   f"{list(frame.columns)}")
                return False
            mapping[key] = column
        self.column_mapping = mapping

        table = frame.copy()
        for key, column in mapping.items():
            table[key] = frame[column].to_numpy()
        try:
            table = self._clean(table)
        except (ValueError, TypeError) as exc:
            self.last_error = f"cannot clean data: {exc}"
            return False
        if table.empty:
            self.last_error = "no valid rows remain after cleaning"
            return False
        self.raw_data = table
        return True

    def _clean(self, table):
        """Clean dates and numeric fields, recording every correction made."""
        table = table.reset_index(drop=True)
        table[DATE_COLUMN] = pd.to_datetime(table[DATE_COLUMN], errors="coerce")
        bad_dates = int(table[DATE_COLUMN].isna().sum())
        if bad_dates:
            self.cleaning_notes.append(f"dropped {bad_dates} rows with invalid dates")
            table = table[table[DATE_COLUMN].notna()]
        table = table.sort_values(DATE_COLUMN).drop_duplicates(subset=DATE_COLUMN, keep="last")
        table = table.reset_index(drop=True)

        for column in NUMERIC_COLUMNS:
            values = pd.to_numeric(table[column], errors="coerce")
            missing = int(values.isna().sum())
            if missing:
                self.cleaning_notes.append(f"{column}: interpolated {missing} missing values")
            values = values.interpolate(limit_direction="both").fillna(0.0)
            negatives = int((values < 0).sum())
            if negatives:
                self.cleaning_notes.append(f"{column}: clipped {negatives} negative values")
                values = values.clip(lower=0.0)
            if (np.diff(values.to_numpy(float)) < 0).any():
                self.cleaning_notes.append(f"{column}: enforced non-decreasing cumulative values")
                values = values.cummax()
            table[column] = values.to_numpy(float)
        return table

    def check_integrity(self):
        """Return a list of integrity problems in the loaded data (empty if none)."""
        if self.raw_data is None:
            return ["no data loaded"]
        issues = []
        for column in REQUIRED_COLUMNS:
            if column not in self.raw_data.columns:
                issues.append(f"missing column {column}")
        if len(self.raw_data) < 2:
            issues.append("fewer than two valid rows")
        for column in NUMERIC_COLUMNS:
            if column in self.raw_data.columns:
                values = self.raw_data[column].to_numpy(float)
                if np.any(values < 0):
                    issues.append(f"{column} contains negative values")
                if np.any(np.diff(values) < 0):
                    issues.append(f"{column} is not non-decreasing")
        return issues

    def compute_daily_states(self):
        """Compute daily S, E, I, R counts from the cumulative data.

        Definitions (per day t, N = population):
            I(t) = cumulative_confirmed - cumulative_deaths - cumulative_recovered
            R(t) = cumulative_deaths + cumulative_recovered
            E(t) = cumulative_confirmed(t + incubation_days) - cumulative_confirmed(t)
            S(t) = N - cumulative_confirmed(t) - E(t)

        Returns:
            pandas.DataFrame with columns day, date, S, E, I, R.
        """
        if self.raw_data is None:
            raise RuntimeError("no data loaded; call load_raw_data() first")
        df = self.raw_data
        n = len(df)
        if n < 2:
            raise ValueError("at least two rows are required to compute daily states")
        confirmed = df[CONFIRMED_COLUMN].to_numpy(float)
        deaths = df[DEATHS_COLUMN].to_numpy(float)
        recovered = df[RECOVERED_COLUMN].to_numpy(float)

        future = np.minimum(np.arange(n) + self.incubation_days, n - 1)
        exposed = np.clip(confirmed[future] - confirmed, 0.0, None)
        infected = np.clip(confirmed - deaths - recovered, 0.0, None)
        removed = deaths + recovered
        susceptible = np.clip(self.population - confirmed - exposed, 0.0, None)

        self.daily_states = pd.DataFrame({
            "day": np.arange(n),
            "date": df[DATE_COLUMN].to_numpy(),
            "S": susceptible,
            "E": exposed,
            "I": infected,
            "R": removed,
        })
        return self.daily_states

    def get_compartments(self):
        """Return the daily compartments as a dict of numpy arrays (S, E, I, R)."""
        if self.daily_states is None:
            raise RuntimeError("daily states not computed; call compute_daily_states()")
        return {key: self.daily_states[key].to_numpy(float) for key in ("S", "E", "I", "R")}

    def save_processed(self, output_dir):
        """Write s.txt, i.txt, r.txt and e.txt (one value per line) to ``output_dir``.

        Returns:
            dict mapping compartment name to the written file path.
        """
        if self.daily_states is None:
            raise RuntimeError("daily states not computed; call compute_daily_states()")
        os.makedirs(output_dir, exist_ok=True)
        paths = {}
        for key, filename in (("S", "s.txt"), ("I", "i.txt"), ("R", "r.txt"), ("E", "e.txt")):
            path = os.path.join(output_dir, filename)
            np.savetxt(path, self.daily_states[key].to_numpy(float), fmt="%.4f")
            paths[key] = path
        return paths
