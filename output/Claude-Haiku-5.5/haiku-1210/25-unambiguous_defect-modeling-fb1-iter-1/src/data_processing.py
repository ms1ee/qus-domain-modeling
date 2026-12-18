"""Loading, field matching, preprocessing and export of Hubei COVID-19 data (PRD 2.2)."""

import logging
import os
import re
from dataclasses import dataclass

import numpy as np
import pandas as pd

from validation import require_number

LOGGER = logging.getLogger(__name__)

STANDARD_FIELD_SYNONYMS = {
    "date": ["date", "日期", "report_date", "reportdate", "time", "day"],
    "cumulative_confirmed": [
        "cumulative_confirmed", "cumulative_cases", "total_confirmed", "confirmed_cases",
        "confirmed", "累计确诊", "累计确诊病例", "确诊", "累计病例",
    ],
    "cumulative_deaths": [
        "cumulative_deaths", "total_deaths", "deaths", "death", "累计死亡", "死亡",
        "累计死亡病例",
    ],
    "cumulative_recovered": [
        "cumulative_recovered", "cumulative_discharges", "recovered", "discharges",
        "discharge", "cured", "累计出院", "出院", "累计治愈", "治愈",
    ],
}
REQUIRED_FIELDS = ("date", "cumulative_confirmed")
NUMERIC_FIELDS = ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")


@dataclass
class FieldMapping:
    """Result of matching one standard field to a source column."""

    standard_field: str
    source_column: str
    match_log: str


def _normalize(text):
    """Lower-case and strip everything except letters, digits and CJK characters."""
    return re.sub(r"[^0-9a-z\u4e00-\u9fff]", "", str(text).strip().lower())


