"""Real-data loading, automatic column matching, preprocessing and standardized export."""

from __future__ import annotations

import difflib
import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from config import HUBEI_POPULATION, write_text

STANDARD_FIELDS: Dict[str, List[str]] = {
    "date": ["date", "日期", "report_date", "datetime", "time", "day"],
    "cumulative_confirmed": ["cumulative_confirmed", "cumulative confirmed", "total_confirmed",
                             "confirmed_cumulative", "累计确诊", "累计确诊病例",
                             "cum_confirmed", "confirmed_total", "confirmed"],
    "cumulative_deaths": ["cumulative_deaths", "total_deaths", "deaths_cumulative", "累计死亡",
                          "累计死亡病例", "cum_deaths", "deaths", "death"],
    "cumulative_recovered": ["cumulative_recovered", "total_recovered", "recovered_cumulative",
                             "累计治愈", "累计出院", "cum_recovered", "discharged", "cured",
                             "recovered"],
}
NUMERIC_FIELDS = ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
EXCLUDE_TOKENS = ("new", "daily", "increase", "新增", "每日", "当日")
FUZZY_THRESHOLD = 0.75


def normalize_column_name(name) -> str:
    """Lower-case, trim and unify separators (spaces, hyphens, dots, underscores)."""
    text = str(name).strip().lower()
    text = re.sub(r"[\s\-\.]+", "_", text)
    text = re.sub(r"[()（）\[\]]", "", text)
    return re.sub(r"_+", "_", text).strip("_")


def match_columns(columns: List[str]) -> Tuple[Dict[str, str], List[str]]:
    """Map raw column names to standard fields.

    Strategy per field: exact normalized match, then substring match, then fuzzy
    match (difflib ratio >= FUZZY_THRESHOLD). Returns (column -> field mapping, log lines).
    """
    log: List[str] = []
    normalized = {col: normalize_column_name(col) for col in columns}
    mapping: Dict[str, str] = {}
    used = set()
    for field, aliases in STANDARD_FIELDS.items():
        norm_aliases = sorted({normalize_column_name(a) for a in aliases}, key=len, reverse=True)
        candidates = [c for c in columns if c not in used]
        if field != "date":
            candidates = [c for c in candidates
                          if not any(token in normalized[c] for token in EXCLUDE_TOKENS)]
        match = None
        for col in candidates:
            if normalized[col] in norm_aliases:
                match = (col, "exact", 1.0)
                break
        if match is None:
            for col in candidates:
                if any(alias and alias in normalized[col] for alias in norm_aliases):
                    match = (col, "substring", 1.0)
                    break
        if match is None:
            best_col, best_score = None, 0.0
            for col in candidates:
                for alias in norm_aliases:
                    score = difflib.SequenceMatcher(None, normalized[col], alias).ratio()
                    if score > best_score:
                        best_col, best_score = col, score
            if best_col is not None and best_score >= FUZZY_THRESHOLD:
                match = (best_col, "fuzzy", best_score)
        if match is not None:
            col, method, score = match
            mapping[col] = field
            used.add(col)
            log.append(f"MATCH  '{col}' -> {field} [{method}, score={score:.2f}]")
        else:
            log.append(f"MISS   field '{field}': no matching column found")
    for col in columns:
        if col not in used:
            log.append(f"UNUSED '{col}'")
    return mapping, log


def check_data_integrity(table: pd.DataFrame) -> List[str]:
    """Return a list of integrity issues found in the standardized table."""
    issues: List[str] = []
    if table.empty:
        return ["table is empty"]
    bad_dates = int(table["date"].isna().sum())
    if bad_dates:
        issues.append(f"{bad_dates} rows have unparseable dates")
    duplicates = int(table["date"].dropna().duplicated().sum())
    if duplicates:
        issues.append(f"{duplicates} duplicated dates")
    for field in NUMERIC_FIELDS:
        missing = int(table[field].isna().sum())
        if missing:
            issues.append(f"{field}: {missing} missing or non-numeric values")
        negatives = int((table[field] < 0).sum())
        if negatives:
            issues.append(f"{field}: {negatives} negative values")
        decreases = int((table[field].diff().dropna() < 0).sum())
        if decreases:
            issues.append(f"{field}: {decreases} decreases in a cumulative series (corrected)")
    inconsistent = int((table["cumulative_deaths"] + table["cumulative_recovered"]
                        > table["cumulative_confirmed"]).sum())
    if inconsistent:
        issues.append(f"{inconsistent} rows where deaths + recovered exceed confirmed cases")
    return issues


def clean_table(table: pd.DataFrame) -> pd.DataFrame:
    """Sort by date, drop duplicate dates, fill gaps and enforce monotone cumulative series."""
    cleaned = table.dropna(subset=["date"]).sort_values("date")
    cleaned = cleaned.drop_duplicates(subset=["date"], keep="last").reset_index(drop=True)
    for field in NUMERIC_FIELDS:
        series = cleaned[field].ffill().fillna(0.0).clip(lower=0.0)
        cleaned[field] = np.maximum.accumulate(series.to_numpy(dtype=float))
    return cleaned


