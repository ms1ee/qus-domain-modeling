"""Loading, column matching, preprocessing and export of Hubei COVID-19 data.

The raw table holds cumulative confirmed cases, deaths and discharges per day.
Daily compartments are derived as follows (population N):
    I(t) = cumulative_confirmed - cumulative_deaths - cumulative_recovered
    R(t) = cumulative_deaths + cumulative_recovered
    E(t) = new confirmed cases over the next ``latent_days`` days (cases that are
           exposed now and expected to be confirmed within the latent window)
    S(t) = N - E(t) - I(t) - R(t)
"""

import logging
import re
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

from config import HUBEI_POPULATION, PROCESSED_DATA_DIR
from validation import check_dataframe_integrity, check_integer, check_positive

logger = logging.getLogger(__name__)

KEY_FIELDS = ("date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
NUMERIC_FIELDS = KEY_FIELDS[1:]
REQUIRED_FIELDS = ("date", "cumulative_confirmed")

FIELD_ALIASES: Dict[str, List[str]] = {
    "date": ["date", "日期", "report_date", "reportdate", "datetime", "time"],
    "cumulative_confirmed": [
        "cumulative_confirmed", "total_confirmed", "confirmed_cumulative", "累计确诊",
        "累计确诊病例", "确诊病例", "确诊", "confirmed",
    ],
    "cumulative_deaths": [
        "cumulative_deaths", "total_deaths", "cumulative_death", "累计死亡", "死亡病例",
        "死亡", "deaths", "death",
    ],
    "cumulative_recovered": [
        "cumulative_recovered", "cumulative_discharged", "total_recovered", "累计出院",
        "累计治愈", "出院", "治愈", "discharged", "discharges", "recovered", "cured",
    ],
}

# Column names containing these tokens describe daily increments, not cumulative totals.
EXCLUDED_TOKENS = ("new", "daily", "新增", "increase", "incremental")


def _normalize(name) -> str:
    """Lower-case a column name and strip spaces, underscores, hyphens and dots."""
    return re.sub(r"[\s_\-.]+", "", str(name)).lower()


class DataProcessor:
    """Load, match, preprocess and export epidemic data."""

    def __init__(self):
        self.raw_data: Optional[pd.DataFrame] = None
        self.processed_data: Optional[pd.DataFrame] = None
        self.column_mapping: Dict[str, str] = {}
        self.match_log: List[str] = []

    def match_columns(self, columns) -> Dict[str, str]:
        """Map standard field names to the columns found in the file.

        Exact (normalised) matches are preferred; otherwise a column containing an alias
        is used, skipping increment columns. Every decision is recorded in ``match_log``.
        """
        mapping: Dict[str, str] = {}
        normalized = {col: _normalize(col) for col in columns}
        used = set()
        for field, aliases in FIELD_ALIASES.items():
            alias_norms = [_normalize(a) for a in aliases]
            chosen = None
            how = ""
            for col, norm in normalized.items():
                if col not in used and norm in alias_norms:
                    chosen, how = col, "exact"
                    break
            if chosen is None:
                for alias_norm in alias_norms:
                    if not alias_norm:
                        continue
                    for col, norm in normalized.items():
                        if col in used or any(tok in norm for tok in EXCLUDED_TOKENS):
                            continue
                        if alias_norm in norm:
                            chosen, how = col, f"partial match on alias '{alias_norm}'"
                            break
                    if chosen is not None:
                        break
            if chosen is not None:
                mapping[field] = chosen
                used.add(chosen)
                message = f"field '{field}' <- column '{chosen}' ({how})"
            else:
                message = f"field '{field}': no matching column found"
            self.match_log.append(message)
            logger.info("column matching: %s", message)
        self.column_mapping = mapping
        return mapping

    def load_raw_data(self, path) -> bool:
        """Load an Excel (or CSV) file and extract the key fields.

        Returns True on success. On failure the reason is logged, ``raw_data`` stays None
        and False is returned.
        """
        self.raw_data = None
        self.match_log = []
        file_path = Path(path)
        try:
            if not file_path.is_file():
                raise FileNotFoundError(f"file not found: {file_path}")
            suffix = file_path.suffix.lower()
            if suffix in (".xlsx", ".xlsm"):
                df = pd.read_excel(file_path, engine="openpyxl")
            elif suffix == ".xls":
                df = pd.read_excel(file_path)
            elif suffix == ".csv":
                df = pd.read_csv(file_path)
            else:
                raise ValueError(f"unsupported file type: {suffix!r}")
        except Exception as exc:  # any read problem is reported, not raised
            logger.error("cannot load data file %s: %s", file_path, exc)
            return False

        logger.info("loaded %s: %d rows x %d columns", file_path.name, df.shape[0], df.shape[1])
        if df.empty:
            logger.error("data file %s contains no rows", file_path)
            return False

        mapping = self.match_columns(df.columns)
        for field in REQUIRED_FIELDS:
            if field not in mapping:
                logger.error("required field '%s' not found; cannot use the data", field)
                return False
        for field in NUMERIC_FIELDS:
            if field not in mapping:
                logger.warning("field '%s' not found; filled with 0", field)

        table = pd.DataFrame(index=df.index)
        for field in KEY_FIELDS:
            table[field] = df[mapping[field]] if field in mapping else np.nan
        table["date"] = pd.to_datetime(table["date"], errors="coerce")
        for field in NUMERIC_FIELDS:
            table[field] = pd.to_numeric(table[field], errors="coerce")

        invalid_dates = int(table["date"].isna().sum())
        if invalid_dates:
            logger.warning("%d row(s) with invalid dates were dropped", invalid_dates)
            table = table.dropna(subset=["date"])
        table = table.sort_values("date").reset_index(drop=True)
        check_dataframe_integrity(table, KEY_FIELDS)

        for field in NUMERIC_FIELDS:
            table[field] = table[field].ffill().fillna(0.0)
        table = table.drop_duplicates(subset="date", keep="last").reset_index(drop=True)
        if table.empty:
            logger.error("no valid rows remain after cleaning")
            return False

        self.raw_data = table
        logger.info("raw data ready: %d daily records", len(table))
        return True

    def compute_daily_values(self, population=HUBEI_POPULATION, latent_days=5) -> pd.DataFrame:
        """Derive daily S, E, I, R counts from the cumulative raw data.

        Returns a DataFrame with columns date, S, E, I, R, new_cases and stores it in
        ``processed_data``.
        """
        if self.raw_data is None:
            raise ValueError("no raw data loaded; call load_raw_data first")
        total = check_positive("population", population)
        window = check_integer("latent_days", latent_days, minimum=1)
        df = self.raw_data

        confirmed = np.maximum.accumulate(df["cumulative_confirmed"].to_numpy(dtype=float))
        deaths = np.maximum.accumulate(df["cumulative_deaths"].to_numpy(dtype=float))
        recovered = np.maximum.accumulate(df["cumulative_recovered"].to_numpy(dtype=float))

        infectious = np.clip(confirmed - deaths - recovered, 0.0, None)
        removed = deaths + recovered
        new_cases = np.clip(np.diff(confirmed, prepend=confirmed[0]), 0.0, None)
        exposed = np.clip(
            pd.Series(new_cases[::-1]).rolling(window, min_periods=1).sum().to_numpy()[::-1],
            0.0,
            None,
        )
        susceptible = total - exposed - infectious - removed
        if np.any(susceptible < 0):
            logger.warning("susceptible count negative on %d day(s); clipped to 0",
                           int(np.sum(susceptible < 0)))
            susceptible = np.clip(susceptible, 0.0, None)

        processed = pd.DataFrame({
            "date": df["date"].dt.strftime("%Y-%m-%d").to_numpy(),
            "S": susceptible,
            "E": exposed,
            "I": infectious,
            "R": removed,
            "new_cases": new_cases,
        })
        self.processed_data = processed
        logger.info("computed daily S/E/I/R for %d days (N=%s)", len(processed), total)
        return processed

    def save_processed_data(self, output_dir=PROCESSED_DATA_DIR) -> Dict[str, Path]:
        """Write s.txt, i.txt, r.txt and e.txt (header line, then date and value per line)."""
        if self.processed_data is None:
            raise ValueError("no processed data; call compute_daily_values first")
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        written = {}
        dates = self.processed_data["date"].tolist()
        for file_name, column in (("s.txt", "S"), ("i.txt", "I"), ("r.txt", "R"), ("e.txt", "E")):
            path = out / file_name
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(f"date\t{column}\n")
                for day, value in zip(dates, self.processed_data[column].to_numpy(dtype=float)):
                    fh.write(f"{day}\t{value:.6f}\n")
            written[file_name] = path
            logger.info("wrote %s", path)
        return written
