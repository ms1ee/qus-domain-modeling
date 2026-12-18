"""Loading, cleaning and preprocessing of Hubei COVID-19 data.

The Excel file is matched to the standard field names by normalised,
alias-based column matching; every match decision is logged.  Raw loading
keeps all rows and the original values; monotone cumulative enforcement is
applied during preprocessing.
"""

import os
import re

import numpy as np
import pandas as pd

from utils import get_logger, write_lines
from validation import require_positive

logger = get_logger(__name__)

REQUIRED_FIELDS = ("date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
NUMERIC_FIELDS = REQUIRED_FIELDS[1:]

FIELD_ALIASES = {
    "date": ["date", "日期", "report_date", "datetime", "time"],
    "cumulative_confirmed": ["cumulative_confirmed", "cumulative_cases", "confirmed",
                             "confirmed_cases", "total_confirmed", "累计确诊", "累计确诊病例"],
    "cumulative_deaths": ["cumulative_deaths", "deaths", "death", "cumulative_death",
                          "total_deaths", "累计死亡"],
    "cumulative_recovered": ["cumulative_recovered", "recovered", "discharges", "discharged",
                             "cured", "cumulative_discharges", "total_recovered",
                             "累计治愈", "累计出院"],
}


def _normalize(name):
    """Normalise a column name for matching (lower case, no separators)."""
    return re.sub(r"[\s_\-\./()]+", "", str(name).strip().lower())


class DataProcessor:
    """Load, clean and convert epidemic data into S, E, I, R series."""

    def __init__(self):
        """Create an empty processor."""
        self.raw_data = None
        self.processed_data = None
        self.column_mapping = {}
        self.match_log = []
        self.integrity_notes = []

    def load_raw_data(self, path):
        """Load the Excel file and extract the key fields.

        Returns True on success.  Returns False (and leaves raw_data as None)
        if the file cannot be read or a required field cannot be matched.
        All rows of the sheet are retained.
        """
        self.raw_data = None
        self.column_mapping = {}
        self.match_log = []
        self.integrity_notes = []
        if not path or not os.path.isfile(path):
            message = f"raw data file not found: {path}"
            logger.error(message)
            self.match_log.append(message)
            return False
        try:
            frame = pd.read_excel(path, engine="openpyxl")
        except Exception as exc:  # any read failure is reported, never raised
            message = f"cannot read Excel file {path}: {exc}"
            logger.error(message)
            self.match_log.append(message)
            return False
        self.integrity_notes.append(
            f"raw table: {frame.shape[0]} rows x {frame.shape[1]} columns")
        if frame.shape[0] != 77 or frame.shape[1] != 10:
            self.integrity_notes.append("note: expected 77 rows x 10 columns (PRD)")
        mapping = self.match_columns(list(frame.columns))
        missing = [field for field in REQUIRED_FIELDS if field not in mapping]
        if missing:
            message = f"required fields could not be matched: {missing}"
            logger.error(message)
            self.match_log.append(message)
            return False
        self.column_mapping = mapping
        table = frame[[mapping[field] for field in REQUIRED_FIELDS]].copy()
        table.columns = list(REQUIRED_FIELDS)
        table = self._clean(table)
        if table.empty:
            message = "no valid rows remain after cleaning"
            logger.error(message)
            self.match_log.append(message)
            return False
        self.raw_data = table
        return True

    def match_columns(self, columns):
        """Map standard field names to actual column names.

        Exact alias matches are preferred; otherwise the shortest column
        containing an alias is used.  Each column is used at most once.
        """
        normalized = {}
        for column in columns:
            normalized.setdefault(_normalize(column), column)
        mapping, used = {}, set()
        for field in REQUIRED_FIELDS:
            aliases = FIELD_ALIASES[field]
            chosen, how = None, ""
            for alias in aliases:
                key = _normalize(alias)
                if key in normalized and normalized[key] not in used:
                    chosen, how = normalized[key], "exact alias"
                    break
            if chosen is None:
                for alias in aliases:
                    key = _normalize(alias)
                    if len(key) < 3:
                        continue
                    candidates = [col for norm, col in normalized.items()
                                  if key in norm and col not in used]
                    if candidates:
                        chosen = min(candidates, key=lambda col: len(_normalize(col)))
                        how = "partial match"
                        break
            if chosen is not None:
                mapping[field] = chosen
                used.add(chosen)
                message = f"matched field '{field}' <- column '{chosen}' ({how})"
                logger.info(message)
            else:
                message = f"WARNING: no column matched field '{field}'"
                logger.warning(message)
            self.match_log.append(message)
        return mapping

    def _clean(self, table):
        """Parse dates, coerce numbers, interpolate gaps and clip negatives.

        Rows are kept (only rows with unparseable dates are removed) and the
        values are not altered beyond missing-value filling and negative clipping.
        """
        table["date"] = pd.to_datetime(table["date"], errors="coerce")
        bad_dates = int(table["date"].isna().sum())
        if bad_dates:
            logger.warning("dropping %d rows with unparseable dates", bad_dates)
            self.integrity_notes.append(f"dropped {bad_dates} rows with invalid dates")
            table = table.dropna(subset=["date"])
        table = table.sort_values("date", kind="stable").reset_index(drop=True)
        for field in NUMERIC_FIELDS:
            table[field] = pd.to_numeric(table[field], errors="coerce")
            missing = int(table[field].isna().sum())
            if missing:
                logger.warning("%s: %d missing values interpolated", field, missing)
                self.integrity_notes.append(f"{field}: {missing} missing values interpolated")
                table[field] = table[field].interpolate(limit_direction="both")
            table[field] = table[field].fillna(0.0)
            negatives = int((table[field] < 0).sum())
            if negatives:
                logger.warning("%s: %d negative values set to 0", field, negatives)
                self.integrity_notes.append(f"{field}: {negatives} negative values set to 0")
                table[field] = table[field].clip(lower=0.0)
            decreases = int((table[field].diff() < 0).sum())
            if decreases:
                self.integrity_notes.append(
                    f"{field}: {decreases} decreases in cumulative series (corrected in preprocessing)")
        return table.reset_index(drop=True)

    def integrity_report(self):
        """Return a list of human-readable integrity notes from loading."""
        return list(self.integrity_notes)

    def preprocess(self, population, latent_window_days=5):
        """Compute daily S, E, I, R counts from the cumulative series.

        Cumulative series are first made non-decreasing.
        S = N - cumulative confirmed
        R = cumulative deaths + cumulative recovered (capped by confirmed)
        E = cases confirmed within the last ``latent_window_days`` (capped by active cases)
        I = active cases - E
        By construction S + E + I + R = N.
        Returns a DataFrame with columns date, S, E, I, R (integer counts).
        """
        if self.raw_data is None:
            raise ValueError("raw data must be loaded before preprocessing")
        population = require_positive("population", population)
        window = int(require_positive("latent_window_days", latent_window_days))
        data = self.raw_data
        confirmed = np.maximum.accumulate(data["cumulative_confirmed"].to_numpy(dtype=float))
        if float(np.max(confirmed)) > population:
            raise ValueError("cumulative confirmed cases exceed the population size")
        removed_raw = np.maximum.accumulate(
            (data["cumulative_deaths"] + data["cumulative_recovered"]).to_numpy(dtype=float))
        recovered = np.minimum(removed_raw, confirmed)
        n_rows = confirmed.size
        lagged = confirmed[np.maximum(np.arange(n_rows) - window, 0)]
        recent = np.maximum(confirmed - lagged, 0.0)
        active = confirmed - recovered
        exposed = np.minimum(recent, active)
        infectious = active - exposed
        susceptible = population - confirmed
        frame = pd.DataFrame({
            "date": data["date"].dt.strftime("%Y-%m-%d"),
            "S": np.rint(susceptible).astype(np.int64),
            "E": np.rint(exposed).astype(np.int64),
            "I": np.rint(infectious).astype(np.int64),
            "R": np.rint(recovered).astype(np.int64),
        })
        self.processed_data = frame
        return frame

    def save_processed(self, directory):
        """Write s.txt, e.txt, i.txt and r.txt (lines 'date<TAB>value')."""
        if self.processed_data is None:
            raise ValueError("preprocess() must be called before saving")
        os.makedirs(directory, exist_ok=True)
        written = []
        for column, filename in (("S", "s.txt"), ("E", "e.txt"),
                                 ("I", "i.txt"), ("R", "r.txt")):
            lines = [f"{d}\t{v}" for d, v in zip(self.processed_data["date"],
                                                  self.processed_data[column])]
            written.append(write_lines(os.path.join(directory, filename), lines))
        return written