class DataProcessor:
    """Loads Hubei COVID-19 data, matches columns, computes S/E/I/R and exports text files."""

    def __init__(self):
        self.raw_data: Optional[pd.DataFrame] = None
        self.processed_data: Optional[pd.DataFrame] = None
        self.match_log: List[str] = []
        self.mapping_accuracy: float = 0.0
        self.integrity_issues: List[str] = []
        self.population: float = float(HUBEI_POPULATION)

    def load_raw_data(self, path) -> bool:
        """Load an Excel (or CSV) file and standardize its key fields.

        Returns False (raw_data stays None) if the file cannot be loaded or a
        required field cannot be matched.
        """
        self.raw_data = None
        self.processed_data = None
        self.match_log = []
        self.mapping_accuracy = 0.0
        self.integrity_issues = []
        file_path = Path(path)
        if not file_path.exists():
            self.match_log.append(f"ERROR file not found: {file_path}")
            return False
        try:
            if file_path.suffix.lower() == ".csv":
                table = pd.read_csv(file_path)
            else:
                table = pd.read_excel(file_path, engine="openpyxl")
        except Exception as exc:  # any read failure means the file cannot be loaded
            self.match_log.append(f"ERROR cannot read '{file_path}': {exc}")
            return False
        if table.empty:
            self.match_log.append(f"ERROR file '{file_path}' contains no rows")
            return False

        table.columns = [str(col) for col in table.columns]
        mapping, log = match_columns(list(table.columns))
        self.match_log.extend(log)
        matched_fields = set(mapping.values())
        self.mapping_accuracy = len(matched_fields) / len(STANDARD_FIELDS)
        missing = [field for field in STANDARD_FIELDS if field not in matched_fields]
        if missing:
            self.match_log.append(f"ERROR missing required fields: {', '.join(missing)}")
            return False

        table = table.rename(columns=mapping)
        table = table.loc[:, ~table.columns.duplicated()]
        table["date"] = pd.to_datetime(table["date"], errors="coerce")
        for field in NUMERIC_FIELDS:
            table[field] = pd.to_numeric(table[field], errors="coerce")
        self.integrity_issues = check_data_integrity(table)
        self.raw_data = clean_table(table)
        self.match_log.append(f"mapping accuracy: {self.mapping_accuracy:.0%}")
        return True

    def compute_compartments(self, population=None) -> pd.DataFrame:
        """Compute daily S, E, I, R values.

        S = N - C (cumulative confirmed), I = C - (deaths + recovered),
        R = deaths + recovered, E = daily new confirmed cases.
        """
        if self.raw_data is None or self.raw_data.empty:
            raise ValueError("no raw data loaded; call load_raw_data() successfully first")
        N = float(population) if population is not None else self.population
        if N <= 0:
            raise ValueError(f"population must be positive, got {N}")
        self.population = N
        df = self.raw_data
        confirmed = df["cumulative_confirmed"].to_numpy(dtype=float)
        removed = (df["cumulative_deaths"] + df["cumulative_recovered"]).to_numpy(dtype=float)
        if np.any(confirmed > N):
            raise ValueError("cumulative confirmed cases exceed the population size")
        active = np.clip(confirmed - removed, 0.0, None)
        susceptible = np.clip(N - confirmed, 0.0, None)
        daily_new = np.clip(np.diff(confirmed, prepend=0.0), 0.0, None)
        self.processed_data = pd.DataFrame({
            "date": df["date"],
            "day": np.arange(len(df)),
            "S": susceptible,
            "E": daily_new,
            "I": active,
            "R": removed,
        })
        return self.processed_data

    def get_series(self) -> dict:
        """Return processed series as numpy arrays: time, S, E, I, R and population N."""
        if self.processed_data is None:
            raise ValueError("processed data not available; run compute_compartments() first")
        df = self.processed_data
        return {
            "time": df["day"].to_numpy(dtype=float),
            "S": df["S"].to_numpy(dtype=float),
            "E": df["E"].to_numpy(dtype=float),
            "I": df["I"].to_numpy(dtype=float),
            "R": df["R"].to_numpy(dtype=float),
            "N": self.population,
        }

    def save_processed_data(self, out_dir) -> Dict[str, Path]:
        """Write standardized text files s.txt, e.txt, i.txt, r.txt (day, date, value)."""
        if self.processed_data is None:
            raise ValueError("processed data not available; nothing to save")
        out = Path(out_dir)
        out.mkdir(parents=True, exist_ok=True)
        df = self.processed_data
        days = df["day"].astype(int).tolist()
        dates = df["date"].dt.strftime("%Y-%m-%d").fillna("NA").tolist()
        paths = {}
        for comp in ("S", "E", "I", "R"):
            values = df[comp].to_numpy(dtype=float)
            lines = [f"# {comp} daily values; columns: day date value"]
            lines += [f"{d}\t{dt}\t{v:.4f}" for d, dt, v in zip(days, dates, values)]
            paths[comp] = write_text(out / f"{comp.lower()}.txt", "\n".join(lines) + "\n")
        return paths

    def save_match_log(self, path) -> Path:
        """Write the column matching log and integrity report."""
        lines = list(self.match_log)
        lines.append(f"mapping accuracy: {self.mapping_accuracy:.0%}")
        lines.append("integrity issues:")
        lines += [f"  - {issue}" for issue in self.integrity_issues] or ["  none"]
        return write_text(Path(path), "\n".join(lines) + "\n")
