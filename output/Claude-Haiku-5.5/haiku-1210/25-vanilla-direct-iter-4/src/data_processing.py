"""Real-data loading, column matching, validation and preprocessing.

Pipeline: load Excel -> match column names -> validate -> clean ->
compute daily S, E, I, R -> write standardised text files.
"""
import logging
import re
from pathlib import Path

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

STANDARD_FIELDS = ("date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")

FIELD_SYNONYMS = {
    "date": ["date", "日期", "报告日期", "统计日期", "time", "datetime", "day"],
    "cumulative_confirmed": [
        "cumulative_confirmed", "cumulative confirmed", "total confirmed",
        "confirmed cumulative", "累计确诊", "累计确诊病例", "确诊累计", "确诊",
        "confirmed", "total_confirmed", "cumulative cases",
    ],
    "cumulative_deaths": [
        "cumulative_deaths", "cumulative deaths", "累计死亡", "死亡累计", "死亡",
        "deaths", "total_deaths", "death",
    ],
    "cumulative_recovered": [
        "cumulative_recovered", "cumulative recovered", "累计治愈", "治愈累计",
        "累计出院", "出院累计", "治愈", "出院", "recovered", "discharged",
        "cumulative_discharged", "cured",
    ],
}

# Columns containing these tokens are daily increments, not cumulative totals.
EXCLUDE_TOKENS = ("new", "daily", "新增", "每日", "当日", "日增")

PROCESSED_FILES = {"S": "s.txt", "I": "i.txt", "R": "r.txt", "E": "e.txt"}


def normalize_name(name):
    """Normalise a column name: lower case, no spaces/underscores/punctuation."""
    return re.sub(r"[\s_\-./()（）:：]+", "", str(name)).lower()


