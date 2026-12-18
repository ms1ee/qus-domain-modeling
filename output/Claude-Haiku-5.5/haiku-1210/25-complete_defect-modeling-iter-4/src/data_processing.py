"""Loading, validation and preprocessing of the Hubei COVID-19 data (PRD 2.2 and 2.6)."""

import logging
from pathlib import Path

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

STANDARD_COLUMNS = ("date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
NUMERIC_COLUMNS = ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")

# Keyword alternatives used to recognise the key fields in the Excel header (English or Chinese).
# Each alternative is a tuple of substrings that must all appear in the column name.
COLUMN_RULES = {
    "date": [("date",), ("日期",)],
    "cumulative_confirmed": [("cumulative", "confirm"), ("累计", "确诊"),
                             ("confirm",), ("确诊",)],
    "cumulative_deaths": [("cumulative", "death"), ("累计", "死亡"),
                          ("death",), ("死亡",)],
    "cumulative_recovered": [("cumulative", "discharg"), ("累计", "出院"),
                             ("cumulative", "recover"), ("累计", "治愈"),
                             ("discharg",), ("出院",), ("recover",), ("治愈",)],
}


class DataProcessor:
    """Reads the epidemic Excel file and converts it into S, E, I, R series."""

    EXPECTED_ROWS = 77

    def __init__(self):
        self.raw_data = None          # cleaned table with the standard columns
        self.processed_data = None    # daily S, E, I, R table
        self.column_mapping = {}
        self.warnings = []
        self.last_error = ""

    # ------------------------------------------------------------------ loading
    def load_raw_data(self, path):
        """Load the Excel file. Returns False (raw_data stays None) on failure."""
        self.raw_data = None
        self.warnings = []
        self.last_error = ""
        try:
            raw = pd.read_excel(Path(path), engine="openpyxl")
        except Exception as exc:  # missing file, corrupt workbook, missing openpyxl
            self.last_error = f"cannot read '{path}': {exc}"
            logger.error(self.last_error)
            return False
        if raw is None or raw.empty:
            self.last_error = "the Excel file contains no data rows"
            logger.error(self.last_error)
            return False
        mapping = self._map_columns(raw)
        missing = [name for name in STANDARD_COLUMNS if name not in mapping]
        if missing:
            self.last_error = f"missing key fields: {missing}"
            logger.error(self.last_error)
            return False
        self.column_mapping = mapping
        table = raw[[mapping[name] for name in STANDARD_COLUMNS]].copy()
        table.columns = list(STANDARD_COLUMNS)
        cleaned = self._clean_table(table)
        if cleaned is None or cleaned.empty:
            self.last_error = "no valid rows after cleaning"
            logger.error(self.last_error)
            return False
        self.raw_data = cleaned
        self.warnings.extend(self.validate_table(cleaned))
        for message in self.warnings:
            logger.warning(message)
        return True

    def _map_columns(self, raw):
        """Map standard field names to the actual column names of the file."""
        mapping = {}
        used = set()
        for standard in STANDARD_COLUMNS:
            found = None
            for alternative in COLUMN_RULES[standard]:
                for column in raw.columns:
                    if column in used:
                        continue
                    text = str(column).strip().lower()
                    if all(token in text for token in alternative):
                        found = column
                        break
                if found is not None:
                    break
            if found is not None:
                mapping[standard] = found
                used.add(found)
        return mapping

    def _clean_table(self, table):
        """Parse dates, handle missing or negative values and enforce monotone totals."""
        table = table.copy()
        table["date"] = pd.to_datetime(table["date"], errors="coerce")
        bad_dates = int(table["date"].isna().sum())
        if bad_dates:
            self.warnings.append(f"{bad_dates} rows with invalid dates were dropped")
        table = table.dropna(subset=["date"]).sort_values("date")
        table = table.drop_duplicates(subset="date").reset_index(drop=True)
        for column in NUMERIC_COLUMNS:
            table[column] = pd.to_numeric(table[column], errors="coerce")
        missing = int(table[list(NUMERIC_COLUMNS)].isna().sum().sum())
        if missing:
            self.warnings.append(f"{missing} missing numeric values were interpolated")
            table[list(NUMERIC_COLUMNS)] = table[list(NUMERIC_COLUMNS)].interpolate(
                limit_direction="both").fillna(0.0)
        negatives = int((table[list(NUMERIC_COLUMNS)] < 0).sum().sum())
        if negatives:
            self.warnings.append(f"{negatives} negative values were set to zero")
            table[list(NUMERIC_COLUMNS)] = table[list(NUMERIC_COLUMNS)].clip(lower=0.0)
        for column in NUMERIC_COLUMNS:
            values = table[column].to_numpy(dtype=float)
            if np.any(np.diff(values) < 0):
                self.warnings.append(f"{column} is not monotone; cumulative maximum applied")
            table[column] = np.maximum.accumulate(values)
        return table.reset_index(drop=True)

    def validate_table(self, table):
        """Integrity checks on the cleaned table. Returns a list of issue descriptions."""
        issues = []
        if len(table) != self.EXPECTED_ROWS:
            issues.append(f"expected {self.EXPECTED_ROWS} rows, found {len(table)}")
        if table["date"].duplicated().any():
            issues.append("duplicate dates found")
        removed = table["cumulative_deaths"] + table["cumulative_recovered"]
        inconsistent = int((removed > table["cumulative_confirmed"]).sum())
        if inconsistent:
            issues.append(f"{inconsistent} rows where deaths + recoveries exceed confirmed cases")
        return issues

    # --------------------------------------------------------- preprocessing
    def compute_compartments(self, population, latent_days=5):
        """Compute daily S, E, I, R from the cumulative counts.

        S = N - C (cumulative confirmed); R = deaths + recovered (capped at C);
        active = C - R; E = new cases over the last latent_days (capped at active);
        I = active - E. The four compartments always sum to N.
        """
        if self.raw_data is None:
            raise ValueError("no data loaded; call load_raw_data first")
        if population <= 0:
            raise ValueError("population must be positive")
        if latent_days <= 0:
            raise ValueError("latent_days must be positive")
        table = self.raw_data
        confirmed = table["cumulative_confirmed"].to_numpy(dtype=float)
        if np.any(confirmed > population):
            raise ValueError("cumulative confirmed cases exceed the population")
        removed = np.minimum(table["cumulative_deaths"].to_numpy(dtype=float)
                             + table["cumulative_recovered"].to_numpy(dtype=float), confirmed)
        active = confirmed - removed
        new_cases = np.diff(confirmed, prepend=0.0)
        exposed = pd.Series(new_cases).rolling(latent_days, min_periods=1).sum().to_numpy()
        exposed = np.minimum(exposed, active)
        infectious = active - exposed
        susceptible = population - confirmed
        output = pd.DataFrame({
            "date": table["date"].to_numpy(),
            "S": susceptible,
            "E": exposed,
            "I": infectious,
            "R": removed,
        })
        total = output[["S", "E", "I", "R"]].sum(axis=1).to_numpy()
        if np.max(np.abs(total - population)) > 1e-6 * population:
            raise RuntimeError("compartment totals are inconsistent with the population")
        self.processed_data = output
        return output

    def save_processed_files(self, output_dir):
        """Write s.txt, e.txt, i.txt and r.txt. Returns a dict compartment -> file path."""
        if self.processed_data is None:
            raise ValueError("no processed data; call compute_compartments first")
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        file_names = {"S": "s.txt", "E": "e.txt", "I": "i.txt", "R": "r.txt"}
        dates = self.processed_data["date"]
        paths = {}
        for compartment, file_name in file_names.items():
            path = output_dir / file_name
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("date\tvalue\n")
                for date, value in zip(dates, self.processed_data[compartment]):
                    handle.write(f"{pd.Timestamp(date):%Y-%m-%d}\t{float(value):.4f}\n")
            paths[compartment] = str(path)
        return paths
