"""Loading, column-name matching and preprocessing of Hubei COVID-19 data."""
from __future__ import annotations

import difflib
import logging
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Union

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

# Standard field -> accepted column-name variants (mixed Chinese / English,
# underscore / space separated, any case).
STANDARD_FIELDS: Dict[str, List[str]] = {
    "date": ["date", "日期", "report_date", "statistic_date", "时间", "统计日期", "dt"],
    "cumulative_confirmed": ["cumulative_confirmed", "累计确诊", "累计确诊病例",
                             "confirmed_cumulative", "total_confirmed", "cum confirmed",
                             "cumulative confirmed cases", "确诊累计"],
    "cumulative_deaths": ["cumulative_deaths", "累计死亡", "累计死亡病例", "deaths",
                          "deaths_cumulative", "total_deaths", "cumulative death"],
    "cumulative_recovered": ["cumulative_recovered", "累计治愈", "累计出院", "出院",
                             "discharged_cumulative", "cumulative_discharges",
                             "total_recovered", "cumulative recovered", "recovered"],
}
NUMERIC_FIELDS = ["cumulative_confirmed", "cumulative_deaths", "cumulative_recovered"]
FUZZY_THRESHOLD = 0.8


def normalize_name(name: object) -> str:
    """Normalise a column name: NFKC, lower case, drop spaces/underscores/punctuation."""
    text = unicodedata.normalize("NFKC", str(name)).strip().lower()
    return re.sub(r"[\s_\-./()]+", "", text)


@dataclass
class ColumnMapping:
    """One source column and the standard field it was matched to."""

    source_column: str
    standard_name: Optional[str]
    matched: bool
    score: float
    method: str


class ColumnMapper:
    """Matches source column names to standard field names and logs the result."""

    def __init__(self) -> None:
        self.mappings: List[ColumnMapping] = []
        self.mapping_accuracy: float = 0.0

    @staticmethod
    def _score(ncol: str, nalias: str) -> tuple:
        if not ncol or not nalias:
            return 0.0, ""
        if ncol == nalias:
            return 1.0, "exact"
        shorter, longer = sorted((ncol, nalias), key=len)
        if len(shorter) >= 2 and shorter in longer:
            return 0.9, "substring"
        ratio = difflib.SequenceMatcher(None, ncol, nalias).ratio()
        if ratio >= FUZZY_THRESHOLD:
            return ratio, "fuzzy"
        return 0.0, ""

    def map_columns(self, columns) -> Dict[str, str]:
        """Return {standard_name: source_column} for the matched columns."""
        columns = [str(c) for c in columns]
        candidates = []
        for col in columns:
            ncol = normalize_name(col)
            for std, aliases in STANDARD_FIELDS.items():
                best = (0.0, "")
                for alias in aliases:
                    score = self._score(ncol, normalize_name(alias))
                    if score[0] > best[0]:
                        best = score
                if best[0] > 0:
                    candidates.append((best[0], col, std, best[1]))
        candidates.sort(key=lambda c: c[0], reverse=True)

        mapping: Dict[str, str] = {}
        used = set()
        self.mappings = []
        for score, col, std, method in candidates:
            if std in mapping or col in used:
                continue
            mapping[std] = col
            used.add(col)
            self.mappings.append(ColumnMapping(col, std, True, round(score, 3), method))
        for col in columns:
            if col not in used:
                self.mappings.append(ColumnMapping(col, None, False, 0.0, "unmatched"))
        self.mapping_accuracy = len(mapping) / len(STANDARD_FIELDS)
        for std in STANDARD_FIELDS:
            if std not in mapping:
                logger.warning("no source column matched standard field '%s'", std)
        return mapping

    def log_lines(self) -> List[str]:
        """Human-readable matching log."""
        lines = ["Column matching log",
                 f"mapping accuracy: {self.mapping_accuracy:.1%}"]
        for item in self.mappings:
            if item.matched:
                lines.append(f"MATCH   '{item.source_column}' -> {item.standard_name} "
                             f"(method={item.method}, score={item.score})")
            else:
                lines.append(f"UNMATCH '{item.source_column}' -> no standard field")
        return lines

    def write_log(self, path: Union[str, Path]) -> None:
        """Write the matching log to a text file."""
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("\n".join(self.log_lines()) + "\n", encoding="utf-8")


