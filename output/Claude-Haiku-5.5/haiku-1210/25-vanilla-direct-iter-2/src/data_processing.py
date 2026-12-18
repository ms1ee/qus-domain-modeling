"""Data loading, column-name matching, integrity checks and preprocessing for
the Hubei Province COVID-19 data set.

Daily compartment definitions used by :meth:`DataProcessor.preprocess`:
    S = N - cumulative confirmed                 (susceptible)
    E = daily new confirmed cases                (exposed proxy)
    I = cumulative confirmed - deaths - recovered (active infectious)
    R = cumulative deaths + cumulative recovered  (removed)
so that S + I + R = N holds by construction.
"""

import logging
import os
import re
import shutil
from datetime import datetime

import numpy as np
import pandas as pd

from models.validation import check_population

logger = logging.getLogger(__name__)

STANDARD_FIELDS = ("date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
CUMULATIVE_FIELDS = STANDARD_FIELDS[1:]

FIELD_ALIASES = {
    "date": ["date", "日期", "时间", "report date", "report_date", "datetime",
             "statistic date", "统计日期", "报告日期"],
    "cumulative_confirmed": ["cumulative confirmed", "cumulative_confirmed", "累计确诊",
                             "累计确诊病例", "confirmed cumulative", "confirmed_cumulative",
                             "total confirmed", "total_confirmed", "累计病例"],
    "cumulative_deaths": ["cumulative deaths", "cumulative_deaths", "累计死亡", "累计死亡病例",
                          "deaths cumulative", "deaths_cumulative", "total deaths", "total_deaths"],
    "cumulative_recovered": ["cumulative recovered", "cumulative_recovered", "累计治愈",
                             "累计治愈病例", "累计出院", "累计出院病例", "recovered cumulative",
                             "recovered_cumulative", "total recovered", "total_recovered",
                             "cumulative discharged", "discharged"],
}


def normalize_name(name):
    """Normalise a column name: lower case, no spaces, underscores or hyphens."""
    return re.sub(r"[\s_\-]+", "", str(name).strip().lower())


class DataProcessor:
    """Loads and preprocesses the epidemic time series."""

    def __init__(self):
        self.raw_data = None
        self.processed = None
        self.population = None
        self.mapping = {}
        self.mapping_accuracy = 0.0
        self.match_log = []
        self.source_path = None

    # ------------------------------------------------------------ matching
    def match_columns(self, columns, frame=None):
        """Map standard field names to the columns of a table.

        Three passes are used: exact match after normalisation (case, spaces,
        underscores ignored; Chinese and English aliases), partial match
        (alias contained in the column name) and, for dates, content-based
        detection. Every decision is logged and stored in ``match_log``.

        Returns
        -------
        dict
            standard field -> original column name (only matched fields).
        """
        columns = list(columns)
        normalized = {col: normalize_name(col) for col in columns}
        mapping = {}
        used = set()
        log = []

        def accept(std, col, method):
            mapping[std] = col
            used.add(col)
            message = f"matched '{std}' <- '{col}' ({method})"
            log.append(message)
            logger.info(message)

        # Pass 1: exact match on normalised names
        for std in STANDARD_FIELDS:
            aliases = {normalize_name(alias) for alias in FIELD_ALIASES[std]}
            for col in columns:
                if col not in used and normalized[col] in aliases:
                    accept(std, col, "exact")
                    break

        # Pass 2: alias contained in the column name
        for std in STANDARD_FIELDS:
            if std in mapping:
                continue
            aliases = [normalize_name(alias) for alias in FIELD_ALIASES[std]]
            for col in columns:
                name = normalized[col]
                if col in used or not name:
                    continue
                if any(len(alias) >= 4 and alias in name for alias in aliases):
                    accept(std, col, "partial")
                    break

        # Pass 3: content-based date detection
        if "date" not in mapping and frame is not None:
            for col in columns:
                if col in used or list(frame.columns).count(col) != 1:
                    continue
                series = frame[col]
                if pd.api.types.is_numeric_dtype(series):
                    continue
                parsed = pd.to_datetime(series, errors="coerce")
                if parsed.notna().sum() > 0 and parsed.notna().mean() >= 0.9:
                    accept("date", col, "content")
                    break

        for std in STANDARD_FIELDS:
            if std not in mapping:
                message = f"no column matched for field '{std}'"
                log.append(message)
                logger.warning(message)

        self.mapping = mapping
        self.mapping_accuracy = len(mapping) / len(STANDARD_FIELDS)
        self.match_log = log
        logger.info("column mapping accuracy: %.0f%%", 100.0 * self.mapping_accuracy)
        if self.mapping_accuracy < 0.9:
            logger.warning("column mapping accuracy below the 90%% requirement")
        return mapping

    # ------------------------------------------------------------- loading
    def load_raw_data(self, path):
        """Load the Excel (or CSV) file and store the key fields in ``raw_data``.

        Returns
        -------
        bool
            True on success; False (with raw_data left as None) if the file
            cannot be loaded or required fields are missing.
        """
        self.raw_data = None
        self.source_path = path
        try:
            if not os.path.isfile(path):
                raise FileNotFoundError(f"no such file: {path}")
            if str(path).lower().endswith(".csv"):
                frame = pd.read_csv(path)
            else:
                engine = "openpyxl" if str(path).lower().endswith(".xlsx") else None
                frame = pd.read_excel(path, engine=engine)
        except Exception as exc:  # pandas raises many exception types
            logger.error("failed to load raw data from %s: %s", path, exc)
            return False

        if frame.empty:
            logger.error("raw data file %s contains no rows", path)
            return False

        mapping = self.match_columns(frame.columns, frame)
        missing = [field for field in STANDARD_FIELDS if field not in mapping]
        if missing:
            logger.error("required fields missing from %s: %s", path, ", ".join(missing))
            return False

        data = frame.rename(columns={col: std for std, col in mapping.items()})
        data = data.loc[:, ~data.columns.duplicated()].copy()
        data["date"] = pd.to_datetime(data["date"], errors="coerce")
        for field in CUMULATIVE_FIELDS:
            data[field] = pd.to_numeric(data[field], errors="coerce")

        invalid = {field: int(data[field].isna().sum()) for field in STANDARD_FIELDS}
        logger.info("missing or invalid values per field: %s", invalid)

        data = data[data["date"].notna()].sort_values("date").drop_duplicates("date")
        data = data.reset_index(drop=True)
        if data.empty:
            logger.error("no valid dated rows in %s", path)
            return False
        self.raw_data = data
        return True

    # ----------------------------------------------------- integrity checks
    def check_integrity(self):
        """Return a list of data-integrity problems (empty list if none)."""
        if self.raw_data is None:
            return ["no raw data loaded"]
        df = self.raw_data
        issues = []
        if len(df) < 2:
            issues.append(f"too few rows for modelling: {len(df)}")
        for field in STANDARD_FIELDS:
            missing = int(df[field].isna().sum())
            if missing:
                issues.append(f"{missing} missing value(s) in '{field}'")
        for field in CUMULATIVE_FIELDS:
            values = df[field].dropna()
            if (values < 0).any():
                issues.append(f"negative values in '{field}'")
            if (values.diff().dropna() < 0).any():
                issues.append(f"'{field}' is not monotonic (cumulative counts decrease)")
        both = df[["cumulative_confirmed", "cumulative_deaths", "cumulative_recovered"]].dropna()
        if ((both["cumulative_deaths"] + both["cumulative_recovered"]) > both["cumulative_confirmed"]).any():
            issues.append("deaths + recovered exceed confirmed cases on some days")
        for issue in issues:
            logger.warning("data integrity: %s", issue)
        if not issues:
            logger.info("data integrity checks passed")
        return issues

    # ------------------------------------------------------- preprocessing
    def preprocess(self, population):
        """Compute daily S, E, I, R series and store them in ``processed``.

        Missing values are interpolated, negative values clipped to zero, and
        non-monotonic cumulative series corrected with a cumulative maximum.
        """
        if self.raw_data is None:
            raise ValueError("no raw data loaded; call load_raw_data() first")
        N = check_population(population)
        df = self.raw_data[["date"] + list(CUMULATIVE_FIELDS)].copy()
        for field in CUMULATIVE_FIELDS:
            series = pd.to_numeric(df[field], errors="coerce")
            series = series.interpolate(limit_direction="both").fillna(0.0).clip(lower=0.0)
            decreases = int((series.diff() < 0).sum())
            if decreases:
                logger.warning("'%s' has %d decreasing step(s); applying cumulative maximum",
                               field, decreases)
                series = series.cummax()
            df[field] = series.astype(float)

        confirmed = df["cumulative_confirmed"].to_numpy()
        deaths = df["cumulative_deaths"].to_numpy()
        recovered = df["cumulative_recovered"].to_numpy()
        daily_new = np.diff(confirmed, prepend=confirmed[0])
        daily_new = np.clip(daily_new, 0.0, None)

        processed = pd.DataFrame({
            "date": df["date"].to_numpy(),
            "S": np.clip(N - confirmed, 0.0, None),
            "E": daily_new,
            "I": np.clip(confirmed - deaths - recovered, 0.0, None),
            "R": deaths + recovered,
        })
        deviation = float(np.max(np.abs(processed[["S", "I", "R"]].sum(axis=1) - N)))
        if deviation > 1e-6 * N:
            logger.warning("S + I + R deviates from N by up to %.3f", deviation)
        self.processed = processed
        self.population = N
        return processed

    def get_series(self, name):
        """Return one processed compartment ("S", "E", "I" or "R") as a float array."""
        if self.processed is None:
            raise ValueError("no processed data; call preprocess() first")
        return self.processed[name].to_numpy(dtype=float)

    def save_processed(self, output_dir):
        """Write s.txt, e.txt, i.txt and r.txt (tab separated: date, value).

        Returns
        -------
        dict
            compartment name -> written file path.
        """
        if self.processed is None:
            raise ValueError("no processed data; call preprocess() first")
        os.makedirs(output_dir, exist_ok=True)
        dates = pd.to_datetime(self.processed["date"]).dt.strftime("%Y-%m-%d")
        paths = {}
        for name in ("S", "E", "I", "R"):
            path = os.path.join(output_dir, f"{name.lower()}.txt")
            out = pd.DataFrame({"date": dates, name: self.processed[name].round(4)})
            out.to_csv(path, sep="\t", index=False)
            paths[name] = path
        logger.info("processed data written to %s", output_dir)
        return paths


def backup_file(path, backup_dir):
    """Copy ``path`` into ``backup_dir`` with a timestamp suffix (version management).

    Returns the backup path, or None if the source does not exist.
    """
    if not os.path.isfile(path):
        return None
    os.makedirs(backup_dir, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    base, ext = os.path.splitext(os.path.basename(path))
    target = os.path.join(backup_dir, f"{base}_{stamp}{ext}")
    shutil.copy2(path, target)
    logger.info("backup of %s written to %s", path, target)
    return target
