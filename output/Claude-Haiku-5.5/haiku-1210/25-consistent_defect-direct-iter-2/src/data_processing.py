"""Real-data loading, automatic column matching, preprocessing and export.

The program reads Hubei Province COVID-19 data (Excel or CSV), matches the
column names automatically (mixed Chinese/English, underscores/spaces, case
differences), converts cumulative counts into daily S, E, I, R values and
writes the standardised text files.
"""

import logging
import re
from pathlib import Path

import numpy as np
import pandas as pd

from config import HUBEI_POPULATION, INCUBATION_LOOKAHEAD_DAYS

logger = logging.getLogger("data_processing")

KEY_FIELDS = (
    "date",
    "cumulative_confirmed",
    "cumulative_deaths",
    "cumulative_recovered",
)

ALIASES = {
    "date": ["date", "日期", "time", "report_date", "datetime", "day", "dt"],
    "cumulative_confirmed": [
        "cumulative_confirmed", "cumulative confirmed", "confirmed_cumulative",
        "total_confirmed", "confirmed", "cum_confirmed", "累计确诊", "累计确诊病例",
        "累计确诊人数", "ljqz",
    ],
    "cumulative_deaths": [
        "cumulative_deaths", "cumulative deaths", "deaths", "total_deaths", "death",
        "cum_deaths", "累计死亡", "累计死亡病例", "死亡",
    ],
    "cumulative_recovered": [
        "cumulative_recovered", "cumulative recovered", "recovered", "discharged",
        "cumulative_discharged", "累计出院", "累计治愈", "出院", "治愈", "cum_recovered", "cured",
    ],
}

# Keyword fallbacks used when no alias matches exactly (case-insensitive substring match).
KEYWORDS = {
    "date": ["date", "日期", "time"],
    "cumulative_confirmed": ["confirm", "确诊"],
    "cumulative_deaths": ["death", "dead", "死亡"],
    "cumulative_recovered": ["recover", "discharg", "cure", "出院", "治愈"],
}

# Columns describing non-cumulative quantities must not be used as cumulative fields.
EXCLUDE_KEYWORDS = ("new", "daily", "increase", "active", "current", "新增", "当日", "当天", "现有")


def normalize_name(name):
    """Normalise a column name: lower-case and strip spaces, underscores, dashes, punctuation."""
    text = str(name).strip().lower()
    return re.sub(r"[\s_\-./()（）:：]+", "", text)


