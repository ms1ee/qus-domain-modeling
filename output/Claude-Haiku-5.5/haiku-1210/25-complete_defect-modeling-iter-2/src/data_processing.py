"""Loading, validating and preprocessing of Hubei Province COVID-19 records."""

from __future__ import annotations

import logging
from pathlib import Path

import numpy as np
import pandas as pd

from config import HUBEI_POPULATION, LATENT_WINDOW_DAYS, PROCESSED_DATA_DIR
from validation import check_consistency

logger = logging.getLogger(__name__)

KEY_FIELDS = ("date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
NUMERIC_FIELDS = ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")

# Keywords (English and Chinese) used to identify the columns of the Excel file.
COLUMN_KEYWORDS = {
    "date": ("date", "日期", "时间"),
    "cumulative_confirmed": ("confirm", "确诊"),
    "cumulative_deaths": ("death", "死亡", "died"),
    "cumulative_recovered": ("discharg", "recover", "出院", "治愈", "cure"),
}
EXCLUDED_KEYWORDS = ("new", "新增", "daily", "incre")   # daily increments, not cumulative
PREFERRED_KEYWORDS = ("cumul", "累计", "total")           # cumulative columns


def _match_column(columns, keywords) -> object | None:
    """Return the best column name whose label contains one of ``keywords``."""
    candidates = []
    for column in columns:
        label = str(column).lower()
        if any(k in label for k in keywords) and not any(e in label for e in EXCLUDED_KEYWORDS):
            candidates.append(column)
    if not candidates:
        return None
    preferred = [c for c in candidates
                 if any(p in str(c).lower() for p in PREFERRED_KEYWORDS)]
    return (preferred or candidates)[0]


class DataProcessor:
    """Reads the raw epidemic table and derives daily S, E, I, R compartments."""

    def __init__(self):
        self.raw_data: pd.DataFrame | None = None
        self.source_path: Path | None = None
        self.column_mapping: dict[str, object] = {}
        self.compartments: dict[str, np.ndarray] | None = None
        self.issues: list[str] = []

    # ------------------------------------------------------------------
    # Loading and cleaning
    # ------------------------------------------------------------------
    def _map_columns(self, frame: pd.DataFrame) -> dict[str, object | None]:
        """Identify the key columns of the raw table."""
        mapping: dict[str, object | None] = {}
        for key, keywords in COLUMN_KEYWORDS.items():
            mapping[key] = _match_column(frame.columns, keywords)
        if mapping["date"] is None and len(frame.columns) > 0:
            logger.warning("no date column recognised; using the first column")
            mapping["date"] = frame.columns[0]
        return mapping

    def load_raw_data(self, path) -> bool:
        """Load the Excel file and standardise the key fields.

        Returns False (leaving ``raw_data`` as None) if the file cannot be loaded, the
        required columns are missing, or the data are unusable.
        """
        self.raw_data = None
        self.issues = []
        file_path = Path(path)
        try:
            if not file_path.is_file():
                raise FileNotFoundError(f"file not found: {file_path}")
            if file_path.suffix.lower() not in (".xlsx", ".xlsm", ".xls"):
                raise ValueError(f"unsupported file type: {file_path.suffix}")
            frame = pd.read_excel(file_path)
        except (OSError, ValueError, ImportError) as exc:
            logger.error("cannot load raw data %s: %s", file_path, exc)
            return False
        except Exception as exc:  # pandas/openpyxl may raise library-specific errors
            logger.error("unexpected error reading %s: %s", file_path, exc)
            return False

        if frame.empty:
            logger.error("raw data file %s contains no rows", file_path)
            return False

        self.column_mapping = self._map_columns(frame)
        missing = [k for k in NUMERIC_FIELDS if self.column_mapping.get(k) is None]
        if missing:
            logger.error("required columns not found: %s", ", ".join(missing))
            return False

        cleaned = self._clean(frame, self.column_mapping)
        if cleaned is None:
            return False
        self.raw_data = cleaned
        self.source_path = file_path
        logger.info("loaded %d valid records from %s", len(cleaned), file_path)
        return True

    def _clean(self, frame: pd.DataFrame, mapping: dict) -> pd.DataFrame | None:
        """Standardise column names, types and value ranges; log every correction."""
        date_column = frame[mapping["date"]]
        if pd.api.types.is_numeric_dtype(date_column):
            parsed = pd.to_datetime(date_column, unit="D", origin="1899-12-30",
                                    errors="coerce")
        else:
            parsed = pd.to_datetime(date_column, errors="coerce")
        out = pd.DataFrame({"date": parsed})
        for key in NUMERIC_FIELDS:
            out[key] = pd.to_numeric(frame[mapping[key]], errors="coerce")

        bad_dates = int(out["date"].isna().sum())
        if bad_dates:
            self.issues.append(f"{bad_dates} rows with invalid dates were dropped")
            logger.warning("%d rows with invalid dates were dropped", bad_dates)
        out = out.dropna(subset=["date"]).sort_values("date")
        duplicates = int(out.duplicated(subset=["date"]).sum())
        if duplicates:
            self.issues.append(f"{duplicates} duplicate dates were removed")
            logger.warning("%d duplicate dates removed", duplicates)
        out = out.drop_duplicates(subset=["date"], keep="last")

        for key in NUMERIC_FIELDS:
            missing = int(out[key].isna().sum())
            if missing:
                self.issues.append(f"{key}: {missing} missing values interpolated")
                logger.warning("%s: %d missing values interpolated", key, missing)
                out[key] = out[key].interpolate(limit_direction="both")
            if out[key].isna().any():
                logger.error("%s contains values that cannot be recovered", key)
                return None
            negatives = int((out[key] < 0).sum())
            if negatives:
                self.issues.append(f"{key}: {negatives} negative values set to 0")
                logger.warning("%s: %d negative values set to 0", key, negatives)
                out[key] = out[key].clip(lower=0)
            decreases = int((out[key].diff() < 0).sum())
            if decreases:
                self.issues.append(f"{key}: {decreases} decreasing cumulative values fixed")
                logger.warning("%s: %d decreasing cumulative values fixed", key, decreases)
                out[key] = out[key].cummax()

        if len(out) < 2:
            logger.error("at least two valid daily records are required")
            return None
        return out.reset_index(drop=True)

    # ------------------------------------------------------------------
    # Compartment computation
    # ------------------------------------------------------------------
    def compute_daily_compartments(self, population: float = HUBEI_POPULATION,
                                   latent_window: int = LATENT_WINDOW_DAYS
                                   ) -> dict[str, np.ndarray]:
        """Derive daily S, E, I, R values from the cumulative records.

        * I(t) = cumulative confirmed - deaths - discharged (active cases)
        * R(t) = deaths + discharged (removed cases)
        * E(t) = new confirmed cases over the next ``latent_window`` days (cases exposed on
          day t that surface after the incubation period)
        * S(t) = N - E(t) - I(t) - R(t)
        """
        if self.raw_data is None:
            raise RuntimeError("no data loaded; call load_raw_data() first")
        if population <= 0:
            raise ValueError("population must be positive")
        if latent_window < 1:
            raise ValueError("latent_window must be at least 1 day")

        confirmed = self.raw_data["cumulative_confirmed"].to_numpy(dtype=float)
        deaths = self.raw_data["cumulative_deaths"].to_numpy(dtype=float)
        discharged = self.raw_data["cumulative_recovered"].to_numpy(dtype=float)

        removed = deaths + discharged
        active = np.clip(confirmed - removed, 0.0, None)
        new_cases = np.diff(confirmed, prepend=confirmed[0])
        n = confirmed.size
        exposed = np.zeros(n)
        for t in range(n):
            exposed[t] = new_cases[t + 1:t + 1 + latent_window].sum()

        susceptible = population - exposed - active - removed
        if np.any(susceptible < 0):
            logger.warning("S(t) became negative for %d days and was clipped at 0",
                           int(np.sum(susceptible < 0)))
            self.issues.append("S(t) clipped at zero on some days")
            susceptible = np.clip(susceptible, 0.0, None)

        compartments = {"S": susceptible, "E": exposed, "I": active, "R": removed}
        issues = check_consistency(compartments, None)
        for issue in issues:
            logger.warning("compartment check: %s", issue)
        self.issues.extend(issues)
        self.compartments = compartments
        return compartments

    def save_compartments(self, directory=PROCESSED_DATA_DIR,
                          compartments: dict[str, np.ndarray] | None = None) -> dict[str, Path]:
        """Write the daily S, I, R, E values as text files (one value per line)."""
        data = compartments if compartments is not None else self.compartments
        if data is None:
            raise RuntimeError("no compartments computed; nothing to save")
        target = Path(directory)
        target.mkdir(parents=True, exist_ok=True)
        paths: dict[str, Path] = {}
        for key, filename in (("S", "s.txt"), ("I", "i.txt"), ("R", "r.txt"), ("E", "e.txt")):
            path = target / filename
            np.savetxt(path, np.asarray(data[key], dtype=float), fmt="%.4f")
            paths[key] = path
        logger.info("processed compartment files written to %s", target)
        return paths