class DataProcessor:
    """Loads epidemic data and derives daily S, E, I, R compartments."""

    def __init__(self, population: float = 58_500_000, incubation_days: int = 5) -> None:
        if population <= 0:
            raise ValueError("population must be positive")
        if incubation_days <= 0:
            raise ValueError("incubation_days must be positive")
        self.population = float(population)
        self.incubation_days = int(incubation_days)
        self.raw_data: Optional[pd.DataFrame] = None
        self.raw_source: Optional[pd.DataFrame] = None
        self.source_path: Optional[Path] = None
        self.column_mapper = ColumnMapper()
        self.integrity_issues: List[str] = []
        self.compartments: Optional[pd.DataFrame] = None

    def load_raw_data(self, path: Union[str, Path]) -> bool:
        """Load an Excel or CSV file and standardise its key columns.

        Returns:
            True on success; False (raw_data stays None) if the file cannot be loaded.
        """
        self.raw_data = None
        file_path = Path(path)
        try:
            if not file_path.is_file():
                raise FileNotFoundError(f"no such file: {file_path}")
            if file_path.suffix.lower() == ".csv":
                raw = pd.read_csv(file_path)
            else:
                raw = pd.read_excel(file_path, engine="openpyxl")
        except Exception as exc:  # noqa: BLE001 - any loading failure means False
            logger.error("cannot load data file %s: %s", file_path, exc)
            return False
        if raw.empty:
            logger.error("data file %s contains no rows", file_path)
            return False
        self.source_path = file_path
        self.raw_source = raw.copy()
        mapping = self.column_mapper.map_columns(raw.columns)
        try:
            self.raw_data = self._standardize(raw, mapping)
        except Exception as exc:  # noqa: BLE001
            logger.error("cannot standardise data from %s: %s", file_path, exc)
            self.raw_data = None
            return False
        logger.info("loaded %d rows from %s (mapping accuracy %.0f%%)",
                    len(self.raw_data), file_path, 100 * self.column_mapper.mapping_accuracy)
        return True

    def _standardize(self, raw: pd.DataFrame, mapping: Dict[str, str]) -> pd.DataFrame:
        """Build the standard frame and apply integrity checks."""
        if "date" not in mapping:
            raise ValueError("no date column could be matched")
        self.integrity_issues = []
        frame = pd.DataFrame(index=raw.index)
        frame["date"] = raw[mapping["date"]]
        for field_name in NUMERIC_FIELDS:
            frame[field_name] = raw[mapping[field_name]] if field_name in mapping else np.nan
            if field_name not in mapping:
                self.integrity_issues.append(f"{field_name}: column missing, filled with 0")

        frame["date"] = pd.to_datetime(frame["date"], errors="coerce")
        bad_dates = int(frame["date"].isna().sum())
        if bad_dates:
            self.integrity_issues.append(f"{bad_dates} row(s) with invalid date dropped")
        frame = frame.dropna(subset=["date"])

        for field_name in NUMERIC_FIELDS:
            frame[field_name] = pd.to_numeric(frame[field_name], errors="coerce")
            invalid = int(frame[field_name].isna().sum())
            if invalid:
                self.integrity_issues.append(f"{field_name}: {invalid} missing/invalid value(s) filled")

        frame = frame.sort_values("date").drop_duplicates("date", keep="last").reset_index(drop=True)
        frame[NUMERIC_FIELDS] = frame[NUMERIC_FIELDS].ffill().fillna(0.0).astype(float)

        for field_name in NUMERIC_FIELDS:
            negatives = int((frame[field_name] < 0).sum())
            if negatives:
                self.integrity_issues.append(f"{field_name}: {negatives} negative value(s) set to 0")
                frame[field_name] = frame[field_name].clip(lower=0.0)
            cummax = frame[field_name].cummax()
            decreasing = int((cummax != frame[field_name]).sum())
            if decreasing:
                self.integrity_issues.append(
                    f"{field_name}: {decreasing} non-monotonic cumulative value(s) corrected")
                frame[field_name] = cummax
        for issue in self.integrity_issues:
            logger.warning("data integrity: %s", issue)
        return frame

    def check_integrity(self) -> List[str]:
        """Return the list of integrity issues found while loading."""
        return list(self.integrity_issues)

    def compute_compartments(self) -> pd.DataFrame:
        """Compute daily S, E, I, R from the standardised data.

        S = N - cumulative confirmed
        I = cumulative confirmed - cumulative deaths - cumulative recovered (active cases)
        R = cumulative deaths + cumulative recovered
        E = cases confirmed in the last ``incubation_days`` days (proxy for exposed)
        """
        if self.raw_data is None:
            raise RuntimeError("no data loaded; call load_raw_data() first")
        df = self.raw_data
        confirmed = df["cumulative_confirmed"].to_numpy(dtype=float)
        removed = (df["cumulative_deaths"].to_numpy(dtype=float)
                   + df["cumulative_recovered"].to_numpy(dtype=float))
        k = self.incubation_days
        lagged = np.concatenate([np.zeros(k), confirmed])[:len(confirmed)]
        s_values = np.clip(self.population - confirmed, 0.0, None)
        i_values = np.clip(confirmed - removed, 0.0, None)
        r_values = removed
        e_values = np.clip(confirmed - lagged, 0.0, None)
        self.compartments = pd.DataFrame({
            "day": np.arange(len(df)),
            "date": df["date"].dt.strftime("%Y-%m-%d").to_numpy(),
            "S": s_values,
            "E": e_values,
            "I": i_values,
            "R": r_values,
        })
        return self.compartments

    def export_standard_files(self, output_dir: Union[str, Path]) -> Dict[str, Path]:
        """Write s.txt, e.txt, i.txt, r.txt (one value per line)."""
        if self.compartments is None:
            self.compute_compartments()
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        paths: Dict[str, Path] = {}
        for name in ("S", "E", "I", "R"):
            target = out / f"{name.lower()}.txt"
            values = self.compartments[name].to_numpy(dtype=float)
            target.write_text("\n".join(f"{v:.4f}" for v in values) + "\n", encoding="utf-8")
            paths[name] = target
        return paths

    def save_raw_csv(self, path: Union[str, Path]) -> bool:
        """Save the unmodified source table as CSV."""
        if self.raw_source is None:
            return False
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        self.raw_source.to_csv(target, index=False)
        return True
