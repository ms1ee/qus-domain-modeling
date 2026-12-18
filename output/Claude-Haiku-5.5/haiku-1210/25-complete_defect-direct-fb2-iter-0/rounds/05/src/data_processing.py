"""Loading, cleaning and compartment computation for Hubei COVID-19 data."""

import logging
import os

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

KEY_FIELDS = ("date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")

# Keywords used to recognise columns (English and Chinese headers)
FIELD_KEYWORDS = {
    "date": ("date", "日期", "time"),
    "cumulative_confirmed": ("confirm", "确诊"),
    "cumulative_deaths": ("death", "dead", "死亡"),
    "cumulative_recovered": ("recover", "discharg", "cure", "出院", "治愈"),
}
CUMULATIVE_HINTS = ("cum", "累计", "累积", "total")

HUBEI_POPULATION = 58500000


class DataProcessor:
    """Loads raw epidemic data and derives daily S, E, I, R compartments.

    Assumptions for the derived compartments:
        I: active infected = cumulative confirmed - deaths - recovered
        R: removed = cumulative deaths + cumulative recovered
        E: exposed estimate = sum of new confirmed cases over the last latent_days days
        S: N - E - I - R (clipped at zero)
    """

    def __init__(self, population=HUBEI_POPULATION, latent_days=5):
        if population <= 0:
            raise ValueError("population must be positive")
        if latent_days < 1:
            raise ValueError("latent_days must be at least 1")
        self.population = float(population)
        self.latent_days = int(latent_days)
        self.raw_data = None
        self.compartments = None

    def _map_columns(self, df):
        """Map the key fields to the actual column labels of the table."""
        mapping = {}
        for field, keywords in FIELD_KEYWORDS.items():
            candidates = [
                col for col in df.columns
                if any(key in str(col).lower() for key in keywords)
            ]
            if not candidates:
                continue
            if field != "date":
                preferred = [
                    col for col in candidates
                    if any(hint in str(col).lower() for hint in CUMULATIVE_HINTS)
                ]
                if preferred:
                    candidates = preferred
            mapping[field] = candidates[0]
        return mapping

    def load_raw_data(self, path):
        """Load the Excel file and keep the key fields.

        Returns True on success. Returns False and leaves raw_data as None if
        the file cannot be read or a key field is missing.
        """
        try:
            df = pd.read_excel(path, engine="openpyxl")
        except Exception as exc:  # file missing, corrupt, or unreadable
            logger.error("Cannot load raw data from %s: %s", path, exc)
            self.raw_data = None
            return False

        mapping = self._map_columns(df)
        missing = [field for field in KEY_FIELDS if field not in mapping]
        if missing:
            logger.error("Raw data lacks required fields: %s", ", ".join(missing))
            self.raw_data = None
            return False

        table = df[[mapping[field] for field in KEY_FIELDS]].copy()
        table.columns = list(KEY_FIELDS)
        table["date"] = pd.to_datetime(table["date"], errors="coerce")
        for field in KEY_FIELDS[1:]:
            table[field] = pd.to_numeric(table[field], errors="coerce")
        table = table.dropna(subset=["date"]).sort_values("date").reset_index(drop=True)
        for field in KEY_FIELDS[1:]:
            table[field] = table[field].interpolate(limit_direction="both").fillna(0.0)

        self.raw_data = table
        logger.info("Loaded %d rows of raw data from %s", len(table), os.path.basename(path))
        return True

    def compute_compartments(self):
        """Compute daily S, E, I, R from the cumulative series and store them."""
        if self.raw_data is None:
            raise RuntimeError("no raw data loaded")
        df = self.raw_data
        confirmed = np.maximum.accumulate(df["cumulative_confirmed"].to_numpy(dtype=float))
        deaths = np.maximum.accumulate(df["cumulative_deaths"].to_numpy(dtype=float))
        recovered = np.maximum.accumulate(df["cumulative_recovered"].to_numpy(dtype=float))

        new_cases = np.clip(np.diff(confirmed, prepend=confirmed[0]), 0.0, None)
        removed = deaths + recovered
        infected = np.clip(confirmed - removed, 0.0, None)
        exposed = pd.Series(new_cases).rolling(self.latent_days, min_periods=1).sum().to_numpy()
        susceptible = np.clip(self.population - exposed - infected - removed, 0.0, None)

        self.compartments = pd.DataFrame({
            "date": df["date"],
            "S": susceptible,
            "E": exposed,
            "I": infected,
            "R": removed,
        })
        return self.compartments

    def save_compartment_files(self, out_dir):
        """Write s.txt, e.txt, i.txt and r.txt (tab-separated date and value)."""
        if self.compartments is None:
            raise RuntimeError("compartments have not been computed")
        os.makedirs(out_dir, exist_ok=True)
        paths = []
        for name in ("S", "E", "I", "R"):
            path = os.path.join(out_dir, f"{name.lower()}.txt")
            table = pd.DataFrame({
                "date": self.compartments["date"].dt.strftime("%Y-%m-%d"),
                name: self.compartments[name].round(4),
            })
            table.to_csv(path, sep="\t", index=False)
            paths.append(path)
        return paths

    def get_observed_series(self):
        """Return observed daily arrays for fitting and validation."""
        if self.compartments is None:
            raise RuntimeError("compartments have not been computed")
        comp = self.compartments
        return {
            "N": self.population,
            "dates": comp["date"].dt.strftime("%Y-%m-%d").tolist(),
            "S": comp["S"].to_numpy(dtype=float),
            "E": comp["E"].to_numpy(dtype=float),
            "I": comp["I"].to_numpy(dtype=float),
            "R": comp["R"].to_numpy(dtype=float),
        }
