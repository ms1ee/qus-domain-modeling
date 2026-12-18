"""Loading, automatic column matching, cleaning and preprocessing of the
Hubei COVID-19 data set.

Column matching runs in three stages: exact match after name normalisation,
substring match, and fuzzy (difflib) match. Every decision is written to a
matching log together with an accuracy score for each mapped field.
"""

import datetime as _dt
import difflib
import logging
import os
import re

import numpy as np
import pandas as pd

LOGGER = logging.getLogger(__name__)

STANDARD_FIELDS = {
    "date": ["date", "日期", "time", "report_date", "report_time", "dt", "报告日期"],
    "cumulative_confirmed": [
        "cumulative_confirmed", "total_confirmed", "confirmed_cumulative",
        "confirmed_total", "confirmed", "累计确诊", "确诊", "累计确诊病例",
    ],
    "cumulative_deaths": [
        "cumulative_deaths", "total_deaths", "deaths_cumulative", "deaths",
        "death", "累计死亡", "死亡",
    ],
    "cumulative_recovered": [
        "cumulative_recovered", "total_recovered", "recovered_cumulative",
        "recovered", "cumulative_discharges", "discharges", "discharged",
        "累计出院", "出院", "治愈",
    ],
}
KEY_FIELDS = tuple(STANDARD_FIELDS)
FUZZY_CUTOFF = 0.75
SUBSTRING_SCORE = 0.9
# Columns containing these hints describe increments or ratios, not cumulative totals.
NON_CUMULATIVE_HINTS = ("new", "daily", "新增", "increase", "delta", "rate", "ratio")


def normalize_name(name):
    """Lower-case a column name and unify separators to single underscores."""
    text = str(name).strip().lower()
    text = re.sub(r"[\s\-\./]+", "_", text)
    text = re.sub(r"_+", "_", text).strip("_")
    return text


