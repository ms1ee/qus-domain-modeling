"""Loading, validation and preprocessing of Hubei Province COVID-19 data.

The raw Excel table is standardised to the columns ``date``,
``cumulative_confirmed``, ``cumulative_deaths`` and ``cumulative_recovered``.
Daily compartment counts S, E, I and R are then derived for the population.
"""

import logging
from pathlib import Path

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

CUMULATIVE_COLUMNS = (
    "cumulative_confirmed",
    "cumulative_deaths",
    "cumulative_recovered",
)
REQUIRED_COLUMNS = ("date",) + CUMULATIVE_COLUMNS

# Keywords (English or Chinese, lower-case) used to locate source columns.
_COLUMN_KEYWORDS = {
    "date": ("date", "日期", "时间", "time"),
    "cumulative_confirmed": ("confirm", "确诊"),
    "cumulative_deaths": ("death", "死亡"),
    "cumulative_recovered": ("recover", "discharg", "cure", "出院", "治愈"),
}
# Words suggesting that a column holds cumulative (not daily) values.
_CUMULATIVE_HINTS = ("cum", "累计", "累积", "total")


def _match_column(columns, keywords):
    """Find the column whose name matches one of ``keywords``.

    Columns that also look cumulative are preferred over daily ones.
    Returns ``None`` if no column matches.
    """
    candidates = [
        col for col in columns
        if any(key in str(col).lower() for key in keywords)
    ]
    if not candidates:
        return None
    for col in candidates:
        if any(hint in str(col).lower() for hint in _CUMULATIVE_HINTS):
            return col
    return candidates[0]


def check_data_integrity(frame):
    """Return a list of human readable problems found in a standardised table."""
    issues = []
    if frame is None or frame.empty:
        return ["data table is empty"]
    for col in REQUIRED_COLUMNS:
        if col not in frame.columns:
            issues.append(f"missing column '{col}'")
    if issues:
        return issues
    if frame["date"].isna().any():
        issues.append("some dates could not be parsed")
    if frame["date"].duplicated().any():
        issues.append("duplicate dates found")
    for col in CUMULATIVE_COLUMNS:
        n_missing = int(frame[col].isna().sum())
        if n_missing:
            issues.append(f"{n_missing} missing values in '{col}'")
        n_negative = int((frame[col] < 0).sum())
        if n_negative:
            issues.append(f"{n_negative} negative values in '{col}'")
        n_decreasing = int((frame[col].diff() < 0).sum())
        if n_decreasing:
            issues.append(f"'{col}' decreases on {n_decreasing} day(s)")
    return issues


def check_result_consistency(processed, population, tol=1e-6):
    """Check that the derived S, E, I, R counts are consistent.

    Returns a list of issues; an empty list means the data is consistent.
    """
    issues = []
    if processed is None or processed.empty:
        return ["processed data is empty"]
    total = processed[["S", "E", "I", "R"]].sum(axis=1).to_numpy(float)
    max_dev = float(np.max(np.abs(total - population)))
    if max_dev > tol * max(population, 1.0):
        issues.append(f"S+E+I+R deviates from N by up to {max_dev:.3f}")
    for col in ("S", "E", "I", "R"):
        n_neg = int((processed[col] < 0).sum())
        if n_neg:
            issues.append(f"{n_neg} negative values in '{col}'")
    return issues


