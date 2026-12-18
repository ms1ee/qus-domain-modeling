"""Loading, cleaning and preprocessing of the Hubei Province COVID-19 data.

The Excel file is expected to hold cumulative counts of confirmed cases,
deaths and discharges (recoveries) per day. Column names are matched by
keywords in English or Chinese. Cumulative columns are preferred over daily
increments and over active/current counts.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

import numpy as np
import pandas as pd

HUBEI_POPULATION = 58_500_000
DEFAULT_LATENT_DAYS = 5

KEY_FIELDS = ("date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")

COLUMN_KEYWORDS: Dict[str, Tuple[str, ...]] = {
    "date": ("date", "日期", "time", "时间", "day"),
    "cumulative_confirmed": ("confirm", "确诊"),
    "cumulative_deaths": ("death", "死亡", "died"),
    "cumulative_recovered": ("recover", "discharg", "出院", "治愈", "cured"),
}
# Columns containing these words hold daily increments, not cumulative counts
DAILY_MARKERS = ("new", "新增", "daily", "每日", "当日", "increase", "新增")
# Columns containing these words hold active / current counts, not cumulative ones
ACTIVE_MARKERS = ("现有", "current", "active", "剩余", "疑似", "suspect", "remaining")
# Columns containing these words are cumulative series
CUMULATIVE_MARKERS = ("累计", "累积", "cumulative", "total", "accumulated")


class DataProcessor:
    """Loads the raw Excel table and derives daily S, E, I, R compartments."""

    def __init__(self) -> None:
        self.raw_frame: Optional[pd.DataFrame] = None  # original table as read
        self.raw_data: Optional[pd.DataFrame] = None  # cleaned key fields
        self.processed_data: Optional[pd.DataFrame] = None
        self.column_mapping: Dict[str, str] = {}
        self.last_error: Optional[str] = None

    def load_raw_data(self, path: Union[str, Path]) -> bool:
        """Load and clean the raw Excel file.

        Returns:
            True on success. False (with raw_data left as None and last_error
            set) when the file cannot be read or required fields are missing.
        """
        self.raw_frame = None
        self.raw_data = None
        self.processed_data = None
        self.column_mapping = {}
        self.last_error = None

        file_path = Path(path)
        if not file_path.exists():
            self.last_error = f"file not found: {file_path}"
            return False
        try:
            frame = pd.read_excel(file_path, engine="openpyxl")
        except Exception as exc:  # any read failure means the file cannot be loaded
            self.last_error = f"cannot read {file_path}: {exc}"
            return False
        if frame is None or frame.empty:
            self.last_error = f"{file_path} contains no data"
            return False
        try:
            mapping = self._map_columns(frame)
            cleaned = self._clean(frame, mapping)
        except ValueError as exc:
            self.last_error = str(exc)
            return False
        self.raw_frame = frame
        self.column_mapping = mapping
        self.raw_data = cleaned
        return True

    @staticmethod
    def _map_columns(frame: pd.DataFrame) -> Dict[str, str]:
        """Map each key field to the most suitable column of the table.

        Preference order: contains a cumulative marker, is not a daily or
        active count, then the first match in column order.

        Raises:
            ValueError: if a required numeric field cannot be found.
        """
        mapping: Dict[str, str] = {}
        used = set()
        for field, keywords in COLUMN_KEYWORDS.items():
            candidates: List[Any] = []
            for column in frame.columns:
                if column in used:
                    continue
                name = str(column).lower()
                if any(keyword in name for keyword in keywords):
                    candidates.append(column)

            def is_excluded(column: Any) -> bool:
                name = str(column).lower()
                return any(m in name for m in DAILY_MARKERS + ACTIVE_MARKERS)

            def is_cumulative(column: Any) -> bool:
                name = str(column).lower()
                return any(m in name for m in CUMULATIVE_MARKERS)

            if field == "date":
                pool = candidates
            else:
                clean = [c for c in candidates if not is_excluded(c)]
                cumulative = [c for c in clean if is_cumulative(c)]
                pool = cumulative or clean or candidates

            if not pool:
                if field == "date" and frame.columns[0] not in used:
                    pool = [frame.columns[0]]
                else:
                    raise ValueError(
                        f"required field '{field}' not found in columns {list(frame.columns)}"
                    )
            mapping[field] = pool[0]
            used.add(pool[0])
        return mapping

    @staticmethod
    def _clean(frame: pd.DataFrame, mapping: Dict[str, str]) -> pd.DataFrame:
        """Build the standardised table keeping every original row.

        Dates are parsed (unparseable entries become NaT and are kept). Counts
        are converted to numbers; gaps are filled from neighbours and negative
        values are clipped to zero. Rows are sorted chronologically only when
        every date is valid.
        """
        cleaned = pd.DataFrame()
        cleaned["date"] = pd.to_datetime(frame[mapping["date"]], errors="coerce")
        for field in KEY_FIELDS[1:]:
            cleaned[field] = pd.to_numeric(frame[mapping[field]], errors="coerce")
        for field in KEY_FIELDS[1:]:
            cleaned[field] = cleaned[field].ffill().bfill().fillna(0.0).clip(lower=0.0)
        if cleaned["date"].notna().all():
            cleaned = cleaned.sort_values("date", kind="stable").reset_index(drop=True)
        else:
            cleaned = cleaned.reset_index(drop=True)
        return cleaned

    def compute_daily_compartments(
        self,
        population: int = HUBEI_POPULATION,
        latent_days: int = DEFAULT_LATENT_DAYS,
    ) -> pd.DataFrame:
        """Derive daily S, E, I, R values from the cumulative counts.

        Definitions:
            I(t) = confirmed(t) - deaths(t) - discharged(t)   active infectious
            R(t) = deaths(t) + discharged(t)                  removed
            E(t) = confirmed(t + latent_days) - confirmed(t)  cases still in the
                   incubation period that will be confirmed within latent_days
            S(t) = N - confirmed(t) - E(t)                    never infected

        Returns:
            DataFrame with columns date, S, E, I, R (integers).

        Raises:
            ValueError: if no data is loaded or the population is invalid.
        """
        if self.raw_data is None:
            raise ValueError("no data loaded; call load_raw_data() first")
        if population <= 0:
            raise ValueError("population must be positive")
        if latent_days < 0:
            raise ValueError("latent_days must be non-negative")

        confirmed = self.raw_data["cumulative_confirmed"].to_numpy(dtype=float)
        deaths = self.raw_data["cumulative_deaths"].to_numpy(dtype=float)
        recovered = self.raw_data["cumulative_recovered"].to_numpy(dtype=float)
        n_days = len(confirmed)

        future_index = np.minimum(np.arange(n_days) + int(latent_days), n_days - 1)
        exposed = np.clip(confirmed[future_index] - confirmed, 0.0, None)
        infectious = np.clip(confirmed - deaths - recovered, 0.0, None)
        removed = deaths + recovered
        susceptible = np.clip(population - confirmed - exposed, 0.0, None)

        daily = pd.DataFrame(
            {
                "date": self.raw_data["date"].to_numpy(),
                "S": np.rint(susceptible).astype(np.int64),
                "E": np.rint(exposed).astype(np.int64),
                "I": np.rint(infectious).astype(np.int64),
                "R": np.rint(removed).astype(np.int64),
            }
        )
        self.processed_data = daily
        return daily

    def export_text_files(self, output_dir: Union[str, Path]) -> Dict[str, Path]:
        """Write s.txt, i.txt, r.txt and e.txt (tab-separated date and value).

        Returns:
            Mapping of file name to written path.

        Raises:
            ValueError: if the daily compartments have not been computed.
            OSError: if a file cannot be written.
        """
        if self.processed_data is None:
            raise ValueError("compute_daily_compartments() must run before export")
        directory = Path(output_dir)
        directory.mkdir(parents=True, exist_ok=True)
        written: Dict[str, Path] = {}
        for file_name, column in (("s.txt", "S"), ("i.txt", "I"), ("r.txt", "R"), ("e.txt", "E")):
            path = directory / file_name
            lines = [f"# date\t{column}"]
            for date, value in zip(self.processed_data["date"], self.processed_data[column]):
                stamp = pd.Timestamp(date).strftime("%Y-%m-%d")
                lines.append(f"{stamp}\t{int(value)}")
            try:
                path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            except OSError as exc:
                raise OSError(f"cannot write {path}: {exc}") from exc
            written[file_name] = path
        return written
