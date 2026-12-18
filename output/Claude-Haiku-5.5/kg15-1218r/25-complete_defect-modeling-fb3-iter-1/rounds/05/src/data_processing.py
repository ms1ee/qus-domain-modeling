"""Load, clean and convert the Hubei Province COVID-19 data.

The Excel file is read with pandas and the key fields are located by keyword
matching on column names (Chinese and English names are both recognised).
Cumulative series are cleaned (missing values interpolated, negatives clipped,
monotonicity enforced) and converted into daily S, E, I and R values.
"""

import logging
import os

import numpy as np
import pandas as pd

from validation import require_positive

logger = logging.getLogger(__name__)

EXPECTED_ROWS = 77
EXPECTED_COLUMNS = 10

# Words that mark a column as a daily (non-cumulative) quantity.
NON_CUMULATIVE = ("new", "newly", "新增", "daily", "当日", "current", "现有")

# field name -> (keywords that identify the column, keywords that exclude it)
FIELD_KEYWORDS = {
    "date": (("date", "日期"), ()),
    "cumulative_confirmed": (
        ("confirm", "确诊"),
        NON_CUMULATIVE + ("death", "死亡", "discharge", "出院", "recover", "治愈"),
    ),
    "cumulative_deaths": (("death", "死亡"), NON_CUMULATIVE),
    "cumulative_recovered": (("discharge", "recover", "出院", "治愈"), NON_CUMULATIVE),
}

NUMERIC_FIELDS = ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")


def _find_column(columns, keywords, excludes):
    """Return the first column whose lower-cased name matches the keywords."""
    for column in columns:
        text = str(column).lower()
        if any(word in text for word in excludes):
            continue
        if any(word in text for word in keywords):
            return column
    return None


