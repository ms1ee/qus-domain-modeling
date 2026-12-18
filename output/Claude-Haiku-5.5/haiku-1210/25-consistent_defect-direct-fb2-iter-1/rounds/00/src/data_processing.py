"""Loading, column-name matching, preprocessing and export of COVID-19 data."""

from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

HUBEI_POPULATION = 58_500_000

# Canonical field -> accepted column-name variants (mixed Chinese/English,
# underscores, spaces, case differences are all tolerated).
CANONICAL_FIELDS: Dict[str, List[str]] = {
    "date": ["date", "日期", "report_date", "reportdate", "datetime", "time"],
    "cumulative_confirmed": [
        "cumulative_confirmed", "cumulative confirmed", "cumulativeconfirmed",
        "累计确诊", "累计确诊病例", "total_confirmed", "confirmed_cases",
        "confirmed", "确诊", "累计病例",
    ],
    "cumulative_deaths": [
        "cumulative_deaths", "cumulative deaths", "cumulative_death",
        "累计死亡", "死亡", "total_deaths", "deaths", "death",
    ],
    "cumulative_recovered": [
        "cumulative_recovered", "cumulative recovered", "累计治愈", "治愈",
        "累计出院", "出院", "recovered", "discharged", "cured",
        "cumulative_discharged",
    ],
}

STANDARD_COLUMNS = ["date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered"]
NUMERIC_COLUMNS = STANDARD_COLUMNS[1:]


def normalize_column_name(name) -> str:
    """Lower-case a column name and strip spaces, underscores, hyphens and punctuation."""
    text = str(name).strip().lower()
    return re.sub(r"[\s_\-\./()（）]+", "", text)


