"""Load, validate and preprocess Hubei Province COVID-19 cumulative case data."""

from pathlib import Path

import numpy as np
import pandas as pd

from validation import check_positive, check_positive_int

KEY_FIELDS = ("date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
NUMERIC_FIELDS = ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
COLUMN_KEYWORDS = {
    "date": ("date", "日期", "time"),
    "cumulative_confirmed": ("confirm", "确诊"),
    "cumulative_deaths": ("death", "died", "死亡"),
    "cumulative_recovered": ("recover", "cure", "discharg", "出院", "治愈"),
}
EXPECTED_ROWS = 77
PROCESSED_FILES = {"S": "s.txt", "I": "i.txt", "R": "r.txt", "E": "e.txt"}


class DataProcessor:
    """Reads the raw Excel table and derives daily S, E, I, R series."""

    def __init__(self):
        self.raw_data = None
        self.source_path = None
        self.column_mapping = {}
        self.issues = []

    def load_raw_data(self, path):
        """Load the Excel file and keep the four key fields.

        Returns True on success. On failure returns False and leaves raw_data as None.
        """
        self.raw_data = None
        self.column_mapping = {}
        self.issues = []
        self.source_path = Path(path)
        try:
            frame = pd.read_excel(self.source_path, engine="openpyxl")
        except Exception as exc:  # any read failure means the file cannot be loaded
            self.issues.append(f"cannot read '{self.source_path}': {exc}")
            return False
        if frame.empty:
            self.issues.append("the Excel sheet is empty")
            return False
        mapping = self._map_columns(frame)
        if "date" not in mapping:
            mapping["date"] = frame.columns[0]
            self.issues.append("no date column recognised; first column used as date")
        missing = [key for key in KEY_FIELDS if key not in mapping]
        if missing:
            self.issues.append(f"missing key fields: {', '.join(missing)}")
            return False
        if frame.shape[0] != EXPECTED_ROWS:
            self.issues.append(f"expected {EXPECTED_ROWS} rows, found {frame.shape[0]}")
        table = frame[[mapping[key] for key in KEY_FIELDS]].copy()
        table.columns = list(KEY_FIELDS)
        self.raw_data = self._clean(table)
        self.column_mapping = mapping
        return True

    @staticmethod
    def _map_columns(frame):
        """Map key fields to the first matching column names (keyword search)."""
        mapping = {}
        used = set()
        for key in KEY_FIELDS:
            for column in frame.columns:
                if column in used:
                    continue
                name = str(column).lower()
                if any(keyword.lower() in name for keyword in COLUMN_KEYWORDS[key]):
                    mapping[key] = column
                    used.add(column)
                    break
        return mapping

    def _clean(self, table):
        """Handle abnormal data: unreadable dates, NaN, negatives and non-monotonic totals."""
        cleaned = table.copy()
        cleaned["date"] = pd.to_datetime(cleaned["date"], errors="coerce")
        bad_dates = int(cleaned["date"].isna().sum())
        if bad_dates:
            self.issues.append(f"{bad_dates} rows with unreadable dates were dropped")
        cleaned = cleaned.dropna(subset=["date"]).sort_values("date").reset_index(drop=True)
        for column in NUMERIC_FIELDS:
            values = pd.to_numeric(cleaned[column], errors="coerce")
            missing = int(values.isna().sum())
            if missing:
                self.issues.append(f"{column}: {missing} missing values interpolated")
            values = values.interpolate(limit_direction="both").fillna(0.0)
            negatives = int((values < 0).sum())
            if negatives:
                self.issues.append(f"{column}: {negatives} negative values clipped to zero")
                values = values.clip(lower=0.0)
            cumulative = values.cummax()
            if (cumulative != values).any():
                self.issues.append(f"{column}: non-monotonic cumulative values corrected")
            cleaned[column] = cumulative.astype(float)
        return cleaned

    def validate_raw_data(self):
        """Run integrity checks on the loaded table and return a list of issue strings."""
        issues = list(self.issues)
        if self.raw_data is None:
            issues.append("no data loaded")
            return issues
        table = self.raw_data
        if len(table) != EXPECTED_ROWS:
            issues.append(f"row count {len(table)} differs from expected {EXPECTED_ROWS}")
        if table["date"].duplicated().any():
            issues.append("duplicate dates found")
        gaps = table["date"].diff().dt.days.dropna()
        irregular = int((gaps != 1).sum())
        if irregular:
            issues.append(f"{irregular} irregular date gaps")
        inconsistent = int((table["cumulative_confirmed"] < table["cumulative_deaths"]
                            + table["cumulative_recovered"]).sum())
        if inconsistent:
            issues.append(f"{inconsistent} days where deaths + recovered exceed confirmed")
        return issues

    def compute_compartments(self, population, latent_days=5):
        """Derive daily S, E, I, R series.

        S = N - C,  I = C - D - Rc,  R = D + Rc (C: confirmed, D: deaths, Rc: recovered).
        E(t) is approximated as the number of cases confirmed in the following
        latent_days days (cases still in their incubation period at day t).
        """
        if self.raw_data is None:
            raise ValueError("no data loaded")
        population = check_positive("population", population)
        latent_days = check_positive_int("latent_days", latent_days)
        confirmed = self.raw_data["cumulative_confirmed"].to_numpy(dtype=float)
        deaths = self.raw_data["cumulative_deaths"].to_numpy(dtype=float)
        recovered = self.raw_data["cumulative_recovered"].to_numpy(dtype=float)
        n_days = confirmed.size

        removed = deaths + recovered
        infected = np.clip(confirmed - removed, 0.0, None)
        susceptible = np.clip(population - confirmed, 0.0, None)

        new_cases = np.clip(np.diff(confirmed, prepend=confirmed[0]), 0.0, None)
        padded = np.concatenate([new_cases, np.zeros(latent_days + 1)])
        cumsum = np.concatenate([[0.0], np.cumsum(padded)])
        t = np.arange(n_days)
        exposed = np.clip(cumsum[t + latent_days + 1] - cumsum[t + 1], 0.0, None)

        return {
            "dates": self.raw_data["date"].to_numpy(),
            "S": susceptible,
            "E": exposed,
            "I": infected,
            "R": removed,
            "population": population,
        }

    def save_processed_data(self, compartments, out_dir):
        """Write s.txt, i.txt, r.txt and e.txt; returns a dict of written paths."""
        out = Path(out_dir)
        out.mkdir(parents=True, exist_ok=True)
        written = {}
        for key, filename in PROCESSED_FILES.items():
            values = np.asarray(compartments[key], dtype=float)
            path = out / filename
            np.savetxt(path, values, fmt="%.6f",
                       header=f"Daily {key} values, Hubei Province ({values.size} days)")
            written[key] = path
        return written
