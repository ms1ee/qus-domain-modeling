"""Loading, column matching, validation and preprocessing of Hubei COVID-19 data.

Column names may be written in Chinese or English, with underscores, spaces or
other separators, in any letter case. Names are compared after removing all
separators and case; if no exact match exists, a fuzzy match with similarity
≥ 0.8 is accepted.
"""
from __future__ import annotations

import difflib
import logging
import re
from pathlib import Path

import numpy as np
import pandas as pd

LOGGER = logging.getLogger(__name__)

REQUIRED_FIELDS = ("date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
NUMERIC_FIELDS = REQUIRED_FIELDS[1:]
FUZZY_CUTOFF = 0.8

FIELD_ALIASES = {
    "date": [
        "date", "日期", "报告日期", "统计日期", "report_date", "reportdate",
        "time", "day", "dt",
    ],
    "cumulative_confirmed": [
        "cumulative_confirmed", "cumulative confirmed", "累计确诊", "累计确诊病例",
        "累计确诊人数", "confirmed_cumulative", "total_confirmed", "cum_confirmed",
        "confirmed", "确诊",
    ],
    "cumulative_deaths": [
        "cumulative_deaths", "cumulative death", "累计死亡", "累计死亡人数",
        "deaths", "death", "total_deaths", "cum_deaths", "死亡",
    ],
    "cumulative_recovered": [
        "cumulative_recovered", "cumulative recovered", "累计治愈", "累计出院",
        "累计治愈人数", "recovered", "cured", "discharged", "total_recovered",
        "cum_recovered", "治愈", "出院",
    ],
}


def _compact(name) -> str:
    """Lower-case a name and remove separators, spaces and punctuation."""
    return re.sub(r"[\W_]+", "", str(name).strip().lower())


class DataProcessor:
    """Load the epidemic workbook and derive daily S, E, I, R compartments."""

    def __init__(self):
        self.raw_data: pd.DataFrame | None = None
        self.match_log: list[str] = []
        self.mapping: dict[str, object] = {}
        self.mapping_accuracy = 0.0
        self.data_issues: list[str] = []

    # ------------------------------------------------------------------ matching
    def match_columns(self, columns) -> dict:
        """Map required fields to actual column names.

        Returns:
            Dict field -> column label (or None when unmatched). Every decision
            is appended to ``self.match_log``.
        """
        columns = list(columns)
        mapping: dict[str, object] = {}
        used: set = set()
        self.match_log = []
        for field in REQUIRED_FIELDS:
            alias_keys = {_compact(alias) for alias in FIELD_ALIASES[field]}
            alias_keys.add(_compact(field))
            candidates = [col for col in columns if col not in used]
            found, method = None, "unmatched"
            for col in candidates:
                if _compact(col) in alias_keys:
                    found, method = col, "exact"
                    break
            if found is None:
                best_score, best_col = 0.0, None
                for col in candidates:
                    key = _compact(col)
                    for alias in alias_keys:
                        score = difflib.SequenceMatcher(None, key, alias).ratio()
                        if score > best_score:
                            best_score, best_col = score, col
                if best_col is not None and best_score >= FUZZY_CUTOFF:
                    found, method = best_col, f"fuzzy similarity {best_score:.2f}"
            mapping[field] = found
            if found is not None:
                used.add(found)
            entry = f"{field} <- {found!r} ({method})"
            self.match_log.append(entry)
            LOGGER.info("column match: %s", entry)
        matched = sum(value is not None for value in mapping.values())
        self.mapping = mapping
        self.mapping_accuracy = matched / len(REQUIRED_FIELDS)
        return mapping

    # ------------------------------------------------------------------ loading
    def load_raw_data(self, path) -> bool:
        """Load the Excel workbook.

        Returns:
            True on success. False (with ``raw_data`` left as None) if the file
            cannot be loaded or required fields cannot be matched.
        """
        self.raw_data = None
        path = Path(path)
        if not path.exists():
            LOGGER.error("data file not found: %s", path)
            return False
        try:
            frame = pd.read_excel(path, engine="openpyxl")
        except Exception as exc:  # any read/parse failure is reported, not raised
            LOGGER.error("could not read %s: %s", path, exc)
            return False
        if frame.empty:
            LOGGER.error("data file %s contains no rows", path)
            return False
        mapping = self.match_columns(frame.columns)
        missing = [field for field in REQUIRED_FIELDS if mapping[field] is None]
        if missing:
            LOGGER.error("required fields could not be matched: %s", ", ".join(missing))
            return False
        table = pd.DataFrame(index=frame.index)
        for field in REQUIRED_FIELDS:
            series = frame[mapping[field]]
            if isinstance(series, pd.DataFrame):
                series = series.iloc[:, 0]
            table[field] = series.to_numpy()
        table["date"] = pd.to_datetime(table["date"], errors="coerce")
        for field in NUMERIC_FIELDS:
            table[field] = pd.to_numeric(table[field], errors="coerce")
        cleaned = self._clean(table)
        if len(cleaned) == 0:
            LOGGER.error("no usable rows remain after cleaning %s", path)
            return False
        self.raw_data = cleaned
        return True

    def _clean(self, table: pd.DataFrame) -> pd.DataFrame:
        """Abnormal-data handling: drop bad dates, fill gaps, repair monotonicity."""
        issues: list[str] = []
        before = len(table)
        table = table.dropna(subset=["date"]).sort_values("date", kind="stable")
        if len(table) < before:
            issues.append(f"dropped {before - len(table)} rows with invalid dates")
        table = table.drop_duplicates(subset="date", keep="last").reset_index(drop=True)
        for field in NUMERIC_FIELDS:
            missing = int(table[field].isna().sum())
            if missing:
                issues.append(f"{field}: {missing} missing/invalid values forward-filled")
            values = table[field].ffill().bfill().fillna(0.0).to_numpy(dtype=float)
            negatives = int(np.sum(values < 0))
            if negatives:
                issues.append(f"{field}: {negatives} negative values set to 0")
            values = np.maximum(values, 0.0)
            drops = int(np.sum(np.diff(values) < 0)) if len(values) > 1 else 0
            if drops:
                issues.append(f"{field}: {drops} decreases in a cumulative series repaired")
            table[field] = np.maximum.accumulate(values)
        self.data_issues = issues
        for issue in issues:
            LOGGER.warning("data repair: %s", issue)
        return table

    # ------------------------------------------------------------- validation
    def validate_data(self) -> list[str]:
        """Input integrity checks on the loaded table; returns a list of findings."""
        if self.raw_data is None:
            return ["no data loaded"]
        findings = list(self.data_issues)
        data = self.raw_data
        confirmed = data["cumulative_confirmed"].to_numpy(float)
        removed = (data["cumulative_deaths"] + data["cumulative_recovered"]).to_numpy(float)
        if np.any(removed > confirmed):
            count = int(np.sum(removed > confirmed))
            findings.append(f"deaths + recovered exceed confirmed on {count} day(s)")
        gaps = data["date"].diff().dt.days.dropna()
        if (gaps > 1).any():
            findings.append(f"{int((gaps > 1).sum())} gap(s) larger than one day in dates")
        if not findings:
            findings.append("no integrity problems found")
        for finding in findings:
            LOGGER.info("validation: %s", finding)
        return findings

    # ------------------------------------------------------------ preprocessing
    def compute_compartments(self, population, latent_days=7) -> pd.DataFrame:
        """Derive daily S, E, I, R from the cumulative series.

        - S(t) = population - cumulative confirmed
        - I(t) = cumulative confirmed - deaths - recovered (active cases)
        - R(t) = deaths + recovered (cumulative removed)
        - E(t) = new confirmed cases summed over the last ``latent_days`` days
          (an approximation of the incubating cohort)

        Returns:
            DataFrame with columns date, S, E, I, R, new_confirmed.
        """
        if self.raw_data is None:
            raise ValueError("no data loaded: call load_raw_data() first")
        population = float(population)
        if not np.isfinite(population) or population <= 0:
            raise ValueError(f"population must be positive, got {population}")
        latent_days = int(latent_days)
        if latent_days < 1:
            raise ValueError(f"latent_days must be at least 1, got {latent_days}")
        data = self.raw_data
        confirmed = data["cumulative_confirmed"].to_numpy(float)
        removed = (data["cumulative_deaths"] + data["cumulative_recovered"]).to_numpy(float)
        if np.any(confirmed > population):
            raise ValueError("cumulative confirmed cases exceed the configured population")
        new_cases = np.maximum(np.diff(confirmed, prepend=0.0), 0.0)
        exposed = pd.Series(new_cases).rolling(latent_days, min_periods=1).sum().to_numpy()
        infectious = np.maximum(confirmed - removed, 0.0)
        susceptible = np.maximum(population - confirmed, 0.0)
        return pd.DataFrame({
            "date": data["date"].to_numpy(),
            "S": susceptible,
            "E": exposed,
            "I": infectious,
            "R": removed,
            "new_confirmed": new_cases,
        })

    # ----------------------------------------------------------------- saving
    @staticmethod
    def save_compartments(table: pd.DataFrame, output_dir) -> dict:
        """Write one-value-per-line text files s.txt, e.txt, i.txt, r.txt."""
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        paths = {}
        for name in ("S", "E", "I", "R"):
            path = output_dir / f"{name.lower()}.txt"
            np.savetxt(path, table[name].to_numpy(dtype=float), fmt="%.6f")
            paths[name] = path
        return paths

    @staticmethod
    def save_csv(table: pd.DataFrame, path) -> Path:
        """Write a table as CSV (result data format)."""
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        table.to_csv(path, index=False)
        return path
