"""Loading, cleaning and standardising Hubei COVID-19 data.

The raw Excel table is mapped onto four key fields (``date``,
``cumulative_confirmed``, ``cumulative_deaths``, ``cumulative_recovered``).
Columns are first recognised by header keywords (English and Chinese); if
that fails, the date column and the numeric cumulative columns are identified
from their contents, in column order.
Daily compartment values (S, E, I, R) are derived from the cumulative counts.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple, Union

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

NUMERIC_FIELDS: Tuple[str, ...] = (
    "cumulative_confirmed",
    "cumulative_deaths",
    "cumulative_recovered",
)
KEY_FIELDS: Tuple[str, ...] = ("date",) + NUMERIC_FIELDS

# Keywords (English and Chinese) used to recognise the key columns.
_KEYWORDS: Dict[str, Tuple[str, ...]] = {
    "date": ("date", "日期", "时间", "time"),
    "cumulative_confirmed": ("confirm", "确诊"),
    "cumulative_deaths": ("death", "died", "死亡"),
    "cumulative_recovered": ("discharg", "recover", "cure", "出院", "治愈"),
}
# Markers that indicate a cumulative (rather than daily) column.
_CUMULATIVE_MARKERS: Tuple[str, ...] = ("cumul", "累计", "累积", "total", "cum", "ljqz")

EXPECTED_ROWS = 77
EXPECTED_COLUMNS = 10


class DataProcessor:
    """Load, validate and preprocess the epidemic data table."""

    def __init__(self) -> None:
        self.raw_data: Optional[pd.DataFrame] = None
        self.source_file: Optional[str] = None
        self.last_error: str = ""
        self.integrity_report: Dict[str, object] = {}
        self._original_rows = 0
        self._original_columns = 0
        self._cleaning_stats: Dict[str, int] = {}

    # ------------------------------------------------------------------
    # Loading and standardisation
    # ------------------------------------------------------------------
    @staticmethod
    def _normalise(name: object) -> str:
        return str(name).strip().lower()

    def _map_columns(self, frame: pd.DataFrame) -> Dict[str, object]:
        """Map each key field to the most suitable original column."""
        columns = list(frame.columns)
        mapping: Dict[str, object] = {}

        # Step 1: header keyword matching.
        for key in KEY_FIELDS:
            keywords = _KEYWORDS[key]
            candidates = [
                col
                for col in columns
                if col not in mapping.values()
                and any(word in self._normalise(col) for word in keywords)
            ]
            if not candidates:
                continue
            if key != "date":
                preferred = [
                    col
                    for col in candidates
                    if any(m in self._normalise(col) for m in _CUMULATIVE_MARKERS)
                ]
                if preferred:
                    candidates = preferred
            mapping[key] = candidates[0]

        # Step 2: content-based fallback for the date column.
        if "date" not in mapping:
            best_col = None
            best_ratio = 0.0
            for col in columns:
                if col in mapping.values():
                    continue
                series = frame[col]
                if pd.api.types.is_datetime64_any_dtype(series):
                    ratio = 1.0
                elif pd.api.types.is_numeric_dtype(series):
                    continue  # plain numbers are not dates
                else:
                    parsed = pd.to_datetime(series, errors="coerce")
                    ratio = float(parsed.notna().mean()) if len(series) else 0.0
                if ratio > best_ratio:
                    best_col, best_ratio = col, ratio
            if best_col is not None and best_ratio >= 0.9:
                mapping["date"] = best_col
                logger.info("date column identified from contents: %r", best_col)

        # Step 3: content-based fallback for cumulative numeric columns (column order).
        remaining_numeric = [
            col
            for col in columns
            if col not in mapping.values() and pd.api.types.is_numeric_dtype(frame[col])
        ]
        for key in NUMERIC_FIELDS:
            if key not in mapping and remaining_numeric:
                mapping[key] = remaining_numeric.pop(0)
                logger.info("%s identified from column position: %r", key, mapping[key])

        return mapping

    def _standardise(self, frame: pd.DataFrame) -> pd.DataFrame:
        """Rename key columns, clean values and enforce consistency."""
        mapping = self._map_columns(frame)
        missing = [key for key in KEY_FIELDS if key not in mapping]
        if missing:
            raise ValueError(f"missing key fields in input table: {missing}")

        out = frame.rename(columns={orig: key for key, orig in mapping.items()}).copy()
        out["date"] = pd.to_datetime(out["date"], errors="coerce")
        bad_dates = int(out["date"].isna().sum())
        out = out.dropna(subset=["date"])

        for field in NUMERIC_FIELDS:
            out[field] = pd.to_numeric(out[field], errors="coerce")
        missing_values = int(out[list(NUMERIC_FIELDS)].isna().sum().sum())

        out = (
            out.sort_values("date", kind="mergesort")
            .drop_duplicates(subset="date", keep="last")
            .reset_index(drop=True)
        )
        for field in NUMERIC_FIELDS:
            out[field] = out[field].ffill().bfill()
        if out.empty or out[list(NUMERIC_FIELDS)].isna().any().any():
            raise ValueError("no usable numeric values in input table")

        negative_values = 0
        monotone_fixes = 0
        for field in NUMERIC_FIELDS:
            values = np.rint(out[field].to_numpy(dtype=float))
            negative_values += int((values < 0).sum())
            values = np.maximum(values, 0.0)
            monotone = np.maximum.accumulate(values)  # cumulative counts never decrease
            monotone_fixes += int((monotone != values).sum())
            out[field] = monotone.astype(np.int64)

        self._cleaning_stats = {
            "unparseable_dates_dropped": bad_dates,
            "missing_numeric_values_filled": missing_values,
            "negative_values_clipped": negative_values,
            "non_monotonic_values_fixed": monotone_fixes,
        }
        if bad_dates or missing_values or negative_values or monotone_fixes:
            logger.warning("data cleaning applied: %s", self._cleaning_stats)
        return out

    def load_raw_data(self, path: Union[str, Path]) -> bool:
        """Load the Excel file and standardise its key fields.

        Returns
        -------
        bool
            ``True`` on success. ``False`` if the file cannot be loaded or
            does not contain the required fields; ``raw_data`` stays ``None``.
        """
        self.raw_data = None
        self.last_error = ""
        path = Path(path)
        if not path.exists():
            self.last_error = f"file not found: {path}"
            logger.error(self.last_error)
            return False
        try:
            frame = pd.read_excel(path, engine="openpyxl")
        except Exception as exc:  # pandas/openpyxl raise many exception types
            self.last_error = f"cannot read Excel file {path}: {exc}"
            logger.error(self.last_error)
            return False
        if frame is None or frame.empty:
            self.last_error = f"Excel file {path} contains no rows"
            logger.error(self.last_error)
            return False
        self._original_rows, self._original_columns = frame.shape
        try:
            standardised = self._standardise(frame)
        except ValueError as exc:
            self.last_error = str(exc)
            logger.error("cannot standardise data: %s", exc)
            return False
        self.raw_data = standardised
        self.source_file = str(path)
        self.integrity_report = self.check_integrity()
        logger.info("loaded %d rows from %s", len(standardised), path)
        return True

    # ------------------------------------------------------------------
    # Validation
    # ------------------------------------------------------------------
    def check_integrity(self) -> Dict[str, object]:
        """Run input integrity and consistency checks on the loaded data."""
        if self.raw_data is None:
            return {"loaded": False}
        df = self.raw_data
        report: Dict[str, object] = {
            "loaded": True,
            "source_file": self.source_file,
            "original_rows": self._original_rows,
            "original_columns": self._original_columns,
            "rows": int(len(df)),
            "expected_rows": EXPECTED_ROWS,
            "row_count_ok": int(len(df)) == EXPECTED_ROWS,
            "date_start": str(df["date"].min().date()),
            "date_end": str(df["date"].max().date()),
            "dates_monotonic": bool(df["date"].is_monotonic_increasing),
            "cumulative_fields_monotonic": all(
                bool(np.all(np.diff(df[f].to_numpy()) >= 0)) for f in NUMERIC_FIELDS
            ),
        }
        report.update(self._cleaning_stats)
        if not report["row_count_ok"]:
            logger.warning("expected %d rows, found %d", EXPECTED_ROWS, len(df))
        return report

    # ------------------------------------------------------------------
    # Derived quantities
    # ------------------------------------------------------------------
    def compute_daily_states(self, population: float, latent_days: int = 5) -> pd.DataFrame:
        """Derive daily S, E, I, R values from the cumulative counts.

        Definitions (documented approximations):
        * S = N - cumulative confirmed cases
        * I = cumulative confirmed - (cumulative deaths + cumulative recovered)
        * R = cumulative deaths + cumulative recovered
        * E = new confirmed cases over the next ``latent_days`` days, i.e. the
          people who were exposed on day t and become detectable within the
          latent window.

        Returns
        -------
        pandas.DataFrame
            Columns ``date``, ``S``, ``E``, ``I``, ``R`` (integers).
        """
        if self.raw_data is None:
            raise RuntimeError("no data loaded; call load_raw_data() first")
        population = float(population)
        if population <= 0:
            raise ValueError("population must be positive")
        latent_days = int(latent_days)
        if latent_days < 1:
            raise ValueError("latent_days must be >= 1")

        df = self.raw_data
        confirmed = df["cumulative_confirmed"].to_numpy(dtype=float)
        removed = (df["cumulative_deaths"] + df["cumulative_recovered"]).to_numpy(dtype=float)
        if np.any(removed > confirmed):
            logger.warning("removed cases exceed confirmed cases on some days; clipping")
            removed = np.minimum(removed, confirmed)

        infectious = confirmed - removed
        susceptible = np.maximum(population - confirmed, 0.0)

        new_cases = np.diff(confirmed, prepend=confirmed[0])
        cumsum = np.concatenate([[0.0], np.cumsum(new_cases)])
        n = confirmed.size
        start = np.minimum(np.arange(n) + 1, n)
        end = np.minimum(np.arange(n) + latent_days + 1, n)
        exposed = cumsum[end] - cumsum[start]

        return pd.DataFrame(
            {
                "date": df["date"].to_numpy(),
                "S": np.rint(susceptible).astype(np.int64),
                "E": np.rint(exposed).astype(np.int64),
                "I": np.rint(infectious).astype(np.int64),
                "R": np.rint(removed).astype(np.int64),
            }
        )

    @staticmethod
    def observed_series(states: pd.DataFrame) -> Dict[str, np.ndarray]:
        """Return the S, E, I, R columns as float arrays."""
        return {
            key: states[key].to_numpy(dtype=float) for key in ("S", "E", "I", "R")
        }

    def save_state_files(self, states: pd.DataFrame, output_dir: Union[str, Path]) -> Dict[str, Path]:
        """Write s.txt, i.txt, r.txt and e.txt (date and value per line)."""
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        files = {"s.txt": "S", "i.txt": "I", "r.txt": "R", "e.txt": "E"}
        written: Dict[str, Path] = {}
        for filename, column in files.items():
            path = out / filename
            try:
                with path.open("w", encoding="utf-8") as handle:
                    handle.write("date\tvalue\n")
                    for date, value in zip(states["date"], states[column]):
                        handle.write(f"{pd.Timestamp(date):%Y-%m-%d}\t{int(value)}\n")
            except OSError as exc:
                logger.error("cannot write %s: %s", path, exc)
                raise
            written[filename] = path
        return written
