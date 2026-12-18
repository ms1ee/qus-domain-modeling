"""Loading, automatic field matching, cleaning and compartment derivation of
Hubei Province COVID-19 data."""

from __future__ import annotations

import difflib
import logging
import re
from pathlib import Path
from typing import Dict, List, Optional, Sequence

import numpy as np
import pandas as pd

import config as project_config
import validation

logger = logging.getLogger(__name__)

REQUIRED_FIELDS = validation.REQUIRED_FIELDS
COUNT_FIELDS = ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
FUZZY_THRESHOLD = 0.75

# Aliases of the standard fields (matching is case-, space-, underscore- and
# language-insensitive).
STANDARD_FIELDS: Dict[str, Sequence[str]] = {
    "date": ("date", "日期", "时间", "time", "report_date", "report_time", "dt"),
    "cumulative_confirmed": (
        "cumulative_confirmed", "cumulative confirmed", "confirmed_cumulative",
        "total_confirmed", "cum_confirmed", "累计确诊", "累计确诊病例", "累计确诊人数",
        "确诊累计", "confirmed", "确诊", "确诊病例", "total confirmed",
    ),
    "cumulative_deaths": (
        "cumulative_deaths", "cumulative deaths", "deaths_cumulative", "total_deaths",
        "cum_deaths", "累计死亡", "累计死亡病例", "死亡累计", "deaths", "death", "死亡",
        "死亡病例", "total deaths",
    ),
    "cumulative_recovered": (
        "cumulative_recovered", "cumulative recovered", "recovered_cumulative",
        "total_recovered", "cum_recovered", "累计治愈", "累计出院", "出院累计",
        "累计治愈出院", "recovered", "discharged", "discharges", "discharge", "cured",
        "治愈", "出院",
    ),
}

# Columns that hold daily (non-cumulative) increments are never matched.
EXCLUDE_TOKENS = ("新增", "daily", "new_", "_new", "increment", "rate", "percent")


def _normalize(name) -> str:
    """Lower-case, strip and unify separators (spaces, hyphens, dots, slashes)."""
    text = str(name).strip().lower()
    text = re.sub(r"[\s\-\./\\()（）]+", "_", text)
    text = re.sub(r"_+", "_", text).strip("_")
    return text


def _is_excluded(normalized: str) -> bool:
    return any(token in normalized for token in EXCLUDE_TOKENS)


