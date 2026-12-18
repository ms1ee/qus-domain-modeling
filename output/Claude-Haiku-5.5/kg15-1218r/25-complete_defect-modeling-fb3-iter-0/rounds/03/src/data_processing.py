"""Loading, cleaning, preprocessing and export of Hubei COVID-19 data.

The Excel file is expected to contain a date column and cumulative counts of
confirmed cases, deaths and discharges. Column names are detected by keyword
(English or Chinese), so the file can use either language.

Daily compartments (population N):
    I (infectious)  = cumulative confirmed - deaths - recovered (active cases)
    R (removed)     = deaths + recovered
    E (exposed)     = cases confirmed within the incubation window ahead
                      (cumulative confirmed at t + L minus at t)
    S (susceptible) = N - cumulative confirmed - E
"""

import logging
import os

import numpy as np
import pandas as pd

from models.numerics import check_positive

LOGGER = logging.getLogger(__name__)

KEY_FIELDS = ("date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")

_FIELD_KEYWORDS = {
    "date": ("date", "日期"),
    "cumulative_confirmed": ("confirm", "确诊"),
    "cumulative_deaths": ("death", "died", "死亡"),
    "cumulative_recovered": ("recover", "discharg", "cure", "出院", "治愈"),
}
_EXCLUDED_TERMS = ("new", "新增", "daily", "每日", "current", "现有", "active", "现存")


def detect_columns(columns):
    """Map key fields to the first matching column names.

    Columns describing daily ("new"/"daily") or current counts are skipped
    for the cumulative fields.
    """
    mapping = {}
    for field_name, keywords in _FIELD_KEYWORDS.items():
        for column in columns:
            name = str(column).strip().lower()
            if not any(keyword in name for keyword in keywords):
                continue
            if field_name != "date" and any(term in name for term in _EXCLUDED_TERMS):
                continue
            mapping[field_name] = column
            break
    return mapping


def _clean_numeric(series, field_name):
    """Convert to non-negative, non-decreasing integers (abnormal data handling)."""
    values = pd.to_numeric(series, errors="coerce").astype(float).reset_index(drop=True)
    bad = int(values.isna().sum())
    if bad:
        LOGGER.warning("%s: %d non-numeric values replaced by interpolation", field_name, bad)
    values = values.interpolate(limit_direction="both")
    if values.isna().any():
        raise ValueError(f"{field_name} has no usable numeric values")
    negative = int((values < 0).sum())
    if negative:
        LOGGER.warning("%s: %d negative values clipped to 0", field_name, negative)
        values = values.clip(lower=0.0)
    if not values.is_monotonic_increasing:
        LOGGER.warning("%s is not monotonic; applying running maximum", field_name)
        values = values.cummax()
    return values.round().astype("int64")


class DataProcessor:
    """Loads the raw epidemic table and derives daily compartments."""

    def __init__(self):
        self.raw_data = None
        self.daily_data = None

    def load_raw_data(self, path):
        """Load the Excel file and extract the key fields.

        Returns False (and leaves ``raw_data`` as None) if the file cannot be
        loaded or the required columns cannot be found.
        """
        self.raw_data = None
        if not path or not os.path.isfile(path):
            LOGGER.error("Raw data file not found: %s", path)
            return False
        try:
            frame = pd.read_excel(path, engine="openpyxl")
        except Exception as exc:  # pylint: disable=broad-except
            LOGGER.error("Cannot read Excel file %s: %s", path, exc)
            return False
        if frame.empty:
            LOGGER.error("Excel file %s contains no rows", path)
            return False
        mapping = detect_columns(frame.columns)
        missing = [name for name in KEY_FIELDS if name not in mapping]
        if missing:
            LOGGER.error("Required columns not found in %s: %s", path, missing)
            return False
        frame = frame.reset_index(drop=True)
        dates = pd.to_datetime(frame[mapping["date"]], errors="coerce")
        keep = dates.notna()
        if not keep.all():
            LOGGER.warning("Dropping %d rows with invalid dates", int((~keep).sum()))
        if not keep.any():
            LOGGER.error("No valid dates found in %s", path)
            return False
        table = pd.DataFrame({
            "date": dates[keep].dt.normalize().reset_index(drop=True)})
        try:
            for field_name in KEY_FIELDS[1:]:
                table[field_name] = _clean_numeric(
                    frame.loc[keep, mapping[field_name]], field_name)
        except ValueError as exc:
            LOGGER.error("Cannot clean data from %s: %s", path, exc)
            return False
        table = (table.sort_values("date")
                 .drop_duplicates("date", keep="last")
                 .reset_index(drop=True))
        self.raw_data = table
        return True

    def compute_daily_compartments(self, population, incubation_days=5):
        """Compute daily S, E, I and R values and store them in ``daily_data``.

        Returns a DataFrame with columns date, susceptible, exposed,
        infectious and recovered (recovered = deaths + discharges).
        """
        if self.raw_data is None:
            raise RuntimeError("raw data has not been loaded")
        population = check_positive("population", population)
        lead = int(check_positive("incubation_days", incubation_days))
        confirmed = self.raw_data["cumulative_confirmed"].to_numpy(dtype=float)
        deaths = self.raw_data["cumulative_deaths"].to_numpy(dtype=float)
        recovered = self.raw_data["cumulative_recovered"].to_numpy(dtype=float)
        if np.any(confirmed > population):
            raise ValueError("cumulative confirmed cases exceed the population")
        n_days = len(confirmed)
        future = np.minimum(np.arange(n_days) + lead, n_days - 1)
        exposed = np.clip(confirmed[future] - confirmed, 0.0, None)
        infectious = np.clip(confirmed - deaths - recovered, 0.0, None)
        removed = deaths + recovered
        susceptible = np.clip(population - confirmed - exposed, 0.0, None)
        self.daily_data = pd.DataFrame({
            "date": self.raw_data["date"],
            "susceptible": susceptible,
            "exposed": exposed,
            "infectious": infectious,
            "recovered": removed,
        })
        return self.daily_data


def save_compartment_files(daily, directory):
    """Write s.txt, i.txt, r.txt and e.txt (one value per line)."""
    os.makedirs(directory, exist_ok=True)
    mapping = {
        "s.txt": "susceptible",
        "i.txt": "infectious",
        "r.txt": "recovered",
        "e.txt": "exposed",
    }
    paths = []
    for filename, column in mapping.items():
        path = os.path.join(directory, filename)
        np.savetxt(path, daily[column].to_numpy(dtype=float), fmt="%.4f")
        paths.append(path)
    return paths
