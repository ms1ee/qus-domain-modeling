"""Loading, column matching, cleaning and preprocessing of Hubei COVID-19 data."""
from __future__ import annotations

import logging
import re
from datetime import datetime
from difflib import SequenceMatcher
from pathlib import Path

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

STANDARD_FIELDS = ("date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
NUMERIC_FIELDS = ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")

FIELD_ALIASES = {
    "date": ["date", "日期", "time", "report_date", "reportdate", "day",
             "statistic_date", "时间"],
    "cumulative_confirmed": ["cumulative_confirmed", "cumulativeconfirmed",
                             "cumulative confirmed", "累计确诊", "累计确诊病例",
                             "total_confirmed", "totalconfirmed",
                             "confirmed_cumulative", "confirmed", "确诊",
                             "累计确诊人数"],
    "cumulative_deaths": ["cumulative_deaths", "cumulativedeaths", "累计死亡",
                          "累计死亡病例", "total_deaths", "deaths", "death", "死亡"],
    "cumulative_recovered": ["cumulative_recovered", "cumulativerecovered",
                             "累计治愈", "累计出院", "recovered", "cured",
                             "discharged", "cumulative_discharged", "治愈", "出院",
                             "累计治愈出院"],
}

# Tokens that mark a column as a daily/new value rather than a cumulative one.
EXCLUDE_TOKENS = ("daily", "new", "incremental", "新增", "每日")


class DataProcessor:
    """Loads the epidemic table, matches columns, cleans and derives S/E/I/R series."""

    MIN_MATCH_CONFIDENCE = 0.75

    def __init__(self, population: float = 58500000, latent_days: int = 5):
        self.population = population
        self.latent_days = latent_days
        self.raw_data = None            # pandas.DataFrame | None
        self.processed = None           # DataFrame with date, S, E, I, R
        self.source_file = None
        self.row_count = 0
        self.column_count = 0
        self.column_mapping = []        # list of dicts (raw_column, standard_field, match_confidence)
        self.mapping_accuracy = 0.0
        self.mapping_log = []           # list of (timestamp, entry)

    # ------------------------------------------------------------------ logging
    def _log(self, entry: str, level: int = logging.INFO) -> None:
        self.mapping_log.append((datetime.now().isoformat(timespec="seconds"), entry))
        logger.log(level, entry)

    # ------------------------------------------------------------ column match
    @staticmethod
    def normalize_name(name) -> str:
        """Lower-case and strip separators/punctuation (keeps Chinese characters)."""
        return re.sub(r"[\W_]+", "", str(name).strip().lower())

    @staticmethod
    def _score(raw_norm: str, alias_norm: str) -> float:
        if raw_norm == alias_norm:
            return 1.0
        ratio = SequenceMatcher(None, raw_norm, alias_norm).ratio()
        shorter, longer = sorted((raw_norm, alias_norm), key=len)
        if len(shorter) >= 4 and shorter in longer:
            ratio = max(ratio, 0.9)
        return ratio

    def match_columns(self, columns) -> dict:
        """Map raw column names to standard fields.

        Returns {standard_field: raw_column}. Every candidate decision is logged.
        """
        candidates = []
        for raw in columns:
            raw_norm = self.normalize_name(raw)
            if not raw_norm:
                continue
            for std, aliases in FIELD_ALIASES.items():
                best_conf, best_alias = 0.0, None
                for alias in aliases:
                    alias_norm = self.normalize_name(alias)
                    if any(tok in raw_norm and tok not in alias_norm for tok in EXCLUDE_TOKENS):
                        continue
                    conf = self._score(raw_norm, alias_norm)
                    if conf > best_conf:
                        best_conf, best_alias = conf, alias
                if best_conf > 0.5:
                    candidates.append((best_conf, raw, std, best_alias))
                    self._log(f"candidate: '{raw}' ~ '{std}' via alias '{best_alias}' "
                              f"(confidence {best_conf:.2f})")

        candidates.sort(key=lambda c: c[0], reverse=True)
        mapping, used_raw = {}, set()
        for conf, raw, std, alias in candidates:
            if conf < self.MIN_MATCH_CONFIDENCE:
                continue
            if std in mapping or raw in used_raw:
                continue
            mapping[std] = (raw, conf)
            used_raw.add(raw)
            self._log(f"MATCHED '{raw}' -> '{std}' (alias '{alias}', confidence {conf:.2f})")

        for std in STANDARD_FIELDS:
            if std not in mapping:
                self._log(f"NOT MATCHED: standard field '{std}'", logging.WARNING)

        self.mapping_accuracy = len(mapping) / len(STANDARD_FIELDS)
        self._log(f"column mapping accuracy: {self.mapping_accuracy:.0%} "
                  f"({len(mapping)}/{len(STANDARD_FIELDS)} fields)")
        if self.mapping_accuracy < 0.9:
            self._log("mapping accuracy below 90% target", logging.WARNING)

        self.column_mapping = [
            {"raw_column": raw, "standard_field": std, "match_confidence": conf}
            for std, (raw, conf) in mapping.items()
        ]
        return {std: raw for std, (raw, _) in mapping.items()}

    # ---------------------------------------------------------------- loading
    def _read_table(self, path: Path) -> pd.DataFrame:
        suffix = path.suffix.lower()
        if suffix in (".xlsx", ".xlsm"):
            return pd.read_excel(path, engine="openpyxl")
        if suffix == ".csv":
            try:
                return pd.read_csv(path, encoding="utf-8")
            except UnicodeDecodeError:
                return pd.read_csv(path, encoding="gbk")
        raise ValueError(f"unsupported file type '{suffix}'")

    def load_raw_data(self, path) -> bool:
        """Load the table, match columns and store it in ``raw_data``.

        Returns False (raw_data stays None) when the file cannot be loaded or a
        required field cannot be matched.
        """
        self.raw_data = None
        path = Path(path)
        self.source_file = str(path)
        if not path.exists():
            self._log(f"ERROR: data file not found: {path}", logging.ERROR)
            return False
        try:
            df = self._read_table(path)
        except Exception as exc:  # noqa: BLE001 - report any loader failure
            self._log(f"ERROR: could not read {path}: {exc}", logging.ERROR)
            return False
        if df is None or df.empty:
            self._log(f"ERROR: data file {path} is empty", logging.ERROR)
            return False

        df.columns = [str(c).strip() for c in df.columns]
        self.row_count, self.column_count = df.shape
        self._log(f"loaded {path.name}: {self.row_count} rows x {self.column_count} columns")

        mapping = self.match_columns(list(df.columns))
        missing = [f for f in STANDARD_FIELDS if f not in mapping]
        if missing:
            self._log(f"ERROR: missing required fields: {missing}", logging.ERROR)
            return False

        df = df.rename(columns={raw: std for std, raw in mapping.items()})
        df["date"] = pd.to_datetime(df["date"], errors="coerce")
        self.raw_data = df
        return True

    # ---------------------------------------------------------------- cleaning
    def clean_records(self, df: pd.DataFrame = None) -> pd.DataFrame:
        """Integrity checks: drop bad dates, coerce numbers, interpolate gaps,
        remove duplicates, clip negatives and enforce non-decreasing cumulative counts."""
        if df is None:
            if self.raw_data is None:
                raise ValueError("no data loaded; call load_raw_data() first")
            df = self.raw_data
        df = df.copy()

        before = len(df)
        df = df.dropna(subset=["date"])
        if len(df) < before:
            self._log(f"dropped {before - len(df)} rows with invalid dates", logging.WARNING)

        for col in NUMERIC_FIELDS:
            df[col] = pd.to_numeric(df[col], errors="coerce")
            n_missing = int(df[col].isna().sum())
            if n_missing:
                self._log(f"{col}: {n_missing} missing/non-numeric values interpolated",
                          logging.WARNING)

        df = df.sort_values("date")
        df[list(NUMERIC_FIELDS)] = df[list(NUMERIC_FIELDS)].interpolate(
            method="linear", limit_direction="both")
        df = df.dropna(subset=list(NUMERIC_FIELDS))

        n_dup = int(df.duplicated(subset=["date"]).sum())
        if n_dup:
            self._log(f"dropped {n_dup} duplicate dates (kept last)", logging.WARNING)
        df = df.drop_duplicates(subset=["date"], keep="last")

        for col in NUMERIC_FIELDS:
            n_neg = int((df[col] < 0).sum())
            if n_neg:
                self._log(f"{col}: {n_neg} negative values clipped to 0", logging.WARNING)
                df[col] = df[col].clip(lower=0)
            n_dec = int((df[col].diff() < 0).sum())
            if n_dec:
                self._log(f"{col}: {n_dec} decreases in a cumulative series corrected",
                          logging.WARNING)
                df[col] = df[col].cummax()
        return df.reset_index(drop=True)

    # ----------------------------------------------------------- preprocessing
    def preprocess(self, population=None, latent_days=None) -> pd.DataFrame:
        """Derive daily S, E, I, R series.

        Definitions:
            R = cumulative deaths + cumulative recovered (removed)
            A = cumulative confirmed - R (active cases)
            E = sum of new confirmed cases over the last `latent_days` days (capped at A)
            I = A - E
            S = N - cumulative confirmed
        so that S + E + I + R = N holds by construction.
        """
        N = float(population if population is not None else self.population)
        L = int(latent_days if latent_days is not None else self.latent_days)
        clean = self.clean_records()

        confirmed = clean["cumulative_confirmed"].to_numpy(dtype=float)
        deaths = clean["cumulative_deaths"].to_numpy(dtype=float)
        recovered = clean["cumulative_recovered"].to_numpy(dtype=float)

        R = np.minimum(deaths + recovered, confirmed)
        active = confirmed - R
        new_cases = np.diff(confirmed, prepend=confirmed[0])
        E = pd.Series(new_cases).rolling(L, min_periods=1).sum().to_numpy()
        E = np.minimum(np.maximum(E, 0.0), active)
        I = active - E
        S_raw = N - confirmed
        if np.any(S_raw < 0):
            self._log("cumulative confirmed exceeds population; S clipped at 0", logging.WARNING)
        S = np.maximum(S_raw, 0.0)

        processed = pd.DataFrame({
            "date": clean["date"].to_numpy(),
            "S": S, "E": E, "I": I, "R": R,
            "cumulative_confirmed": confirmed,
            "cumulative_deaths": deaths,
            "cumulative_recovered": recovered,
        })
        deviation = float(np.max(np.abs(S + E + I + R - N)))
        self._log(f"preprocessing: {len(processed)} days, max |S+E+I+R-N| = {deviation:.3g}")
        self.processed = processed
        return processed

    # ----------------------------------------------------------------- output
    def save_standard_files(self, processed: pd.DataFrame, out_dir) -> dict:
        """Write s.txt, i.txt, r.txt and e.txt (lines: 'YYYY-MM-DD<TAB>value')."""
        out_dir = Path(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        paths = {}
        for name, column in (("s", "S"), ("i", "I"), ("r", "R"), ("e", "E")):
            path = out_dir / f"{name}.txt"
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("# date\tvalue\n")
                for date, value in zip(processed["date"], processed[column]):
                    handle.write(f"{pd.Timestamp(date):%Y-%m-%d}\t{float(value):.4f}\n")
            paths[name] = str(path)
            self._log(f"wrote {path}")
        return paths

    def save_raw_csv(self, path) -> str:
        """Store the matched raw table as CSV."""
        if self.raw_data is None:
            raise ValueError("no raw data to save")
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self.raw_data.to_csv(path, index=False, encoding="utf-8")
        return str(path)

    def save_mapping_log(self, path) -> str:
        """Write the column matching and preprocessing log."""
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("Column matching and preprocessing log\n")
            for ts, entry in self.mapping_log:
                handle.write(f"[{ts}] {entry}\n")
        return str(path)