class DataProcessor:
    """Reads the epidemic table, matches its columns and derives S, E, I, R."""

    def __init__(self):
        self.raw_data: Optional[pd.DataFrame] = None
        self.processed_data: Optional[pd.DataFrame] = None
        self.column_mapping: Dict[str, str] = {}
        self.match_log: List[str] = []
        self.mapping_accuracy: float = 0.0
        self.source_path: Optional[Path] = None

    # ------------------------------------------------------------------
    # Loading and column matching
    # ------------------------------------------------------------------
    def match_columns(self, columns: Sequence) -> Dict[str, str]:
        """Map original column names to standard field names.

        Strategy per standard field: exact alias match -> substring match ->
        fuzzy (difflib) match. Returns {original_column: standard_name}.
        Every decision is appended to ``self.match_log``.
        """
        mapping: Dict[str, str] = {}
        self.match_log = []
        matched = 0
        for std_name, aliases in STANDARD_FIELDS.items():
            alias_norm = [_normalize(a) for a in aliases]
            candidates = [c for c in columns if c not in mapping]
            chosen, method = None, ""
            for col in candidates:
                if _normalize(col) in alias_norm:
                    chosen, method = col, "exact alias match"
                    break
            if chosen is None:
                for col in candidates:
                    norm = _normalize(col)
                    if std_name != "date" and _is_excluded(norm):
                        continue
                    hits = [a for a in alias_norm if len(a) >= 2 and a in norm]
                    if hits:
                        chosen = col
                        method = f"substring match on '{max(hits, key=len)}'"
                        break
            if chosen is None:
                best_score, best_col = 0.0, None
                for col in candidates:
                    norm = _normalize(col)
                    if std_name != "date" and _is_excluded(norm):
                        continue
                    score = max(difflib.SequenceMatcher(None, norm, a).ratio()
                                for a in alias_norm)
                    if score > best_score:
                        best_score, best_col = score, col
                if best_col is not None and best_score >= FUZZY_THRESHOLD:
                    chosen = best_col
                    method = f"fuzzy match (score {best_score:.2f})"
            if chosen is None:
                self.match_log.append(f"[UNMATCHED] standard field '{std_name}': no column found")
            else:
                mapping[chosen] = std_name
                matched += 1
                self.match_log.append(f"[MATCHED] '{chosen}' -> '{std_name}' via {method}")
        self.mapping_accuracy = matched / len(STANDARD_FIELDS)
        for line in self.match_log:
            logger.info(line)
        logger.info("column mapping accuracy: %.0f%%", 100.0 * self.mapping_accuracy)
        return mapping

    def load_raw_data(self, path) -> bool:
        """Load an Excel (or CSV) file. Returns False and leaves raw_data None on failure."""
        self.raw_data = None
        self.source_path = Path(path)
        if not self.source_path.is_file():
            logger.error("raw data file not found: %s", self.source_path)
            return False
        suffix = self.source_path.suffix.lower()
        try:
            if suffix in (".xlsx", ".xlsm", ".xls"):
                df = pd.read_excel(self.source_path)
            elif suffix == ".csv":
                df = pd.read_csv(self.source_path)
            else:
                logger.error("unsupported data file type: %s", suffix)
                return False
        except Exception as exc:  # noqa: BLE001 - any loader failure is reported
            logger.error("failed to read %s: %s", self.source_path, exc)
            return False
        if df is None or df.empty:
            logger.error("data file %s contains no rows", self.source_path)
            return False
        self.column_mapping = self.match_columns(list(df.columns))
        df = df.rename(columns=self.column_mapping)
        for issue in validation.check_input_integrity(df):
            logger.warning("input integrity: %s", issue)
        self.raw_data = df
        return True

    # ------------------------------------------------------------------
    # Preprocessing
    # ------------------------------------------------------------------
    def preprocess(self, population: Optional[float] = None,
                   latent_days: Optional[int] = None) -> pd.DataFrame:
        """Clean the key fields and derive daily S, E, I, R compartments.

        Definitions (documented assumptions):
          R(t) = cumulative deaths + cumulative recovered
          I(t) = cumulative confirmed - R(t)                 (active infections)
          E(t) = cumulative confirmed(t + latent_days) - cumulative confirmed(t)
                 (cases that will be confirmed within the latent period)
          S(t) = N - E(t) - I(t) - R(t)
        """
        if self.raw_data is None:
            raise ValueError("no raw data loaded; call load_raw_data() first")
        defaults = project_config.DEFAULT_CONFIG["data"]
        population = float(population if population is not None else defaults["population"])
        latent_days = int(latent_days if latent_days is not None else defaults["latent_days"])
        missing = [f for f in REQUIRED_FIELDS if f not in self.raw_data.columns]
        if missing:
            raise ValueError(f"missing key fields in raw data: {', '.join(missing)}")

        df = self.raw_data[list(REQUIRED_FIELDS)].copy()
        df["date"] = pd.to_datetime(df["date"], errors="coerce")
        invalid = df["date"].isna()
        if invalid.any():
            logger.warning("dropping %d rows with invalid dates", int(invalid.sum()))
            df = df[~invalid]
        for col in COUNT_FIELDS:
            df[col] = pd.to_numeric(df[col], errors="coerce")
        df = df.sort_values("date").drop_duplicates("date", keep="last").reset_index(drop=True)
        if df.empty:
            raise ValueError("no valid rows remain after cleaning")
        df[list(COUNT_FIELDS)] = df[list(COUNT_FIELDS)].interpolate(limit_direction="both").fillna(0.0)
        for col in COUNT_FIELDS:
            df[col] = df[col].clip(lower=0.0).cummax()

        n = len(df)
        confirmed = df["cumulative_confirmed"].to_numpy(dtype=float)
        removed = (df["cumulative_deaths"] + df["cumulative_recovered"]).to_numpy(dtype=float)
        future_idx = np.minimum(np.arange(n) + latent_days, n - 1)
        exposed = np.clip(confirmed[future_idx] - confirmed, 0.0, None)
        infectious = np.clip(confirmed - removed, 0.0, None)
        recovered = removed
        susceptible = np.clip(population - exposed - infectious - recovered, 0.0, None)

        df["S"] = susceptible
        df["E"] = exposed
        df["I"] = infectious
        df["R"] = recovered
        df["daily_new_confirmed"] = df["cumulative_confirmed"].diff().fillna(0.0).clip(lower=0.0)

        for issue in validation.check_result_consistency(
                {"S": susceptible, "E": exposed, "I": infectious, "R": recovered}, population):
            logger.warning("derived compartments: %s", issue)
        self.processed_data = df
        return df

    def get_series(self) -> Dict[str, np.ndarray]:
        """Return daily arrays: time, S, E, I, R."""
        if self.processed_data is None:
            raise ValueError("preprocess() must be called before get_series()")
        df = self.processed_data
        return {
            "time": np.arange(len(df), dtype=float),
            "S": df["S"].to_numpy(dtype=float),
            "E": df["E"].to_numpy(dtype=float),
            "I": df["I"].to_numpy(dtype=float),
            "R": df["R"].to_numpy(dtype=float),
        }

    def write_compartment_files(self, output_dir=None) -> Dict[str, Path]:
        """Write standardised tab-separated files s.txt, i.txt, r.txt, e.txt."""
        if self.processed_data is None:
            raise ValueError("preprocess() must be called before writing files")
        out = Path(output_dir) if output_dir is not None else project_config.PROCESSED_DATA_DIR
        out.mkdir(parents=True, exist_ok=True)
        df = self.processed_data
        paths: Dict[str, Path] = {}
        for filename, column in (("s.txt", "S"), ("i.txt", "I"), ("r.txt", "R"), ("e.txt", "E")):
            path = out / filename
            frame = pd.DataFrame({
                "date": df["date"].dt.strftime("%Y-%m-%d"),
                "value": df[column].round(4),
            })
            frame.to_csv(path, sep="\t", index=False)
            paths[column] = path
        return paths
