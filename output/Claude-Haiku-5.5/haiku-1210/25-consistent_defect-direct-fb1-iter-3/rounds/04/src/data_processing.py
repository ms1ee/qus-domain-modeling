"""Loading, column-name matching, preprocessing and export of epidemic data."""

import difflib
import logging
import os
import re
import unicodedata

import numpy as np
import pandas as pd

from config import HUBEI_POPULATION

logger = logging.getLogger("epidemic.data")

KEY_FIELDS = ("date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
CUMULATIVE_FIELDS = KEY_FIELDS[1:]

# Accepted column-name variants (mixed Chinese/English, underscores, spaces, case).
FIELD_ALIASES = {
    "date": ["date", "日期", "report_date", "reportdate", "datetime", "time", "时间", "day"],
    "cumulative_confirmed": [
        "cumulative_confirmed", "cumulative confirmed", "cumulativeConfirmed",
        "cum_confirmed", "total_confirmed", "confirmed_cumulative",
        "累计确诊", "累计确诊病例",
    ],
    "cumulative_deaths": [
        "cumulative_deaths", "cumulative deaths", "cum_deaths", "total_deaths",
        "deaths", "累计死亡", "累计死亡病例", "死亡",
    ],
    "cumulative_recovered": [
        "cumulative_recovered", "cumulative recovered", "cum_recovered",
        "total_recovered", "recovered", "cumulative_discharged", "discharged",
        "累计治愈", "累计出院", "治愈", "出院",
    ],
}

FUZZY_CUTOFF = 0.8


def normalize_name(name):
    """Normalize a column name: NFKC, lower case, drop separators and symbols."""
    text = unicodedata.normalize("NFKC", str(name)).strip().lower()
    return re.sub(r"[\W_]+", "", text)


class DataProcessor:
    """Loads Hubei COVID-19 data and derives daily S, E, I, R compartments."""

    def __init__(self):
        self.raw_data = None
        self.column_mapping = {}
        self.mapping_accuracy = 0.0
        self.match_log = []
        self.compartments = None

    def load_raw_data(self, path):
        """Load an Excel (or CSV) file. Returns False if it cannot be loaded."""
        self.raw_data = None
        self.column_mapping = {}
        self.mapping_accuracy = 0.0
        self.match_log = []
        try:
            path = os.fspath(path)
        except TypeError:
            logger.error("invalid data path: %r", path)
            return False
        if not isinstance(path, str) or not os.path.isfile(path):
            logger.error("data file not found: %s", path)
            return False
        try:
            if path.lower().endswith(".csv"):
                df = pd.read_csv(path)
            else:
                df = pd.read_excel(path, engine="openpyxl")
        except Exception as exc:  # any read/parse failure is reported, not raised
            logger.error("failed to read %s: %s", path, exc)
            return False
        if df.empty:
            logger.error("data file %s contains no rows", path)
            return False
        self.column_mapping = self.match_columns(list(df.columns))
        self.raw_data = df.rename(columns=self.column_mapping)
        logger.info("loaded %d rows x %d columns from %s", len(df), df.shape[1], path)
        return True

    def match_columns(self, columns):
        """Map raw column names to canonical key fields.

        Pass 1 uses exact matches on normalized names; pass 2 uses fuzzy
        matching (difflib ratio >= 0.8) for fields still unmatched.
        Every decision is written to self.match_log and the logger.
        Returns {raw_column: canonical_field}.
        """
        normalized = {col: normalize_name(col) for col in columns}
        mapping = {}
        used = set()
        log = []

        for field, aliases in FIELD_ALIASES.items():
            alias_norm = {normalize_name(a) for a in aliases}
            for col in columns:
                if col in used:
                    continue
                if normalized[col] and normalized[col] in alias_norm:
                    mapping[col] = field
                    used.add(col)
                    log.append(f"exact match: '{col}' -> {field}")
                    break

        for field, aliases in FIELD_ALIASES.items():
            if field in mapping.values():
                continue
            alias_norm = [normalize_name(a) for a in aliases]
            best_col, best_score = None, 0.0
            for col in columns:
                if col in used or not normalized[col]:
                    continue
                score = max(difflib.SequenceMatcher(None, normalized[col], a).ratio()
                            for a in alias_norm)
                if score > best_score:
                    best_col, best_score = col, score
            if best_col is not None and best_score >= FUZZY_CUTOFF:
                mapping[best_col] = field
                used.add(best_col)
                log.append(f"fuzzy match ({best_score:.2f}): '{best_col}' -> {field}")
            else:
                log.append(f"no match found for field '{field}'")

        matched = len({v for v in mapping.values() if v in KEY_FIELDS})
        self.mapping_accuracy = matched / len(KEY_FIELDS)
        self.match_log = log
        for line in log:
            logger.info("column matching: %s", line)
        logger.info("column mapping accuracy: %.1f%%", 100.0 * self.mapping_accuracy)
        if self.mapping_accuracy < 0.9:
            logger.warning("column mapping accuracy below 90%%")
        return mapping

    def check_integrity(self):
        """Return a list of data-integrity issues (empty list if none)."""
        if self.raw_data is None:
            return ["no data loaded"]
        issues = []
        df = self.raw_data
        for field in KEY_FIELDS:
            if field not in df.columns:
                issues.append(f"missing key field '{field}'")
                continue
            nulls = int(df[field].isna().sum())
            if nulls:
                issues.append(f"field '{field}' has {nulls} missing values")
            if field in CUMULATIVE_FIELDS:
                values = pd.to_numeric(df[field], errors="coerce")
                negatives = int((values < 0).sum())
                if negatives:
                    issues.append(f"field '{field}' has {negatives} negative values")
                decreases = int((values.diff() < 0).sum())
                if decreases:
                    issues.append(f"field '{field}' decreases on {decreases} days")
        for issue in issues:
            logger.warning("integrity check: %s", issue)
        return issues

    def save_raw_csv(self, path):
        """Save the loaded raw table as CSV."""
        if self.raw_data is None:
            raise ValueError("no raw data loaded")
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        self.raw_data.to_csv(path, index=False, encoding="utf-8-sig")
        return path

    def preprocess(self, population=HUBEI_POPULATION, incubation_days=5):
        """Compute daily S, E, I, R arrays from the cumulative data.

        Definitions:
            R = cumulative deaths + cumulative recovered
            I = cumulative confirmed - R (active confirmed cases)
            E = new confirmed cases over the next `incubation_days` days
                (cases still in the latent period, an estimate)
            S = population - E - I - R (clipped at zero)
        Returns the dict {"dates", "S", "E", "I", "R"} and stores it in self.compartments.
        """
        if self.raw_data is None:
            raise ValueError("no raw data loaded; call load_raw_data first")
        if not isinstance(population, (int, float)) or population <= 0:
            raise ValueError(f"population must be positive (got {population})")

        df = self.raw_data.copy()
        if "date" in df.columns:
            df["date"] = pd.to_datetime(df["date"], errors="coerce")
            df = df.dropna(subset=["date"]).sort_values("date").reset_index(drop=True)
        if df.empty:
            raise ValueError("no valid rows remain after cleaning")

        for field in CUMULATIVE_FIELDS:
            if field not in df.columns:
                logger.warning("field '%s' missing; treated as zero", field)
                df[field] = 0.0
            values = (pd.to_numeric(df[field], errors="coerce")
                      .interpolate(limit_direction="both")
                      .fillna(0.0)
                      .clip(lower=0.0)
                      .cummax())
            df[field] = values

        confirmed = df["cumulative_confirmed"].to_numpy(dtype=float)
        removed = (df["cumulative_deaths"].to_numpy(dtype=float)
                   + df["cumulative_recovered"].to_numpy(dtype=float))
        infectious = np.maximum(confirmed - removed, 0.0)
        new_cases = np.diff(confirmed, prepend=confirmed[0])
        k = max(1, int(incubation_days))
        n = len(confirmed)
        exposed = np.array([new_cases[t + 1:t + 1 + k].sum() for t in range(n)])
        susceptible = np.maximum(population - exposed - infectious - removed, 0.0)

        if "date" in df.columns and pd.api.types.is_datetime64_any_dtype(df["date"]):
            dates = df["date"].dt.strftime("%Y-%m-%d").tolist()
        else:
            dates = [str(i) for i in range(n)]

        self.compartments = {
            "dates": dates,
            "S": susceptible,
            "E": exposed,
            "I": infectious,
            "R": removed,
        }
        logger.info("preprocessed %d daily records", n)
        return dict(self.compartments)

    def save_compartments(self, out_dir):
        """Write s.txt, i.txt, r.txt, e.txt (one value per day) into out_dir."""
        if self.compartments is None:
            raise ValueError("compartments not computed; call preprocess first")
        os.makedirs(out_dir, exist_ok=True)
        paths = {}
        for key, fname in (("S", "s.txt"), ("I", "i.txt"), ("R", "r.txt"), ("E", "e.txt")):
            path = os.path.join(out_dir, fname)
            np.savetxt(path, self.compartments[key], fmt="%.6f",
                       header=f"Daily {key} compartment, Hubei Province (one value per day)")
            paths[key] = path
        return paths
