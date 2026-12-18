"""Loading, validating and converting Hubei Province COVID-19 data into SEIR states."""
from __future__ import annotations

import logging
import os
import re

import numpy as np
import pandas as pd

from validation import require_positive

logger = logging.getLogger(__name__)

STANDARD_COLUMNS = ["date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered"]

# Accepted header variants (English and Chinese) for each standard field.
COLUMN_ALIASES = {
    "date": ["date", "datetime", "time", "report_date", "日期", "时间"],
    "cumulative_confirmed": [
        "cumulative_confirmed", "cum_confirmed", "total_confirmed", "confirmed",
        "confirmed_cases", "累计确诊", "确诊", "累计确诊病例",
    ],
    "cumulative_deaths": [
        "cumulative_deaths", "cum_deaths", "total_deaths", "deaths", "death",
        "累计死亡", "死亡",
    ],
    "cumulative_recovered": [
        "cumulative_recovered", "cum_recovered", "total_recovered", "recovered",
        "discharged", "cured", "累计治愈", "治愈", "累计出院", "出院",
    ],
}

# Columns whose names contain these words are daily increments, never cumulative totals.
EXCLUDED_WORDS = ("new", "daily", "新增", "每日")

EXPECTED_ROWS = 77


def _normalize(name):
    """Lower-case a header and strip spaces, underscores, punctuation and brackets."""
    return re.sub(r"[\s_\-\(\)\uff08\uff09:/\\.]+", "", str(name).strip().lower())


