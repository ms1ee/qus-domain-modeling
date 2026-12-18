"""Real-data loading, automatic column matching and preprocessing (Hubei COVID-19 data).

Column matching: every column name is normalised (lower case, spaces/hyphens/dots
replaced by underscores, punctuation removed) and matched against known aliases for
the four required fields. Matching uses three strategies in priority order:
exact alias match, keyword match (including Chinese keywords) and fuzzy similarity.
Each decision is recorded in ``mapping_log``.
"""
from __future__ import annotations

import logging
import re
from difflib import SequenceMatcher
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

REQUIRED_FIELDS = [
    "date",
    "cumulative_confirmed",
    "cumulative_deaths",
    "cumulative_recovered",
]
NUMERIC_FIELDS = ["cumulative_confirmed", "cumulative_deaths", "cumulative_recovered"]

ALIASES: Dict[str, List[str]] = {
    "date": ["date", "datetime", "day", "time", "report_date", "日期", "时间", "报告日期"],
    "cumulative_confirmed": [
        "cumulative_confirmed",
        "confirmed_cumulative",
        "total_confirmed",
        "confirmed_total",
        "confirmed",
        "cum_confirmed",
        "累计确诊",
        "累计确诊病例",
        "确诊累计",
        "累计确诊人数",
    ],
    "cumulative_deaths": [
        "cumulative_deaths",
        "deaths_cumulative",
        "total_deaths",
        "deaths_total",
        "deaths",
        "death",
        "cum_deaths",
        "累计死亡",
        "累计死亡病例",
        "死亡累计",
    ],
    "cumulative_recovered": [
        "cumulative_recovered",
        "recovered_cumulative",
        "total_recovered",
        "recovered_total",
        "recovered",
        "cured",
        "cumulative_discharged",
        "discharged",
        "cum_recovered",
        "累计治愈",
        "累计治愈病例",
        "累计出院",
        "治愈累计",
        "出院累计",
    ],
}

KEYWORDS: Dict[str, tuple] = {
    "date": ("date", "日期", "time"),
    "cumulative_confirmed": ("confirm", "确诊"),
    "cumulative_deaths": ("death", "decease", "死亡"),
    "cumulative_recovered": ("recover", "cure", "discharg", "治愈", "出院"),
}
# Words indicating non-cumulative quantities; such columns must not be matched by keyword.
EXCLUDE_WORDS = ("new", "daily", "increase", "新增", "每日", "current", "active", "现有", "现存", "remaining")
FUZZY_THRESHOLD = 0.75
METHOD_PRIORITY = {"exact": 0, "keyword": 1, "fuzzy": 2}


def normalize_column_name(name) -> str:
    """Normalise a column name for matching.

    Lower-cases the text, converts spaces, hyphens, dots and slashes to underscores,
    removes other punctuation and collapses repeated underscores. Chinese characters
    are preserved.
    """
    text = str(name).strip().lower()
    text = re.sub(r"[\s\-\./\\]+", "_", text)
    text = re.sub(r"[^\w\u4e00-\u9fff]+", "_", text)
    text = re.sub(r"_+", "_", text).strip("_")
    return text


def _keyword_match(norm: str, canonical: str) -> bool:
    if canonical != "date" and any(word in norm for word in EXCLUDE_WORDS):
        return False
    return any(word in norm for word in KEYWORDS[canonical])


