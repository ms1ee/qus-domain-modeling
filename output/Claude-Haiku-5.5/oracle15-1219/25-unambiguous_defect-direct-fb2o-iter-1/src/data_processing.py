"""Loading, field matching, cleaning and compartment computation for the
Hubei COVID-19 data set (Excel)."""

import logging
import re
from pathlib import Path

import numpy as np
import pandas as pd

from validation import check_positive, check_nonnegative

logger = logging.getLogger(__name__)

HUBEI_POPULATION = 58_500_000
DEFAULT_INCUBATION_DAYS = 7

REQUIRED_FIELDS = ("date", "cumulative_confirmed")
NUMERIC_FIELDS = ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")

# Candidate column names (Chinese and English); matched case-insensitively.
COLUMN_ALIASES = {
    "date": ["date", "日期", "报告日期", "time", "report_date", "datetime"],
    "cumulative_confirmed": [
        "cumulative_confirmed", "累计确诊", "累计确诊病例", "confirmed",
        "确诊", "total_confirmed", "ljqz",
    ],
    "cumulative_deaths": [
        "cumulative_deaths", "累计死亡", "累计死亡病例", "deaths", "death",
        "死亡", "total_deaths",
    ],
    "cumulative_recovered": [
        "cumulative_recovered", "累计治愈", "累计出院", "累计治愈出院",
        "recovered", "recovery", "cured", "discharged", "出院", "治愈",
    ],
}


def _normalize(name):
    """Normalise a column name for matching."""
    return re.sub(r"[\s\-]+", "_", str(name).strip().lower())


def match_columns(columns):
    """Map standard field names to the actual column names in a table.

    Exact (normalised) matches are preferred; substring matches are used as a
    fallback. Every decision is logged.

    Returns:
        dict mapping standard field name -> original column name.
    """
    normalized = {col: _normalize(col) for col in columns}
    mapping = {}
    used = set()
    for field, aliases in COLUMN_ALIASES.items():
        found = None
        for alias in aliases:
            target = _normalize(alias)
            for col, norm in normalized.items():
                if col not in used and norm == target:
                    found = col
                    break
            if found is not None:
                break
        if found is None:
            for alias in aliases:
                target = _normalize(alias)
                for col, norm in normalized.items():
                    if col not in used and target in norm:
                        found = col
                        break
                if found is not None:
                    break
        if found is not None:
            mapping[field] = found
            used.add(found)
            logger.info("field match: %s <- column '%s'", field, found)
        else:
            logger.warning("field match: no column found for '%s'", field)
    return mapping


