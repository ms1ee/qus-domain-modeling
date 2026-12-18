"""Loading, cleaning and compartment conversion of the Hubei COVID-19 data.

Compartment definitions used (documented assumptions, since the source data
has no exposed counts):
  R(t) = cumulative deaths + cumulative recovered (removed)
  I(t) = cumulative confirmed - R(t)                 (active confirmed cases)
  E(t) = sum of new confirmed cases over the next ``latent_days`` days
         (infections not yet confirmed, i.e. still latent)
  S(t) = N - S... i.e. N - E(t) - I(t) - R(t)
"""

import logging
import os
import re

import numpy as np
import pandas as pd

from utils import write_text

logger = logging.getLogger(__name__)

CANONICAL_FIELDS = ("date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
REQUIRED_FIELDS = ("date", "cumulative_confirmed")
NUMERIC_FIELDS = CANONICAL_FIELDS[1:]

FIELD_ALIASES = {
    "date": ["date", "日期", "reportdate", "datetime", "time"],
    "cumulative_confirmed": [
        "cumulative_confirmed", "cumulative confirmed", "cumulativeconfirmed",
        "total_confirmed", "confirmed", "confirmed_cases", "累计确诊", "确诊病例", "确诊",
    ],
    "cumulative_deaths": [
        "cumulative_deaths", "cumulative deaths", "cumulativedeaths", "total_deaths",
        "deaths", "death", "累计死亡", "死亡病例", "死亡",
    ],
    "cumulative_recovered": [
        "cumulative_recovered", "cumulative recovered", "cumulativerecovered",
        "cumulative_discharged", "recovered", "discharged", "cured", "discharge",
        "累计治愈", "累计出院", "治愈", "出院",
    ],
}

INCREMENTAL_MARKERS = ("new", "daily", "increase", "新增", "每日")


def _normalize(name):
    """Normalise a column name for matching (case, spaces, underscores ignored)."""
    return re.sub(r"[\s_\-.]+", "", str(name)).lower()


def _is_incremental(normalized_name):
    return any(marker in normalized_name for marker in INCREMENTAL_MARKERS)


def match_columns(columns):
    """Map canonical field names to actual column names.

    Exact (normalised) matches are preferred; containment matches are used
    as a fallback, excluding incremental ("new"/"daily") columns. Returns
    (mapping, log_lines) where mapping maps canonical field -> column name.
    """
    columns = list(columns)
    normalized = {column: _normalize(column) for column in columns}
    mapping, log_lines, used = {}, [], set()
    for field in CANONICAL_FIELDS:
        aliases = [_normalize(alias) for alias in FIELD_ALIASES[field]]
        found, how = None, ""
        for alias in aliases:
            hits = [c for c in columns if c not in used and normalized[c] == alias]
            if hits:
                found, how = hits[0], "exact"
                break
        if found is None:
            for alias in aliases:
                if len(alias) < 4:
                    continue
                hits = [
                    c for c in columns
                    if c not in used and alias in normalized[c]
                    and not _is_incremental(normalized[c])
                ]
                if hits:
                    found, how = hits[0], "partial"
                    break
        if found is None:
            log_lines.append(f"[MATCH] field '{field}': no matching column found")
        else:
            mapping[field] = found
            used.add(found)
            log_lines.append(f"[MATCH] field '{field}' <- column '{found}' ({how} match)")
    return mapping, log_lines


class DataProcessor:
    """Loads Excel case data, cleans it and derives daily S, E, I, R series."""

    def __init__(self):
        self.raw_data = None
        self.column_mapping = {}
        self.match_log = []
        self.validation_messages = []

    def load_raw_data(self, path):
        """Load and standardise the Excel file. Returns True on success.

        On failure (missing file, unreadable workbook, missing required
        fields) the error is logged, raw_data stays None and False is returned.
        """
        if not path or not os.path.isfile(path):
            logger.error("Raw data file not found: %s", path)
            return False
        try:
            frame = pd.read_excel(path, engine="openpyxl")
        except Exception as exc:  # pandas/openpyxl raise many exception types
            logger.error("Could not read Excel file %s: %s", path, exc)
            return False
        if frame is None or frame.empty:
            logger.error("Excel file %s contains no data rows", path)
            return False

        mapping, log_lines = match_columns(frame.columns)
        self.column_mapping = mapping
        self.match_log = log_lines
        for line in log_lines:
            logger.info(line)

        missing = [field for field in REQUIRED_FIELDS if field not in mapping]
        if missing:
            logger.error("Required fields missing from %s: %s", path, ", ".join(missing))
            return False

        table = pd.DataFrame(index=frame.index)
        for field in CANONICAL_FIELDS:
            if field in mapping:
                table[field] = frame[mapping[field]]
            else:
                table[field] = np.nan
                logger.warning("Optional field '%s' not found; it will be set to 0", field)
                self.validation_messages.append(f"field '{field}' missing; filled with 0")
        try:
            cleaned = self._clean(table)
        except (ValueError, TypeError, KeyError) as exc:
            logger.error("Data cleaning failed: %s", exc)
            return False
        if cleaned.empty:
            logger.error("No valid rows remain after cleaning %s", path)
            return False
        self.raw_data = cleaned
        logger.info("Loaded %d valid rows from %s", len(cleaned), path)
        return True

    def _clean(self, table):
        """Parse types, drop invalid rows and enforce non-decreasing cumulative counts."""
        table = table.copy()
        table["date"] = pd.to_datetime(table["date"], errors="coerce")
        n_bad_dates = int(table["date"].isna().sum())
        if n_bad_dates:
            self.validation_messages.append(f"{n_bad_dates} rows with invalid dates dropped")
            logger.warning("%d rows with invalid dates were dropped", n_bad_dates)
        table = table.dropna(subset=["date"])

        for field in NUMERIC_FIELDS:
            table[field] = pd.to_numeric(table[field], errors="coerce")
        n_bad_conf = int(table["cumulative_confirmed"].isna().sum())
        if n_bad_conf:
            self.validation_messages.append(
                f"{n_bad_conf} rows without confirmed counts dropped")
            logger.warning("%d rows without confirmed counts were dropped", n_bad_conf)
        table = table.dropna(subset=["cumulative_confirmed"])

        for field in ("cumulative_deaths", "cumulative_recovered"):
            n_missing = int(table[field].isna().sum())
            if n_missing:
                self.validation_messages.append(f"{n_missing} missing '{field}' values set to 0")
                logger.warning("%d missing '%s' values set to 0", n_missing, field)
            table[field] = table[field].fillna(0.0)

        table = table.sort_values("date").drop_duplicates("date", keep="last")
        table = table.reset_index(drop=True)

        for field in NUMERIC_FIELDS:
            negatives = int((table[field] < 0).sum())
            if negatives:
                self.validation_messages.append(f"{negatives} negative '{field}' values set to 0")
                logger.warning("%d negative '%s' values set to 0", negatives, field)
                table.loc[table[field] < 0, field] = 0.0
            values = table[field].to_numpy(dtype=float)
            fixed = np.maximum.accumulate(values)
            changed = int(np.sum(fixed != values))
            if changed:
                self.validation_messages.append(
                    f"{changed} non-monotone '{field}' values corrected")
                logger.warning("%d non-monotone '%s' values corrected", changed, field)
                table[field] = fixed
        return table

    def validate_raw_data(self):
        """Return the list of validation messages gathered during loading."""
        if self.raw_data is None:
            return ["no data loaded"]
        messages = list(self.validation_messages)
        messages.append(f"{len(self.raw_data)} rows available after validation")
        return messages

    def compute_seir_series(self, population, latent_days=5):
        """Compute daily S, E, I, R counts as a DataFrame with a 'date' column."""
        if self.raw_data is None:
            raise RuntimeError("no raw data loaded; call load_raw_data first")
        if population <= 0:
            raise ValueError("population must be positive")
        latent_days = int(latent_days)
        if latent_days < 1:
            raise ValueError("latent_days must be at least 1")

        table = self.raw_data
        confirmed = table["cumulative_confirmed"].to_numpy(dtype=float)
        removed = (table["cumulative_deaths"].to_numpy(dtype=float)
                   + table["cumulative_recovered"].to_numpy(dtype=float))
        infected = np.clip(confirmed - removed, 0.0, None)
        daily_new = np.clip(np.diff(confirmed, prepend=confirmed[0]), 0.0, None)

        n_points = len(confirmed)
        exposed = np.array([
            daily_new[t + 1:t + 1 + latent_days].sum() for t in range(n_points)
        ])
        susceptible = population - exposed - infected - removed
        if np.any(susceptible < 0):
            logger.warning("Negative susceptible counts occurred; clipped to 0")
            susceptible = np.clip(susceptible, 0.0, None)

        return pd.DataFrame({
            "date": table["date"].to_numpy(),
            "S": susceptible,
            "E": exposed,
            "I": infected,
            "R": removed,
        })


def save_compartment_files(compartments, out_dir, backup_dir=None):
    """Write s.txt, i.txt, r.txt and e.txt (tab-separated: date and value)."""
    file_map = {"S": "s.txt", "I": "i.txt", "R": "r.txt", "E": "e.txt"}
    paths = []
    for column, file_name in file_map.items():
        lines = [f"date\t{column}"]
        for date, value in zip(compartments["date"], compartments[column]):
            stamp = pd.Timestamp(date).strftime("%Y-%m-%d")
            lines.append(f"{stamp}\t{float(value):.4f}")
        path = os.path.join(out_dir, file_name)
        write_text(path, "\n".join(lines) + "\n", backup_dir)
        paths.append(path)
    return paths