class DataProcessor:
    """Loads the raw epidemic table and derives SEIR compartment series."""

    def __init__(self):
        self.raw_data = None
        self.processed = None
        self.source_path = None
        self.row_count = 0
        self.column_count = 0
        self.column_map = {}

    def load_raw_data(self, path):
        """Load the Excel file into ``self.raw_data``.

        Returns True on success. Returns False and leaves ``raw_data`` as None
        if the file is missing, unreadable or does not contain the key fields.
        """
        self.raw_data = None
        self.source_path = path
        if not os.path.isfile(path):
            logger.error("data file not found: %s", path)
            return False
        try:
            table = pd.read_excel(path, engine="openpyxl")
        except Exception as exc:  # pandas/openpyxl raise several exception types
            logger.error("could not read Excel file %s: %s", path, exc)
            return False
        self.row_count, self.column_count = table.shape
        if (self.row_count, self.column_count) != (EXPECTED_ROWS, EXPECTED_COLUMNS):
            logger.warning(
                "data shape is %d x %d; expected %d x %d",
                self.row_count, self.column_count, EXPECTED_ROWS, EXPECTED_COLUMNS,
            )
        try:
            self.raw_data = self._standardize(table)
        except ValueError as exc:
            logger.error("invalid data in %s: %s", path, exc)
            self.raw_data = None
            return False
        return True

    def _standardize(self, table):
        """Select key fields, clean them and return the standardised DataFrame."""
        if table is None or table.empty:
            raise ValueError("the Excel sheet is empty")

        mapping = {}
        for field, (keywords, excludes) in FIELD_KEYWORDS.items():
            column = _find_column(table.columns, keywords, excludes)
            if column is None:
                if field == "date":
                    column = table.columns[0]  # fall back to the first column
                    logger.warning("date column not recognised; using '%s'", column)
                else:
                    raise ValueError(f"required field '{field}' not found in columns")
            mapping[field] = column
        self.column_map = mapping

        frame = pd.DataFrame({
            "date": pd.to_datetime(table[mapping["date"]], errors="coerce"),
        })
        for field in NUMERIC_FIELDS:
            frame[field] = pd.to_numeric(table[mapping[field]], errors="coerce")

        bad_dates = int(frame["date"].isna().sum())
        if bad_dates:
            logger.warning("dropping %d rows with an invalid date", bad_dates)
        frame = frame.dropna(subset=["date"]).sort_values("date")
        frame = frame.drop_duplicates(subset="date").reset_index(drop=True)

        missing = int(frame[list(NUMERIC_FIELDS)].isna().sum().sum())
        if missing:
            logger.warning("interpolating %d missing numeric values", missing)
        frame[list(NUMERIC_FIELDS)] = frame[list(NUMERIC_FIELDS)].interpolate(
            limit_direction="both"
        ).fillna(0.0)

        negatives = int((frame[list(NUMERIC_FIELDS)] < 0).sum().sum())
        if negatives:
            logger.warning("clipping %d negative values to zero", negatives)
            frame[list(NUMERIC_FIELDS)] = frame[list(NUMERIC_FIELDS)].clip(lower=0.0)

        # Cumulative counts cannot decrease; enforce monotonicity.
        for field in NUMERIC_FIELDS:
            frame[field] = np.maximum.accumulate(frame[field].to_numpy(dtype=float))

        if len(frame) < 2:
            raise ValueError("at least two valid dated rows are required")
        return frame

    def compute_compartments(self, population):
        """Compute daily S, E, I and R series.

        * S = N - cumulative confirmed (never infected)
        * R = cumulative deaths + cumulative discharges (removed)
        * I = cumulative confirmed - R (active infections)
        * E = daily new confirmed cases (proxy for the exposed flow)

        Returns a DataFrame with columns date, day, S, E, I, R and stores it in
        ``self.processed``.
        """
        if self.raw_data is None:
            raise ValueError("no raw data loaded; call load_raw_data first")
        population = require_positive("population", population)

        cum_confirmed = self.raw_data["cumulative_confirmed"].to_numpy(dtype=float)
        deaths = self.raw_data["cumulative_deaths"].to_numpy(dtype=float)
        recovered = self.raw_data["cumulative_recovered"].to_numpy(dtype=float)
        removed = deaths + recovered

        inconsistent = removed > cum_confirmed
        if np.any(inconsistent):
            logger.warning(
                "%d days have deaths+discharges above confirmed cases; adjusting",
                int(np.sum(inconsistent)),
            )
            cum_confirmed = np.maximum(cum_confirmed, removed)
        if cum_confirmed.max() > population:
            raise ValueError("population is smaller than the cumulative confirmed cases")

        susceptible = population - cum_confirmed
        infectious = cum_confirmed - removed
        exposed = np.concatenate(([0.0], np.diff(cum_confirmed)))

        self.processed = pd.DataFrame({
            "date": self.raw_data["date"].to_numpy(),
            "day": np.arange(len(cum_confirmed)),
            "S": susceptible,
            "E": exposed,
            "I": infectious,
            "R": removed,
        })
        return self.processed

    def save_processed(self, output_dir):
        """Write s.txt, e.txt, i.txt and r.txt (date and value per line)."""
        if self.processed is None:
            raise ValueError("no processed data; call compute_compartments first")
        os.makedirs(output_dir, exist_ok=True)
        paths = {}
        for column, file_name in (("S", "s.txt"), ("E", "e.txt"),
                                  ("I", "i.txt"), ("R", "r.txt")):
            path = os.path.join(output_dir, file_name)
            with open(path, "w", encoding="utf-8") as handle:
                for date, value in zip(self.processed["date"], self.processed[column]):
                    stamp = pd.Timestamp(date).strftime("%Y-%m-%d")
                    handle.write(f"{stamp}\t{float(value):.4f}\n")
            paths[column] = path
        return paths

    def observed_series(self):
        """Return the processed S, E, I and R series as numpy arrays."""
        if self.processed is None:
            raise ValueError("no processed data; call compute_compartments first")
        return {name: self.processed[name].to_numpy(dtype=float)
                for name in ("S", "E", "I", "R")}