class DataProcessor:
    """Loads the epidemic workbook and computes daily S, E, I, R values."""

    def __init__(self):
        self.raw_data = None
        self.column_mapping = {}
        self.matching_log = []
        self.matching_accuracy = 0.0
        self.source_path = None

    def _log(self, entry):
        """Record a log entry with timestamp."""
        self.matching_log.append((_dt.datetime.now(), entry))
        LOGGER.info(entry)

    def match_columns(self, columns):
        """Match source column names to the standard fields.

        Returns a dict {standard_field: source_column}. Also fills
        ``column_mapping`` and ``matching_accuracy`` and logs every decision.
        """
        normalized = {col: normalize_name(col) for col in columns}
        mapping, scores, used = {}, {}, set()

        def assign(std, col, score, method):
            mapping[std] = col
            scores[std] = score
            used.add(col)
            self._log(f"matched '{col}' -> '{std}' (method={method}, accuracy={score:.2f})")

        def targets_for(std):
            return {normalize_name(s) for s in STANDARD_FIELDS[std]} | {normalize_name(std)}

        for std in KEY_FIELDS:
            for col, norm in normalized.items():
                if col not in used and norm in targets_for(std):
                    assign(std, col, 1.0, "exact")
                    break
        for std in KEY_FIELDS:
            if std in mapping:
                continue
            for col, norm in normalized.items():
                if col in used or any(h in norm for h in NON_CUMULATIVE_HINTS):
                    continue
                if any(len(t) >= 4 and t in norm for t in targets_for(std)):
                    assign(std, col, SUBSTRING_SCORE, "substring")
                    break
        for std in KEY_FIELDS:
            if std in mapping:
                continue
            best_ratio, best_col = 0.0, None
            for col, norm in normalized.items():
                if col in used or any(h in norm for h in NON_CUMULATIVE_HINTS):
                    continue
                ratio = max(
                    difflib.SequenceMatcher(None, norm, t).ratio() for t in targets_for(std)
                )
                if ratio > best_ratio:
                    best_ratio, best_col = ratio, col
            if best_col is not None and best_ratio >= FUZZY_CUTOFF:
                assign(std, best_col, round(best_ratio, 3), "fuzzy")
        for std in KEY_FIELDS:
            if std not in mapping:
                self._log(f"no source column matched standard field '{std}'")
        self.column_mapping = {
            std: {"sourceColumnName": mapping[std], "standardFieldName": std,
                  "matchAccuracy": scores[std]}
            for std in mapping
        }
        self.matching_accuracy = len(mapping) / len(KEY_FIELDS)
        return mapping

    def load_raw_data(self, path):
        """Load the data file (xlsx/xls/csv) and map its key fields.

        Returns True on success. Returns False and leaves ``raw_data`` as None
        if the file cannot be read or a required field cannot be matched.
        """
        self.raw_data = None
        self.column_mapping = {}
        if not path or not os.path.isfile(path):
            self._log(f"data file not found: {path}")
            return False
        try:
            if str(path).lower().endswith(".csv"):
                table = pd.read_csv(path)
            else:
                table = pd.read_excel(path)
        except Exception as exc:  # pylint: disable=broad-except
            self._log(f"failed to read '{path}': {exc}")
            return False
        if table.empty:
            self._log(f"data file '{path}' contains no rows")
            return False
        mapping = self.match_columns(table.columns)
        missing = [f for f in KEY_FIELDS if f not in mapping]
        if missing:
            self._log(f"cannot load data: missing fields {missing}")
            return False
        data = table[[mapping[f] for f in KEY_FIELDS]].copy()
        data.columns = list(KEY_FIELDS)
        data["date"] = pd.to_datetime(data["date"], errors="coerce")
        for col in KEY_FIELDS[1:]:
            data[col] = pd.to_numeric(data[col], errors="coerce")
        invalid_dates = int(data["date"].isna().sum())
        if invalid_dates:
            self._log(f"{invalid_dates} rows have unparseable dates")
        self.raw_data = data.reset_index(drop=True)
        self.source_path = path
        return True

    def clean_data(self):
        """Return a cleaned copy of the raw data.

        Drops rows without a valid date, removes duplicated dates, sorts by
        date, fills missing numbers from the previous value and enforces that
        cumulative series never decrease.
        """
        if self.raw_data is None:
            raise ValueError("no data loaded; call load_raw_data() first")
        frame = self.raw_data.dropna(subset=["date"]).sort_values("date")
        frame = frame.drop_duplicates("date").reset_index(drop=True)
        for col in KEY_FIELDS[1:]:
            values = frame[col].ffill().fillna(0.0).clip(lower=0.0).to_numpy(dtype=float)
            repaired = np.maximum.accumulate(values)
            changed = int(np.sum(repaired != values))
            if changed:
                self._log(f"repaired {changed} non-monotonic values in '{col}'")
            frame[col] = repaired
        return frame

    def compute_daily_states(self, population, incubation_days=5):
        """Compute the daily S, E, I, R series.

        I = cumulative confirmed - (deaths + recovered)
        R = deaths + recovered
        E = new confirmed cases over the last ``incubation_days`` days, capped at I
            (proxy for people still in the incubation period)
        S = N - E - I - R (so that S + E + I + R = N)

        Returns a DataFrame with columns date, cumulative_confirmed,
        cumulative_deaths, cumulative_recovered, new_confirmed, S, E, I, R.
        """
        cleaned = self.clean_data()
        confirmed = cleaned["cumulative_confirmed"].to_numpy(dtype=float)
        deaths = cleaned["cumulative_deaths"].to_numpy(dtype=float)
        recovered = cleaned["cumulative_recovered"].to_numpy(dtype=float)
        removed = deaths + recovered
        infectious = np.clip(confirmed - removed, 0.0, None)
        new_cases = np.clip(np.diff(confirmed, prepend=confirmed[0]), 0.0, None)
        window = max(1, int(incubation_days))
        recent = pd.Series(new_cases).rolling(window=window, min_periods=1).sum().to_numpy()
        exposed = np.minimum(recent, infectious)
        susceptible = population - (exposed + infectious + removed)
        if np.any(susceptible < 0):
            self._log("susceptible count became negative on some days and was clipped to 0")
        susceptible = np.clip(susceptible, 0.0, None)
        return pd.DataFrame({
            "date": cleaned["date"].to_numpy(),
            "cumulative_confirmed": confirmed,
            "cumulative_deaths": deaths,
            "cumulative_recovered": recovered,
            "new_confirmed": new_cases,
            "S": susceptible,
            "E": exposed,
            "I": infectious,
            "R": removed,
        })

    @staticmethod
    def write_state_files(daily, output_dir):
        """Write s.txt, i.txt, r.txt and e.txt (tab-separated: date and value).

        Returns a dict {compartment: file_path}.
        """
        os.makedirs(output_dir, exist_ok=True)
        paths = {}
        for column, file_name in (("S", "s.txt"), ("I", "i.txt"), ("R", "r.txt"), ("E", "e.txt")):
            path = os.path.join(output_dir, file_name)
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(f"date\t{column}\n")
                for date, value in zip(daily["date"], daily[column]):
                    stamp = pd.Timestamp(date).date().isoformat()
                    handle.write(f"{stamp}\t{float(value):.2f}\n")
            paths[column] = path
        return paths

    def write_matching_log(self, path):
        """Write the column matching log to a text file. Returns the path."""
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("Column matching log\n")
            for stamp, entry in self.matching_log:
                handle.write(f"{stamp:%Y-%m-%d %H:%M:%S} {entry}\n")
            handle.write(f"matching accuracy: {self.matching_accuracy:.2%}\n")
        return path
