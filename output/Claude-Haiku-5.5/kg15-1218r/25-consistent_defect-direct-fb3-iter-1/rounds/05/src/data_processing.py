"""Loading, automatic column matching, preprocessing and export of epidemic data."""

from __future__ import annotations

import difflib
import logging
import re
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

# Standard field -> accepted column-name variants (mixed Chinese/English, separators, case).
STANDARD_FIELDS: Dict[str, List[str]] = {
    "date": ["date", "日期", "report_date", "time", "datetime", "day", "Date Time"],
    "cumulative_confirmed": ["cumulative_confirmed", "累计确诊", "累计确诊病例",
                             "confirmed_cumulative", "total_confirmed", "cum_confirmed",
                             "Cumulative Confirmed", "累计确诊人数"],
    "cumulative_deaths": ["cumulative_deaths", "累计死亡", "累计死亡病例",
                          "deaths_cumulative", "total_deaths", "cum deaths", "累计死亡人数"],
    "cumulative_recovered": ["cumulative_recovered", "累计治愈", "累计出院", "累计治愈出院",
                             "recovered_cumulative", "cumulative_discharged",
                             "discharged_cumulative", "累计治愈人数"],
}
NUMERIC_FIELDS = ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
FUZZY_THRESHOLD = 0.8


def normalize_name(name) -> str:
    """Normalise a column name: lower case, no spaces, underscores, hyphens or dots."""
    return re.sub(r"[\s_\-\.]+", "", str(name).strip().lower())