class DataProcessor:
    """Load raw COVID-19 data and derive standardised S, E, I, R series.

    Attributes
    ----------
    raw_data : pandas.DataFrame or None
        Standardised raw table, or ``None`` if loading has not succeeded.
    processed_data : pandas.DataFrame or None
        Daily S, E, I, R series produced by :meth:`preprocess`.
    integrity_issues : list[str]
        Data integrity problems detected while loading.
    """

    def __init__(self):
        self.raw_data = None
        self.processed_data = None
        self.integrity_issues = []

    def load_raw_data(self, path):
        """Load the Excel file at ``path``.

        Returns
        -------
        bool
            True on success. False (with ``raw_data`` left as ``None``) if the
            file cannot be read or the required columns cannot be identified.
        """
        self.raw_data = None
        try:
            frame = pd.read_excel(path, engine="openpyxl")
        except Exception as exc:  # any read failure means "cannot be loaded"
            logger.error("Cannot load raw data from %s: %s", path, exc)
            return False
        if frame is None or frame.empty:
            logger.error("Raw data file %s contains no rows", path)
            return False

        standardised = self._standardise(frame)
        if standardised is None:
            return False

        self.raw_data = standardised
        self.integrity_issues = check_data_integrity(standardised)
        for issue in self.integrity_issues:
            logger.warning("Data integrity: %s", issue)
        return True

    def _standardise(self, frame):
        """Map the source columns onto the standard column names."""
        mapping = {}
        for key, keywords in _COLUMN_KEYWORDS.items():
            col = _match_column(frame.columns, keywords)
            if col is None:
                logger.error("Required column '%s' not found in raw data", key)
                return None
            mapping[key] = col

        table = pd.DataFrame(
            {
                "date": pd.to_datetime(frame[mapping["date"]], errors="coerce"),
                "cumulative_confirmed": pd.to_numeric(
                    frame[mapping["cumulative_confirmed"]], errors="coerce"
                ),
                "cumulative_deaths": pd.to_numeric(
                    frame[mapping["cumulative_deaths"]], errors="coerce"
                ),
                "cumulative_recovered": pd.to_numeric(
                    frame[mapping["cumulative_recovered"]], errors="coerce"
                ),
            }
        )
        table = table.dropna(subset=["date"]).sort_values("date")
        table = table.reset_index(drop=True)
        if table.empty:
            logger.error("No valid dates found in raw data")
            return None
        return table

    def preprocess(self, population, latent_days=5):
        """Derive daily S, E, I and R counts.

        Definitions (cumulative values are made non-decreasing and missing values
        are interpolated):

        * ``I = C - D - Rc``: active infectious cases.
        * ``R = D + Rc``: removed cases (deaths and recoveries).
        * ``E(t) = C(t + latent_days) - C(t)``: an approximation of the exposed
          population, i.e. infections not yet confirmed.
        * ``S = N - E - I - R``: remaining susceptible population.

        Parameters
        ----------
        population : float
            Total population N.
        latent_days : int
            Look-ahead window (days) used to approximate the exposed count.

        Returns
        -------
        pandas.DataFrame
            Columns: date, cumulative_* values, S, E, I, R.

        Raises
        ------
        ValueError
            If no raw data is loaded or the parameters are invalid.
        """
        if self.raw_data is None:
            raise ValueError("no raw data loaded; call load_raw_data() first")
        if population <= 0:
            raise ValueError("population must be positive")
        if int(latent_days) < 1:
            raise ValueError("latent_days must be at least 1")

        df = self.raw_data.drop_duplicates(subset="date", keep="last")
        df = df.sort_values("date").reset_index(drop=True)
        for col in CUMULATIVE_COLUMNS:
            series = df[col].interpolate(limit_direction="both").fillna(0.0)
            df[col] = series.clip(lower=0.0).cummax()

        confirmed = df["cumulative_confirmed"].to_numpy(float)
        deaths = df["cumulative_deaths"].to_numpy(float)
        recovered = df["cumulative_recovered"].to_numpy(float)
        if confirmed.max() > population:
            raise ValueError("cumulative confirmed cases exceed the population")

        n_days = len(df)
        lag = int(latent_days)
        future = np.minimum(np.arange(n_days) + lag, n_days - 1)
        exposed = np.clip(confirmed[future] - confirmed, 0.0, None)
        exposed = np.minimum(exposed, population - confirmed)

        infectious = np.clip(confirmed - deaths - recovered, 0.0, None)
        removed = deaths + recovered
        susceptible = np.maximum(population - exposed - infectious - removed, 0.0)

        self.processed_data = pd.DataFrame(
            {
                "date": df["date"],
                "cumulative_confirmed": confirmed,
                "cumulative_deaths": deaths,
                "cumulative_recovered": recovered,
                "S": susceptible,
                "E": exposed,
                "I": infectious,
                "R": removed,
            }
        )
        return self.processed_data

    def save_processed(self, output_dir):
        """Write the daily S, E, I, R series as text files.

        Files written: ``s.txt``, ``i.txt``, ``r.txt``, ``e.txt`` in
        ``output_dir``.

        Returns
        -------
        dict
            Mapping from compartment name to the written file path.

        Raises
        ------
        ValueError
            If :meth:`preprocess` has not been run.
        """
        if self.processed_data is None:
            raise ValueError("no processed data; call preprocess() first")
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        paths = {}
        for column, filename in (("S", "s.txt"), ("I", "i.txt"),
                                 ("R", "r.txt"), ("E", "e.txt")):
            path = out / filename
            header = (
                f"Daily {column} counts, Hubei Province COVID-19 "
                f"({len(self.processed_data)} days)"
            )
            np.savetxt(
                path,
                self.processed_data[column].to_numpy(float),
                fmt="%.6f",
                header=header,
            )
            paths[column] = path
        logger.info("Processed data written to %s", out)
        return paths