class DataProcessor:
    """Load, match, preprocess and export epidemic case data."""

    def __init__(self, population=HUBEI_POPULATION):
        self.population = population
        self.raw_data = None
        self.processed_data = None
        self.column_mapping = {}
        self.match_log = []
        self.mapping_accuracy = 0.0
        self.source_path = None

    # ------------------------------------------------------------------ loading
    @staticmethod
    def _read_csv(path):
        """Read a CSV file trying common encodings."""
        last_error = None
        for encoding in ("utf-8-sig", "gbk"):
            try:
                return pd.read_csv(path, encoding=encoding)
            except UnicodeDecodeError as exc:
                last_error = exc
        raise ValueError(f"Cannot decode CSV file {path}: {last_error}")

    def match_columns(self, columns):
        """Match the source column names to the standard key fields.

        Matching order for each field:
          1. alias match after normalisation (case / spaces / underscores ignored);
          2. keyword match (substring) excluding non-cumulative columns.

        Returns:
            (mapping, log_lines, accuracy) where mapping is {standard_name: source_name}.
        """
        mapping, log = {}, []
        used = set()
        for field in KEY_FIELDS:
            alias_keys = {normalize_name(alias) for alias in ALIASES[field]}
            found, method = None, None
            for col in columns:
                if col not in used and normalize_name(col) in alias_keys:
                    found, method = col, "alias"
                    break
            if found is None:
                for col in columns:
                    if col in used:
                        continue
                    lowered = str(col).lower()
                    if any(word in lowered for word in EXCLUDE_KEYWORDS):
                        continue
                    if any(word in lowered for word in KEYWORDS[field]):
                        found, method = col, "keyword"
                        break
            if found is not None:
                used.add(found)
                mapping[field] = found
                log.append(f"[MATCH:{method}] source column '{found}' -> standard field '{field}'")
            else:
                log.append(f"[MISS] no source column found for standard field '{field}'")
        accuracy = len(mapping) / len(KEY_FIELDS)
        return mapping, log, accuracy

    def load_raw_data(self, path):
        """Load the raw epidemic table.

        Returns:
            True on success; False (raw_data stays None) if the file cannot be loaded.
        """
        self.raw_data = None
        try:
            file_path = Path(path)
            if not file_path.is_file():
                logger.error("Data file not found: %s", file_path)
                return False
            suffix = file_path.suffix.lower()
            if suffix == ".csv":
                df = self._read_csv(file_path)
            elif suffix in (".xlsx", ".xlsm"):
                df = pd.read_excel(file_path, engine="openpyxl")
            elif suffix == ".xls":
                df = pd.read_excel(file_path)
            else:
                logger.error("Unsupported data file format: %s", suffix)
                return False
        except Exception as exc:  # any loading problem is reported, not raised
            logger.error("Failed to load data file %s: %s", path, exc)
            return False

        if df is None or df.empty:
            logger.error("Data file %s contains no rows", path)
            return False

        df.columns = [str(col).strip() for col in df.columns]
        mapping, log, accuracy = self.match_columns(list(df.columns))
        for line in log:
            logger.info(line)
        logger.info("Column mapping accuracy: %.1f%%", accuracy * 100)
        self.match_log = log
        self.mapping_accuracy = accuracy
        self.column_mapping = mapping

        if accuracy < 0.9:
            logger.warning("Column mapping accuracy %.1f%% is below the 90%% target", accuracy * 100)

        rename = {original: field for field, original in mapping.items()}
        df = df.rename(columns=rename)
        ordered = [f for f in KEY_FIELDS if f in df.columns] + [
            c for c in df.columns if c not in KEY_FIELDS
        ]
        self.raw_data = df[ordered].copy()
        self.source_path = file_path
        return True

    def save_raw_csv(self, path):
        """Store the loaded raw table as a CSV file (raw data format)."""
        if self.raw_data is None:
            raise ValueError("No raw data loaded")
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self.raw_data.to_csv(path, index=False)
        return path

    # ------------------------------------------------------------ integrity
    def check_data_integrity(self, df=None):
        """Check the raw table: missing fields, missing/negative values, non-monotonic cumulative counts."""
        table = self.raw_data if df is None else df
        issues = []
        if table is None:
            issues.append("no data loaded")
        else:
            missing = [f for f in KEY_FIELDS if f not in table.columns]
            if missing:
                issues.append(f"missing key fields: {missing}")
            else:
                n_missing = int(table[list(KEY_FIELDS)].isna().sum().sum())
                if n_missing:
                    issues.append(f"{n_missing} missing values in key fields")
                numeric = table[list(KEY_FIELDS[1:])].apply(pd.to_numeric, errors="coerce")
                n_negative = int((numeric < 0).sum().sum())
                if n_negative:
                    issues.append(f"{n_negative} negative values in case counts")
                for col in KEY_FIELDS[1:]:
                    decreases = int((numeric[col].diff().dropna() < 0).sum())
                    if decreases:
                        issues.append(f"cumulative field '{col}' decreases on {decreases} days")
                n_dup = int(table["date"].duplicated().sum())
                if n_dup:
                    issues.append(f"{n_dup} duplicated dates")
        for issue in issues:
            logger.warning("Integrity check: %s", issue)
        if not issues:
            logger.info("Input data integrity check passed")
        return issues

    # --------------------------------------------------------- preprocessing
    def preprocess(self, population=None):
        """Convert cumulative counts into daily S, E, I, R values.

        Definitions (population N):
            R = cumulative deaths + cumulative recovered (removed)
            I = cumulative confirmed - R (active infections)
            E = cases confirmed within the next INCUBATION_LOOKAHEAD_DAYS days
                (approximate exposed individuals awaiting confirmation)
            S = N - I - E - R

        Returns:
            pandas.DataFrame with columns date, S, E, I, R (also stored in processed_data).
        """
        if self.raw_data is None:
            raise ValueError("No raw data loaded; call load_raw_data() first")
        missing = [f for f in KEY_FIELDS if f not in self.raw_data.columns]
        if missing:
            raise ValueError(f"Cannot preprocess; missing key fields: {missing}")

        population = float(population or self.population)
        df = self.raw_data[list(KEY_FIELDS)].copy()
        df["date"] = pd.to_datetime(df["date"], errors="coerce")
        n_bad_dates = int(df["date"].isna().sum())
        if n_bad_dates:
            logger.warning("Dropping %d rows with unreadable dates", n_bad_dates)
            df = df.dropna(subset=["date"])
        value_cols = list(KEY_FIELDS[1:])
        for col in value_cols:
            df[col] = pd.to_numeric(df[col], errors="coerce")
        df = df.sort_values("date").drop_duplicates("date", keep="last").reset_index(drop=True)
        df[value_cols] = df[value_cols].interpolate(limit_direction="both").fillna(0.0)
        if df.empty:
            raise ValueError("No valid rows remain after preprocessing")

        # Cumulative counts cannot decrease; enforce this for robustness.
        for col in value_cols:
            df[col] = np.maximum.accumulate(df[col].to_numpy(dtype=float))

        confirmed = df["cumulative_confirmed"].to_numpy(dtype=float)
        removed = df["cumulative_deaths"].to_numpy(dtype=float) + df[
            "cumulative_recovered"
        ].to_numpy(dtype=float)
        infected = np.clip(confirmed - removed, 0.0, None)

        k = INCUBATION_LOOKAHEAD_DAYS
        future = np.concatenate([confirmed[k:], np.full(min(k, len(confirmed)), confirmed[-1])])
        future = future[: len(confirmed)]
        exposed = np.clip(future - confirmed, 0.0, None)

        susceptible = population - infected - exposed - removed
        if np.any(susceptible < 0):
            logger.warning("Susceptible count became negative on %d days; clipped to 0",
                           int(np.sum(susceptible < 0)))
            susceptible = np.clip(susceptible, 0.0, None)

        self.processed_data = pd.DataFrame(
            {"date": df["date"].to_numpy(), "S": susceptible, "E": exposed, "I": infected, "R": removed}
        )
        return self.processed_data

    def check_processed_consistency(self, population=None):
        """Verify S + E + I + R == N for every day (result data consistency check)."""
        if self.processed_data is None:
            raise ValueError("No processed data available")
        population = float(population or self.population)
        total = self.processed_data[["S", "E", "I", "R"]].sum(axis=1).to_numpy()
        issues = []
        deviation = np.abs(total - population)
        bad_days = int(np.sum(deviation > 1e-3 * population))
        if bad_days:
            issues.append(f"S+E+I+R differs from N on {bad_days} days")
        if np.any(self.processed_data[["S", "E", "I", "R"]].to_numpy() < 0):
            issues.append("negative compartment values in processed data")
        for issue in issues:
            logger.warning("Consistency check: %s", issue)
        if not issues:
            logger.info("Processed data consistency check passed")
        return issues

    def save_processed_files(self, output_dir):
        """Write s.txt, i.txt, r.txt, e.txt (one value per day) and processed_data.csv."""
        if self.processed_data is None:
            raise ValueError("No processed data available to save")
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        start = pd.Timestamp(self.processed_data["date"].iloc[0]).date()
        end = pd.Timestamp(self.processed_data["date"].iloc[-1]).date()
        for file_name, column in (("s.txt", "S"), ("i.txt", "I"), ("r.txt", "R"), ("e.txt", "E")):
            np.savetxt(
                out / file_name,
                self.processed_data[column].to_numpy(dtype=float),
                fmt="%.4f",
                header=f"Daily {column} values from {start} to {end} (one value per day)",
                comments="# ",
            )
        self.processed_data.to_csv(out / "processed_data.csv", index=False)
        return out
