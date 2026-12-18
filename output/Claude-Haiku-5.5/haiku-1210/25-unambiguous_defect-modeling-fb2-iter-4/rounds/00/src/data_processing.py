"""Loading, column matching, preprocessing and export of Hubei COVID-19 data.

The raw Excel table may use different column names. Each key field is matched
first by normalised exact name, then by a partial (substring) match that
ignores daily/new-case columns. Every decision is written to ``match_log``.
"""

import logging
import os
import re

import numpy as np
import pandas as pd

LOGGER = logging.getLogger("epidemic_project.data")

KEY_FIELDS = ("date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
NUMERIC_FIELDS = KEY_FIELDS[1:]

FIELD_ALIASES = {
    "date": ["date", "datetime", "report_date", "day", "日期", "报告日期", "时间"],
    "cumulative_confirmed": [
        "cumulative_confirmed", "cumulativeconfirmed", "total_confirmed",
        "confirmed", "confirmed_cases", "累计确诊", "累计确诊病例", "累计确诊人数",
    ],
    "cumulative_deaths": [
        "cumulative_deaths", "total_deaths", "deaths", "death",
        "累计死亡", "累计死亡病例",
    ],
    "cumulative_recovered": [
        "cumulative_recovered", "total_recovered", "recovered", "discharged",
        "discharge", "cured", "累计治愈", "累计出院", "累计治愈出院",
    ],
}

# Columns containing these words describe daily or current values, not cumulative totals.
EXCLUDED_WORDS = ("new", "daily", "increase", "新增", "每日", "现有", "current", "active", "update")


def _normalize(name):
    """Lower-case a column name and strip separators and brackets."""
    return re.sub(r"[\s_\-\[\]()（）]+", "", str(name).strip().lower())


class DataProcessor:
    """Load, check, preprocess and export the epidemic data.

    Attributes
    ----------
    raw_data : pandas.DataFrame or None
        Loaded table with columns "date", "cumulative_confirmed",
        "cumulative_deaths", "cumulative_recovered".
    processed : pandas.DataFrame or None
        Daily S, E, I, R values produced by ``preprocess``.
    match_log : list of str
        Messages describing column matching and data repairs.
    """

    def __init__(self):
        self.raw_data = None
        self.processed = None
        self.match_log = []
        self.source_path = None

    def _log(self, message, level=logging.INFO):
        """Record a message both in the match log and in the logger."""
        self.match_log.append(f"[{logging.getLevelName(level)}] {message}")
        LOGGER.log(level, message)

    def match_columns(self, columns):
        """Map standard field names onto the actual column names.

        Returns
        -------
        dict
            Mapping standard field -> column name (missing fields are absent).
        """
        normalized = {col: _normalize(col) for col in columns}
        mapping = {}
        used = set()
        for field, aliases in FIELD_ALIASES.items():
            alias_norm = [_normalize(alias) for alias in aliases]
            chosen, method = None, None
            for col in columns:
                if col not in used and normalized[col] in alias_norm:
                    chosen, method = col, "exact"
                    break
            if chosen is None:
                for col in columns:
                    if col in used:
                        continue
                    text = normalized[col]
                    if any(alias for alias in alias_norm if len(alias) >= 4 and alias in text) \
                            and not any(word in str(col).lower() for word in EXCLUDED_WORDS):
                        chosen, method = col, "partial"
                        break
            if chosen is None:
                self._log(f"no column matched field '{field}'", logging.WARNING)
            else:
                mapping[field] = chosen
                used.add(chosen)
                self._log(f"matched field '{field}' <- column '{chosen}' ({method} match)")
        return mapping

    def _date_column_fallback(self, table, columns):
        """Use the first column as dates when no date column was matched."""
        if not columns:
            return None
        first = columns[0]
        parsed = pd.to_datetime(table[first], errors="coerce")
        if parsed.notna().mean() > 0.5:
            self._log(f"date column not matched; using first column '{first}' as dates",
                      logging.WARNING)
            return first
        return None

    def load_raw_data(self, path):
        """Load the raw Excel (or CSV) table and standardise its key fields.

        Returns
        -------
        bool
            True on success; False (with raw_data left as None) if the file
            cannot be loaded or contains no usable rows.
        """
        self.raw_data = None
        self.match_log = []
        self.source_path = path
        self._log(f"loading raw data from {path}")
        if not path or not os.path.isfile(path):
            self._log(f"file not found: {path}", logging.ERROR)
            return False
        try:
            if str(path).lower().endswith(".csv"):
                table = pd.read_csv(path)
            else:
                table = pd.read_excel(path, engine="openpyxl")
        except Exception as exc:  # any read failure means the data is unavailable
            self._log(f"cannot read file: {exc}", logging.ERROR)
            return False
        if table is None or table.empty:
            self._log("the table is empty", logging.ERROR)
            return False

        self._log(f"table shape: {table.shape[0]} rows x {table.shape[1]} columns")
        columns = list(table.columns)
        mapping = self.match_columns(columns)
        date_col = mapping.get("date")
        if date_col is None:
            date_col = self._date_column_fallback(table, columns)
        if date_col is None:
            self._log("no date column available; data cannot be loaded", logging.ERROR)
            return False

        frame = pd.DataFrame({"date": pd.to_datetime(table[date_col], errors="coerce")})
        for field in NUMERIC_FIELDS:
            col = mapping.get(field)
            if col is None:
                self._log(f"field '{field}' missing; column filled with NaN", logging.WARNING)
                frame[field] = np.nan
            else:
                frame[field] = pd.to_numeric(table[col], errors="coerce")
                missing = int(frame[field].isna().sum())
                if missing:
                    self._log(f"field '{field}' has {missing} non-numeric/missing values",
                              logging.WARNING)

        before = len(frame)
        frame = (frame.dropna(subset=["date"])
                 .sort_values("date")
                 .drop_duplicates("date", keep="last")
                 .reset_index(drop=True))
        dropped = before - len(frame)
        if dropped:
            self._log(f"dropped {dropped} rows without a valid or with a duplicate date",
                      logging.WARNING)
        if frame.empty:
            self._log("no usable rows after cleaning", logging.ERROR)
            return False
        self.raw_data = frame
        self._log(f"loaded {len(frame)} daily records")
        return True

    def save_match_log(self, path):
        """Write the column matching and cleaning log to a text file."""
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("\n".join(self.match_log) + "\n")
        return path

    @staticmethod
    def _clean_cumulative(series, name):
        """Make a cumulative series numeric, gap-free and non-decreasing."""
        values = pd.to_numeric(series, errors="coerce")
        missing = int(values.isna().sum())
        if missing:
            LOGGER.warning("%s: %d missing values filled from neighbours", name, missing)
        values = values.ffill().bfill().fillna(0.0)
        negatives = int((values < 0).sum())
        if negatives:
            LOGGER.warning("%s: %d negative values set to 0", name, negatives)
        values = values.clip(lower=0.0)
        monotone = values.cummax()
        corrections = int((monotone != values).sum())
        if corrections:
            LOGGER.warning("%s: %d decreasing cumulative values corrected", name, corrections)
        return monotone

    def preprocess(self, population, latent_days=5):
        """Compute daily S, E, I, R values.

        Definitions (cumulative inputs C, D, Rc):
            I(t) = C(t) - Rc(t) - D(t)            active confirmed cases
            R(t) = Rc(t) + D(t)                    removed (recovered + dead)
            E(t) = C(t + latent_days) - C(t)       cases still to be confirmed
                                                   within the latency window
            S(t) = N - E(t) - I(t) - R(t)          remainder of the population
        E is a proxy: infected people who are not yet detected are not directly
        observed in the data.

        Returns
        -------
        pandas.DataFrame
            Columns: date, S, E, I, R (integers, one row per day).
        """
        if self.raw_data is None:
            raise RuntimeError("no raw data loaded; call load_raw_data first")
        if population is None or float(population) <= 0:
            raise ValueError("population must be positive")
        latent_days = int(latent_days)
        if latent_days < 0:
            raise ValueError("latent_days must be non-negative")
        population = float(population)
        df = self.raw_data

        confirmed = self._clean_cumulative(df["cumulative_confirmed"], "cumulative_confirmed")
        deaths = self._clean_cumulative(df["cumulative_deaths"], "cumulative_deaths")
        recovered = self._clean_cumulative(df["cumulative_recovered"], "cumulative_recovered")

        removed = recovered + deaths
        infected = (confirmed - removed).clip(lower=0.0)
        future = confirmed.shift(-latent_days).fillna(confirmed.iloc[-1])
        exposed = (future - confirmed).clip(lower=0.0)
        susceptible = (population - exposed - infected - removed).clip(lower=0.0)

        self.processed = pd.DataFrame({
            "date": df["date"].values,
            "S": np.rint(susceptible.values).astype(np.int64),
            "E": np.rint(exposed.values).astype(np.int64),
            "I": np.rint(infected.values).astype(np.int64),
            "R": np.rint(removed.values).astype(np.int64),
        })
        self._log(f"preprocessed {len(self.processed)} days (N={population:.0f}, "
                  f"latent window={latent_days} days)")
        return self.processed

    def get_series(self, name):
        """Return one processed compartment ("S", "E", "I" or "R") as a float array."""
        if self.processed is None:
            raise RuntimeError("no processed data; call preprocess first")
        return self.processed[name].to_numpy(dtype=float)

    def save_processed(self, output_dir):
        """Write s.txt, e.txt, i.txt and r.txt (tab-separated date and value)."""
        if self.processed is None:
            raise RuntimeError("no processed data; call preprocess first")
        os.makedirs(output_dir, exist_ok=True)
        written = {}
        for key, filename in (("S", "s.txt"), ("I", "i.txt"), ("R", "r.txt"), ("E", "e.txt")):
            path = os.path.join(output_dir, filename)
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("date\tvalue\n")
                for date, value in zip(self.processed["date"], self.processed[key]):
                    handle.write(f"{pd.Timestamp(date):%Y-%m-%d}\t{int(value)}\n")
            written[key] = path
        return written
