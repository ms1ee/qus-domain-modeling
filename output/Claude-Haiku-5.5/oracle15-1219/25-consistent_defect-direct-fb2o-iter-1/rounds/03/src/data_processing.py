"""Loading, column matching, validation, cleaning and compartment preprocessing
of the Hubei COVID-19 data."""

import logging
import os
import re
import unicodedata

import numpy as np
import pandas as pd

from settings import EXPECTED_DATA_ROWS

LOGGER = logging.getLogger(__name__)

REQUIRED_FIELDS = ("date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
CUMULATIVE_FIELDS = REQUIRED_FIELDS[1:]

# Known column-name variants (normalised before comparison).
FIELD_ALIASES = {
    "date": [
        "date", "日期", "datetime", "report_date", "stat_date", "time", "统计日期", "报告日期",
    ],
    "cumulative_confirmed": [
        "cumulative_confirmed", "cumulative_confirmed_cases", "cum_confirmed",
        "total_confirmed", "confirmed_cumulative", "累计确诊", "累计确诊病例", "确诊累计",
    ],
    "cumulative_deaths": [
        "cumulative_deaths", "cumulative_death", "cum_deaths", "total_deaths",
        "deaths_cumulative", "累计死亡", "累计死亡病例", "死亡累计",
    ],
    "cumulative_recovered": [
        "cumulative_recovered", "cumulative_discharged", "cumulative_cured",
        "total_recovered", "recovered_cumulative", "累计治愈", "累计出院", "治愈累计", "出院累计",
    ],
}

_SEPARATORS = re.compile(r"[\s\-\./\\()（）\[\]:：,，]+")


def normalize_column_name(name):
    """Normalise a column name: NFKC, lower case, separators -> underscore."""
    text = unicodedata.normalize("NFKC", str(name)).strip().lower()
    text = _SEPARATORS.sub("_", text)
    text = re.sub(r"_+", "_", text).strip("_")
    return text


class DataProcessor:
    """Load raw epidemic data, match its columns and derive S, E, I, R series."""

    def __init__(self):
        """Create an empty processor."""
        self.raw_data = None
        self.source_path = None
        self.column_mapping = {}
        self.match_log = []
        self.match_accuracy = 0.0
        self.integrity_issues = []
        self.clean_frame = None

    def load_raw_data(self, path):
        """Load a CSV or Excel file and match its columns to the standard fields.

        Returns
        -------
        bool
            True if the file was loaded; False (``raw_data`` stays None) otherwise.
        """
        self.raw_data = None
        if not path or not os.path.isfile(path):
            LOGGER.error("Data file not found: %s", path)
            return False
        extension = os.path.splitext(path)[1].lower()
        try:
            if extension == ".csv":
                frame = pd.read_csv(path)
            elif extension in (".xlsx", ".xlsm", ".xls"):
                frame = pd.read_excel(path)
            else:
                LOGGER.error("Unsupported data file type: %s", extension)
                return False
        except Exception as exc:  # pragma: no cover - depends on file content
            LOGGER.error("Failed to read %s: %s", path, exc)
            return False

        if frame is None or frame.empty:
            LOGGER.error("Data file %s contains no rows", path)
            return False

        frame.columns = [str(col).strip() for col in frame.columns]
        self.column_mapping = self.match_columns(frame)
        rename_map = {col: field for field, col in self.column_mapping.items()}
        self.raw_data = frame.rename(columns=rename_map)
        self.source_path = path
        LOGGER.info("Loaded %d rows x %d columns from %s", len(frame), frame.shape[1], path)
        return True

    def match_columns(self, frame):
        """Map standard field names to the frame's columns.

        Matching order per field: (1) exact match of normalised names, then
        (2) substring match for names of length >= 4. Every decision is logged
        in ``self.match_log``. ``self.match_accuracy`` is the fraction of required
        fields that were matched.
        """
        mapping = {}
        used = set()
        self.match_log = []
        normalized = {col: normalize_column_name(col) for col in frame.columns}

        for field in REQUIRED_FIELDS:
            aliases = [normalize_column_name(alias) for alias in FIELD_ALIASES[field]]
            found, method = None, None
            for col, norm in normalized.items():
                if col not in used and norm in aliases:
                    found, method = col, "exact"
                    break
            if found is None:
                for col, norm in normalized.items():
                    if col in used or len(norm) < 4:
                        continue
                    if any(len(alias) >= 4 and (alias in norm or norm in alias) for alias in aliases):
                        found, method = col, "substring"
                        break
            if found is None:
                self.match_log.append(
                    f"[MISS] {field}: no column matched; columns={list(frame.columns)}"
                )
                LOGGER.warning("No column matched field '%s'", field)
            else:
                mapping[field] = found
                used.add(found)
                self.match_log.append(f"[MATCH:{method}] {field} <- '{found}'")
                LOGGER.info("Matched field '%s' to column '%s' (%s)", field, found, method)

        self.match_accuracy = len(mapping) / len(REQUIRED_FIELDS)
        self.match_log.append(f"Mapping accuracy: {self.match_accuracy:.0%}")
        return mapping

    def validate_raw_data(self):
        """Input data integrity checks.

        Returns
        -------
        list[str]
            Human-readable issues (empty if none were found).
        """
        issues = []
        if self.raw_data is None:
            issues.append("no raw data loaded")
            self.integrity_issues = issues
            return issues
        frame = self.raw_data
        if frame.empty:
            issues.append("data table is empty")
        if len(frame) != EXPECTED_DATA_ROWS:
            issues.append(f"row count {len(frame)} differs from expected {EXPECTED_DATA_ROWS}")
        for field in REQUIRED_FIELDS:
            if field not in frame.columns:
                issues.append(f"missing required field '{field}'")
                continue
            null_count = int(frame[field].isna().sum())
            if null_count:
                issues.append(f"field '{field}' has {null_count} missing values")
        for field in CUMULATIVE_FIELDS:
            if field not in frame.columns:
                continue
            numeric = pd.to_numeric(frame[field], errors="coerce")
            if (numeric < 0).any():
                issues.append(f"field '{field}' contains negative values")
            if numeric.diff().dropna().lt(0).any():
                issues.append(f"field '{field}' is not monotonically non-decreasing")
        for issue in issues:
            LOGGER.warning("Data integrity: %s", issue)
        self.integrity_issues = issues
        return issues

    def preprocess(self):
        """Clean the raw table: parse dates, coerce numbers, sort, fill gaps and
        enforce non-negative, non-decreasing cumulative counts.

        Returns
        -------
        pandas.DataFrame
            The cleaned table (also stored in ``clean_frame``).
        """
        if self.raw_data is None:
            raise ValueError("no raw data loaded")
        missing = [field for field in REQUIRED_FIELDS if field not in self.raw_data.columns]
        if missing:
            raise ValueError(f"cannot preprocess: missing fields {missing}")

        frame = self.raw_data[list(REQUIRED_FIELDS)].copy()
        frame["date"] = pd.to_datetime(frame["date"], errors="coerce")
        dropped = int(frame["date"].isna().sum())
        if dropped:
            LOGGER.warning("Dropped %d rows with unreadable dates", dropped)
        frame = (
            frame.dropna(subset=["date"])
            .drop_duplicates(subset="date")
            .sort_values("date")
            .reset_index(drop=True)
        )
        for field in CUMULATIVE_FIELDS:
            frame[field] = pd.to_numeric(frame[field], errors="coerce")
        frame[list(CUMULATIVE_FIELDS)] = frame[list(CUMULATIVE_FIELDS)].ffill().fillna(0.0)
        for field in CUMULATIVE_FIELDS:
            frame[field] = frame[field].clip(lower=0).cummax()
        if frame.empty:
            raise ValueError("no valid rows remain after preprocessing")
        self.clean_frame = frame
        return frame

    def compute_compartments(self, population, latent_days=5):
        """Derive daily S, E, I, R counts.

        Definitions (C = cumulative confirmed, D = deaths, Rec = recovered):

        * R = D + Rec
        * I = C - D - Rec                       (active confirmed cases)
        * E(t) = new confirmed cases in days t+1 .. t+latent_days (still latent)
        * S = N - C - E

        Returns
        -------
        dict
            Keys ``time``, ``S``, ``E``, ``I``, ``R``, ``C`` (numpy arrays).
        """
        if population <= 0:
            raise ValueError("population must be positive")
        if latent_days < 0:
            raise ValueError("latent_days must be non-negative")
        frame = self.clean_frame if self.clean_frame is not None else self.preprocess()

        confirmed = frame["cumulative_confirmed"].to_numpy(dtype=float)
        deaths = frame["cumulative_deaths"].to_numpy(dtype=float)
        recovered = frame["cumulative_recovered"].to_numpy(dtype=float)
        length = confirmed.size

        new_cases = np.diff(confirmed, prepend=confirmed[0])
        cumsum = np.concatenate(([0.0], np.cumsum(new_cases)))
        idx = np.arange(length)
        upper = np.minimum(idx + 1 + int(latent_days), length)
        lower = np.minimum(idx + 1, length)
        exposed = cumsum[upper] - cumsum[lower]

        infected = np.clip(confirmed - deaths - recovered, 0.0, None)
        removed = deaths + recovered
        susceptible = np.clip(population - confirmed - exposed, 0.0, None)
        return {
            "time": idx.astype(float),
            "S": susceptible,
            "E": exposed,
            "I": infected,
            "R": removed,
            "C": confirmed,
        }

    def save_raw_csv(self, path):
        """Store the (renamed) raw table as CSV. Returns False if no data is loaded."""
        if self.raw_data is None:
            LOGGER.error("No raw data to save")
            return False
        directory = os.path.dirname(path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        self.raw_data.to_csv(path, index=False, encoding="utf-8-sig")
        return True

    def save_processed_data(self, out_dir, compartments):
        """Write s.txt, i.txt, r.txt and e.txt (one value per day).

        Returns
        -------
        list[str]
            Paths of the written files.
        """
        os.makedirs(out_dir, exist_ok=True)
        written = []
        for key, filename in (("S", "s.txt"), ("I", "i.txt"), ("R", "r.txt"), ("E", "e.txt")):
            path = os.path.join(out_dir, filename)
            np.savetxt(
                path,
                np.asarray(compartments[key], dtype=float),
                fmt="%.6f",
                header=f"Daily {key} counts, one value per day",
            )
            written.append(path)
        return written