class DataProcessor:
    """Load, validate and preprocess Hubei COVID-19 cumulative data."""

    def __init__(self):
        self.raw_data = None
        self.clean_frame = None
        self.column_mapping = {}
        self.mapping_log = []
        self.mapping_accuracy = 0.0
        self.validation_issues = []
        self.compartments = None
        self.dates = None
        self.source_path = None

    # ------------------------------------------------------------------ loading
    def load_raw_data(self, path):
        """Load an Excel file and map its columns to the standard field names.

        Returns False (with ``raw_data`` left as None) if the file cannot be loaded.
        """
        self.raw_data = None
        path = Path(path)
        if not path.exists():
            logger.error("raw data file not found: %s", path)
            return False
        try:
            frame = pd.read_excel(path, engine="openpyxl")
        except Exception as exc:  # pragma: no cover - depends on file content
            logger.error("failed to read %s: %s", path, exc)
            return False
        if frame is None or frame.empty:
            logger.error("raw data file %s contains no rows", path)
            return False

        self.source_path = path
        self.column_mapping = self.match_columns(list(frame.columns))
        rename = {original: standard for standard, original in self.column_mapping.items()}
        self.raw_data = frame.rename(columns=rename)
        logger.info("loaded %d rows x %d columns from %s", len(frame), frame.shape[1], path)
        return True

    # ----------------------------------------------------------- column matching
    def match_columns(self, columns):
        """Match raw column names to standard fields.

        Strategy per field: (1) exact match after normalisation (case, underscores,
        spaces and punctuation ignored); (2) fuzzy containment of a known synonym,
        excluding daily-increment columns. Every decision is written to
        ``self.mapping_log``.
        """
        mapping = {}
        used = set()
        self.mapping_log = []
        for field in STANDARD_FIELDS:
            synonyms = FIELD_SYNONYMS[field]
            normalised_syn = {normalize_name(s) for s in synonyms}
            found = None
            for column in columns:
                if column not in used and normalize_name(column) in normalised_syn:
                    found = (column, "exact", normalize_name(column))
                    break
            if found is None:
                best = None
                for column in columns:
                    if column in used:
                        continue
                    ncol = normalize_name(column)
                    if any(token in ncol for token in EXCLUDE_TOKENS):
                        continue
                    for synonym in synonyms:
                        nsyn = normalize_name(synonym)
                        if nsyn and nsyn in ncol and (best is None or len(nsyn) > best[2]):
                            best = (column, "fuzzy", len(nsyn))
                if best is not None:
                    found = best
            if found is not None:
                mapping[field] = found[0]
                used.add(found[0])
                message = f"matched '{found[0]}' -> '{field}' ({found[1]})"
            else:
                message = f"no column matched for field '{field}'"
            self.mapping_log.append(message)
            logger.info("column mapping: %s", message)

        self.mapping_accuracy = len(mapping) / len(STANDARD_FIELDS)
        self.mapping_log.append(
            f"mapping accuracy: {self.mapping_accuracy * 100:.1f}% "
            f"({len(mapping)}/{len(STANDARD_FIELDS)} fields)"
        )
        logger.info("column mapping accuracy: %.1f%%", self.mapping_accuracy * 100)
        return mapping

    def write_mapping_log(self, path):
        """Write the detailed column-matching log to a text file."""
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("Column matching log\n")
            handle.write("\n".join(self.mapping_log) + "\n")
        return path

    # ---------------------------------------------------------------- validation
    def validate_dataset(self, expected_rows=77):
        """Input data integrity checks. Returns a dict with ``passed`` and ``issues``."""
        if self.raw_data is None:
            raise ValueError("no data loaded; call load_raw_data() first")
        frame = self.raw_data
        issues = []
        for field in STANDARD_FIELDS:
            if field not in frame.columns:
                issues.append(f"missing required field '{field}'")
        if len(frame) != expected_rows:
            issues.append(f"row count {len(frame)} differs from expected {expected_rows}")
        if "date" in frame.columns:
            parsed = pd.to_datetime(frame["date"], errors="coerce")
            bad_dates = int(parsed.isna().sum())
            if bad_dates:
                issues.append(f"{bad_dates} date values could not be parsed")
            duplicates = int(parsed.dropna().duplicated().sum())
            if duplicates:
                issues.append(f"{duplicates} duplicated dates")
        for field in STANDARD_FIELDS[1:]:
            if field not in frame.columns:
                continue
            raw = frame[field]
            numeric = pd.to_numeric(raw, errors="coerce")
            non_numeric = int(numeric.isna().sum() - raw.isna().sum())
            if non_numeric:
                issues.append(f"{non_numeric} non-numeric values in '{field}'")
            if int(raw.isna().sum()):
                issues.append(f"{int(raw.isna().sum())} missing values in '{field}'")
            negatives = int((numeric < 0).sum())
            if negatives:
                issues.append(f"{negatives} negative values in '{field}'")
        self.validation_issues = issues
        for issue in issues:
            logger.warning("data validation: %s", issue)
        return {"passed": not issues, "issues": issues}

    # ---------------------------------------------------------------- cleaning
    def clean_data(self):
        """Parse dates, coerce numbers, repair gaps and enforce monotone cumulative totals."""
        if self.raw_data is None:
            raise ValueError("no data loaded; call load_raw_data() first")
        missing = [f for f in STANDARD_FIELDS if f not in self.raw_data.columns]
        if missing:
            raise ValueError(f"cannot clean data, missing fields: {missing}")

        frame = self.raw_data[list(STANDARD_FIELDS)].copy()
        frame["date"] = pd.to_datetime(frame["date"], errors="coerce")
        dropped = int(frame["date"].isna().sum())
        if dropped:
            logger.warning("dropping %d rows with unparseable dates", dropped)
        frame = frame.dropna(subset=["date"])
        frame = frame.drop_duplicates(subset="date", keep="first")
        frame = frame.sort_values("date").reset_index(drop=True)

        for field in STANDARD_FIELDS[1:]:
            series = pd.to_numeric(frame[field], errors="coerce")
            filled = int(series.isna().sum())
            series = series.interpolate(limit_direction="both").fillna(0.0)
            negatives = int((series < 0).sum())
            series = series.clip(lower=0.0)
            values = np.maximum.accumulate(series.to_numpy(dtype=float))
            if filled or negatives:
                logger.warning("'%s': repaired %d missing and %d negative values", field, filled, negatives)
            frame[field] = values

        self.clean_frame = frame
        self.dates = frame["date"].dt.strftime("%Y-%m-%d").tolist()
        return frame

    # ------------------------------------------------------------ compartments
    def compute_compartments(self, population, latent_days=5.0):
        """Derive daily S, E, I, R arrays from the cleaned cumulative data.

        I = C - D - R_cum (active cases), R = D + R_cum (removed),
        E = new confirmed cases * latent_days (estimated latent population),
        S = N - C - E (so that S + E + I + R = N).
        """
        if self.clean_frame is None:
            raise ValueError("data not cleaned; call clean_data() first")
        population = float(population)
        if population <= 0:
            raise ValueError(f"population must be positive, got {population}")
        if latent_days < 0:
            raise ValueError(f"latent_days must be non-negative, got {latent_days}")

        confirmed = self.clean_frame["cumulative_confirmed"].to_numpy(dtype=float)
        deaths = self.clean_frame["cumulative_deaths"].to_numpy(dtype=float)
        recovered = self.clean_frame["cumulative_recovered"].to_numpy(dtype=float)

        active_raw = confirmed - deaths - recovered
        negative_active = int((active_raw < 0).sum())
        if negative_active:
            logger.warning("%d days with deaths+recovered > confirmed; active clipped to 0", negative_active)
        infected = np.clip(active_raw, 0.0, None)
        removed = deaths + recovered
        new_cases = np.clip(np.diff(confirmed, prepend=confirmed[0]), 0.0, None)
        exposed = new_cases * latent_days
        susceptible = np.clip(population - confirmed - exposed, 0.0, None)

        self.compartments = {"S": susceptible, "E": exposed, "I": infected, "R": removed}
        return self.compartments

    def write_processed(self, output_dir):
        """Write s.txt, i.txt, r.txt, e.txt (tab-separated date and value)."""
        if self.compartments is None or self.dates is None:
            raise ValueError("compartments not computed; call compute_compartments() first")
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        written = []
        for key, filename in PROCESSED_FILES.items():
            path = output_dir / filename
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(f"date\t{key}\n")
                for date, value in zip(self.dates, self.compartments[key]):
                    handle.write(f"{date}\t{value:.4f}\n")
            written.append(path)
        logger.info("wrote processed data files to %s", output_dir)
        return written

    def get_series(self):
        """Return the daily compartment arrays (dict with S, E, I, R)."""
        if self.compartments is None:
            raise ValueError("compartments not computed")
        return {key: value.copy() for key, value in self.compartments.items()}
