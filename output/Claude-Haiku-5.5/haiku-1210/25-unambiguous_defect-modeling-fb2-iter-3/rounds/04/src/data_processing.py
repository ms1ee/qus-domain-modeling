"""Excel data loading, validation, preprocessing and export.

The COVID-19 Hubei data are read from an Excel workbook. Column names may
vary (English or Chinese, different case or separators); the matching
decisions are recorded in ``column_matching_log``.
"""

import logging
import os
import re
from pathlib import Path

import numpy as np
import pandas as pd

from models.base import check_positive

LOGGER = logging.getLogger(__name__)

DEFAULT_POPULATION = 58500000
DEFAULT_LATENT_DAYS = 5
EXPECTED_SHAPE = (77, 10)

REQUIRED_FIELDS = ("date", "cumulative_confirmed")
NUMERIC_FIELDS = (
    "cumulative_confirmed",
    "cumulative_deaths",
    "cumulative_recovered",
)

FIELD_ALIASES = {
    "date": ("date", "day", "time", "report_date", "日期", "报告日期"),
    "cumulative_confirmed": (
        "cumulative_confirmed", "cumulative_confirmed_cases",
        "confirmed", "confirmed_cases", "total_confirmed",
        "cumulative_cases", "累计确诊", "累计确诊病例", "确诊",
    ),
    "cumulative_deaths": (
        "cumulative_deaths", "deaths", "death", "total_deaths",
        "cumulative_death", "累计死亡", "死亡",
    ),
    "cumulative_recovered": (
        "cumulative_recovered", "recovered", "discharges", "discharged",
        "cumulative_discharges", "cumulative_discharged",
        "total_recovered", "累计出院", "出院",
    ),
}

PROCESSED_FILES = {
    "S": "s.txt",
    "E": "e.txt",
    "I": "i.txt",
    "R": "r.txt",
}


def normalize_column_name(name):
    """Lower-case a column name and unify separators to underscores."""
    text = str(name).strip().lower()
    return re.sub(r"[\s\-\./]+", "_", text)


def _monotonic(values):
    """Clip negatives to zero and enforce a non-decreasing cumulative
    series."""
    cleaned = np.nan_to_num(np.asarray(values, dtype=float), nan=0.0)
    return np.maximum.accumulate(np.clip(cleaned, 0.0, None))


