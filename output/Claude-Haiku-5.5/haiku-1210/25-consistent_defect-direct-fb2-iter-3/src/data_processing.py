"""Loading, column-name matching and preprocessing of Hubei COVID-19 data."""

import logging
import re
from pathlib import Path

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

REQUIRED_FIELDS = ("date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
NUMERIC_FIELDS = ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")

# Known column-name variants (mixed Chinese/English, underscores, spaces, case).
FIELD_ALIASES = {
    "date": ["date", "日期", "time", "report_date", "reportdate", "dt"],
    "cumulative_confirmed": [
        "cumulative_confirmed", "cum_confirmed", "total_confirmed", "confirmed",
        "累计确诊", "累计确诊病例", "确诊", "累计确诊人数",
    ],
    "cumulative_deaths": [
        "cumulative_deaths", "cum_deaths", "total_deaths", "deaths", "death",
        "累计死亡", "死亡", "累计死亡人数",
    ],
    "cumulative_recovered": [
        "cumulative_recovered", "cum_recovered", "total_recovered", "recovered",
        "cured", "discharged", "cumulative_discharged", "累计出院", "出院",
        "累计治愈", "治愈",
    ],
}


def _compact(name):
    """Normalise a column name: lower case, no separators or punctuation."""
    text = str(name).strip().lower()
    return re.sub(r"[\s_\-\./\\()（）\[\]:：]+", "", text)


class DataProcessor:
    """Loads raw epidemic data and derives daily S, E, I, R series."""

    def __init__(self):
        self.raw_data = None
        self.column_mapping = {}
        self.mapping_log = []
        self.mapping_accuracy = 0.0
        self.integrity_issues = []

    # ------------------------------------------------------------------ loading
    def load_raw_data(self, path):
        """Load an Excel or CSV file and standardise its key columns.

        Returns True on success. On failure returns False and leaves raw_data None.
        """
        self.raw_data = None
        self.column_mapping = {}
        self.mapping_log = []
        self.integrity_issues = []
        path = Path(path)
        try:
            if not path.exists():
                raise FileNotFoundError(f"file not found: {path}")
            suffix = path.suffix.lower()
            if suffix == ".xlsx":
                frame = pd.read_excel(path, engine="openpyxl")
            elif suffix == ".csv":
                frame = pd.read_csv(path)
            else:
                raise ValueError(f"unsupported file type '{suffix}' (use .xlsx or .csv)")
        except Exception as exc:  # any I/O or parsing problem means "cannot load"
            logger.error("Cannot load raw data from %s: %s", path, exc)
            return False
        if frame.empty:
            logger.error("Raw data file %s contains no rows", path)
            return False

        mapping = self.match_columns(list(frame.columns))
        for line in self.mapping_log:
            logger.info(line)
        missing = [field for field in REQUIRED_FIELDS if field not in mapping]
        if missing:
            logger.error("Missing required fields: %s", ", ".join(missing))
            return False

        frame = frame.rename(columns={orig: std for std, orig in mapping.items()})
        cleaned = self._clean(frame)
        if cleaned is None:
            return False
        self.raw_data = cleaned
        self.column_mapping = mapping
        logger.info("Loaded %d rows from %s", len(cleaned), path)
        return True

    def match_columns(self, columns):
        """Map raw column names to the standard field names.

        Pass 1 matches normalised names exactly; pass 2 accepts an alias contained
        in the column name (aliases of length >= 4). Returns {standard: original}.
        Sets ``mapping_log`` and ``mapping_accuracy`` (fraction of required fields matched).
        """
        mapping = {}
        used = set()
        self.mapping_log = []
        for field, aliases in FIELD_ALIASES.items():
            alias_keys = [_compact(alias) for alias in aliases]
            found, method = None, None
            for col in columns:
                if col not in used and _compact(col) in alias_keys:
                    found, method = col, "exact"
                    break
            if found is None:
                for col in columns:
                    key = _compact(col)
                    if col in used:
                        continue
                    if any(len(ak) >= 4 and ak in key for ak in alias_keys):
                        found, method = col, "fuzzy"
                        break
            if found is not None:
                mapping[field] = found
                used.add(found)
                self.mapping_log.append(f"[MATCH] '{found}' -> '{field}' ({method})")
            else:
                self.mapping_log.append(f"[MISS] no column matches required field '{field}'")
        self.mapping_accuracy = len(mapping) / len(REQUIRED_FIELDS)
        self.mapping_log.append(f"[SUMMARY] mapping accuracy = {self.mapping_accuracy:.0%}")
        return mapping

    def _clean(self, frame):
        """Parse dates, repair missing values and enforce cumulative monotonicity."""
        df = frame.copy()
        df["date"] = pd.to_datetime(df["date"], errors="coerce")
        bad_dates = int(df["date"].isna().sum())
        if bad_dates:
            self.integrity_issues.append(f"{bad_dates} rows with unparsable dates were dropped")
            df = df.dropna(subset=["date"])
        df = df.sort_values("date").drop_duplicates(subset="date").reset_index(drop=True)
        for col in NUMERIC_FIELDS:
            df[col] = pd.to_numeric(df[col], errors="coerce")
            n_missing = int(df[col].isna().sum())
            if n_missing:
                self.integrity_issues.append(f"{col}: {n_missing} missing values interpolated")
                df[col] = df[col].interpolate(limit_direction="both")
            n_negative = int((df[col] < 0).sum())
            if n_negative:
                self.integrity_issues.append(f"{col}: {n_negative} negative values clipped to 0")
                df[col] = df[col].clip(lower=0)
            n_decrease = int((np.diff(df[col].to_numpy(float)) < 0).sum())
            if n_decrease:
                self.integrity_issues.append(
                    f"{col}: {n_decrease} decreases in a cumulative series corrected"
                )
            df[col] = np.maximum.accumulate(df[col].to_numpy(float))
        if df.empty:
            logger.error("No valid rows remain after cleaning")
            return None
        return df

    # -------------------------------------------------------------- processing
    def compute_daily_seir(self, population, incubation_days=5):
        """Derive daily S, E, I, R arrays so that S + E + I + R = population.

        S = N - cumulative confirmed; R = cumulative deaths + recovered;
        E = new confirmed cases over the last ``incubation_days`` (approximation of the
        latent group, capped by the active count); I = active cases minus E.
        """
        if self.raw_data is None:
            raise RuntimeError("No raw data loaded; call load_raw_data first")
        if population <= 0:
            raise ValueError(f"Abnormal population value: {population}")
        if incubation_days < 1:
            raise ValueError("incubation_days must be at least 1")
        df = self.raw_data
        confirmed = df["cumulative_confirmed"].to_numpy(float)
        deaths = df["cumulative_deaths"].to_numpy(float)
        recovered = df["cumulative_recovered"].to_numpy(float)
        if np.max(confirmed) > population:
            self.integrity_issues.append("cumulative confirmed exceeds population; S clipped at 0")
        new_cases = np.clip(np.diff(confirmed, prepend=confirmed[0]), 0.0, None)
        exposed = pd.Series(new_cases).rolling(int(incubation_days), min_periods=1).sum()
        active = np.clip(confirmed - deaths - recovered, 0.0, None)
        exposed = np.minimum(exposed.to_numpy(float), active)
        infectious = active - exposed
        removed = deaths + recovered
        susceptible = np.clip(population - confirmed, 0.0, None)
        return pd.DataFrame(
            {
                "date": df["date"].to_numpy(),
                "S": susceptible,
                "E": exposed,
                "I": infectious,
                "R": removed,
            }
        )

    # ----------------------------------------------------------------- output
    def save_raw_csv(self, path):
        """Store the cleaned raw table as CSV."""
        if self.raw_data is None:
            raise RuntimeError("No raw data loaded")
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self.raw_data.to_csv(path, index=False)
        return str(path)

    def save_processed_files(self, daily, out_dir, population=None):
        """Write s.txt, i.txt, r.txt and e.txt (one value per day) to ``out_dir``."""
        out_dir = Path(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        written = {}
        for key, filename in (("S", "s.txt"), ("I", "i.txt"), ("R", "r.txt"), ("E", "e.txt")):
            path = out_dir / filename
            header = f"Daily {key} values from Hubei data; one value per line"
            if population is not None:
                header += f"; N={population}"
            np.savetxt(path, daily[key].to_numpy(float), fmt="%.4f", header=header)
            written[key] = str(path)
        return written
