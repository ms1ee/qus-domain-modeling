"""Real-data loading, automatic column matching, preprocessing and export.

The Hubei COVID-19 workbook (data/epidemic_data.xlsx) may use mixed Chinese and
English headers, underscores, spaces or different capitalisation. Column names
are normalised (lower case, all punctuation, spaces and underscores removed)
and matched against a synonym table by exact match, containment, or string
similarity. Matches are assigned greedily by score, one column per field.
"""

import difflib
import logging
import os
import re
from dataclasses import dataclass

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

HUBEI_POPULATION = 58_500_000
STANDARD_FIELDS = ("date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
REQUIRED_FIELDS = ("date", "cumulative_confirmed")
MATCH_THRESHOLD = 0.6
CONTAINMENT_SCORE = 0.85

SYNONYMS = {
    "date": ["date", "日期", "时间", "time", "report_date", "reportdate", "day", "统计日期", "报告日期"],
    "cumulative_confirmed": [
        "cumulative_confirmed", "cumulativeconfirmed", "cumulative confirmed", "累计确诊",
        "累计确诊病例", "confirmed", "total_confirmed", "totalconfirmed", "确诊", "确诊病例",
        "cum_confirmed",
    ],
    "cumulative_deaths": [
        "cumulative_deaths", "cumulativedeaths", "cumulative deaths", "累计死亡", "死亡",
        "死亡人数", "deaths", "death", "total_deaths", "cum_deaths", "累计死亡病例",
    ],
    "cumulative_recovered": [
        "cumulative_recovered", "cumulativerecovered", "累计治愈", "治愈", "出院",
        "累计出院", "discharges", "discharge", "recovered", "cured", "cum_recovered",
        "累计出院病例", "累计治愈病例",
    ],
}


@dataclass
class FieldMapping:
    """Mapping from a source column to a standard field."""

    sourceColumnName: str
    standardFieldName: str
    matchAccuracy: float


def normalize_name(name):
    """Normalise a column name: lower case, without spaces, underscores and punctuation."""
    return re.sub(r"[\W_]+", "", str(name).strip()).lower()


def similarity_score(source, target):
    """Similarity between two normalised names in [0, 1]."""
    if not source or not target:
        return 0.0
    if source == target:
        return 1.0
    score = difflib.SequenceMatcher(None, source, target).ratio()
    if len(target) >= 3 and (target in source or source in target):
        score = max(score, CONTAINMENT_SCORE)
    return score


class DataProcessor:
    """Loads Hubei epidemic data and derives daily S, E, I, R compartments."""

    def __init__(self, population=HUBEI_POPULATION):
        self.population = float(population)
        self.raw_data = None
        self.original_data = None
        self.source_path = None
        self.field_mappings = []
        self.mapping_accuracy = 0.0
        self.match_log = []
        self.compartments = None
        self.compartment_dates = None

    # ------------------------------------------------------------------
    # loading and column matching
    # ------------------------------------------------------------------
    def load_raw_data(self, path):
        """Load an Excel or CSV file and standardise its key fields.

        Returns
        -------
        bool
            True on success. False (with ``raw_data`` left as None) if the file
            cannot be read or a required field cannot be matched.
        """
        self.raw_data = None
        if not path or not os.path.isfile(path):
            logger.error("data file not found: %s", path)
            return False
        extension = os.path.splitext(path)[1].lower()
        try:
            if extension in (".xlsx", ".xls"):
                frame = pd.read_excel(path)
            elif extension == ".csv":
                frame = pd.read_csv(path)
            else:
                logger.error("unsupported data file format: %s", extension)
                return False
        except Exception as exc:  # pandas raises several exception types
            logger.error("failed to read %s: %s", path, exc)
            return False

        if frame is None or frame.empty:
            logger.error("data file %s contains no rows", path)
            return False

        self.original_data = frame.copy()
        self.field_mappings = self.match_columns(frame.columns)
        mapped = {mapping.standardFieldName: mapping.sourceColumnName for mapping in self.field_mappings}
        self.mapping_accuracy = len(mapped) / float(len(STANDARD_FIELDS))

        missing = [field for field in REQUIRED_FIELDS if field not in mapped]
        if missing:
            logger.error("required fields could not be matched: %s", ", ".join(missing))
            return False

        standard = pd.DataFrame(index=frame.index)
        standard["date"] = pd.to_datetime(frame[mapped["date"]], errors="coerce")
        for field in STANDARD_FIELDS[1:]:
            if field in mapped:
                standard[field] = pd.to_numeric(frame[mapped[field]], errors="coerce")
            else:
                logger.warning("field %s not found; filled with zeros", field)
                standard[field] = 0.0

        cleaned = self._clean_frame(standard)
        if cleaned.empty:
            logger.error("no valid rows remain after cleaning %s", path)
            return False

        self.raw_data = cleaned.reset_index(drop=True)
        self.source_path = path
        return True

    def match_columns(self, columns):
        """Match source column names to standard fields.

        Each match is logged. Returns a list of :class:`FieldMapping`.
        """
        self.match_log = []
        candidates = []
        for column in columns:
            normalized = normalize_name(column)
            for field, synonyms in SYNONYMS.items():
                score = max(similarity_score(normalized, normalize_name(name)) for name in synonyms)
                if score >= MATCH_THRESHOLD:
                    candidates.append((score, str(column), field))

        candidates.sort(key=lambda item: -item[0])
        used_columns = set()
        used_fields = set()
        mappings = []
        for score, column, field in candidates:
            if column in used_columns or field in used_fields:
                continue
            used_columns.add(column)
            used_fields.add(field)
            mappings.append(FieldMapping(column, field, round(float(score), 3)))
            self.match_log.append(f"matched column '{column}' -> '{field}' (score {score:.2f})")

        for field in STANDARD_FIELDS:
            if field not in used_fields:
                self.match_log.append(f"no source column matched standard field '{field}'")
        for column in columns:
            if str(column) not in used_columns:
                self.match_log.append(f"source column '{column}' was not used")
        for line in self.match_log:
            logger.info(line)
        return mappings

    def _clean_frame(self, frame):
        """Drop invalid dates, sort, interpolate gaps and enforce cumulative monotonicity."""
        initial_rows = len(frame)
        frame = frame.dropna(subset=["date"]).sort_values("date")
        frame = frame.drop_duplicates(subset=["date"], keep="last").copy()
        if len(frame) < initial_rows:
            logger.warning("%d rows dropped (invalid or duplicate dates)", initial_rows - len(frame))

        for field in STANDARD_FIELDS[1:]:
            missing = int(frame[field].isna().sum())
            if missing:
                logger.warning("%d missing values in %s interpolated", missing, field)
            values = frame[field].interpolate(limit_direction="both").fillna(0.0).to_numpy(dtype=float)
            if np.any(values < 0):
                logger.warning("negative values in %s clipped to zero", field)
                values = np.clip(values, 0.0, None)
            frame[field] = np.maximum.accumulate(values)
        return frame

    # ------------------------------------------------------------------
    # preprocessing
    # ------------------------------------------------------------------
    def compute_compartments(self, incubation_days=5):
        """Derive daily S, E, I and R series from the cumulative data.

        - I = cumulative confirmed - cumulative deaths - cumulative recovered (active cases)
        - R = cumulative deaths + cumulative recovered (removed)
        - E = cases confirmed within the next ``incubation_days`` days (approximation of
          people infected but not yet confirmed/infectious)
        - S = N - E - I - R (clipped at zero)
        """
        if self.raw_data is None:
            raise RuntimeError("no data loaded; call load_raw_data() first")
        confirmed = self.raw_data["cumulative_confirmed"].to_numpy(dtype=float)
        deaths = self.raw_data["cumulative_deaths"].to_numpy(dtype=float)
        recovered = self.raw_data["cumulative_recovered"].to_numpy(dtype=float)
        count = confirmed.size

        infectious = np.clip(confirmed - deaths - recovered, 0.0, None)
        removed = deaths + recovered
        lead = max(int(incubation_days), 1)
        ahead = np.minimum(np.arange(count) + lead, count - 1)
        exposed = np.clip(confirmed[ahead] - confirmed, 0.0, None)
        susceptible = np.clip(self.population - exposed - infectious - removed, 0.0, None)

        self.compartments = {"S": susceptible, "E": exposed, "I": infectious, "R": removed}
        self.compartment_dates = self.raw_data["date"].to_numpy()
        return self.compartments

    def write_processed_files(self, out_dir):
        """Write s.txt, e.txt, i.txt and r.txt (one daily value per line)."""
        if self.compartments is None:
            raise RuntimeError("compute_compartments() must run before writing files")
        os.makedirs(out_dir, exist_ok=True)
        paths = []
        for key, filename in (("S", "s.txt"), ("E", "e.txt"), ("I", "i.txt"), ("R", "r.txt")):
            path = os.path.join(out_dir, filename)
            values = self.compartments[key]
            header = (
                f"Daily values of compartment {key}; population N={self.population:.0f}; "
                f"{values.size} days; source={self.source_path}"
            )
            np.savetxt(path, values, fmt="%.4f", header=header)
            paths.append(path)
        return paths

    def save_raw_csv(self, path):
        """Save the raw table (as read from the source file) to CSV."""
        frame = self.original_data if self.original_data is not None else self.raw_data
        if frame is None:
            raise RuntimeError("no data loaded")
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        frame.to_csv(path, index=False, encoding="utf-8-sig")
        return path