class DataProcessor:
    """Loads COVID-19 case data and derives daily S, E, I, R series."""

    def __init__(self) -> None:
        self.raw_data: Optional[pd.DataFrame] = None
        self.column_mapping: Dict[str, str] = {}
        self.match_log: List[str] = []
        self.mapping_accuracy: float = 0.0
        self.processed: Optional[Dict[str, object]] = None
        self.integrity_issues: List[str] = []

    # ------------------------------------------------------------------ matching
    def match_columns(self, columns) -> Dict[str, str]:
        """Map original column names to standard fields (exact, then fuzzy matching).

        Returns {original_column: standard_field}. Accuracy and a detailed log are
        stored in ``mapping_accuracy`` and ``match_log``.
        """
        self.match_log = []
        mapping: Dict[str, str] = {}
        normalized = {col: normalize_name(col) for col in columns}
        for field, aliases in STANDARD_FIELDS.items():
            alias_norms = [normalize_name(a) for a in aliases]
            chosen, method = None, ""
            for col, norm in normalized.items():
                if col not in mapping and norm in alias_norms:
                    chosen, method = col, "exact"
                    break
            if chosen is None:
                best_col, best_score = None, 0.0
                for col, norm in normalized.items():
                    if col in mapping:
                        continue
                    for alias in alias_norms:
                        score = difflib.SequenceMatcher(None, norm, alias).ratio()
                        if score > best_score:
                            best_col, best_score = col, score
                if best_col is not None and best_score >= FUZZY_THRESHOLD:
                    chosen, method = best_col, f"fuzzy score={best_score:.2f}"
            if chosen is not None:
                mapping[chosen] = field
                self.match_log.append(f"MATCH   '{chosen}' -> {field} ({method})")
            else:
                self.match_log.append(f"MISSING field '{field}': no matching column found")
        matched = len(set(mapping.values()))
        self.mapping_accuracy = matched / len(STANDARD_FIELDS)
        self.match_log.append(
            f"Mapping accuracy: {matched}/{len(STANDARD_FIELDS)} = "
            f"{self.mapping_accuracy * 100:.1f}% (required >= 90%)")
        for line in self.match_log:
            logger.info(line)
        self.column_mapping = mapping
        return mapping

    # ------------------------------------------------------------------- loading
    @staticmethod
    def _read_file(path: Path) -> pd.DataFrame:
        """Read an Excel (.xlsx/.xlsm) or CSV file into a DataFrame."""
        suffix = path.suffix.lower()
        if suffix in (".xlsx", ".xlsm"):
            return pd.read_excel(path, engine="openpyxl")
        if suffix == ".csv":
            try:
                return pd.read_csv(path, encoding="utf-8-sig")
            except UnicodeDecodeError:
                return pd.read_csv(path, encoding="gbk")
        raise ValueError(f"Unsupported file type '{suffix}'")

    def load_raw_data(self, path) -> bool:
        """Load the data file. Returns False (raw_data stays None) on any failure."""
        self.raw_data = None
        file_path = Path(path)
        if not file_path.is_file():
            logger.error("Data file not found: %s", file_path)
            return False
        try:
            frame = self._read_file(file_path)
        except Exception as exc:  # pragma: no cover - depends on file content
            logger.error("Cannot read data file %s: %s", file_path, exc)
            return False
        if frame.empty:
            logger.error("Data file %s contains no rows", file_path)
            return False
        self.match_columns(frame.columns)
        missing = [f for f in STANDARD_FIELDS if f not in self.column_mapping.values()]
        if missing:
            logger.error("Required fields missing from %s: %s", file_path, missing)
            return False
        frame = frame.rename(columns=self.column_mapping)
        cleaned = self._clean(frame)
        if cleaned is None or cleaned.empty:
            logger.error("No valid rows remain after cleaning %s", file_path)
            return False
        self.raw_data = cleaned
        self.integrity_issues = self.check_integrity()
        for issue in self.integrity_issues:
            logger.warning("Integrity issue: %s", issue)
        logger.info("Loaded %d rows from %s", len(cleaned), file_path)
        return True

    def _clean(self, frame: pd.DataFrame) -> Optional[pd.DataFrame]:
        """Parse dates, coerce numbers, repair gaps and sort chronologically."""
        df = frame.copy()
        df["date"] = pd.to_datetime(df["date"], errors="coerce")
        bad_dates = int(df["date"].isna().sum())
        if bad_dates:
            logger.warning("Dropping %d rows with unparseable dates", bad_dates)
        df = df.dropna(subset=["date"])
        for field in NUMERIC_FIELDS:
            df[field] = pd.to_numeric(df[field], errors="coerce")
            bad = int(df[field].isna().sum())
            if bad:
                logger.warning("%s: %d missing/invalid values interpolated", field, bad)
            df[field] = df[field].interpolate(limit_direction="both").fillna(0.0)
            negative = df[field] < 0
            if negative.any():
                logger.warning("%s: %d negative values set to 0", field, int(negative.sum()))
                df.loc[negative, field] = 0.0
        df = (df.sort_values("date")
                .drop_duplicates(subset="date", keep="last")
                .reset_index(drop=True))
        return df

    def check_integrity(self) -> List[str]:
        """Return a list of data integrity problems (empty when the data are clean)."""
        issues: List[str] = []
        if self.raw_data is None:
            return ["no data loaded"]
        df = self.raw_data
        for field in NUMERIC_FIELDS:
            drops = int((df[field].diff().dropna() < 0).sum())
            if drops:
                issues.append(f"{field} decreases on {drops} day(s); cumulative series "
                              "should be non-decreasing")
        removed = df["cumulative_deaths"] + df["cumulative_recovered"]
        over = int((removed > df["cumulative_confirmed"]).sum())
        if over:
            issues.append(f"deaths+recovered exceed confirmed on {over} day(s)")
        if df["date"].duplicated().any():
            issues.append("duplicate dates present")
        return issues

    def save_raw_csv(self, path) -> None:
        """Store the loaded raw data as CSV."""
        if self.raw_data is None:
            raise RuntimeError("No raw data loaded")
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        self.raw_data.to_csv(target, index=False, encoding="utf-8-sig")

    def write_match_log(self, path) -> None:
        """Write the column matching log to a text file."""
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        with open(target, "w", encoding="utf-8") as fh:
            fh.write("Column matching log\n")
            fh.write("\n".join(self.match_log) + "\n")

    # ------------------------------------------------------------- preprocessing
    def preprocess(self, population: float, latent_days: int = 5) -> Dict[str, object]:
        """Derive daily S, E, I, R from the cumulative series.

        I = active cases (confirmed - deaths - recovered).
        R = removed (deaths + recovered).
        E = cases confirmed within the next ``latent_days`` days (exposed approximation).
        S = population - E - I - R (clipped at zero).
        """
        if self.raw_data is None:
            raise RuntimeError("No data loaded; call load_raw_data first")
        if not np.isfinite(population) or population <= 0:
            raise ValueError(f"population must be positive, got {population!r}")
        df = self.raw_data
        confirmed = np.maximum.accumulate(df["cumulative_confirmed"].to_numpy(float))
        deaths = np.maximum.accumulate(df["cumulative_deaths"].to_numpy(float))
        recovered = np.maximum.accumulate(df["cumulative_recovered"].to_numpy(float))
        removed = deaths + recovered
        infectious = np.clip(confirmed - removed, 0.0, None)
        n = len(confirmed)
        future_idx = np.minimum(np.arange(n) + int(latent_days), n - 1)
        exposed = np.clip(confirmed[future_idx] - confirmed, 0.0, None)
        susceptible = np.clip(population - exposed - infectious - removed, 0.0, None)
        self.processed = {
            "dates": df["date"].dt.strftime("%Y-%m-%d").tolist(),
            "S": susceptible,
            "E": exposed,
            "I": infectious,
            "R": removed,
            "N": float(population),
        }
        return self.processed

    def save_processed(self, output_dir) -> None:
        """Write s.txt, i.txt, r.txt and e.txt (date and daily value per line)."""
        if self.processed is None:
            raise RuntimeError("Call preprocess before saving processed data")
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        dates = self.processed["dates"]
        for key, filename in (("S", "s.txt"), ("I", "i.txt"), ("R", "r.txt"), ("E", "e.txt")):
            values = self.processed[key]
            with open(out / filename, "w", encoding="utf-8") as fh:
                fh.write("date\tvalue\n")
                for date, value in zip(dates, values):
                    fh.write(f"{date}\t{value:.2f}\n")
