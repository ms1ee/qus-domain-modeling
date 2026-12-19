"""Real-data loading, column matching, cleaning and compartment derivation.

The Hubei COVID-19 workbook is read with pandas/openpyxl. Column names vary
between sources, so each key field is matched by normalised alias first and by
keyword fallback second; every decision is recorded in a match log.
"""

import logging
import re
from pathlib import Path

import numpy as np
import pandas as pd

from data_management import validate_raw_table
from models._validation import require_positive

logger = logging.getLogger(__name__)

KEY_FIELDS = ("date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
CUMULATIVE_FIELDS = ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")

FIELD_ALIASES = {
    "date": ["date", "日期", "report_date", "time", "datetime", "day"],
    "cumulative_confirmed": [
        "cumulative_confirmed", "cumulative confirmed", "total_confirmed",
        "confirmed", "confirmed_cases", "累计确诊", "累计确诊病例", "确诊",
    ],
    "cumulative_deaths": [
        "cumulative_deaths", "deaths", "total_deaths", "death", "累计死亡", "死亡",
    ],
    "cumulative_recovered": [
        "cumulative_recovered", "recovered", "discharged", "cumulative_discharged",
        "total_recovered", "累计出院", "出院", "治愈",
    ],
}

FIELD_KEYWORDS = {
    "date": ["date", "日期"],
    "cumulative_confirmed": ["confirm", "确诊"],
    "cumulative_deaths": ["death", "死亡"],
    "cumulative_recovered": ["recover", "discharg", "cure", "出院", "治愈"],
}


def _normalize(name):
    """Lower-case a column name and strip spaces, underscores and hyphens."""
    return re.sub(r"[\s_\-]+", "", str(name).strip().lower())


class DataProcessor:
    """Load, clean and transform the Hubei epidemic data."""

    def __init__(self):
        self.raw_data = None
        self.source_path = None
        self.integrity_issues = []
        self._match_log = []

    # ------------------------------------------------------------------
    # Loading
    # ------------------------------------------------------------------
    def load_raw_data(self, path):
        """Load the Excel workbook.

        Returns
        -------
        bool
            True when the file was loaded. False (with ``raw_data`` left as
            None) when the file is missing, unreadable or empty.
        """
        self.raw_data = None
        self.source_path = None
        self._match_log = []
        self.integrity_issues = []
        try:
            file_path = Path(path)
        except TypeError:
            logger.error("Invalid data path: %r", path)
            return False
        if not file_path.exists():
            logger.error("Data file not found: %s", file_path)
            return False
        try:
            frame = pd.read_excel(file_path, engine="openpyxl")
        except Exception as exc:  # pandas/openpyxl raise many exception types
            logger.error("Cannot read Excel file %s: %s", file_path, exc)
            return False
        if frame.empty:
            logger.error("Excel file %s contains no rows", file_path)
            return False

        try:
            frame = self._match_columns(frame)
            self.integrity_issues = validate_raw_table(frame)
            for issue in self.integrity_issues:
                logger.warning("Integrity check: %s", issue)
            frame = self._clean(frame)
        except Exception as exc:
            logger.error("Failed to process data from %s: %s", file_path, exc)
            return False

        self.raw_data = frame
        self.source_path = str(file_path)
        logger.info("Loaded %d rows from %s", len(frame), file_path)
        return True

    def get_match_log(self):
        """Return a copy of the column matching log."""
        return list(self._match_log)

    def _log(self, message):
        self._match_log.append(message)
        logger.info(message)

    def _match_columns(self, frame):
        """Rename source columns to the canonical key field names."""
        normalized = {col: _normalize(col) for col in frame.columns}
        renamed = {}
        used = set()
        for field in KEY_FIELDS:
            match, reason = None, ""
            for alias in FIELD_ALIASES[field]:
                target = _normalize(alias)
                for col, norm in normalized.items():
                    if col not in used and norm == target:
                        match, reason = col, f"exact alias '{alias}'"
                        break
                if match is not None:
                    break
            if match is None:
                for col, norm in normalized.items():
                    if col in used:
                        continue
                    if any(kw in norm for kw in FIELD_KEYWORDS[field]):
                        match, reason = col, "keyword fallback"
                        break
            if match is None:
                self._log(f"{field}: no matching column found")
                continue
            renamed[match] = field
            used.add(match)
            self._log(f"{field} <- '{match}' ({reason})")
        return frame.rename(columns=renamed)

    def _clean(self, frame):
        """Standardise dates and numbers, fill gaps and enforce cumulative order."""
        frame = frame.dropna(how="all").copy()
        if "date" in frame.columns:
            frame["date"] = pd.to_datetime(frame["date"], errors="coerce")
            bad_dates = int(frame["date"].isna().sum())
            if bad_dates:
                self._log(f"date: dropped {bad_dates} rows with unparseable dates")
                frame = frame.dropna(subset=["date"])
            frame = frame.sort_values("date").drop_duplicates("date", keep="last")
        for field in CUMULATIVE_FIELDS:
            if field not in frame.columns:
                continue
            values = pd.to_numeric(frame[field], errors="coerce")
            missing = int(values.isna().sum())
            if missing:
                self._log(f"{field}: filled {missing} missing values by interpolation")
            values = values.interpolate(limit_direction="both").fillna(0.0)
            negatives = int((values < 0).sum())
            if negatives:
                self._log(f"{field}: clipped {negatives} negative values to 0")
            values = values.clip(lower=0.0)
            cumulative = values.cummax()
            changed = int((cumulative != values).sum())
            if changed:
                self._log(f"{field}: corrected {changed} non-monotonic values")
            frame[field] = cumulative.to_numpy(dtype=float)
        return frame.reset_index(drop=True)

    # ------------------------------------------------------------------
    # Derived compartments
    # ------------------------------------------------------------------
    def compute_compartments(self, population, sigma):
        """Derive daily S, E, I, R series from the cumulative data.

        Definitions:
            I = confirmed - deaths - recovered   (active infectious cases)
            R = deaths + recovered               (removed cases)
            E = daily new confirmed / sigma       (quasi-steady-state exposed)
            S = N - E - I - R                    (never below zero)

        Returns
        -------
        dict
            Keys ``S``, ``E``, ``I``, ``R``, ``new_cases`` (numpy arrays) and
            ``dates`` (list of strings or day indices).
        """
        if self.raw_data is None:
            raise ValueError("no data loaded; call load_raw_data first")
        population = require_positive("population", population)
        sigma = require_positive("sigma", sigma)
        missing = [f for f in CUMULATIVE_FIELDS if f not in self.raw_data.columns]
        if missing:
            raise ValueError(f"missing required fields: {', '.join(missing)}")

        confirmed = self.raw_data["cumulative_confirmed"].to_numpy(dtype=float)
        deaths = self.raw_data["cumulative_deaths"].to_numpy(dtype=float)
        recovered = self.raw_data["cumulative_recovered"].to_numpy(dtype=float)

        infectious = np.clip(confirmed - deaths - recovered, 0.0, None)
        removed = deaths + recovered
        new_cases = np.clip(np.diff(confirmed, prepend=confirmed[0]), 0.0, None)
        exposed = new_cases / sigma
        susceptible = np.clip(population - exposed - infectious - removed, 0.0, None)

        if "date" in self.raw_data.columns:
            dates = [str(pd.Timestamp(d).date()) for d in self.raw_data["date"]]
        else:
            dates = [str(i) for i in range(len(confirmed))]

        return {
            "dates": dates,
            "S": susceptible,
            "E": exposed,
            "I": infectious,
            "R": removed,
            "new_cases": new_cases,
        }

    def save_processed(self, result, directories):
        """Write s.txt, e.txt, i.txt and r.txt into each directory.

        Returns
        -------
        list of pathlib.Path
            Paths of all written files.
        """
        written = []
        for directory in directories:
            directory = Path(directory)
            directory.mkdir(parents=True, exist_ok=True)
            for key, filename in (("S", "s.txt"), ("I", "i.txt"), ("R", "r.txt"), ("E", "e.txt")):
                path = directory / filename
                np.savetxt(path, np.asarray(result[key], dtype=float), fmt="%.4f")
                written.append(path)
        return written
