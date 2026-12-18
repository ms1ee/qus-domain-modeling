"""Loading, cleaning and daily-compartment computation for Hubei COVID-19 data."""

import logging
import os

import numpy as np
import pandas as pd

from models._checks import check_positive
from validation import check_raw_table, clean_cumulative_series

LOGGER = logging.getLogger(__name__)

# field -> (keywords that must appear in the column name, keywords that must not)
FIELD_RULES = {
    "date": (("date", "日期", "time"), ()),
    "cumulative_confirmed": (("confirm", "确诊"), ("新增", "new", "daily", "疑似", "suspect")),
    "cumulative_deaths": (("death", "died", "死亡"), ("新增", "new", "daily")),
    "cumulative_recovered": (
        ("recover", "discharg", "cure", "出院", "治愈"),
        ("新增", "new", "daily"),
    ),
}


def _find_column(columns, keywords, excludes):
    """Return the first column whose lower-cased name matches the keyword rules."""
    for column in columns:
        name = str(column).lower()
        if any(key in name for key in keywords) and not any(ex in name for ex in excludes):
            return column
    return None


class DataProcessor:
    """Loads the Excel data set and derives daily S, E, I, R series."""

    def __init__(self):
        self.raw_data = None
        self.compartments = None
        self.column_map = {}

    def load_raw_data(self, path):
        """Load the Excel file. Returns False (raw_data stays None) if it cannot be loaded."""
        self.raw_data = None
        self.column_map = {}
        try:
            if not os.path.isfile(path):
                raise FileNotFoundError(f"file not found: {path}")
            raw = pd.read_excel(path, engine="openpyxl")
        except Exception as exc:  # any I/O or parsing problem is reported, not raised
            LOGGER.error("cannot load raw data from %s: %s", path, exc)
            return False
        try:
            table = self._standardize(raw)
        except ValueError as exc:
            LOGGER.error("raw data from %s has an unsupported layout: %s", path, exc)
            return False
        for issue in check_raw_table(table):
            LOGGER.warning("data integrity: %s", issue)
        self.raw_data = table
        return True

    def _standardize(self, raw):
        """Map the source columns to the standard fields and convert types."""
        if raw is None or raw.empty:
            raise ValueError("raw table is empty")
        columns = list(raw.columns)
        mapping = {}
        for field, (keywords, excludes) in FIELD_RULES.items():
            column = _find_column(columns, keywords, excludes)
            if column is None and field == "date":
                column = columns[0]
            if column is None:
                raise ValueError(f"required field '{field}' not found among {columns}")
            mapping[field] = column
        self.column_map = mapping

        table = pd.DataFrame({
            "date": pd.to_datetime(raw[mapping["date"]], errors="coerce"),
            "cumulative_confirmed": pd.to_numeric(
                raw[mapping["cumulative_confirmed"]], errors="coerce"),
            "cumulative_deaths": pd.to_numeric(
                raw[mapping["cumulative_deaths"]], errors="coerce"),
            "cumulative_recovered": pd.to_numeric(
                raw[mapping["cumulative_recovered"]], errors="coerce"),
        })
        table = table.dropna(subset=["date"]).sort_values("date").reset_index(drop=True)
        if len(table) < 2:
            raise ValueError("at least two dated rows are required")
        return table

    def compute_daily_compartments(self, population, latent_days=5):
        """Compute daily S, E, I, R values.

        I = cumulative confirmed - deaths - recovered (active cases)
        R = deaths + recovered
        E = new confirmed cases within the next ``latent_days`` days (exposed proxy)
        S = population - cumulative confirmed - E
        Returns a DataFrame with columns date, S, E, I, R.
        """
        if self.raw_data is None:
            raise ValueError("no raw data loaded; call load_raw_data first")
        population = check_positive("population", population)
        latent = int(latent_days)
        if latent < 0:
            raise ValueError("latent_days must be non-negative")

        table = self.raw_data
        confirmed = clean_cumulative_series(table["cumulative_confirmed"]).to_numpy()
        deaths = clean_cumulative_series(table["cumulative_deaths"]).to_numpy()
        recovered = clean_cumulative_series(table["cumulative_recovered"]).to_numpy()

        n = len(table)
        ahead = np.minimum(np.arange(n) + latent, n - 1)
        exposed = np.clip(confirmed[ahead] - confirmed, 0.0, None)
        infectious = np.clip(confirmed - deaths - recovered, 0.0, None)
        removed = deaths + recovered
        susceptible = np.clip(population - confirmed - exposed, 0.0, None)

        self.compartments = pd.DataFrame({
            "date": table["date"].to_numpy(),
            "S": susceptible,
            "E": exposed,
            "I": infectious,
            "R": removed,
        })
        return self.compartments.copy()

    def save_daily_series(self, output_dir):
        """Write s.txt, i.txt, r.txt and e.txt (tab-separated date and value).

        Returns a dict mapping compartment name to the written file path.
        """
        if self.compartments is None:
            raise ValueError("no compartments computed; call compute_daily_compartments first")
        os.makedirs(output_dir, exist_ok=True)
        dates = pd.to_datetime(self.compartments["date"]).dt.strftime("%Y-%m-%d")
        paths = {}
        for key, filename in (("S", "s.txt"), ("I", "i.txt"), ("R", "r.txt"), ("E", "e.txt")):
            path = os.path.join(output_dir, filename)
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(f"date\t{key}\n")
                for day, value in zip(dates, self.compartments[key]):
                    handle.write(f"{day}\t{float(value):.6f}\n")
            paths[key] = path
        return paths
