"""Real-data loading, automatic column matching, and compartment preprocessing.

The loader accepts Excel (.xlsx/.xls) and CSV files. Column names are matched to
the standard fields date, cumulative_confirmed, cumulative_deaths and
cumulative_recovered in two passes: exact match on a normalised name (case,
spaces, underscores, punctuation and separators ignored; Chinese synonyms
accepted) and then partial (substring) match. Daily/new-case columns are never
used for the cumulative fields. Every decision is written to ``match_log``.
The header row is detected automatically among the first few rows of the file.
"""

import logging
import os
import re
from dataclasses import dataclass

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

STANDARD_FIELDS = ("date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
REQUIRED_FIELDS = ("date", "cumulative_confirmed")
CUMULATIVE_FIELDS = ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
MAX_HEADER_ROW = 4

FIELD_SYNONYMS = {
    "date": [
        "date", "dates", "日期", "时间", "time", "datetime", "date_time",
        "日期时间", "report_date", "report date", "day",
    ],
    "cumulative_confirmed": [
        "cumulative_confirmed", "cumulative confirmed", "confirmed",
        "total_confirmed", "confirmed_cumulative", "cum_confirmed",
        "total_cases", "confirmed_cases", "cumulative_cases",
        "累计确诊", "累计确诊病例", "确诊", "确诊病例", "累计确诊人数",
    ],
    "cumulative_deaths": [
        "cumulative_deaths", "cumulative deaths", "deaths", "death",
        "total_deaths", "death_toll", "累计死亡", "累计死亡人数",
        "累计死亡病例", "死亡",
    ],
    "cumulative_recovered": [
        "cumulative_recovered", "cumulative recovered", "recovered",
        "discharges", "discharge", "discharged", "cured", "total_recovered",
        "cumulative_discharges", "recovered_cases", "cured_cases",
        "累计治愈", "治愈", "出院", "累计出院", "累计出院病例", "治愈出院",
    ],
}

# Words that mark daily (non-cumulative) columns; they are never used in partial matching.
DAILY_MARKERS = ("new", "daily", "新增", "当日", "每日")
CUMULATIVE_MARKERS = ("cumul", "total", "累计", "总")

PARTIAL_MATCH_ACCURACY = 0.9
EXACT_MATCH_ACCURACY = 1.0


@dataclass
class ColumnMapping:
    """Mapping from an original column name to a standard field."""

    originalColumnName: str
    standardFieldName: str
    matchAccuracy: float


def normalize_column_name(name):
    """Normalise a column name: lower case, punctuation and separators unified to underscores."""
    text = str(name).strip().lower()
    text = re.sub(r"[^0-9a-z\u4e00-\u9fff]+", "_", text)
    return text.strip("_")


def _read_csv_any_encoding(path, header=0):
    """Read a CSV file trying common encodings (UTF-8, GBK for Chinese headers)."""
    last_error = None
    for encoding in ("utf-8-sig", "gbk", "utf-8", "latin1"):
        try:
            return pd.read_csv(path, encoding=encoding, header=header)
        except UnicodeDecodeError as exc:
            last_error = exc
    raise ValueError(f"Cannot decode CSV file {path}: {last_error}")


class DataProcessor:
    """Load, clean and convert epidemic case data into compartment time series."""

    def __init__(self):
        self.raw_data = None
        self.column_mappings = []
        self.mapping_accuracy = 0.0
        self.match_log = []
        self.integrity_issues = []
        self.compartments = None

    # ------------------------------------------------------------------ loading
    def _read_table(self, path, extension, header):
        if extension in (".xlsx", ".xls"):
            return pd.read_excel(path, header=header)
        return _read_csv_any_encoding(path, header=header)

    def load_raw_data(self, path):
        """Load the data file and standardise its key columns.

        Returns
        -------
        bool
            True when the file was loaded. The date and cumulative_confirmed
            fields are required; a missing deaths or recovered field is filled
            with zeros and logged. False (with raw_data left as None) if the
            file cannot be read, is empty, or lacks a required field.
        """
        self.raw_data = None
        if not path or not os.path.isfile(path):
            logger.error("Data file not found: %s", path)
            return False

        extension = os.path.splitext(path)[1].lower()
        if extension not in (".xlsx", ".xls", ".csv"):
            logger.error("Unsupported data file type: %s", extension)
            return False

        table = None
        mapping = {}
        for header in range(MAX_HEADER_ROW + 1):
            try:
                candidate = self._read_table(path, extension, header)
            except Exception as exc:
                if header == 0:
                    logger.error("Failed to read data file %s: %s", path, exc)
                    return False
                break
            if candidate is None or candidate.empty:
                continue
            candidate_mapping = self.match_columns(list(candidate.columns))
            if all(field in candidate_mapping for field in STANDARD_FIELDS):
                table, mapping = candidate, candidate_mapping
                if header > 0:
                    logger.info("Header row detected at row %d", header + 1)
                break
            if table is None:
                table, mapping = candidate, candidate_mapping

        if table is None or table.empty:
            logger.error("Data file %s contains no rows", path)
            return False

        missing_required = [field for field in REQUIRED_FIELDS if field not in mapping]
        if missing_required:
            logger.error("Required fields could not be matched: %s", ", ".join(missing_required))
            return False

        table = table.rename(columns={original: field for field, original in mapping.items()})
        for field in STANDARD_FIELDS:
            if field not in table.columns:
                logger.warning("Field %s not found; filled with zeros", field)
                table[field] = 0.0

        table["date"] = pd.to_datetime(table["date"], errors="coerce")
        invalid_dates = int(table["date"].isna().sum())
        if invalid_dates:
            logger.warning("Dropping %d rows with invalid dates", invalid_dates)
            table = table.dropna(subset=["date"])

        for field in CUMULATIVE_FIELDS:
            table[field] = pd.to_numeric(table[field], errors="coerce")
            missing_values = int(table[field].isna().sum())
            if missing_values:
                logger.warning("%s: %d missing values interpolated", field, missing_values)
            table[field] = table[field].interpolate(limit_direction="both").fillna(0.0)

        table = table.sort_values("date").reset_index(drop=True)
        if table.empty:
            logger.error("No valid rows remain after cleaning %s", path)
            return False

        self.raw_data = table
        self.integrity_issues = self.check_integrity()
        logger.info("Loaded %d rows from %s", len(table), path)
        return True

    # ------------------------------------------------------------ column match
    def match_columns(self, columns):
        """Match original column names to the standard fields.

        Pass 1 accepts normalised exact matches (accuracy 1.0). Pass 2 accepts
        substring matches between the normalised column name and a synonym
        (accuracy 0.9), preferring cumulative/total columns and ignoring daily
        ones. Returns a dict mapping standard field -> original column.
        ``self.column_mappings``, ``self.mapping_accuracy`` and ``self.match_log``
        are updated.
        """
        self.match_log = []
        self.column_mappings = []
        normalized = {column: normalize_column_name(column) for column in columns}
        used = set()
        mapping = {}

        def assign(field, column, accuracy, method):
            mapping[field] = column
            used.add(column)
            self.column_mappings.append(ColumnMapping(str(column), field, accuracy))
            message = (
                f"Column {str(column)!r} -> {field} ({method} match, "
                f"accuracy {accuracy:.2f})"
            )
            self.match_log.append(message)
            logger.info(message)

        # Pass 1: exact match on normalised names
        for field in STANDARD_FIELDS:
            synonyms = {normalize_column_name(s) for s in FIELD_SYNONYMS[field]}
            for column in columns:
                if column in used:
                    continue
                if normalized[column] in synonyms:
                    assign(field, column, EXACT_MATCH_ACCURACY, "exact")
                    break

        # Pass 2: partial (substring) match; cumulative columns preferred, daily ones skipped
        def is_daily(name):
            return any(marker in name for marker in DAILY_MARKERS)

        def is_cumulative(name):
            return any(marker in name for marker in CUMULATIVE_MARKERS)

        for field in STANDARD_FIELDS:
            if field in mapping:
                continue
            synonyms = [normalize_column_name(s) for s in FIELD_SYNONYMS[field]]
            candidates = [c for c in columns if c not in used and normalized[c]]
            candidates.sort(key=lambda c: (not is_cumulative(normalized[c]), is_daily(normalized[c])))
            for column in candidates:
                name = normalized[column]
                if field != "date" and is_daily(name):
                    continue
                if any(syn and (syn in name or name in syn) for syn in synonyms):
                    assign(field, column, PARTIAL_MATCH_ACCURACY, "partial")
                    break

        for field in STANDARD_FIELDS:
            if field not in mapping:
                message = f"No column matched standard field {field!r}"
                self.match_log.append(message)
                logger.warning(message)

        self.mapping_accuracy = sum(m.matchAccuracy for m in self.column_mappings) / len(
            STANDARD_FIELDS
        )
        logger.info("Column mapping accuracy: %.2f", self.mapping_accuracy)
        return mapping

    # --------------------------------------------------------------- integrity
    def check_integrity(self):
        """Check and repair the loaded table. Returns the list of issues found."""
        issues = []
        table = self.raw_data
        if table is None:
            return ["no data loaded"]

        for field in CUMULATIVE_FIELDS:
            negatives = int((table[field] < 0).sum())
            if negatives:
                issues.append(f"{field}: {negatives} negative values set to 0")
                table[field] = table[field].clip(lower=0)
            decreases = int((table[field].diff() < 0).sum())
            if decreases:
                issues.append(
                    f"{field}: {decreases} decreases in a cumulative series "
                    "corrected with a running maximum"
                )
                table[field] = table[field].cummax()

        inconsistent = int(
            (table["cumulative_deaths"] + table["cumulative_recovered"]
             > table["cumulative_confirmed"]).sum()
        )
        if inconsistent:
            issues.append(
                f"{inconsistent} days where deaths + recovered exceed confirmed cases"
            )

        for issue in issues:
            logger.warning("Data integrity: %s", issue)
        return issues

    # ----------------------------------------------------------- preprocessing
    def compute_compartments(self, population, latent_days=7):
        """Derive daily S, E, I, R values from the cumulative series.

        - I(t) = C(t) - D(t) - Rec(t)      (confirmed and still active)
        - R(t) = D(t) + Rec(t)             (deaths and recovered/discharged)
        - E(t) = C(t + latent_days) - C(t) (cases confirmed within the latent period)
        - S(t) = N - C(t) - E(t)           (never infected or currently unexposed)

        Returns
        -------
        pandas.DataFrame
            Columns date, S, E, I, R (non-negative, S + E + I + R = N when unclipped).
        """
        if self.raw_data is None:
            raise RuntimeError("No data loaded; call load_raw_data() first")
        if population <= 0:
            raise ValueError("Population must be positive")
        if latent_days < 0:
            raise ValueError("latent_days must be non-negative")

        table = self.raw_data
        N = float(population)
        confirmed = table["cumulative_confirmed"].to_numpy(dtype=float)
        deaths = table["cumulative_deaths"].to_numpy(dtype=float)
        recovered = table["cumulative_recovered"].to_numpy(dtype=float)
        n = len(confirmed)

        future_index = np.minimum(np.arange(n) + int(latent_days), n - 1)
        exposed = np.clip(confirmed[future_index] - confirmed, 0.0, None)
        infected = np.clip(confirmed - deaths - recovered, 0.0, None)
        removed = deaths + recovered
        susceptible = np.clip(N - confirmed - exposed, 0.0, None)

        self.compartments = pd.DataFrame(
            {
                "date": table["date"].to_numpy(),
                "S": susceptible,
                "E": exposed,
                "I": infected,
                "R": removed,
            }
        )
        return self.compartments

    def write_compartment_files(self, compartments, output_dir):
        """Write s.txt, e.txt, i.txt, r.txt (one daily value per line)."""
        os.makedirs(output_dir, exist_ok=True)
        paths = {}
        for key, filename in (("S", "s.txt"), ("E", "e.txt"), ("I", "i.txt"), ("R", "r.txt")):
            path = os.path.join(output_dir, filename)
            np.savetxt(path, compartments[key].to_numpy(dtype=float), fmt="%.4f")
            paths[key] = path
        logger.info("Compartment files written to %s", output_dir)
        return paths

    def save_raw_csv(self, path):
        """Store the cleaned raw table as CSV. Returns True on success."""
        if self.raw_data is None:
            logger.error("No raw data to save")
            return False
        os.makedirs(os.path.dirname(path), exist_ok=True)
        self.raw_data.to_csv(path, index=False)
        return True

    def observed_arrays(self):
        """Return the daily compartments as numpy arrays keyed by S, E, I, R."""
        if self.compartments is None:
            raise RuntimeError("Compartments not computed; call compute_compartments() first")
        return {
            key: self.compartments[key].to_numpy(dtype=float)
            for key in ("S", "E", "I", "R")
        }
