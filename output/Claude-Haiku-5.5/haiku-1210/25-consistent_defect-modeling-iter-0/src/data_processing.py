"""Hubei COVID-19 data loading, column-name matching, cleaning and SEIR preprocessing."""

from __future__ import annotations

import difflib
import logging
import re
from pathlib import Path

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

STANDARD_FIELDS = ("date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
REQUIRED_FIELDS = ("date", "cumulative_confirmed")
NUMERIC_FIELDS = ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")

# Known column-name variants (Chinese, English, underscore/space separated, mixed case)
FIELD_ALIASES = {
    "date": ["date", "日期", "time", "report_date", "reportdate", "day", "dt", "datetime"],
    "cumulative_confirmed": [
        "cumulative_confirmed",
        "cumulativeconfirmed",
        "累计确诊",
        "累计确诊病例",
        "累计确诊人数",
        "确诊累计",
        "confirmed_cumulative",
        "total_confirmed",
        "totalconfirmed",
        "confirmed",
    ],
    "cumulative_deaths": [
        "cumulative_deaths",
        "cumulativedeaths",
        "累计死亡",
        "累计死亡病例",
        "累计死亡人数",
        "死亡",
        "total_deaths",
        "deaths",
        "death",
    ],
    "cumulative_recovered": [
        "cumulative_recovered",
        "cumulativerecovered",
        "累计治愈",
        "累计出院",
        "累计治愈出院",
        "累计出院病例",
        "出院",
        "治愈",
        "cumulative_discharged",
        "cumulative_discharges",
        "recovered",
        "discharges",
        "discharge",
        "cured",
    ],
}

_SEPARATOR_PATTERN = re.compile(r"[\s_\-./\\()（）:：]+")


def normalize_column_name(name) -> str:
    """Lower-case a column name and strip separators so variants compare equal."""
    return _SEPARATOR_PATTERN.sub("", str(name).strip().lower())


class ColumnMapping:
    """Mapping of one source column to a standard field."""

    def __init__(self, source_column_name: str, standard_field_name: str, match_accuracy: float, method: str) -> None:
        self.source_column_name = source_column_name
        self.standard_field_name = standard_field_name
        self.match_accuracy = match_accuracy
        self.method = method

    def __repr__(self) -> str:
        return (
            f"ColumnMapping({self.source_column_name!r} -> {self.standard_field_name!r}, "
            f"accuracy={self.match_accuracy:.2f}, method={self.method})"
        )


class DataProcessor:
    """Loads the epidemic table, matches columns, cleans data and derives SEIR states."""

    def __init__(self) -> None:
        self.raw_data: pd.DataFrame | None = None
        self.source_path: str | None = None
        self.column_mappings: list[ColumnMapping] = []
        self.match_log: list[str] = []
        self.mapping_accuracy: float = 0.0
        self.integrity_report: dict = {}

    # ----------------------------------------------------------- logging
    def _log(self, message: str, level: int = logging.INFO) -> None:
        self.match_log.append(message)
        logger.log(level, message)

    # ----------------------------------------------------------- loading
    @staticmethod
    def _read_table(path) -> pd.DataFrame:
        path = Path(path)
        if not path.exists():
            raise FileNotFoundError(f"file not found: {path}")
        suffix = path.suffix.lower()
        if suffix == ".csv":
            return pd.read_csv(path)
        if suffix == ".xlsx":
            return pd.read_excel(path, engine="openpyxl")
        return pd.read_excel(path)

    def load_raw_data(self, path) -> bool:
        """Load a CSV/Excel table and standardise its key fields.

        Returns False (with raw_data left as None) when the file cannot be
        loaded or the required fields cannot be identified.
        """
        self.source_path = str(path)
        self.raw_data = None
        self.match_log = []
        try:
            frame = self._read_table(path)
        except Exception as exc:  # noqa: BLE001 - any read failure is reported
            self._log(f"failed to load '{path}': {exc}", logging.ERROR)
            return False
        if frame is None or frame.empty:
            self._log(f"file '{path}' contains no rows", logging.ERROR)
            return False

        mapping = self.match_columns(frame.columns)
        missing_required = [f for f in REQUIRED_FIELDS if mapping.get(f) is None]
        if missing_required:
            self._log(f"required fields not found: {missing_required}", logging.ERROR)
            return False

        try:
            table = self._build_table(frame, mapping)
        except Exception as exc:  # noqa: BLE001
            self._log(f"failed to clean data: {exc}", logging.ERROR)
            return False
        if table.empty:
            self._log("no valid rows after cleaning", logging.ERROR)
            return False
        self.raw_data = table
        self._log(
            f"loaded {len(table)} rows; mapping accuracy {self.mapping_accuracy:.0%}"
        )
        return True

    # ----------------------------------------------------------- matching
    def _match_field(self, field, columns, used, normalized):
        """Return (column, score, method) for a standard field, or None."""
        aliases = [normalize_column_name(a) for a in FIELD_ALIASES[field]]
        free = [c for c in columns if c not in used and normalized[c]]
        # 1) exact normalised match
        for alias in aliases:
            for col in free:
                if normalized[col] == alias:
                    return col, 1.0, "exact"
        # 2) substring match (ignoring very short fragments)
        for alias in aliases:
            if len(alias) < 3:
                continue
            for col in free:
                name = normalized[col]
                if len(name) < 3:
                    continue
                if alias in name or name in alias:
                    return col, 0.9, "substring"
        # 3) fuzzy match
        for alias in aliases:
            names = [normalized[c] for c in free]
            close = difflib.get_close_matches(alias, names, n=1, cutoff=0.75)
            if close:
                for col in free:
                    if normalized[col] == close[0]:
                        return col, difflib.SequenceMatcher(None, alias, close[0]).ratio(), "fuzzy"
        return None

    def match_columns(self, columns) -> dict:
        """Match source columns to standard fields and record a detailed log."""
        columns = list(columns)
        normalized = {c: normalize_column_name(c) for c in columns}
        self.column_mappings = []
        used: set = set()
        mapping: dict = {}
        for field in STANDARD_FIELDS:
            found = self._match_field(field, columns, used, normalized)
            if found is None:
                mapping[field] = None
                self._log(f"no column matched standard field '{field}'", logging.WARNING)
                continue
            col, score, method = found
            used.add(col)
            mapping[field] = col
            self.column_mappings.append(ColumnMapping(str(col), field, score, method))
            self._log(
                f"matched column '{col}' -> '{field}' (method={method}, score={score:.2f})"
            )
        matched = sum(1 for f in STANDARD_FIELDS if mapping[f] is not None)
        self.mapping_accuracy = matched / len(STANDARD_FIELDS)
        self._log(f"column mapping accuracy: {self.mapping_accuracy:.0%}")
        return mapping

    # ----------------------------------------------------------- cleaning
    def _build_table(self, frame: pd.DataFrame, mapping: dict) -> pd.DataFrame:
        report = {
            "rows_input": int(len(frame)),
            "invalid_dates": 0,
            "duplicate_dates_removed": 0,
            "missing_values_filled": 0,
            "negative_values_clipped": 0,
            "non_monotonic_fixed": 0,
        }
        dates = pd.to_datetime(frame[mapping["date"]], errors="coerce")
        report["invalid_dates"] = int(dates.isna().sum())
        data = {"date": dates}
        for field in NUMERIC_FIELDS:
            col = mapping.get(field)
            if col is None:
                self._log(f"field '{field}' missing; filled with zeros", logging.WARNING)
                data[field] = pd.Series(0.0, index=frame.index)
            else:
                data[field] = pd.to_numeric(frame[col], errors="coerce")
        table = pd.DataFrame(data, index=frame.index)
        table = table[table["date"].notna()].copy()
        before = len(table)
        table = table.drop_duplicates(subset="date", keep="last")
        report["duplicate_dates_removed"] = before - len(table)
        table = table.sort_values("date").reset_index(drop=True)

        for field in NUMERIC_FIELDS:
            report["missing_values_filled"] += int(table[field].isna().sum())
            table[field] = table[field].interpolate(limit_direction="both").fillna(0.0)
            negative = table[field] < 0
            report["negative_values_clipped"] += int(negative.sum())
            values = table[field].clip(lower=0.0).to_numpy(dtype=float)
            fixed = np.maximum.accumulate(values)  # cumulative counts must not decrease
            report["non_monotonic_fixed"] += int(np.sum(fixed != values))
            table[field] = np.rint(fixed).astype(np.int64)

        report["rows_output"] = int(len(table))
        self.integrity_report = report
        self._log(f"integrity check: {report}")
        return table

    # ----------------------------------------------------------- outputs
    def save_raw_csv(self, path) -> Path:
        """Store the standardised raw table as CSV."""
        if self.raw_data is None:
            raise ValueError("no data loaded")
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self.raw_data.to_csv(path, index=False)
        return path

    def compute_states(self, population: float, incubation_days: int = 7) -> pd.DataFrame:
        """Derive daily S, E, I, R from the cumulative counts.

        R = deaths + recovered; I = confirmed - R (active cases);
        E = rolling sum of new confirmed cases over the incubation window;
        S = N - confirmed - E. The four compartments sum to N.
        """
        if self.raw_data is None:
            raise ValueError("no data loaded")
        if population <= 0:
            raise ValueError(f"population must be positive, got {population}")
        if incubation_days < 1:
            raise ValueError(f"incubation period must be at least 1 day, got {incubation_days}")
        df = self.raw_data
        confirmed = df["cumulative_confirmed"].to_numpy(dtype=float)
        removed = (
            df["cumulative_deaths"].to_numpy(dtype=float)
            + df["cumulative_recovered"].to_numpy(dtype=float)
        )
        recovered_total = removed
        infectious = np.clip(confirmed - recovered_total, 0.0, None)
        new_cases = np.clip(np.diff(confirmed, prepend=0.0), 0.0, None)
        exposed = pd.Series(new_cases).rolling(int(incubation_days), min_periods=1).sum().to_numpy()
        susceptible = np.clip(population - confirmed - exposed, 0.0, None)
        states = pd.DataFrame(
            {
                "date": df["date"].to_numpy(),
                "S": susceptible,
                "E": exposed,
                "I": infectious,
                "R": recovered_total,
            }
        )
        return states

    def export_text_files(self, states: pd.DataFrame, out_dir) -> list[Path]:
        """Write s.txt, i.txt, r.txt and e.txt (one value per day)."""
        out_dir = Path(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        written = []
        for key, filename in (("S", "s.txt"), ("I", "i.txt"), ("R", "r.txt"), ("E", "e.txt")):
            path = out_dir / filename
            np.savetxt(path, states[key].to_numpy(dtype=float), fmt="%.4f")
            written.append(path)
        return written
