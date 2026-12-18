"""Loading, cleaning and preprocessing of the Hubei COVID-19 Excel data.

Column names may vary (English or Chinese, different spacing, underscores or
case). Each standard field is matched by an exact alias first, then by fuzzy
string similarity. Every matching decision is recorded in ``match_log``.
"""

from __future__ import annotations

import difflib
import logging
import re
from pathlib import Path
from typing import Optional, Union

import numpy as np
import pandas as pd

from validation import require_positive, require_positive_int

logger = logging.getLogger(__name__)

EXPECTED_ROWS = 77
STANDARD_FIELDS = ("date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
NUMERIC_FIELDS = STANDARD_FIELDS[1:]
REQUIRED_FIELDS = ("date", "cumulative_confirmed")
COMPARTMENT_FILES = {"S": "s.txt", "E": "e.txt", "I": "i.txt", "R": "r.txt"}

FIELD_ALIASES = {
    "date": ("date", "datetime", "day", "time", "report date", "日期", "时间"),
    "cumulative_confirmed": (
        "cumulative confirmed", "confirmed cumulative", "total confirmed",
        "confirmed", "cum confirmed", "累计确诊", "累计确诊病例", "确诊病例累计",
    ),
    "cumulative_deaths": (
        "cumulative deaths", "total deaths", "deaths", "death", "cum deaths",
        "累计死亡", "死亡", "死亡人数",
    ),
    "cumulative_recovered": (
        "cumulative recovered", "total recovered", "recovered", "discharges",
        "discharged", "discharge", "cured", "累计治愈", "累计出院", "出院", "治愈",
    ),
}


def normalise_name(name) -> str:
    """Lower-case a column name and unify separators to single spaces."""
    return re.sub(r"[\s_\-]+", " ", str(name).strip().lower()).strip()


def match_columns(columns) -> tuple:
    """Map standard field names onto the actual column names.

    Returns
    -------
    (mapping, log): ``mapping`` maps standard field -> original column name,
    ``log`` is a list of human-readable matching messages.
    """
    normalised = {}
    for column in columns:
        normalised.setdefault(normalise_name(column), column)
    mapping, log, used = {}, [], set()
    for field, aliases in FIELD_ALIASES.items():
        chosen, method = None, None
        for alias in aliases:
            key = normalise_name(alias)
            if key in normalised and normalised[key] not in used:
                chosen, method = normalised[key], "alias"
                break
        if chosen is None:
            candidates = [key for key, col in normalised.items() if col not in used]
            close = difflib.get_close_matches(normalise_name(field), candidates, n=1, cutoff=0.8)
            if close:
                chosen, method = normalised[close[0]], "fuzzy"
        if chosen is None:
            log.append(f"[MISS] no column matched field '{field}'")
        else:
            mapping[field] = chosen
            used.add(chosen)
            log.append(f"[MATCH] field '{field}' <- column '{chosen}' ({method} match)")
    return mapping, log


class DataProcessor:
    """Loads the epidemic workbook and derives daily S, E, I, R series."""

    def __init__(self) -> None:
        self.raw_data: Optional[pd.DataFrame] = None
        self.original_columns: list = []
        self.column_mapping: dict = {}
        self.match_log: list = []
        self.quality_log: list = []
        self.source_path: Optional[str] = None
        self.row_count = 0
        self.column_count = 0

    # ----------------------------------------------------------- loading
    def _note(self, message: str) -> None:
        self.quality_log.append(message)
        logger.warning(message)

    def load_raw_data(self, path: Union[str, Path]) -> bool:
        """Load the Excel workbook.

        Returns False (with ``raw_data`` left as None) when the file cannot be
        read or the required fields (date, cumulative confirmed) are missing.
        """
        self.raw_data = None
        self.match_log = []
        self.quality_log = []
        file_path = Path(path)
        if not file_path.is_file():
            message = f"[ERROR] data file not found: {file_path}"
            self.match_log.append(message)
            logger.error(message)
            return False
        try:
            table = pd.read_excel(file_path, engine="openpyxl")
        except Exception as exc:  # any read failure must not crash the program
            message = f"[ERROR] could not read {file_path}: {exc}"
            self.match_log.append(message)
            logger.error(message)
            return False
        if table.empty:
            logger.error("Data file %s contains no rows", file_path)
            return False

        self.source_path = str(file_path)
        self.original_columns = [str(c) for c in table.columns]
        self.row_count, self.column_count = table.shape
        mapping, log = match_columns(table.columns)
        if "date" not in mapping:
            for column in table.columns:
                if pd.api.types.is_datetime64_any_dtype(table[column]):
                    mapping["date"] = column
                    log.append(f"[MATCH] field 'date' <- column '{column}' (datetime dtype)")
                    break
        self.match_log.extend(log)
        for line in log:
            logger.info(line)

        missing = [field for field in REQUIRED_FIELDS if field not in mapping]
        if missing:
            logger.error("Required fields missing from data: %s", missing)
            return False

        data = pd.DataFrame(index=table.index)
        for field in STANDARD_FIELDS:
            if field in mapping:
                data[field] = table[mapping[field]]
            else:
                self._note(f"optional field '{field}' not found; it is set to 0")
                data[field] = np.nan
        self.column_mapping = mapping
        cleaned = self._clean(data)
        if cleaned.empty:
            logger.error("No valid rows remain after cleaning")
            return False
        self.raw_data = cleaned
        return True

    def _clean(self, data: pd.DataFrame) -> pd.DataFrame:
        """Parse dates, repair numeric fields and enforce cumulative monotonicity."""
        df = data.copy()
        df["date"] = pd.to_datetime(df["date"], errors="coerce")
        bad_dates = int(df["date"].isna().sum())
        if bad_dates:
            self._note(f"dropped {bad_dates} rows with unparseable dates")
        df = df[df["date"].notna()].copy()
        for field in NUMERIC_FIELDS:
            values = pd.to_numeric(df[field], errors="coerce")
            missing = int(values.isna().sum())
            if missing:
                self._note(f"{missing} missing values in '{field}' filled by neighbouring values")
            values = values.ffill().bfill().fillna(0.0)
            negatives = int((values < 0).sum())
            if negatives:
                self._note(f"{negatives} negative values in '{field}' set to 0")
                values = values.clip(lower=0.0)
            df[field] = values.round().astype("int64")
        df = (df.sort_values("date")
                .drop_duplicates(subset="date", keep="last")
                .reset_index(drop=True))
        for field in NUMERIC_FIELDS:
            if (df[field].diff().dropna() < 0).any():
                self._note(f"'{field}' is not cumulative; enforced non-decreasing values")
                df[field] = df[field].cummax()
        return df

    # ------------------------------------------------------ integrity checks
    def check_integrity(self) -> list:
        """Return a list of data-integrity findings (empty list means clean)."""
        issues = list(self.quality_log)
        if self.raw_data is None:
            return issues + ["no data loaded"]
        if self.row_count != EXPECTED_ROWS:
            issues.append(f"expected {EXPECTED_ROWS} rows, found {self.row_count}")
        if self.column_count != 10:
            issues.append(f"expected 10 columns, found {self.column_count}")
        if self.raw_data["date"].duplicated().any():
            issues.append("duplicate dates remain after cleaning")
        if len(self.raw_data) < 2:
            issues.append("fewer than two rows; cannot estimate parameters")
        return issues

    # ---------------------------------------------------- preprocessing
    def compute_compartments(self, population: float, exposed_window_days: int = 5) -> pd.DataFrame:
        """Derive daily S, E, I, R values.

        Assumptions (documented in the analysis report):
        * R = cumulative deaths + cumulative recovered (removed individuals);
        * active cases = cumulative confirmed - R;
        * E = new confirmed cases over the last ``exposed_window_days`` days,
          capped by active cases (cases still in the incubation window);
        * I = active cases - E;
        * S = N - E - I - R.
        """
        if self.raw_data is None:
            raise ValueError("no data loaded; call load_raw_data() first")
        total = require_positive(population, "population")
        window = require_positive_int(exposed_window_days, "exposed_window_days")

        df = self.raw_data
        confirmed = df["cumulative_confirmed"].to_numpy(dtype=float)
        removed = (df["cumulative_deaths"] + df["cumulative_recovered"]).to_numpy(dtype=float)
        new_cases = np.clip(np.diff(confirmed, prepend=confirmed[0]), 0.0, None)
        exposed_raw = pd.Series(new_cases).rolling(window, min_periods=1).sum().to_numpy()
        active = np.clip(confirmed - removed, 0.0, None)
        exposed = np.minimum(exposed_raw, active)
        infectious = active - exposed
        recovered = removed
        susceptible = total - exposed - infectious - recovered
        if np.any(susceptible < 0):
            self._note("susceptible count became negative for some days and was set to 0")
            susceptible = np.clip(susceptible, 0.0, None)

        return pd.DataFrame({
            "date": df["date"].to_numpy(),
            "S": susceptible,
            "E": exposed,
            "I": infectious,
            "R": recovered,
            "new_confirmed": new_cases,
        })

    def export_compartment_files(self, compartments: pd.DataFrame, output_dir: Union[str, Path]) -> dict:
        """Write s.txt, e.txt, i.txt, r.txt (tab-separated: date and value)."""
        target_dir = Path(output_dir)
        target_dir.mkdir(parents=True, exist_ok=True)
        written = {}
        for key, filename in COMPARTMENT_FILES.items():
            target = target_dir / filename
            with open(target, "w", encoding="utf-8") as handle:
                handle.write("date\tvalue\n")
                for day, value in zip(compartments["date"], compartments[key]):
                    stamp = pd.Timestamp(day).date().isoformat()
                    handle.write(f"{stamp}\t{float(value):.4f}\n")
            written[key] = target
        logger.info("Exported compartment files to %s", target_dir)
        return written
