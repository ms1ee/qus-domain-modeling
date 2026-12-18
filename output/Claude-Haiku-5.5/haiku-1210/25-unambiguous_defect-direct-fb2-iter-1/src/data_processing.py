"""Load, match, clean and convert Hubei COVID-19 data into S, E, I, R series."""

from __future__ import annotations

import logging
import re
from pathlib import Path

import numpy as np
import pandas as pd

from config import write_text_file
from validation import check_consistency, check_count, check_positive

logger = logging.getLogger(__name__)

DEFAULT_POPULATION = 58_500_000  # Hubei Province population (approximate)
STANDARD_FIELDS = ("date", "cumulative_confirmed", "cumulative_deaths",
                   "cumulative_recovered")
REQUIRED_FIELDS = ("date", "cumulative_confirmed")
FIELD_ALIASES = {
    "date": ["date", "report_date", "time", "日期", "报告日期", "统计日期"],
    "cumulative_confirmed": ["cumulative_confirmed", "cumulative_confirmed_cases",
                             "total_confirmed", "confirmed", "confirmed_cases",
                             "累计确诊", "累计确诊病例", "确诊"],
    "cumulative_deaths": ["cumulative_deaths", "total_deaths", "deaths", "death",
                          "累计死亡", "累计死亡病例", "死亡"],
    "cumulative_recovered": ["cumulative_recovered", "total_recovered", "recovered",
                             "cured", "discharged", "cumulative_discharged",
                             "累计治愈", "累计出院", "治愈", "出院"],
}
_NORMALISE_PATTERN = re.compile(r"[\s_\-\(\)（）/\.]+")


def normalise_name(name) -> str:
    """Normalise a column name: drop separators/spaces and lower-case it."""
    return _NORMALISE_PATTERN.sub("", str(name)).lower()


def match_columns(columns, aliases: dict | None = None) -> tuple[dict, list[str]]:
    """Map standard field names to actual column names.

    First tries exact matches on normalised names, then partial (substring)
    matches for aliases of at least four characters. Returns the mapping and a
    list of log lines describing every decision.
    """
    aliases = aliases or FIELD_ALIASES
    norm_cols = {col: normalise_name(col) for col in columns}
    mapping: dict[str, object] = {}
    log: list[str] = []
    used: set = set()
    for field, names in aliases.items():
        alias_norm = [normalise_name(a) for a in names]
        found, how = None, ""
        for col, ncol in norm_cols.items():
            if col not in used and ncol in alias_norm:
                found, how = col, "exact"
                break
        if found is None:
            for col, ncol in norm_cols.items():
                if col in used or not ncol:
                    continue
                if any(len(a) >= 4 and a in ncol for a in alias_norm):
                    found, how = col, "partial"
                    break
        if found is not None:
            mapping[field] = found
            used.add(found)
            log.append(f"matched column '{found}' -> {field} ({how})")
        else:
            log.append(f"no column matched standard field '{field}'")
    return mapping, log


