"""Loading, column matching and preprocessing of the Hubei COVID-19 data.

Pipeline:
    1. load_raw_data()          read Excel/CSV, match column names, clean values
    2. compute_daily_series()   derive daily S, E, I, R series
    3. write_standard_files()   write s.txt, i.txt, r.txt, e.txt
"""

import difflib
import logging
import os
import re
from dataclasses import dataclass

import numpy as np
import pandas as pd

from utils import write_csv, write_lines

logger = logging.getLogger(__name__)

# Standard field -> accepted raw column aliases (Chinese, English, mixed).
STANDARD_FIELDS = {
    "date": ["date", "日期", "report_date", "dt", "统计日期", "报告日期"],
    "cumulative_confirmed": [
        "cumulative_confirmed", "cumulative confirmed", "累计确诊", "累计确诊病例",
        "confirmed_total", "total_confirmed", "cum_confirmed", "ConfirmedCumulative",
    ],
    "cumulative_deaths": [
        "cumulative_deaths", "cumulative deaths", "累计死亡", "累计死亡病例",
        "total_deaths", "cum_deaths", "deaths",
    ],
    "cumulative_recovered": [
        "cumulative_recovered", "cumulative recovered", "累计治愈", "累计出院",
        "cumulative_discharged", "cum_recovered", "discharges", "recovered",
    ],
}
REQUIRED_FIELDS = ("date", "cumulative_confirmed")
MATCH_THRESHOLD = 0.8
MIN_MATCH_ACCURACY = 0.9
LATENT_DAYS_DEFAULT = 5


@dataclass
class ColumnMapping:
    """Mapping from a raw column name to a standard field."""

    raw_column: str
    standard_field: str
    match_accuracy: float
    method: str


def normalize_name(name):
    """Normalise a column name: lower case, no spaces, underscores, dashes or dots."""
    text = str(name).strip().lower()
    return re.sub(r"[\s_\-\./]+", "", text)