class DataProcessor:
    """Reads the raw epidemic table and derives S, E, I, R compartments."""

    def __init__(self):
        self.raw_data = None
        self.field_mapping = {}
        self.compartments = None
        self.source_path = None

    def load_raw_data(self, path):
        """Load and clean the Excel file.

        Returns:
            True on success; False (with ``raw_data`` set to None) if the file
            is missing, unreadable, empty, or lacks the required fields.
        """
        self.raw_data = None
        path = Path(path)
        if not path.exists():
            logger.error("raw data file not found: %s", path)
            return False
        try:
            table = pd.read_excel(path, engine="openpyxl")
        except Exception as exc:  # noqa: BLE001 - any read failure is reported
            logger.error("cannot read Excel file %s: %s", path, exc)
            return False
        if table.empty:
            logger.error("raw data file %s contains no rows", path)
            return False
        logger.info("loaded %d rows x %d columns from %s",
                    table.shape[0], table.shape[1], path)

        self.field_mapping = match_columns(table.columns)
        missing = [field for field in REQUIRED_FIELDS if field not in self.field_mapping]
        if missing:
            logger.error("required fields missing from data: %s", missing)
            return False

        cleaned = self._build_clean_table(table, self.field_mapping)
        if cleaned is None or cleaned.empty:
            logger.error("no usable rows after cleaning")
            return False
        self.raw_data = cleaned
        self.source_path = path
        return True

    @staticmethod
    def _build_clean_table(table, mapping):
        """Select key fields, parse dates, fix missing and abnormal values."""
        data = pd.DataFrame(index=table.index)
        data["date"] = pd.to_datetime(table[mapping["date"]], errors="coerce")
        bad_dates = int(data["date"].isna().sum())
        if bad_dates:
            logger.warning("dropping %d rows with unparseable dates", bad_dates)

        for field in NUMERIC_FIELDS:
            if field in mapping:
                data[field] = pd.to_numeric(table[mapping[field]], errors="coerce")
            else:
                logger.warning("field '%s' not found; assuming zero", field)
                data[field] = 0.0

        data = data.dropna(subset=["date"])
        data = (
            data.sort_values("date")
            .drop_duplicates(subset="date", keep="last")
            .reset_index(drop=True)
        )
        if data.empty:
            return data

        for field in NUMERIC_FIELDS:
            series = data[field]
            n_missing = int(series.isna().sum())
            if n_missing:
                logger.warning("%s: %d missing values interpolated", field, n_missing)
            series = series.interpolate(limit_direction="both").fillna(0.0)
            n_negative = int((series < 0).sum())
            if n_negative:
                logger.warning("%s: %d negative values clipped to 0", field, n_negative)
            series = series.clip(lower=0.0)
            n_decreasing = int((series.diff() < 0).sum())
            if n_decreasing:
                logger.warning(
                    "%s: %d decreases in a cumulative series corrected", field,
                    n_decreasing,
                )
                series = series.cummax()
            data[field] = series.astype(float)
        return data

    def compute_compartments(self, population=HUBEI_POPULATION,
                             incubation_days=DEFAULT_INCUBATION_DAYS):
        """Compute daily S, E, I, R values.

        Definitions:
          * I(t) = confirmed(t) - deaths(t) - recovered(t)  (active cases)
          * R(t) = deaths(t) + recovered(t)
          * E(t) = confirmed(t + k) - confirmed(t), the cases expected to be
            confirmed within the incubation window k (exposed individuals)
          * S(t) = N - E(t) - I(t) - R(t), clipped at zero

        Returns:
            pandas.DataFrame with columns date, S, E, I, R, or None on failure.
        """
        if self.raw_data is None:
            logger.error("compute_compartments called without loaded data")
            return None
        population = check_positive("population", population)
        incubation_days = int(check_nonnegative("incubation_days", incubation_days))

        frame = self.raw_data
        confirmed = frame["cumulative_confirmed"].to_numpy(dtype=float)
        deaths = frame["cumulative_deaths"].to_numpy(dtype=float)
        recovered = frame["cumulative_recovered"].to_numpy(dtype=float)
        n_rows = len(frame)

        infectious = np.clip(confirmed - deaths - recovered, 0.0, None)
        removed = deaths + recovered
        future_index = np.minimum(np.arange(n_rows) + incubation_days, n_rows - 1)
        exposed = np.clip(confirmed[future_index] - confirmed, 0.0, None)
        susceptible_raw = population - exposed - infectious - removed
        n_clipped = int((susceptible_raw < 0).sum())
        if n_clipped:
            logger.warning("S clipped at zero on %d days (data exceed population)",
                           n_clipped)
        susceptible = np.clip(susceptible_raw, 0.0, None)

        self.compartments = pd.DataFrame(
            {
                "date": frame["date"].to_numpy(),
                "S": susceptible,
                "E": exposed,
                "I": infectious,
                "R": removed,
            }
        )
        logger.info("computed compartments for %d days (N=%d, k=%d)",
                    n_rows, population, incubation_days)
        return self.compartments

    def save_processed_data(self, output_dir):
        """Write s.txt, i.txt, r.txt, e.txt and seir_summary.txt to ``output_dir``.

        Returns:
            dict of written file paths, or None if no compartments exist.
        """
        if self.compartments is None:
            logger.error("no compartments to save; run compute_compartments first")
            return None
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        written = {}
        dates = self.compartments["date"]
        for column, filename in (("S", "s.txt"), ("I", "i.txt"),
                                 ("R", "r.txt"), ("E", "e.txt")):
            path = out / filename
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(f"date\t{column}\n")
                for date, value in zip(dates, self.compartments[column]):
                    stamp = pd.Timestamp(date).strftime("%Y-%m-%d")
                    handle.write(f"{stamp}\t{value:.4f}\n")
            written[column] = path

        summary_path = out / "seir_summary.txt"
        comp = self.compartments
        peak_idx = int(comp["I"].to_numpy().argmax())
        lines = [
            "SEIR compartment summary (Hubei COVID-19 data)",
            f"source file: {self.source_path}",
            f"days: {len(comp)}",
            f"date range: {pd.Timestamp(dates.iloc[0]).date()} to "
            f"{pd.Timestamp(dates.iloc[-1]).date()}",
            f"peak active infectious I: {comp['I'].iloc[peak_idx]:.1f} "
            f"on {pd.Timestamp(dates.iloc[peak_idx]).date()}",
            f"final removed R: {comp['R'].iloc[-1]:.1f}",
            f"maximum exposed E: {comp['E'].max():.1f}",
            "field mapping: " + ", ".join(
                f"{k}<-{v}" for k, v in self.field_mapping.items()
            ),
        ]
        with open(summary_path, "w", encoding="utf-8") as handle:
            handle.write("\n".join(lines) + "\n")
        written["summary"] = summary_path
        logger.info("processed data written to %s", out)
        return written