class DataProcessor:
    """Loads raw epidemic data, matches fields, derives S/E/I/R and writes text files."""

    def __init__(self):
        self.raw_data = None
        self.field_mappings = []
        self.match_log = []
        self.compartments = None
        self.source_path = None

    def _log(self, message):
        self.match_log.append(message)
        LOGGER.info(message)

    def load_raw_data(self, path):
        """Load an Excel or CSV file and standardise its key fields.

        Returns:
            True on success; False (raw_data stays None) if the file cannot be loaded
            or the required fields cannot be identified.
        """
        self.raw_data = None
        self.field_mappings = []
        self.match_log = []
        if not path or not os.path.isfile(path):
            self._log(f"data file not found: {path}")
            return False
        ext = os.path.splitext(path)[1].lower()
        try:
            if ext == ".xlsx":
                table = pd.read_excel(path, engine="openpyxl")
            elif ext == ".csv":
                table = pd.read_csv(path)
            else:
                self._log(f"unsupported file type: {ext}")
                return False
        except Exception as exc:  # any read failure is reported, never raised
            self._log(f"failed to read {path}: {exc}")
            return False
        if table is None or table.empty:
            self._log("data file is empty")
            return False
        self._log(f"read {len(table)} rows x {table.shape[1]} columns from {path}")
        standardized = self._standardize(table)
        if standardized is None:
            return False
        self.raw_data = standardized
        self.source_path = path
        return True

    def _standardize(self, table):
        """Match columns to standard fields and clean the values."""
        original = list(table.columns)
        columns = [str(c) for c in original]
        label_of = dict(zip(columns, original))
        used = set()
        mapped = {}
        self.field_mappings = []
        for field, synonyms in STANDARD_FIELD_SYNONYMS.items():
            best = (0, None, None)
            for col in columns:
                if col in used:
                    continue
                norm = _normalize(col)
                if not norm:
                    continue
                for syn in synonyms:
                    ns = _normalize(syn)
                    if not ns:
                        continue
                    if norm == ns:
                        score = 1000 + len(ns)
                    elif ns in norm:
                        score = len(ns)
                    elif len(norm) >= 3 and norm in ns:
                        score = len(norm)
                    else:
                        continue
                    if score > best[0]:
                        best = (score, col, syn)
            score, col, syn = best
            if col is None:
                message = f"field '{field}': no matching column found"
                self.field_mappings.append(FieldMapping(field, "", message))
            else:
                used.add(col)
                mapped[field] = label_of[col]
                message = (f"field '{field}' <- column '{col}' "
                           f"(synonym '{syn}', score {score})")
                self.field_mappings.append(FieldMapping(field, col, message))
            self._log(message)

        missing = [f for f in REQUIRED_FIELDS if f not in mapped]
        if missing:
            self._log(f"required field(s) missing: {', '.join(missing)}")
            return None

        df = pd.DataFrame({f: table[mapped[f]].to_numpy() for f in mapped})
        df["date"] = pd.to_datetime(df["date"], errors="coerce")
        invalid_dates = int(df["date"].isna().sum())
        if invalid_dates:
            self._log(f"dropped {invalid_dates} rows with invalid dates")
        df = df.dropna(subset=["date"]).sort_values("date")
        duplicates = int(df.duplicated(subset=["date"], keep="last").sum())
        if duplicates:
            self._log(f"dropped {duplicates} duplicated dates (kept last)")
            df = df.drop_duplicates(subset=["date"], keep="last")

        for field in NUMERIC_FIELDS:
            if field not in df.columns:
                df[field] = 0.0
                self._log(f"optional field '{field}' absent; filled with 0")
            values = pd.to_numeric(df[field], errors="coerce")
            n_bad = int(values.isna().sum())
            if n_bad:
                self._log(f"'{field}': {n_bad} non-numeric values interpolated")
            values = values.interpolate(limit_direction="both").fillna(0.0)
            n_neg = int((values < 0).sum())
            if n_neg:
                self._log(f"'{field}': {n_neg} negative values clipped to 0")
                values = values.clip(lower=0.0)
            n_drop = int((values.diff() < 0).sum())
            if n_drop:
                self._log(f"'{field}': {n_drop} decreasing cumulative points; "
                          "replaced by running maximum")
            df[field] = np.maximum.accumulate(values.to_numpy(dtype=float))

        df = df.reset_index(drop=True)
        if df.empty:
            self._log("no valid rows after cleaning")
            return None
        self._log(f"standardised table has {len(df)} rows")
        return df[["date", *NUMERIC_FIELDS]]

    def compute_compartments(self, population, latent_days=5):
        """Derive daily S, E, I, R counts.

        I = cumulative confirmed - (deaths + recovered)  (active confirmed cases)
        R = deaths + recovered
        E = cases confirmed within the next latent_days days (estimated exposures)
        S = population - cumulative confirmed - E

        Returns:
            pandas.DataFrame with columns date, S, E, I, R.
        """
        if self.raw_data is None:
            raise ValueError("no data loaded")
        n_pop = require_number("population", population)
        if n_pop <= 0:
            raise ValueError("population must be positive")
        lag = int(require_number("latent_days", latent_days))
        if lag < 1:
            raise ValueError("latent_days must be >= 1")
        df = self.raw_data
        cum_conf = df["cumulative_confirmed"].to_numpy(dtype=float)
        removed = (df["cumulative_deaths"].to_numpy(dtype=float)
                   + df["cumulative_recovered"].to_numpy(dtype=float))
        n = len(cum_conf)
        future = np.minimum(np.arange(n) + lag, n - 1)
        exposed = np.maximum(cum_conf[future] - cum_conf, 0.0)
        infectious = np.maximum(cum_conf - removed, 0.0)
        susceptible = np.maximum(n_pop - cum_conf - exposed, 0.0)
        if np.any(cum_conf > n_pop):
            self._log("cumulative confirmed exceeds population on some days")
        self.compartments = pd.DataFrame({
            "date": df["date"].to_numpy(),
            "S": susceptible,
            "E": exposed,
            "I": infectious,
            "R": removed,
        })
        return self.compartments

    def save_standard_files(self, output_dir):
        """Write s.txt, e.txt, i.txt and r.txt (tab-separated: date, value).

        Returns:
            dict mapping "S", "E", "I", "R" to the written file paths.
        """
        if self.compartments is None:
            raise ValueError("compartments not computed")
        os.makedirs(output_dir, exist_ok=True)
        dates = self.compartments["date"].dt.strftime("%Y-%m-%d").tolist()
        paths = {}
        for key, filename in (("S", "s.txt"), ("E", "e.txt"), ("I", "i.txt"), ("R", "r.txt")):
            path = os.path.join(output_dir, filename)
            values = self.compartments[key].to_numpy(dtype=float)
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("# date\tvalue\n")
                for day, value in zip(dates, values):
                    handle.write(f"{day}\t{value:.4f}\n")
            paths[key] = path
        return paths