class DataProcessor:
    """Loads epidemic data and produces daily compartment series."""

    def __init__(self):
        self.raw_data = None
        self.column_mappings = []
        self.matching_accuracy = 0.0
        self.source_file = None
        self.integrity_notes = []
        self.processed = None

    # ------------------------------------------------------------------ matching
    def match_columns(self, columns):
        """Match raw column names to standard fields.

        Exact matches after normalisation score 1.0; otherwise a similarity
        ratio is used (threshold ``MATCH_THRESHOLD``). Returns a dict
        mapping standard field -> ColumnMapping and logs every decision.
        """
        candidates = []
        for raw in columns:
            norm_raw = normalize_name(raw)
            for field, aliases in STANDARD_FIELDS.items():
                best, method = 0.0, "fuzzy"
                for alias in aliases:
                    norm_alias = normalize_name(alias)
                    if norm_raw == norm_alias:
                        best, method = 1.0, "exact"
                        break
                    ratio = difflib.SequenceMatcher(None, norm_raw, norm_alias).ratio()
                    if ratio > best:
                        best, method = ratio, "fuzzy"
                if best >= MATCH_THRESHOLD:
                    candidates.append((best, method, str(raw), field))

        candidates.sort(key=lambda item: item[0], reverse=True)
        mappings, used_raw = {}, set()
        for score, method, raw, field in candidates:
            if field in mappings or raw in used_raw:
                continue
            mappings[field] = ColumnMapping(raw, field, score, method)
            used_raw.add(raw)

        for field in STANDARD_FIELDS:
            if field in mappings:
                mapping = mappings[field]
                logger.info("Column match: '%s' -> %s (accuracy %.2f, %s)",
                            mapping.raw_column, field, mapping.match_accuracy,
                            mapping.method)
            else:
                logger.warning("Column match: no raw column found for '%s'", field)
        for raw in columns:
            if str(raw) not in used_raw:
                logger.debug("Column '%s' is not used", raw)

        self.column_mappings = list(mappings.values())
        self.matching_accuracy = len(mappings) / float(len(STANDARD_FIELDS))
        logger.info("Column matching accuracy: %.0f%%", 100 * self.matching_accuracy)
        if self.matching_accuracy < MIN_MATCH_ACCURACY:
            logger.warning("Column matching accuracy below %.0f%%",
                           100 * MIN_MATCH_ACCURACY)
        return mappings

    # ------------------------------------------------------------------ loading
    def load_raw_data(self, path):
        """Load an Excel or CSV file. Returns False (raw_data stays None) on failure."""
        self.raw_data = None
        try:
            if not os.path.isfile(path):
                logger.error("Data file not found: %s", path)
                return False
            ext = os.path.splitext(path)[1].lower()
            if ext in (".xlsx", ".xlsm"):
                frame = pd.read_excel(path, engine="openpyxl")
            elif ext == ".csv":
                frame = pd.read_csv(path)
            else:
                logger.error("Unsupported data file format: %s", ext)
                return False
        except Exception as exc:  # pandas raises many exception types
            logger.error("Failed to read %s: %s", path, exc)
            return False

        if frame.empty:
            logger.error("Data file %s contains no rows", path)
            return False

        logger.info("Loaded %d rows x %d columns from %s", frame.shape[0],
                    frame.shape[1], path)
        mappings = self.match_columns(list(frame.columns))
        missing = [field for field in REQUIRED_FIELDS if field not in mappings]
        if missing:
            logger.error("Required fields missing from data: %s", ", ".join(missing))
            return False

        data = pd.DataFrame(index=frame.index)
        for field in STANDARD_FIELDS:
            if field in mappings:
                data[field] = frame[mappings[field].raw_column]
            else:
                data[field] = np.nan
                note = f"field '{field}' missing; filled with 0"
                self.integrity_notes.append(note)
                logger.warning(note)

        rows_before = len(data)
        data["date"] = pd.to_datetime(data["date"], errors="coerce")
        data = data.dropna(subset=["date"])
        dropped = rows_before - len(data)
        if dropped:
            note = f"dropped {dropped} rows with invalid dates"
            self.integrity_notes.append(note)
            logger.warning(note)

        numeric = [field for field in STANDARD_FIELDS if field != "date"]
        for field in numeric:
            data[field] = pd.to_numeric(data[field], errors="coerce")
            bad = int(data[field].isna().sum())
            if bad:
                note = f"{field}: {bad} missing/invalid values filled by forward fill"
                self.integrity_notes.append(note)
                logger.warning(note)

        data = data.sort_values("date").drop_duplicates("date", keep="last")
        data[numeric] = data[numeric].ffill().fillna(0.0)
        for field in numeric:
            decreases = int((data[field].diff() < 0).sum())
            if decreases:
                note = f"{field}: {decreases} decreasing cumulative values corrected"
                self.integrity_notes.append(note)
                logger.warning(note)
            data[field] = data[field].cummax()

        self.raw_data = data.reset_index(drop=True)
        self.source_file = path
        return True

    def dataset_info(self):
        """Return basic information about the loaded dataset."""
        if self.raw_data is None:
            return {"loaded": False}
        return {
            "loaded": True,
            "source": self.source_file,
            "rows": int(self.raw_data.shape[0]),
            "columns": int(self.raw_data.shape[1]),
            "matching_accuracy": self.matching_accuracy,
        }

    def save_raw_csv(self, path):
        """Store the cleaned raw table as CSV."""
        if self.raw_data is None:
            raise RuntimeError("no raw data loaded")
        return write_csv(path, self.raw_data)

    # ------------------------------------------------------------- preprocessing
    def compute_daily_series(self, population, latent_days=LATENT_DAYS_DEFAULT):
        """Compute daily S, E, I, R series and store them in ``self.processed``.

        Definitions (cumulative confirmed C, deaths D, recovered Rc):
            I(t) = C(t) - D(t) - Rc(t)           currently infectious
            R(t) = D(t) + Rc(t)                  removed
            E(t) = C(t + L) - C(t)               cases confirmed within the
                                                  latent window L (exposed proxy)
            S(t) = N - E(t) - I(t) - R(t)        susceptible remainder
        """
        if self.raw_data is None:
            raise RuntimeError("no raw data loaded; call load_raw_data() first")
        if population <= 0:
            raise ValueError("population must be positive")
        frame = self.raw_data
        n = len(frame)
        lag = max(int(latent_days), 0)

        confirmed = frame["cumulative_confirmed"].to_numpy(dtype=float)
        removed = (frame["cumulative_deaths"] + frame["cumulative_recovered"]).to_numpy(dtype=float)
        infectious = np.clip(confirmed - removed, 0.0, None)
        recovered = removed
        future_index = np.minimum(np.arange(n) + lag, n - 1)
        exposed = np.clip(confirmed[future_index] - confirmed, 0.0, None)
        susceptible = np.clip(population - exposed - infectious - recovered, 0.0, None)
        new_confirmed = np.diff(confirmed, prepend=confirmed[0])

        self.processed = pd.DataFrame({
            "date": frame["date"].to_numpy(),
            "S": susceptible,
            "E": exposed,
            "I": infectious,
            "R": recovered,
            "new_confirmed": new_confirmed,
        })
        return self.processed

    def observed_arrays(self):
        """Return the processed S, E, I, R series as numpy arrays."""
        if self.processed is None:
            raise RuntimeError("daily series not computed")
        return {col: self.processed[col].to_numpy(dtype=float) for col in ("S", "E", "I", "R")}

    def write_standard_files(self, out_dir):
        """Write s.txt, i.txt, r.txt and e.txt (date and value per line)."""
        if self.processed is None:
            raise RuntimeError("daily series not computed")
        paths = {}
        for file_name, column in (("s.txt", "S"), ("i.txt", "I"),
                                  ("r.txt", "R"), ("e.txt", "E")):
            lines = [f"date\t{column}"]
            for date, value in zip(self.processed["date"], self.processed[column]):
                lines.append(f"{pd.Timestamp(date):%Y-%m-%d}\t{value:.4f}")
            paths[file_name] = write_lines(os.path.join(out_dir, file_name), lines)
        return paths