class DataProcessor:
    """Loads Hubei COVID-19 data and derives daily S, E, I, R series."""

    def __init__(self, population: float = HUBEI_POPULATION):
        self.population = float(population)
        self.raw_data: Optional[pd.DataFrame] = None
        self.column_mapping: Dict[str, str] = {}
        self.match_log: List[str] = []
        self.match_accuracy: float = 0.0
        self.integrity_issues: List[str] = []
        self.processed: Optional[pd.DataFrame] = None

    # ------------------------------------------------------------------
    # Column matching
    # ------------------------------------------------------------------
    def match_columns(self, columns) -> Dict[str, str]:
        """Map original column names to canonical field names.

        Exact matching after normalisation is tried first; a substring match
        (ignoring daily/new-case columns) is used as a fallback. Every decision
        is written to self.match_log and the module logger.
        """
        columns = list(columns)
        normalized = {col: normalize_column_name(col) for col in columns}
        mapping: Dict[str, str] = {}
        log: List[str] = []
        used = set()
        for field, aliases in CANONICAL_FIELDS.items():
            alias_norm = [normalize_column_name(a) for a in aliases]
            chosen, how = None, None
            for col in columns:
                if col not in used and normalized[col] in alias_norm:
                    chosen, how = col, "exact"
                    break
            if chosen is None:
                for col in columns:
                    n = normalized[col]
                    if col in used or any(w in n for w in ("daily", "new", "新增")):
                        continue
                    if any(len(a) >= 5 and a in n for a in alias_norm):
                        chosen, how = col, "substring"
                        break
            if chosen is None:
                log.append(f"[UNMATCHED] field '{field}': no matching column")
                continue
            mapping[chosen] = field
            used.add(chosen)
            log.append(f"[MATCH:{how}] column '{chosen}' -> field '{field}'")
        self.column_mapping = mapping
        self.match_accuracy = len(set(mapping.values())) / len(CANONICAL_FIELDS)
        self.match_log = log
        for line in log:
            logger.info(line)
        logger.info("Column mapping accuracy: %.1f%%", 100.0 * self.match_accuracy)
        return mapping

    # ------------------------------------------------------------------
    # Loading
    # ------------------------------------------------------------------
    @staticmethod
    def _read_table(path: Path) -> pd.DataFrame:
        suffix = path.suffix.lower()
        if suffix in (".xlsx", ".xlsm"):
            return pd.read_excel(path, engine="openpyxl")
        if suffix == ".xls":
            return pd.read_excel(path)
        if suffix == ".csv":
            try:
                return pd.read_csv(path, encoding="utf-8-sig")
            except UnicodeDecodeError:
                return pd.read_csv(path, encoding="gbk")
        raise ValueError(f"Unsupported file type: {suffix}")

    def load_raw_data(self, path) -> bool:
        """Load an Excel or CSV file into self.raw_data.

        Returns False (and leaves raw_data as None) if the file cannot be loaded
        or the required date / confirmed-case columns cannot be found.
        """
        path = Path(path)
        self.raw_data = None
        try:
            if not path.exists():
                logger.error("Data file not found: %s", path)
                return False
            df = self._read_table(path)
        except Exception as exc:  # any read failure is reported, never raised
            logger.error("Failed to read %s: %s", path, exc)
            return False
        if df is None or df.empty:
            logger.error("Data file %s is empty", path)
            return False

        mapping = self.match_columns(df.columns)
        if "date" not in mapping.values() or "cumulative_confirmed" not in mapping.values():
            logger.error("Required columns (date, cumulative confirmed) not found")
            return False
        df = df.rename(columns=mapping)
        present = [c for c in STANDARD_COLUMNS if c in df.columns]
        df = df[present].copy()
        for col in NUMERIC_COLUMNS:
            if col not in df.columns:
                logger.warning("Column '%s' not found; filled with zeros", col)
                df[col] = 0.0

        df["date"] = pd.to_datetime(df["date"], errors="coerce")
        for col in NUMERIC_COLUMNS:
            df[col] = pd.to_numeric(df[col], errors="coerce")
        df = df.dropna(subset=["date"]).sort_values("date").drop_duplicates("date")
        if df.empty:
            logger.error("No valid dates found in %s", path)
            return False
        df[NUMERIC_COLUMNS] = df[NUMERIC_COLUMNS].interpolate(limit_direction="both").fillna(0.0)
        df = df.reset_index(drop=True)[STANDARD_COLUMNS]
        self.raw_data = df
        self.integrity_issues = self.check_integrity()
        return True

    def save_raw_csv(self, path) -> bool:
        """Store the loaded raw table as CSV. Returns False if nothing is loaded."""
        if self.raw_data is None:
            return False
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self.raw_data.to_csv(path, index=False)
        return True

    # ------------------------------------------------------------------
    # Validation
    # ------------------------------------------------------------------
    def check_integrity(self) -> List[str]:
        """Input data integrity checks; returns a list of issue descriptions."""
        issues: List[str] = []
        df = self.raw_data
        if df is None:
            return ["No data loaded"]
        if df["date"].duplicated().any():
            issues.append("Duplicate dates detected")
        for col in NUMERIC_COLUMNS:
            values = df[col].to_numpy(float)
            if np.any(values < 0):
                issues.append(f"Negative values in '{col}' (clipped to 0)")
            if np.any(np.diff(values) < 0):
                issues.append(f"Cumulative series '{col}' decreases (made monotone)")
        removed = df["cumulative_deaths"].to_numpy(float) + df["cumulative_recovered"].to_numpy(float)
        if np.any(removed > df["cumulative_confirmed"].to_numpy(float) + 1e-9):
            issues.append("Deaths + recovered exceed confirmed cases on some dates")
        for issue in issues:
            logger.warning("Data integrity: %s", issue)
        return issues

    # ------------------------------------------------------------------
    # Preprocessing
    # ------------------------------------------------------------------
    def preprocess(self) -> pd.DataFrame:
        """Derive daily S, E, I, R values.

        With C, D, Rc the (monotone) cumulative confirmed, death and recovered counts:
            R = D + Rc                   (removed)
            I = C - D - Rc               (active infectious)
            E = daily new confirmed      (exposed pool approximation, >= 0)
            S = N - C - E                (susceptible; S + E + I + R = N)
        """
        if self.raw_data is None:
            raise RuntimeError("No data loaded; call load_raw_data() first")
        df = self.raw_data
        confirmed = np.maximum.accumulate(np.clip(df["cumulative_confirmed"].to_numpy(float), 0, None))
        deaths = np.maximum.accumulate(np.clip(df["cumulative_deaths"].to_numpy(float), 0, None))
        recovered = np.maximum.accumulate(np.clip(df["cumulative_recovered"].to_numpy(float), 0, None))
        removed = deaths + recovered
        infectious = np.maximum(confirmed - removed, 0.0)
        exposed = np.maximum(np.diff(confirmed, prepend=0.0), 0.0)
        susceptible = np.maximum(self.population - confirmed - exposed, 0.0)
        self.processed = pd.DataFrame({
            "date": df["date"].to_numpy(),
            "S": susceptible,
            "E": exposed,
            "I": infectious,
            "R": removed,
        })
        return self.processed

    def save_standard_files(self, out_dir) -> Dict[str, Path]:
        """Write s.txt, e.txt, i.txt and r.txt (one 'date value' line per day)."""
        if self.processed is None:
            self.preprocess()
        out_dir = Path(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        dates = pd.to_datetime(self.processed["date"]).dt.strftime("%Y-%m-%d").tolist()
        paths: Dict[str, Path] = {}
        for file_stem, column in (("s", "S"), ("e", "E"), ("i", "I"), ("r", "R")):
            path = out_dir / f"{file_stem}.txt"
            with path.open("w", encoding="utf-8") as handle:
                handle.write(f"# Daily {column} values, population N={self.population:.0f}\n")
                handle.write("# date\tvalue\n")
                for day, value in zip(dates, self.processed[column].to_numpy(float)):
                    handle.write(f"{day}\t{value:.4f}\n")
            paths[column] = path
        return paths
