"""Loading, validation, preprocessing and compartment derivation for the Hubei COVID-19 data."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Union

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

REQUIRED_COLUMNS = ("date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
NUMERIC_COLUMNS = ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")

# Keywords are tried in priority order; the first matching column wins.
_COLUMN_KEYWORDS: Dict[str, Sequence[str]] = {
    "date": ("date", "日期", "时间", "time"),
    "cumulative_confirmed": ("累计确诊", "确诊", "confirmed", "confirm"),
    "cumulative_deaths": ("死亡", "death", "病亡"),
    "cumulative_recovered": ("出院", "治愈", "recover", "discharg", "cured"),
}
_EXCLUDED_TERMS = ("新增", "new", "daily", "疑似", "suspect", "rate", "率", "日增")


def _find_column(columns: Sequence[object], keywords: Sequence[str]) -> Optional[object]:
    """Return the first column whose name contains a keyword and no excluded term."""
    for keyword in keywords:
        for column in columns:
            name = str(column).lower()
            if keyword.lower() in name and not any(term in name for term in _EXCLUDED_TERMS):
                return column
    return None


class DataProcessor:
    """Load raw epidemic data, clean it and derive S, E, I, R compartments."""

    def __init__(self) -> None:
        """Create an empty processor."""
        self.raw_data: Optional[pd.DataFrame] = None
        self.compartments: Optional[pd.DataFrame] = None
        self.issues: List[str] = []

    def _note(self, message: str) -> None:
        """Record a data-quality issue and log it."""
        self.issues.append(message)
        logger.warning("data issue: %s", message)

    def load_raw_data(self, path: Union[str, Path]) -> bool:
        """Load an Excel (or CSV) file and standardise its key fields.

        Returns:
            True on success; False (with ``raw_data`` left as None) if the file
            cannot be loaded or lacks the required fields.
        """
        self.raw_data = None
        self.issues = []
        file_path = Path(path)
        if not file_path.is_file():
            logger.error("data file not found: %s", file_path)
            return False
        suffix = file_path.suffix.lower()
        try:
            if suffix == ".xlsx":
                raw = pd.read_excel(file_path, engine="openpyxl")
            elif suffix == ".csv":
                raw = pd.read_csv(file_path)
            else:
                logger.error("unsupported data format: %s", suffix)
                return False
        except Exception as exc:  # pandas/openpyxl raise many exception types
            logger.error("cannot read %s: %s", file_path, exc)
            return False
        if raw.empty:
            logger.error("data file %s contains no rows", file_path)
            return False
        try:
            table = self.standardize_columns(raw)
        except ValueError as exc:
            logger.error("invalid data in %s: %s", file_path, exc)
            return False
        self.raw_data = table
        for message in self.validate_integrity(table):
            self._note(message)
        return True

    def standardize_columns(self, raw: pd.DataFrame) -> pd.DataFrame:
        """Select and clean the four key fields.

        Raises:
            ValueError: if a required field cannot be identified.
        """
        columns = list(raw.columns)
        mapping: Dict[str, object] = {}
        missing: List[str] = []
        for field in REQUIRED_COLUMNS:
            found = _find_column(columns, _COLUMN_KEYWORDS[field])
            if found is None:
                missing.append(field)
            mapping[field] = found
        if missing:
            raise ValueError(f"missing required fields: {', '.join(missing)}")
        table = pd.DataFrame({field: raw[mapping[field]].reset_index(drop=True)
                              for field in REQUIRED_COLUMNS})
        return self._clean(table)

    def _clean(self, table: pd.DataFrame) -> pd.DataFrame:
        """Parse types, drop invalid dates, fill gaps, clip negatives and enforce monotonicity.

        Raises:
            ValueError: if no valid rows remain.
        """
        table = table.copy()
        table["date"] = pd.to_datetime(table["date"], errors="coerce")
        invalid_dates = table["date"].isna()
        if invalid_dates.any():
            self._note(f"dropped {int(invalid_dates.sum())} rows with invalid dates")
            table = table[~invalid_dates].copy()
        for field in NUMERIC_COLUMNS:
            table[field] = pd.to_numeric(table[field], errors="coerce").astype(float)
            missing = table[field].isna()
            if missing.any():
                self._note(f"{field}: {int(missing.sum())} missing values interpolated")
            table[field] = table[field].interpolate(limit_direction="both").fillna(0.0)
            negative = table[field] < 0
            if negative.any():
                self._note(f"{field}: {int(negative.sum())} negative values set to 0")
                table.loc[negative, field] = 0.0
        table = table.sort_values("date", kind="mergesort").drop_duplicates("date", keep="last")
        for field in NUMERIC_COLUMNS:
            decreases = int((table[field].diff() < 0).sum())
            if decreases:
                self._note(f"{field}: cumulative series decreased {decreases} times; monotonicity enforced")
            table[field] = table[field].cummax()
        table = table.reset_index(drop=True)
        if table.empty:
            raise ValueError("no valid rows remain after cleaning")
        return table

    def validate_integrity(self, table: Optional[pd.DataFrame] = None) -> List[str]:
        """Check logical consistency of the cleaned table and return messages.

        Checks that cumulative confirmed cases are at least deaths plus recoveries
        and that the table has no missing values.
        """
        data = table if table is not None else self.raw_data
        if data is None:
            return ["no data loaded"]
        messages: List[str] = []
        if data.isna().any().any():
            messages.append("table still contains missing values")
        removed = data["cumulative_deaths"] + data["cumulative_recovered"]
        inconsistent = int((data["cumulative_confirmed"] < removed).sum())
        if inconsistent:
            messages.append(f"{inconsistent} days where deaths + recovered exceed confirmed cases")
        return messages

    def compute_compartments(self, population: float, incubation_days: int = 5) -> pd.DataFrame:
        """Derive daily S, E, I and R counts.

        Definitions:
            R(t) = cumulative deaths + cumulative recovered
            I(t) = cumulative confirmed - R(t)                      (active cases)
            E(t) = cumulative confirmed(t + L) - cumulative confirmed(t)
                   (cases confirmed within the incubation window L)
            S(t) = N - E(t) - I(t) - R(t)

        Raises:
            ValueError: if no data is loaded or the parameters are invalid.
        """
        if self.raw_data is None:
            raise ValueError("no data loaded; call load_raw_data first")
        if not population > 0:
            raise ValueError("population must be positive")
        if int(incubation_days) < 1:
            raise ValueError("incubation_days must be >= 1")
        lead = int(incubation_days)
        df = self.raw_data
        confirmed = df["cumulative_confirmed"].to_numpy(dtype=float)
        removed = (df["cumulative_deaths"] + df["cumulative_recovered"]).to_numpy(dtype=float)
        n = len(df)
        infectious = np.maximum(confirmed - removed, 0.0)
        idx = np.minimum(np.arange(n) + lead, n - 1)
        exposed = np.maximum(confirmed[idx] - confirmed, 0.0)
        susceptible = population - exposed - infectious - removed
        if np.any(susceptible < 0):
            self._note(f"{int(np.sum(susceptible < 0))} days with negative S; clipped to 0")
            susceptible = np.maximum(susceptible, 0.0)
        self.compartments = pd.DataFrame({
            "date": df["date"].to_numpy(),
            "S": susceptible,
            "E": exposed,
            "I": infectious,
            "R": removed,
        })
        return self.compartments

    def save_compartments(self, output_dir: Union[str, Path]) -> Dict[str, Path]:
        """Write s.txt, i.txt, r.txt, e.txt (one value per line) and seir_summary.txt.

        Returns:
            Mapping from file name to written path.

        Raises:
            ValueError: if compartments have not been computed.
        """
        if self.compartments is None:
            raise ValueError("compartments have not been computed")
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        written: Dict[str, Path] = {}
        for file_name, column in (("s.txt", "S"), ("i.txt", "I"),
                                  ("r.txt", "R"), ("e.txt", "E")):
            target = out / file_name
            values = self.compartments[column].to_numpy(dtype=float)
            target.write_text("".join(f"{v:.6f}\n" for v in values), encoding="utf-8")
            written[file_name] = target

        summary_path = out / "seir_summary.txt"
        dates = self.compartments["date"]
        lines = [
            "SEIR compartment summary (Hubei COVID-19 data)",
            f"Days: {len(self.compartments)}",
            f"Date range: {pd.Timestamp(dates.iloc[0]).date()} to {pd.Timestamp(dates.iloc[-1]).date()}",
            "",
        ]
        for column in ("S", "E", "I", "R"):
            series = self.compartments[column]
            lines.append(f"{column}: min={series.min():.2f} max={series.max():.2f} "
                         f"last={series.iloc[-1]:.2f}")
        if self.issues:
            lines.append("")
            lines.append("Data issues handled during preprocessing:")
            lines.extend(f"  - {issue}" for issue in self.issues)
        summary_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        written["seir_summary.txt"] = summary_path
        return written