class DataProcessor:
    """Loads epidemic data, matches columns, cleans data and computes S/E/I/R series."""

    def __init__(self):
        self.raw_data: Optional[pd.DataFrame] = None
        self.column_mapping: Dict[str, str] = {}
        self.mapping_log: List[str] = []
        self.mapping_accuracy: float = 0.0
        self.integrity_issues: List[str] = []
        self.cleaned_data: Optional[pd.DataFrame] = None
        self.processed: Optional[pd.DataFrame] = None

    # ------------------------------------------------------------------
    # Loading and column matching
    # ------------------------------------------------------------------
    def load_raw_data(self, path) -> bool:
        """Load an Excel or CSV table. Returns False (and keeps raw_data None) on failure."""
        self.raw_data = None
        file_path = Path(path)
        if not file_path.exists():
            logger.error("data file not found: %s", file_path)
            return False
        suffix = file_path.suffix.lower()
        try:
            if suffix in (".xlsx", ".xls"):
                table = pd.read_excel(file_path)
            elif suffix == ".csv":
                table = self._read_csv(file_path)
            else:
                logger.error("unsupported data file format: %s", suffix)
                return False
        except Exception as exc:  # pragma: no cover - depends on file contents
            logger.error("failed to read %s: %s", file_path, exc)
            return False

        if table is None or table.empty:
            logger.error("data file %s contains no rows", file_path)
            return False

        mapping = self.match_columns(list(table.columns))
        self.column_mapping = mapping
        rename = {original: canonical for canonical, original in mapping.items()}
        table = table.rename(columns=rename)
        if "date" in table.columns:
            table["date"] = pd.to_datetime(table["date"], errors="coerce")
        for field in NUMERIC_FIELDS:
            if field in table.columns:
                table[field] = pd.to_numeric(table[field], errors="coerce")
        self.raw_data = table
        logger.info("loaded %d rows x %d columns from %s", table.shape[0], table.shape[1], file_path)
        return True

    @staticmethod
    def _read_csv(path: Path) -> pd.DataFrame:
        try:
            return pd.read_csv(path, encoding="utf-8-sig")
        except UnicodeDecodeError:
            return pd.read_csv(path, encoding="gbk")

    def match_columns(self, columns) -> Dict[str, str]:
        """Map canonical field names to original column names.

        Returns a dict {canonical_field: original_column}. Detailed decisions are
        logged and stored in ``self.mapping_log``; ``self.mapping_accuracy`` is the
        fraction of required fields that were matched.
        """
        alias_norm = {
            canon: {normalize_column_name(a) for a in aliases} for canon, aliases in ALIASES.items()
        }
        candidates = []
        for col in columns:
            norm = normalize_column_name(col)
            if not norm:
                continue
            for canon in REQUIRED_FIELDS:
                if norm in alias_norm[canon]:
                    candidates.append((METHOD_PRIORITY["exact"], -1.0, canon, col, "exact"))
                    continue
                if _keyword_match(norm, canon):
                    candidates.append((METHOD_PRIORITY["keyword"], -0.9, canon, col, "keyword"))
                score = max(SequenceMatcher(None, norm, alias).ratio() for alias in alias_norm[canon])
                if score >= FUZZY_THRESHOLD:
                    candidates.append((METHOD_PRIORITY["fuzzy"], -score, canon, col, "fuzzy"))

        candidates.sort(key=lambda c: (c[0], c[1]))
        mapping: Dict[str, str] = {}
        used_columns = set()
        self.mapping_log = []
        for _, neg_score, canon, col, method in candidates:
            if canon in mapping or col in used_columns:
                continue
            mapping[canon] = col
            used_columns.add(col)
            line = f"column {col!r} -> {canon} [{method}, score {-neg_score:.2f}]"
            self.mapping_log.append(line)
            logger.info("column match: %s", line)

        for col in columns:
            if col not in used_columns:
                line = f"column {col!r} not mapped to a required field"
                self.mapping_log.append(line)
                logger.info("column match: %s", line)
        for canon in REQUIRED_FIELDS:
            if canon not in mapping:
                line = f"required field {canon} NOT matched"
                self.mapping_log.append(line)
                logger.warning("column match: %s", line)

        matched = sum(1 for f in REQUIRED_FIELDS if f in mapping)
        self.mapping_accuracy = matched / len(REQUIRED_FIELDS)
        summary = f"mapping accuracy: {self.mapping_accuracy:.0%} ({matched}/{len(REQUIRED_FIELDS)} fields)"
        self.mapping_log.append(summary)
        logger.info(summary)
        if self.mapping_accuracy < 0.9:
            logger.warning("mapping accuracy below the 90%% target")
        return mapping

    # ------------------------------------------------------------------
    # Integrity checks and cleaning
    # ------------------------------------------------------------------
    @staticmethod
    def check_integrity(table: pd.DataFrame) -> List[str]:
        """Report missing values, negative counts and decreasing cumulative counts."""
        issues: List[str] = []
        if table.empty:
            return ["table contains no rows"]
        for field in REQUIRED_FIELDS:
            if field not in table.columns:
                issues.append(f"missing field {field}")
                continue
            missing = int(table[field].isna().sum())
            if missing:
                issues.append(f"{field}: {missing} missing or invalid values")
        for field in NUMERIC_FIELDS:
            if field in table.columns:
                negatives = int((table[field] < 0).sum())
                if negatives:
                    issues.append(f"{field}: {negatives} negative values")
        if "date" in table.columns:
            ordered = table.dropna(subset=["date"]).sort_values("date")
            for field in NUMERIC_FIELDS:
                if field in ordered.columns:
                    decreases = int((ordered[field].diff() < 0).sum())
                    if decreases:
                        issues.append(f"{field}: {decreases} decreases in a cumulative series")
        return issues

    def clean(self) -> pd.DataFrame:
        """Clean the matched fields: drop invalid dates, sort, fill gaps and enforce monotonicity."""
        if self.raw_data is None:
            raise ValueError("no data loaded; call load_raw_data first")
        missing = [f for f in REQUIRED_FIELDS if f not in self.raw_data.columns]
        if missing:
            raise ValueError(f"required fields missing from data: {missing}; mapping={self.column_mapping}")

        table = self.raw_data[REQUIRED_FIELDS].copy()
        table["date"] = pd.to_datetime(table["date"], errors="coerce")
        for field in NUMERIC_FIELDS:
            table[field] = pd.to_numeric(table[field], errors="coerce")
        self.integrity_issues = self.check_integrity(table)
        for issue in self.integrity_issues:
            logger.warning("integrity: %s", issue)

        table = table.dropna(subset=["date"]).sort_values("date")
        table = table.drop_duplicates(subset="date", keep="last")
        table[NUMERIC_FIELDS] = table[NUMERIC_FIELDS].ffill().bfill().fillna(0.0)
        for field in NUMERIC_FIELDS:
            values = table[field].to_numpy(dtype=float)
            negative = values < 0
            if negative.any():
                logger.warning("%s: replacing %d negative values with 0", field, int(negative.sum()))
                values = np.where(negative, 0.0, values)
            table[field] = np.maximum.accumulate(values)
        table = table.reset_index(drop=True)
        if table.empty:
            raise ValueError("no valid rows remain after cleaning")
        self.cleaned_data = table
        return table

    # ------------------------------------------------------------------
    # Compartment computation
    # ------------------------------------------------------------------
    def compute_compartments(self, population: float = 58_500_000, latent_days: int = 5) -> pd.DataFrame:
        """Compute daily S, E, I and R.

        Definitions (documented approximations):
            active   = cumulative_confirmed - cumulative_deaths - cumulative_recovered
            E        = min(active, sum of new confirmed cases over the last latent_days days)
            I        = active - E
            R        = cumulative_deaths + cumulative_recovered
            S        = population - E - I - R (clipped at 0)
        """
        if population is None or not np.isfinite(population) or population <= 0:
            raise ValueError(f"population must be a positive finite number, got {population}")
        if latent_days < 1:
            raise ValueError("latent_days must be at least 1")
        table = self.cleaned_data if self.cleaned_data is not None else self.clean()

        confirmed = table["cumulative_confirmed"].to_numpy(dtype=float)
        deaths = table["cumulative_deaths"].to_numpy(dtype=float)
        recovered = table["cumulative_recovered"].to_numpy(dtype=float)

        new_confirmed = np.maximum(np.diff(confirmed, prepend=confirmed[0]), 0.0)
        recent = pd.Series(new_confirmed).rolling(int(latent_days), min_periods=1).sum().to_numpy()
        active = np.maximum(confirmed - deaths - recovered, 0.0)
        E = np.minimum(recent, active)
        I = active - E
        R = deaths + recovered
        S_raw = population - (E + I + R)
        if np.min(S_raw) < 0:
            logger.warning("population %.0f is too small for the data; S clipped at 0", population)
        S = np.maximum(S_raw, 0.0)

        self.processed = pd.DataFrame(
            {
                "date": table["date"].to_numpy(),
                "S": S,
                "E": E,
                "I": I,
                "R": R,
                "new_confirmed": new_confirmed,
            }
        )
        return self.processed

    def get_observed_arrays(self) -> Dict[str, np.ndarray]:
        """Return the processed S, E, I, R arrays and the date strings."""
        if self.processed is None:
            raise ValueError("compartments not computed; call compute_compartments first")
        dates = pd.to_datetime(self.processed["date"])
        return {
            "S": self.processed["S"].to_numpy(dtype=float),
            "E": self.processed["E"].to_numpy(dtype=float),
            "I": self.processed["I"].to_numpy(dtype=float),
            "R": self.processed["R"].to_numpy(dtype=float),
            "dates": [d.strftime("%Y-%m-%d") for d in dates],
        }

    # ------------------------------------------------------------------
    # Output
    # ------------------------------------------------------------------
    def save_raw_csv(self, path) -> Path:
        """Save the loaded raw table as CSV."""
        if self.raw_data is None:
            raise ValueError("no raw data to save")
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self.raw_data.to_csv(path, index=False)
        return path

    def write_compartment_files(self, out_dir) -> List[Path]:
        """Write s.txt, e.txt, i.txt and r.txt (tab-separated: date, value)."""
        if self.processed is None:
            raise ValueError("compartments not computed; call compute_compartments first")
        out_dir = Path(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        observed = self.get_observed_arrays()
        written = []
        for key, filename in (("S", "s.txt"), ("E", "e.txt"), ("I", "i.txt"), ("R", "r.txt")):
            path = out_dir / filename
            lines = ["date\tvalue"]
            lines.extend(f"{d}\t{v:.6f}" for d, v in zip(observed["dates"], observed[key]))
            path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            written.append(path)
        return written