class DataProcessor:
    """Load, check, preprocess and export epidemic data."""

    def __init__(self):
        self.raw_data = None
        self.column_mapping = {}
        self.column_matching_log = []
        self.validation_messages = []
        self.is_valid = False

    def _log(self, message, level=logging.INFO):
        """Record a message both in the matching log and the logger."""
        self.column_matching_log.append(message)
        LOGGER.log(level, message)

    def get_matching_log(self):
        """Return the column matching log as one string."""
        return "\n".join(self.column_matching_log)

    def match_columns(self, columns):
        """Map standard field names to actual column names.

        Exact (normalized) alias matches are preferred; otherwise a Latin
        alias contained in a column name is accepted.
        """
        normalized = {normalize_column_name(c): c for c in columns}
        mapping = {}
        used = set()
        for field, aliases in FIELD_ALIASES.items():
            chosen = None
            for alias in aliases:
                key = normalize_column_name(alias)
                if key in normalized and normalized[key] not in used:
                    chosen = normalized[key]
                    self._log(f"match '{field}' <- '{chosen}' (exact)")
                    break
            if chosen is None:
                for alias in aliases:
                    key = normalize_column_name(alias)
                    if len(key) < 4 or not key.isascii():
                        continue
                    for col_norm, original in normalized.items():
                        if original in used:
                            continue
                        if key in col_norm:
                            chosen = original
                            self._log(
                                f"match '{field}' <- '{chosen}' "
                                f"(alias '{alias}' contained)"
                            )
                            break
                    if chosen is not None:
                        break
            if chosen is not None:
                mapping[field] = chosen
                used.add(chosen)
            else:
                self._log(f"no column found for '{field}'",
                          logging.WARNING)
        self.column_mapping = mapping
        return mapping

    def load_raw_data(self, path):
        """Load the Excel workbook.

        Returns
        -------
        bool
            True on success. False (with ``raw_data`` left as None) if the
            file is missing, unreadable, empty, or lacks required fields.
        """
        self.raw_data = None
        self.is_valid = False
        self.column_matching_log = []
        self.validation_messages = []

        if not path or not os.path.isfile(str(path)):
            self._log(f"raw data file not found: {path}", logging.ERROR)
            return False
        try:
            frame = pd.read_excel(path, engine="openpyxl")
        except Exception as exc:  # noqa: BLE001 - report any read failure
            self._log(f"failed to read {path}: {exc}", logging.ERROR)
            return False
        if frame.empty:
            self._log("workbook contains no data rows", logging.ERROR)
            return False

        self._log(
            f"loaded table with shape {frame.shape[0]} rows x "
            f"{frame.shape[1]} columns (PRD expects "
            f"{EXPECTED_SHAPE[0]} x {EXPECTED_SHAPE[1]})"
        )
        mapping = self.match_columns(frame.columns)
        missing = [f for f in REQUIRED_FIELDS if f not in mapping]
        if missing:
            self._log(f"required fields missing: {missing}",
                      logging.ERROR)
            return False

        data = pd.DataFrame(index=frame.index)
        data["date"] = pd.to_datetime(
            frame[mapping["date"]], errors="coerce"
        )
        for field in NUMERIC_FIELDS:
            if field in mapping:
                data[field] = pd.to_numeric(
                    frame[mapping[field]], errors="coerce"
                )
            else:
                data[field] = 0.0
                self._log(f"field '{field}' absent; filled with zeros",
                          logging.WARNING)

        bad_dates = int(data["date"].isna().sum())
        if bad_dates:
            self._log(f"dropping {bad_dates} rows with invalid dates",
                      logging.WARNING)
            data = data.dropna(subset=["date"])
        for field in NUMERIC_FIELDS:
            n_missing = int(data[field].isna().sum())
            if n_missing:
                self._log(
                    f"{n_missing} missing values in '{field}' set to 0",
                    logging.WARNING,
                )
                data[field] = data[field].fillna(0.0)

        if data.empty:
            self._log("no valid rows after cleaning", logging.ERROR)
            return False

        data = data.sort_values("date").reset_index(drop=True)
        self.raw_data = data
        self.validate_raw_data()
        return True

    def validate_raw_data(self):
        """Run integrity checks on ``raw_data``.

        Returns the list of messages and sets ``is_valid``. Negative values
        and decreasing cumulative counts are reported but handled by
        preprocessing.
        """
        messages = []
        data = self.raw_data
        if data is None:
            self.is_valid = False
            return ["no data loaded"]
        if data["date"].duplicated().any():
            messages.append("duplicate dates found")
        for field in NUMERIC_FIELDS:
            values = data[field].to_numpy(dtype=float)
            if (values < 0).any():
                messages.append(f"negative values in '{field}'")
            if (np.diff(values) < 0).any():
                messages.append(f"'{field}' decreases over time")
        removed = (data["cumulative_deaths"]
                   + data["cumulative_recovered"]).to_numpy(float)
        if (removed > data["cumulative_confirmed"].to_numpy(float)).any():
            messages.append("deaths + recoveries exceed confirmed cases")
        for message in messages:
            self._log(f"validation: {message}", logging.WARNING)
        self.validation_messages = messages
        self.is_valid = not any(
            m.startswith("duplicate") for m in messages
        )
        return messages

    def preprocess(self, population=DEFAULT_POPULATION,
                   latent_days=DEFAULT_LATENT_DAYS):
        """Compute daily S, E, I, R values.

        Definitions (cumulative series first made monotonic):

        * S(t) = population - confirmed(t)
        * R(t) = min(deaths(t) + recovered(t), confirmed(t))
        * I(t) = confirmed(t) - R(t)  (active cases)
        * E(t) = confirmed(t + latent_days) - confirmed(t), an estimate of
          individuals who will be confirmed within the latent period.

        Returns
        -------
        pandas.DataFrame
            Columns: date, day, S, E, I, R.
        """
        if self.raw_data is None:
            raise ValueError("no data loaded; call load_raw_data first")
        population = check_positive("population", population)
        latent = int(check_positive("latent_days", latent_days))
        data = self.raw_data
        confirmed = _monotonic(data["cumulative_confirmed"])
        deaths = _monotonic(data["cumulative_deaths"])
        recovered = _monotonic(data["cumulative_recovered"])
        if confirmed.max() > population:
            self._log("confirmed cases exceed population; S clipped at 0",
                      logging.WARNING)
        removed = np.minimum(deaths + recovered, confirmed)
        infectious = confirmed - removed
        susceptible = np.maximum(population - confirmed, 0.0)
        n_days = len(confirmed)
        idx = np.minimum(np.arange(n_days) + latent, n_days - 1)
        exposed = confirmed[idx] - confirmed
        daily = pd.DataFrame({
            "date": data["date"].to_numpy(),
            "day": np.arange(n_days),
            "S": susceptible,
            "E": exposed,
            "I": infectious,
            "R": removed,
        })
        return daily

    def write_processed_files(self, daily, output_dir):
        """Write s.txt, e.txt, i.txt and r.txt (lines: ``date value``).

        Returns a dict mapping compartment name to the written file path.
        """
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        paths = {}
        for column, filename in PROCESSED_FILES.items():
            path = out / filename
            with open(path, "w", encoding="utf-8") as handle:
                for date, value in zip(daily["date"], daily[column]):
                    stamp = pd.Timestamp(date).strftime("%Y-%m-%d")
                    handle.write(f"{stamp} {float(value):.6f}\n")
            paths[column] = str(path)
        return paths
