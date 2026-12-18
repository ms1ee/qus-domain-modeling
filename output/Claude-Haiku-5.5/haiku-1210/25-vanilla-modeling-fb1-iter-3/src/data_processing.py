"""Epidemic data loading, column-name matching, preprocessing and export.

Hubei COVID-19 data are read from an Excel workbook.  Column headers are
matched to standard fields using normalised names (case, underscores, spaces
and separators are ignored), explicit Chinese/English aliases and a fuzzy
similarity fallback.  Every matching decision is written to ``match_log``.
"""

import difflib
import logging
import re
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

LOGGER = logging.getLogger(__name__)

HUBEI_POPULATION = 58_500_000  # population used to derive susceptible counts
LATENT_DAYS = 5                # window of recent cases treated as exposed
FUZZY_THRESHOLD = 0.8          # minimum similarity for fuzzy column matches

REQUIRED_FIELDS = ("date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
NUMERIC_FIELDS = REQUIRED_FIELDS[1:]

FIELD_ALIASES = {
    "date": ["date", "日期", "report_date", "reportdate", "statistic_date", "stat date"],
    "cumulative_confirmed": ["cumulative_confirmed", "cumulative confirmed", "累计确诊",
                             "累计确诊病例", "total_confirmed", "confirmed_cumulative",
                             "cum_confirmed"],
    "cumulative_deaths": ["cumulative_deaths", "cumulative deaths", "累计死亡",
                          "累计死亡病例", "total_deaths", "cum_deaths", "deaths"],
    "cumulative_recovered": ["cumulative_recovered", "cumulative recovered", "累计治愈",
                             "累计出院", "累计治愈出院", "discharged", "recovered",
                             "cum_recovered", "total_recovered"],
}

_SEPARATORS = re.compile(r"[\s_\-./\\()（）:：]+")


def normalize_name(name):
    """Normalise a column name: lower case, separators and spaces removed."""
    return _SEPARATORS.sub("", str(name).strip().lower())


class DataProcessor:
    """Loads the raw epidemic workbook and derives standardised compartments."""

    def __init__(self):
        self.raw_data = None          # pandas.DataFrame with the standard fields
        self.source_path = None
        self.column_mapping = {}      # standard field -> source column name
        self.mapping_accuracy = 0.0   # matched fields / required fields
        self.match_log = []           # list of {"timestamp", "message"} entries
        self.integrity_issues = []    # messages from validate_raw_data()
        self.compartments = None      # DataFrame with date, S, E, I, R

    def _log(self, message, level=logging.INFO):
        """Record a message in the match log and in the logging system."""
        self.match_log.append({"timestamp": datetime.now(), "message": message})
        LOGGER.log(level, message)

    def match_columns(self, columns):
        """Map source column names to standard fields.

        Pass 1 uses exact normalised matches against the aliases; pass 2 uses
        the best difflib similarity above FUZZY_THRESHOLD.  Returns a dict
        standard field -> source column.
        """
        normalized = {col: normalize_name(col) for col in columns}
        mapping = {}
        scores = {}
        used = set()
        for field in REQUIRED_FIELDS:
            aliases = {normalize_name(alias) for alias in FIELD_ALIASES[field]}
            for col in columns:
                if col not in used and normalized[col] in aliases:
                    mapping[field] = col
                    scores[field] = 1.0
                    used.add(col)
                    break
        for field in REQUIRED_FIELDS:
            if field in mapping:
                continue
            aliases = [normalize_name(alias) for alias in FIELD_ALIASES[field]]
            best_col = None
            best_score = 0.0
            for col in columns:
                if col in used:
                    continue
                score = max(difflib.SequenceMatcher(None, normalized[col], alias).ratio()
                            for alias in aliases)
                if score > best_score:
                    best_col, best_score = col, score
            if best_col is not None and best_score >= FUZZY_THRESHOLD:
                mapping[field] = best_col
                scores[field] = best_score
                used.add(best_col)
        for field in REQUIRED_FIELDS:
            if field in mapping:
                self._log(f"matched column {mapping[field]!r} -> {field} "
                          f"(similarity {scores[field]:.2f})")
            else:
                self._log(f"no column matched standard field {field!r}", logging.WARNING)
        self.column_mapping = mapping
        self.mapping_accuracy = len(mapping) / len(REQUIRED_FIELDS)
        self._log(f"column mapping accuracy: {self.mapping_accuracy:.0%}")
        return mapping

    def load_raw_data(self, path):
        """Load the Excel workbook and build ``raw_data``.

        Returns False (with raw_data left as None) if the file cannot be read,
        is empty, or lacks the date or confirmed-case column.
        """
        self.raw_data = None
        self.source_path = str(path)
        try:
            frame = pd.read_excel(path, engine="openpyxl")
        except Exception as exc:  # missing, corrupt or unsupported file
            self._log(f"cannot load raw data from {path}: {exc}", logging.ERROR)
            return False
        if frame.empty:
            self._log(f"raw data file {path} contains no rows", logging.ERROR)
            return False
        self._log(f"loaded {frame.shape[0]} rows x {frame.shape[1]} columns from {path}")
        mapping = self.match_columns(list(frame.columns))
        if "date" not in mapping or "cumulative_confirmed" not in mapping:
            self._log("date or cumulative_confirmed column could not be matched",
                      logging.ERROR)
            return False
        standard = pd.DataFrame(index=frame.index)
        standard["date"] = frame[mapping["date"]]
        for field in NUMERIC_FIELDS:
            if field in mapping:
                standard[field] = frame[mapping[field]]
            else:
                self._log(f"{field} missing; filled with zeros", logging.WARNING)
                standard[field] = 0
        cleaned = self._clean(standard)
        if cleaned.empty:
            self._log("no usable rows after cleaning", logging.ERROR)
            return False
        self.raw_data = cleaned
        self.validate_raw_data()
        return True

    def _clean(self, frame):
        """Parse dates, coerce numbers, handle missing and negative values."""
        df = frame.copy().reset_index(drop=True)
        df["date"] = pd.to_datetime(df["date"], errors="coerce")
        bad_dates = int(df["date"].isna().sum())
        if bad_dates:
            self._log(f"dropped {bad_dates} rows with invalid dates", logging.WARNING)
            df = df[df["date"].notna()].reset_index(drop=True)
        for field in NUMERIC_FIELDS:
            values = pd.to_numeric(df[field], errors="coerce")
            missing = int(values.isna().sum())
            if missing:
                self._log(f"{missing} missing values in {field} filled by interpolation",
                          logging.WARNING)
            values = values.interpolate(limit_direction="both").fillna(0)
            negative = int((values < 0).sum())
            if negative:
                self._log(f"{negative} negative values in {field} clipped to 0",
                          logging.WARNING)
                values = values.clip(lower=0)
            df[field] = values.astype(float)
        df = df.sort_values("date").drop_duplicates("date", keep="last")
        return df.reset_index(drop=True)

    def validate_raw_data(self):
        """Run data consistency checks; return and log the list of issue strings."""
        issues = []
        df = self.raw_data
        if df is None:
            return issues
        if len(df) < 10:
            issues.append(f"series has only {len(df)} days; at least 10 are recommended")
        for field in NUMERIC_FIELDS:
            values = df[field].to_numpy(dtype=float)
            decreases = int(np.sum(np.diff(values) < 0)) if len(values) > 1 else 0
            if decreases:
                issues.append(f"{field} decreases on {decreases} day(s); cumulative "
                              "series should be non-decreasing")
        self.integrity_issues = issues
        for issue in issues:
            self._log(issue, logging.WARNING)
        return issues

    def compute_compartments(self, population=HUBEI_POPULATION, latent_days=LATENT_DAYS):
        """Derive daily S, E, I, R counts from the cumulative series.

        Definitions:
          R = cumulative deaths + cumulative recovered
          active = cumulative confirmed - R
          E = new confirmed cases in the last ``latent_days`` days (capped by active)
          I = active - E
          S = population - E - I - R
        """
        if self.raw_data is None:
            raise ValueError("no data loaded; call load_raw_data() first")
        df = self.raw_data
        confirmed = df["cumulative_confirmed"].to_numpy(dtype=float)
        removed = (df["cumulative_deaths"].to_numpy(dtype=float)
                   + df["cumulative_recovered"].to_numpy(dtype=float))
        new_cases = np.clip(np.diff(confirmed, prepend=confirmed[0]), 0.0, None)
        exposed = pd.Series(new_cases).rolling(latent_days, min_periods=1).sum().to_numpy()
        active = np.clip(confirmed - removed, 0.0, None)
        exposed = np.minimum(exposed, active)
        infectious = active - exposed
        susceptible = np.clip(float(population) - exposed - infectious - removed, 0.0, None)
        self.compartments = pd.DataFrame({
            "date": df["date"].to_numpy(),
            "S": susceptible,
            "E": exposed,
            "I": infectious,
            "R": removed,
        })
        self._log(f"computed daily compartments for {len(self.compartments)} days "
                  f"(N={population})")
        return self.compartments

    def export_standard_files(self, output_dir):
        """Write s.txt, i.txt, r.txt and e.txt (date and value per line).

        Returns the list of written file paths.
        """
        if self.compartments is None:
            raise ValueError("compartments not computed; call compute_compartments() first")
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        dates = pd.to_datetime(self.compartments["date"]).dt.strftime("%Y-%m-%d")
        paths = []
        for key, filename in (("S", "s.txt"), ("I", "i.txt"), ("R", "r.txt"), ("E", "e.txt")):
            path = output_dir / filename
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(f"date\t{key}\n")
                for day, value in zip(dates, self.compartments[key]):
                    handle.write(f"{day}\t{value:.2f}\n")
            paths.append(str(path))
        self._log(f"exported standard data files to {output_dir}")
        return paths
