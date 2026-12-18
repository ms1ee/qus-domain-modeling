"""Loading, column matching and preprocessing of the Hubei COVID-19 Excel data."""

import difflib
import logging
import os
import re

import numpy as np
import pandas as pd

from config import HUBEI_POPULATION

logger = logging.getLogger(__name__)

REQUIRED_FIELDS = ("date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
NUMERIC_FIELDS = REQUIRED_FIELDS[1:]
FUZZY_CUTOFF = 0.6
ACCEPT_THRESHOLD = 0.5

# Known column-name variants (mixed Chinese/English, underscores, spaces, case differences).
FIELD_ALIASES = {
    "date": ["date", "日期", "time", "report date", "report_date", "datetime", "day"],
    "cumulative_confirmed": [
        "cumulative confirmed",
        "cumulative_confirmed",
        "confirmed cumulative",
        "total confirmed",
        "total_confirmed",
        "累计确诊",
        "累计确诊病例",
        "确诊累计",
        "confirmed",
    ],
    "cumulative_deaths": [
        "cumulative deaths",
        "cumulative_deaths",
        "total deaths",
        "累计死亡",
        "累计死亡病例",
        "deaths",
        "death",
        "死亡",
    ],
    "cumulative_recovered": [
        "cumulative recovered",
        "cumulative_recovered",
        "累计治愈",
        "累计出院",
        "累计治愈出院",
        "recovered",
        "discharges",
        "discharge",
        "cured",
        "出院",
    ],
}

# Keywords that identify a field inside a column name (substring match).
FIELD_KEYWORDS = {
    "date": ["date", "日期", "time", "day"],
    "cumulative_confirmed": ["confirm", "确诊"],
    "cumulative_deaths": ["death", "dead", "decease", "死亡", "died"],
    "cumulative_recovered": ["recover", "discharg", "cure", "治愈", "出院"],
}
# Markers of cumulative series (preferred over daily/new series).
CUMULATIVE_MARKERS = ["cumul", "total", "accumul", "累计", "累积", "总"]
# Markers of daily/new series (not wanted for the cumulative fields).
DAILY_MARKERS = ["new", "daily", "新增", "increase", "per day", "incremental"]


def normalize_column_name(name):
    """Normalise a column name: split camelCase, lower-case, unify separators."""
    text = str(name).strip()
    text = re.sub(r"([a-z])([A-Z])", r"\1 \2", text)
    text = text.lower()
    text = re.sub(r"[\s_\-\.\(\)\[\]（）【】/:]+", " ", text)
    return text.strip()


def _keyword_score(normalized, field):
    """Score a normalised column name against the keywords of a field (0 if no keyword)."""
    if not any(keyword in normalized for keyword in FIELD_KEYWORDS[field]):
        return 0.0
    if field == "date":
        return 0.9
    if any(marker in normalized for marker in DAILY_MARKERS):
        return 0.3  # daily series: only a last resort, below the acceptance threshold
    if any(marker in normalized for marker in CUMULATIVE_MARKERS):
        return 0.95
    return 0.85


class DataProcessor:
    """Reads the epidemic Excel file and derives daily S, E, I, R series."""

    def __init__(self):
        self.raw_data = None
        self.column_mapping = []
        self.mapping_accuracy = 0.0
        self.integrity_issues = []
        self.daily = None
        self.input_shape = None

    def _candidates(self, column, alias_lookup):
        """All (score, field, method) candidates for one source column."""
        normalized = normalize_column_name(column)
        candidates = []
        if normalized in alias_lookup:
            candidates.append((1.0, alias_lookup[normalized], "exact"))
        for field in FIELD_KEYWORDS:
            score = _keyword_score(normalized, field)
            if score > 0:
                candidates.append((score, field, "keyword"))
        best = difflib.get_close_matches(normalized, list(alias_lookup), n=1, cutoff=FUZZY_CUTOFF)
        if best:
            ratio = difflib.SequenceMatcher(None, normalized, best[0]).ratio()
            candidates.append((ratio * 0.9, alias_lookup[best[0]], "fuzzy"))
        return candidates

    def match_columns(self, columns):
        """Map source column names to standard field names.

        Each source column is scored against every standard field (exact alias, keyword,
        fuzzy similarity). Assignment is best-first with one column per field.
        Every decision is appended to self.column_mapping for the matching log.
        Returns a dict {standard_field: source_column}.
        """
        alias_lookup = {}
        for field, aliases in FIELD_ALIASES.items():
            for alias in aliases:
                alias_lookup[normalize_column_name(alias)] = field

        columns = list(columns)
        pairs = []
        best_by_column = {}
        for column in columns:
            cands = self._candidates(column, alias_lookup)
            best_by_column[column] = max(cands, key=lambda c: c[0]) if cands else (0.0, "", "unmatched")
            for score, field, method in cands:
                pairs.append((score, field, method, column))
        pairs.sort(key=lambda p: p[0], reverse=True)

        mapping = {}
        used_columns = set()
        for score, field, method, column in pairs:
            if score < ACCEPT_THRESHOLD or field in mapping or column in used_columns:
                continue
            mapping[field] = column
            used_columns.add(column)

        self.column_mapping = []
        for column in columns:
            score, field, method = best_by_column[column]
            assigned = mapping.get(field) is column or (field in mapping and mapping[field] == column)
            if not assigned:
                field, method = "", "unmatched" if score < ACCEPT_THRESHOLD else "duplicate-ignored"
            self.column_mapping.append(
                {"source": str(column), "standard": field, "score": round(float(score), 3), "method": method}
            )
            logger.info("column %r -> %s (%s, score %.3f)", column, field or "-", method, score)

        self.mapping_accuracy = sum(f in mapping for f in REQUIRED_FIELDS) / len(REQUIRED_FIELDS)
        logger.info("column mapping accuracy: %.1f%%", 100.0 * self.mapping_accuracy)
        return mapping

    def load_raw_data(self, path):
        """Load the Excel file. Returns False (raw_data stays None) if it cannot be loaded."""
        self.raw_data = None
        self.integrity_issues = []
        if not path or not os.path.isfile(path):
            logger.error("data file not found: %s", path)
            return False
        try:
            frame = pd.read_excel(path, engine="openpyxl")
        except Exception as exc:  # any read/parse failure is reported, not raised
            logger.error("could not read %s: %s", path, exc)
            return False
        if frame.empty:
            logger.error("data file %s contains no rows", path)
            return False
        self.input_shape = frame.shape

        mapping = self.match_columns(frame.columns)
        missing = [field for field in REQUIRED_FIELDS if field not in mapping]
        if missing:
            logger.error("required fields not found in %s: %s", path, ", ".join(missing))
            return False

        data = pd.DataFrame({field: frame[mapping[field]] for field in REQUIRED_FIELDS})
        data["date"] = pd.to_datetime(data["date"], errors="coerce")
        dropped_dates = int(data["date"].isna().sum())
        if dropped_dates:
            self.integrity_issues.append(f"{dropped_dates} rows with invalid dates removed")
        for field in NUMERIC_FIELDS:
            data[field] = pd.to_numeric(data[field], errors="coerce")
            missing_values = int(data[field].isna().sum())
            if missing_values:
                self.integrity_issues.append(f"{missing_values} missing values in {field} filled")

        data = data.dropna(subset=["date"]).sort_values("date")
        data = data.drop_duplicates(subset=["date"]).reset_index(drop=True)
        for field in NUMERIC_FIELDS:
            data[field] = data[field].ffill().fillna(0.0).round().astype(np.int64)
        if data.empty:
            logger.error("no valid rows left after cleaning %s", path)
            return False
        self.raw_data = data
        for issue in self.integrity_issues:
            logger.warning("data integrity: %s", issue)
        return True

    def compute_daily_values(self, population=HUBEI_POPULATION, latent_days=5):
        """Derive daily S, E, I, R and new cases from the cumulative series.

        R = cumulative deaths + cumulative recovered (removed).
        I = cumulative confirmed - R (active infectious cases).
        E = new confirmed cases over the next latent_days days (cases still incubating).
        S = N - E - I - R (never negative).
        """
        if self.raw_data is None:
            raise ValueError("no data loaded; call load_raw_data() first")
        if population <= 0:
            raise ValueError(f"population must be positive, got {population}")
        if latent_days < 1:
            raise ValueError(f"latent_days must be >= 1, got {latent_days}")

        df = self.raw_data
        raw_confirmed = df["cumulative_confirmed"].to_numpy(dtype=float)
        if np.any(np.diff(raw_confirmed) < 0):
            self.integrity_issues.append("cumulative confirmed decreases on some days; made monotonic")
        confirmed = np.maximum.accumulate(raw_confirmed)
        deaths = np.maximum.accumulate(df["cumulative_deaths"].to_numpy(dtype=float))
        recovered = np.maximum.accumulate(df["cumulative_recovered"].to_numpy(dtype=float))

        removed = np.minimum(deaths + recovered, confirmed)
        infectious = confirmed - removed
        new_cases = np.diff(confirmed, prepend=confirmed[0])
        n = len(confirmed)
        exposed = np.zeros(n)
        for t in range(n):
            exposed[t] = new_cases[t + 1 : t + 1 + latent_days].sum()
        susceptible = np.clip(population - exposed - infectious - removed, 0.0, None)

        self.daily = pd.DataFrame(
            {
                "date": df["date"].to_numpy(),
                "S": susceptible,
                "E": exposed,
                "I": infectious,
                "R": removed,
                "new_confirmed": new_cases,
            }
        )
        return self.daily

    def write_standard_files(self, output_dir):
        """Write s.txt, i.txt, r.txt and e.txt (tab-separated date and value columns)."""
        if self.daily is None:
            raise ValueError("daily values not computed; call compute_daily_values() first")
        os.makedirs(output_dir, exist_ok=True)
        written = []
        dates = pd.to_datetime(self.daily["date"]).dt.strftime("%Y-%m-%d")
        for filename, column in (("s.txt", "S"), ("i.txt", "I"), ("r.txt", "R"), ("e.txt", "E")):
            path = os.path.join(output_dir, filename)
            out = pd.DataFrame({"date": dates, "value": self.daily[column].round(2)})
            out.to_csv(path, sep="\t", index=False)
            written.append(path)
        return written

    def write_mapping_log(self, path):
        """Write the column matching log (source column, standard field, score, method)."""
        directory = os.path.dirname(path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        lines = [
            "Column matching log",
            f"mapping accuracy (required fields): {100.0 * self.mapping_accuracy:.1f}%",
            "",
            "source_column\tstandard_field\tscore\tmethod",
        ]
        for item in self.column_mapping:
            lines.append(f"{item['source']}\t{item['standard'] or '-'}\t{item['score']}\t{item['method']}")
        if self.integrity_issues:
            lines.append("")
            lines.append("integrity issues:")
            lines.extend(f"  - {issue}" for issue in self.integrity_issues)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("\n".join(lines) + "\n")
        return path