class DataProcessor:
    """Reads the Excel data set, matches columns and derives daily S, E, I, R series."""

    def __init__(self):
        self.raw_data = None
        self.match_log = []
        self.column_mapping = {}
        self.daily = None

    def load_raw_data(self, path) -> bool:
        """Load the Excel file. Returns False (and leaves ``raw_data`` None) on failure."""
        self.raw_data = None
        self.match_log = []
        if not path or not os.path.isfile(path):
            logger.error("raw data file not found: %s", path)
            return False
        try:
            table = pd.read_excel(path, engine="openpyxl")
        except Exception as exc:  # any read/parse failure must not crash the program
            logger.error("cannot read %s: %s", path, exc)
            return False
        if table is None or table.empty:
            logger.error("raw data file %s contains no rows", path)
            return False

        mapping = self._match_columns(list(table.columns))
        self.column_mapping = mapping
        if "date" not in mapping:
            logger.error("no date column could be matched in %s", path)
            return False

        data = pd.DataFrame(index=table.index)
        for std in STANDARD_COLUMNS:
            if std in mapping:
                data[std] = table[mapping[std]]
            else:
                logger.warning("standard field '%s' is missing; filled with NaN", std)
                data[std] = np.nan

        dates = data["date"]
        if pd.api.types.is_numeric_dtype(dates):
            parsed = pd.to_datetime(dates, unit="D", origin="1899-12-30", errors="coerce")
        else:
            parsed = pd.to_datetime(dates, errors="coerce")
        data["date"] = parsed
        invalid = int(parsed.isna().sum())
        if invalid:
            logger.warning("%d rows with unreadable dates were dropped", invalid)

        for std in STANDARD_COLUMNS[1:]:
            data[std] = pd.to_numeric(data[std], errors="coerce")

        data = data.dropna(subset=["date"]).sort_values("date").reset_index(drop=True)
        if data.empty:
            logger.error("no valid rows remain after date parsing")
            return False
        if len(data) != EXPECTED_ROWS:
            logger.warning("expected %d rows, found %d", EXPECTED_ROWS, len(data))

        self.raw_data = data
        self.check_integrity()
        return True

    def _match_columns(self, columns):
        """Map raw column names onto standard field names; records a matching log."""
        normalized = {}
        for col in columns:
            normalized.setdefault(_normalize(col), col)
        mapping = {}
        used = set()
        for std, aliases in COLUMN_ALIASES.items():
            alias_keys = [_normalize(alias) for alias in aliases]
            chosen, how = None, ""
            for key in alias_keys:  # pass 1: exact (normalised) match
                if key in normalized and normalized[key] not in used:
                    chosen, how = normalized[key], "exact"
                    break
            if chosen is None:  # pass 2: partial match, excluding daily-increment columns
                for col_key, col in normalized.items():
                    if col in used or any(word in col_key for word in EXCLUDED_WORDS):
                        continue
                    if any(len(key) >= 2 and key in col_key for key in alias_keys):
                        chosen, how = col, "partial"
                        break
            if chosen is None:
                message = f"{std}: no matching column found"
                self.match_log.append(message)
                logger.warning(message)
                continue
            mapping[std] = chosen
            used.add(chosen)
            message = f"{std} <- '{chosen}' ({how} match)"
            self.match_log.append(message)
            logger.info(message)
        return mapping

    def check_integrity(self):
        """Log and return data integrity issues (missing, negative, decreasing values)."""
        if self.raw_data is None:
            return ["no data loaded"]
        issues = []
        df = self.raw_data
        for col in STANDARD_COLUMNS[1:]:
            missing = int(df[col].isna().sum())
            if missing:
                issues.append(f"{col}: {missing} missing or non-numeric values")
            negative = int((df[col] < 0).sum())
            if negative:
                issues.append(f"{col}: {negative} negative values")
            decreasing = int((df[col].diff() < 0).sum())
            if decreasing:
                issues.append(f"{col}: {decreasing} decreases in a cumulative series")
        if df["date"].duplicated().any():
            issues.append("duplicate dates present")
        for issue in issues:
            logger.warning("data integrity: %s", issue)
        return issues

    def compute_daily_states(self, population, latent_days=5):
        """Derive daily S, E, I, R counts for the population.

        Definitions (documented approximations):
            R(t) = cumulative deaths + cumulative recovered
            I(t) = cumulative confirmed - R(t)                  (active confirmed cases)
            E(t) = new confirmed cases in the next ``latent_days`` days (unconfirmed exposed)
            S(t) = N - E(t) - I(t) - R(t)
        Abnormal values are replaced by interpolation and cumulative series are made
        monotone before use.
        """
        if self.raw_data is None:
            raise ValueError("no data loaded; call load_raw_data() first")
        N = require_positive("population", population)
        latent = int(require_positive("latent_days", latent_days))
        df = self.raw_data

        series = {}
        for std in STANDARD_COLUMNS[1:]:
            values = df[std].astype(float).where(lambda s: s >= 0)
            values = values.interpolate(limit_direction="both")
            if values.isna().all():
                raise ValueError(f"column '{std}' has no usable values")
            series[std] = np.maximum.accumulate(values.to_numpy(dtype=float))

        confirmed = series["cumulative_confirmed"]
        removed = series["cumulative_deaths"] + series["cumulative_recovered"]
        n = confirmed.size
        new_cases = np.diff(confirmed, prepend=confirmed[0])
        exposed = np.zeros(n)
        for day in range(n):
            exposed[day] = new_cases[day + 1:day + 1 + latent].sum()
        infectious = np.clip(confirmed - removed, 0.0, None)
        recovered = removed
        exposed = np.minimum(exposed, np.clip(N - infectious - recovered, 0.0, None))
        susceptible = np.clip(N - exposed - infectious - recovered, 0.0, None)

        self.daily = {
            "dates": df["date"].dt.strftime("%Y-%m-%d").tolist(),
            "S": susceptible,
            "E": exposed,
            "I": infectious,
            "R": recovered,
        }
        return self.daily

    def save_daily_files(self, daily, out_dir):
        """Write s.txt, i.txt, r.txt and e.txt (one value per line) into ``out_dir``."""
        os.makedirs(out_dir, exist_ok=True)
        paths = {}
        for key, filename in (("S", "s.txt"), ("I", "i.txt"), ("R", "r.txt"), ("E", "e.txt")):
            path = os.path.join(out_dir, filename)
            np.savetxt(path, np.asarray(daily[key], dtype=float), fmt="%.4f")
            paths[key] = path
        logger.info("daily state files written to %s", out_dir)
        return paths

    def write_match_log(self, path):
        """Write the column matching log to a text file."""
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("Column matching log\n")
            handle.write("\n".join(self.match_log) + "\n")
        return path
