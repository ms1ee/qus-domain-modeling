"""Loading, cleaning and preprocessing of the Hubei COVID-19 data set.

Compartment definitions used for the daily data (population N):
    R(t) = cumulative deaths + cumulative recovered (removed)
    active(t) = cumulative confirmed - R(t)
    E(t) = min(new confirmed cases in the last L days, active(t))  (exposed proxy)
    I(t) = active(t) - E(t)                                        (infectious)
    S(t) = N - cumulative confirmed(t)                              (susceptible)
so that S + E + I + R = N.
"""

import os

import numpy as np
import pandas as pd

from validation import (
    check_dataframe_integrity,
    check_monotonic,
    check_number,
    clean_non_negative,
)

KEYWORDS = {
    "date": ("date", "日期", "时间"),
    "cumulative_confirmed": ("confirm", "确诊"),
    "cumulative_deaths": ("death", "dead", "死亡"),
    "cumulative_recovered": ("recover", "discharg", "cure", "出院", "治愈"),
}
CUMULATIVE_HINTS = ("cumulative", "cum", "total", "累计")
EXPECTED_ROWS = 77
EXPECTED_COLUMNS = 10
NUMERIC_COLUMNS = ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")


class DataProcessor:
    """Load raw epidemic data and derive daily compartment values."""

    def __init__(self):
        self.raw_data = None
        self.daily_data = None
        self.source_path = None
        self.warnings = []

    def _map_columns(self, df):
        """Map the source column names onto the standard field names."""
        mapping = {}
        for key, words in KEYWORDS.items():
            candidates = [
                c for c in df.columns if any(w in str(c).lower() for w in words)
            ]
            if key != "date":
                cumulative = [
                    c for c in candidates
                    if any(h in str(c).lower() for h in CUMULATIVE_HINTS)
                ]
                if cumulative:
                    candidates = cumulative
            if candidates:
                mapping[key] = candidates[0]
        return mapping

    def load_raw_data(self, path):
        """Load the Excel file and extract the key fields.

        Returns True on success. On failure raw_data is None and False is returned.
        """
        self.raw_data = None
        self.warnings = []
        self.source_path = path
        if not path or not os.path.isfile(path):
            self.warnings.append(f"data file not found: {path}")
            return False
        try:
            if str(path).lower().endswith((".xlsx", ".xlsm")):
                df = pd.read_excel(path, engine="openpyxl")
            else:
                df = pd.read_excel(path)
        except Exception as exc:  # pragma: no cover - depends on file content
            self.warnings.append(f"cannot read {path}: {exc}")
            return False

        self.warnings.extend(
            check_dataframe_integrity(df, [], EXPECTED_ROWS, EXPECTED_COLUMNS)
        )
        mapping = self._map_columns(df)
        missing = [key for key in KEYWORDS if key not in mapping]
        if missing:
            self.warnings.append(f"required fields not found in data: {missing}")
            return False

        table = pd.DataFrame(
            {
                "date": pd.to_datetime(df[mapping["date"]], errors="coerce"),
                "cumulative_confirmed": pd.to_numeric(
                    df[mapping["cumulative_confirmed"]], errors="coerce"
                ),
                "cumulative_deaths": pd.to_numeric(
                    df[mapping["cumulative_deaths"]], errors="coerce"
                ),
                "cumulative_recovered": pd.to_numeric(
                    df[mapping["cumulative_recovered"]], errors="coerce"
                ),
            }
        )
        dropped = int(table["date"].isna().sum())
        if dropped:
            self.warnings.append(f"{dropped} row(s) without a valid date were dropped")
        table = table.dropna(subset=["date"]).sort_values("date").reset_index(drop=True)
        if table.empty:
            self.warnings.append("no usable rows after cleaning")
            return False

        for col in NUMERIC_COLUMNS:
            n_missing = int(table[col].isna().sum())
            if n_missing:
                self.warnings.append(f"{col}: {n_missing} missing value(s) interpolated")
            table[col] = table[col].interpolate(limit_direction="both").fillna(0.0)
            table[col], clip_warnings = clean_non_negative(col, table[col])
            self.warnings.extend(clip_warnings)
            self.warnings.extend(check_monotonic(col, table[col]))

        self.raw_data = table
        return True

    def compute_daily_compartments(self, population, latent_days=5):
        """Derive daily S, E, I, R values from the cumulative raw data.

        Returns a DataFrame with columns date, S, E, I, R.
        """
        if self.raw_data is None:
            raise ValueError("no raw data loaded; call load_raw_data first")
        population = check_number("population", population, 0.0, strict_minimum=True)
        latent = int(check_number("latent_days", latent_days, 1.0))
        df = self.raw_data
        n = len(df)
        cumulative_confirmed = df["cumulative_confirmed"].to_numpy(dtype=float)
        removed = (
            df["cumulative_deaths"].to_numpy(dtype=float)
            + df["cumulative_recovered"].to_numpy(dtype=float)
        )
        active = np.clip(cumulative_confirmed - removed, 0.0, None)
        shifted = np.zeros(n)
        if n > latent:
            shifted[latent:] = cumulative_confirmed[:-latent]
        window = np.clip(cumulative_confirmed - shifted, 0.0, None)
        exposed = np.minimum(window, active)
        infectious = active - exposed
        susceptible = np.clip(population - cumulative_confirmed, 0.0, None)
        if np.any(cumulative_confirmed > population):
            self.warnings.append("cumulative confirmed cases exceed the population")
        daily = pd.DataFrame(
            {
                "date": df["date"].values,
                "S": susceptible,
                "E": exposed,
                "I": infectious,
                "R": removed,
            }
        )
        self.daily_data = daily
        return daily

    def save_daily_files(self, output_dir):
        """Write s.txt, i.txt, r.txt and e.txt into ``output_dir``.

        Each file has a header line and one ``date<TAB>value`` line per day.
        Returns the list of written paths.
        """
        if self.daily_data is None:
            raise ValueError("daily compartments have not been computed")
        os.makedirs(output_dir, exist_ok=True)
        dates = self.daily_data["date"].dt.strftime("%Y-%m-%d")
        paths = []
        for column, filename in (("S", "s.txt"), ("I", "i.txt"), ("R", "r.txt"), ("E", "e.txt")):
            path = os.path.join(output_dir, filename)
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(f"# date\t{column}\n")
                for day, value in zip(dates, self.daily_data[column]):
                    handle.write(f"{day}\t{value:.4f}\n")
            paths.append(path)
        return paths