class DataProcessor:
    """Loads Excel case data and derives daily S, E, I, R compartments."""

    def __init__(self, population: float = DEFAULT_POPULATION, latent_days: int = 5):
        self.population = check_positive("population", population)
        self.latent_days = check_count("latent_days", latent_days, 1)
        self.raw_data: pd.DataFrame | None = None
        self.processed: pd.DataFrame | None = None
        self.column_map: dict = {}
        self.match_log: list[str] = []
        self.quality_log: list[str] = []

    def load_raw_data(self, path) -> bool:
        """Load the Excel file. Returns False (raw_data stays None) on failure."""
        self.raw_data = None
        path = Path(path)
        if not path.exists():
            logger.error("Data file not found: %s", path)
            return False
        try:
            df = pd.read_excel(path, engine="openpyxl")
        except Exception as exc:  # any read/parse failure is reported, not raised
            logger.error("Could not read Excel file %s: %s", path, exc)
            return False
        if df.empty:
            logger.error("Data file %s contains no rows", path)
            return False

        mapping, log = match_columns(df.columns)
        self.column_map = mapping
        self.match_log = log
        for line in log:
            logger.info("Column matching: %s", line)

        missing = [f for f in REQUIRED_FIELDS if f not in mapping]
        if missing:
            logger.error("Required fields missing from data: %s", missing)
            return False

        out = pd.DataFrame()
        out["date"] = pd.to_datetime(df[mapping["date"]], errors="coerce")
        for field in STANDARD_FIELDS[1:]:
            if field in mapping:
                out[field] = pd.to_numeric(df[mapping[field]], errors="coerce")
            else:
                out[field] = np.nan
                logger.warning("Field %s not found; it will be treated as 0", field)

        n_bad_dates = int(out["date"].isna().sum())
        if n_bad_dates:
            self.quality_log.append(f"dropped {n_bad_dates} rows with invalid dates")
        out = (out.dropna(subset=["date"]).sort_values("date")
               .drop_duplicates("date", keep="last").reset_index(drop=True))
        if out.empty:
            logger.error("No valid rows after date parsing")
            return False

        for field in STANDARD_FIELDS[1:]:
            n_missing = int(out[field].isna().sum())
            if n_missing:
                self.quality_log.append(f"{field}: filled {n_missing} missing values")
                out[field] = out[field].ffill().fillna(0.0)
            n_neg = int((out[field] < 0).sum())
            if n_neg:
                self.quality_log.append(f"{field}: clipped {n_neg} negative values")
                out[field] = out[field].clip(lower=0.0)
            cumulative = out[field].cummax()
            n_dec = int((cumulative != out[field]).sum())
            if n_dec:
                self.quality_log.append(f"{field}: corrected {n_dec} decreasing cumulative values")
                out[field] = cumulative

        for line in self.quality_log:
            logger.info("Data quality: %s", line)
        self.raw_data = out
        return True

    def compute_daily_compartments(self) -> pd.DataFrame:
        """Derive daily S, E, I, R from cumulative counts.

        * I (active infectious) = cumulative confirmed - deaths - recovered.
        * R (removed)           = deaths + recovered.
        * E (exposed, heuristic) = new confirmed cases in the next ``latent_days``
          days, i.e. infections expected to be detected within the latent window.
        * S = N - E - I - R (clipped at zero).
        """
        if self.raw_data is None:
            raise ValueError("no raw data loaded")
        df = self.raw_data
        confirmed = df["cumulative_confirmed"].to_numpy(dtype=float)
        deaths = df["cumulative_deaths"].to_numpy(dtype=float)
        recovered = df["cumulative_recovered"].to_numpy(dtype=float)
        n = len(df)

        active = np.clip(confirmed - deaths - recovered, 0.0, None)
        removed = deaths + recovered
        new_cases = np.clip(np.diff(confirmed, prepend=confirmed[0]), 0.0, None)
        exposed = np.zeros(n)
        for t in range(n):
            exposed[t] = new_cases[t + 1:t + 1 + self.latent_days].sum()
        exposed = np.minimum(exposed, np.clip(self.population - active - removed, 0.0, None))
        susceptible = np.clip(self.population - exposed - active - removed, 0.0, None)

        self.processed = pd.DataFrame({
            "date": df["date"].to_numpy(),
            "S": susceptible,
            "E": exposed,
            "I": active,
            "R": removed,
        })
        return self.processed

    def validate_processed(self) -> list[str]:
        """Consistency check of the derived compartments; returns issue strings."""
        if self.processed is None:
            return ["processed data not computed"]
        return check_consistency(
            {k: self.processed[k].to_numpy(dtype=float) for k in ("S", "E", "I", "R")},
            self.population,
        )

    def save_processed(self, out_dir) -> dict[str, Path]:
        """Write s.txt, e.txt, i.txt and r.txt (one value per line)."""
        if self.processed is None:
            raise ValueError("processed data not computed")
        out_dir = Path(out_dir)
        paths = {}
        for file_key, column in (("s", "S"), ("i", "I"), ("r", "R"), ("e", "E")):
            values = self.processed[column].to_numpy(dtype=float)
            text = "\n".join(f"{v:.6f}" for v in values) + "\n"
            paths[file_key] = write_text_file(out_dir / f"{file_key}.txt", text)
        return paths
