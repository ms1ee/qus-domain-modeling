"""Command-line display, drill-down links and interactive querying of
processed high-value store data."""

from dataclasses import dataclass
from typing import Callable, Optional

import pandas as pd

import config


DISPLAY_COLUMNS = [
    "biz_id",
    "trans_date",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "segment",
    "monetary",
    "value_tag",
    "detail_link",
]

DISPLAY_HEADERS = {
    "biz_id": "Business Group",
    "trans_date": "Transaction Date",
    "store_id": "Store ID",
    "brand_name": "Brand",
    "org_path": "Org Path",
    "private_domain_type": "Private Domain Type",
    "segment": "RFM Segment",
    "monetary": "Avg Monthly Amount",
    "value_tag": "Value Tag",
    "detail_link": "Data Detail Link",
}

REQUIRED_INPUT_COLUMNS = DISPLAY_COLUMNS + ["amount"]

HELP_TEXT = """Commands:
  segment <name>          filter by RFM segment type (e.g. segment High-Value Customer)
  segment all             clear the segment filter
  dates <start> <end>     filter transaction dates, format YYYY-MM-DD (inclusive)
  dates all               clear the date filter
  reset                   clear all filters
  stats                   show segment statistics for all data
  show                    show the current filtered table
  help                    show this help
  quit                    exit"""


@dataclass
class FilterCriteria:
    """Filtering criteria for the displayed table."""

    segment_type: Optional[str] = None
    start_date: Optional[pd.Timestamp] = None
    end_date: Optional[pd.Timestamp] = None


class DataDisplay:
    """Presents processed analytics results as tables and supports interactive queries."""

    def __init__(self):
        self._data = None
        self._criteria = FilterCriteria()

    # ------------------------------------------------------------------
    # Loading and validation
    # ------------------------------------------------------------------
    def load_processed_data(self, df: pd.DataFrame):
        """Load the output of DataProcessor.process_all()."""
        if df is None:
            raise ValueError("processed data is None")
        missing = [c for c in REQUIRED_INPUT_COLUMNS if c not in df.columns]
        if missing:
            raise ValueError(f"processed data is missing columns: {missing}")

        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data = data.sort_values(["biz_id", "trans_date", "store_id"]).reset_index(drop=True)
        self._data = data
        self._criteria = FilterCriteria()

    def _require_data(self):
        if self._data is None:
            raise RuntimeError("No processed data loaded. Call load_processed_data() first.")

    # ------------------------------------------------------------------
    # Filtering
    # ------------------------------------------------------------------
    @staticmethod
    def segment_types():
        return list(config.SEGMENT_NAMES.values())

    def _match_segment(self, name: str) -> Optional[str]:
        target = name.strip().lower()
        for seg in self.segment_types():
            if seg.lower() == target:
                return seg
        return None

    @staticmethod
    def _parse_date(text: str) -> pd.Timestamp:
        try:
            return pd.to_datetime(text.strip(), format="%Y-%m-%d")
        except (ValueError, TypeError) as exc:
            raise ValueError(f"Invalid date '{text}', expected YYYY-MM-DD") from exc

    def set_filters(self, segment_type=None, start_date=None, end_date=None):
        """Set all filter criteria at once."""
        self._require_data()
        seg = None
        if segment_type:
            seg = self._match_segment(segment_type)
            if seg is None:
                raise ValueError(f"Unknown segment type: {segment_type}")
        start = self._parse_date(start_date) if isinstance(start_date, str) else start_date
        end = self._parse_date(end_date) if isinstance(end_date, str) else end_date
        if start is not None and end is not None and start > end:
            raise ValueError("start date must not be later than end date")
        self._criteria = FilterCriteria(segment_type=seg, start_date=start, end_date=end)
        return self.apply_filters()

    def filter_by_segment(self, segment_type: str) -> pd.DataFrame:
        """Filter rows by segment type and return the result."""
        self._require_data()
        seg = self._match_segment(segment_type)
        if seg is None:
            raise ValueError(f"Unknown segment type: {segment_type}")
        self._criteria.segment_type = seg
        return self.apply_filters()

    def filter_by_date_range(self, start_date, end_date) -> pd.DataFrame:
        """Filter rows by an inclusive transaction date range."""
        self._require_data()
        start = self._parse_date(start_date) if isinstance(start_date, str) else pd.Timestamp(start_date)
        end = self._parse_date(end_date) if isinstance(end_date, str) else pd.Timestamp(end_date)
        if start > end:
            raise ValueError("start date must not be later than end date")
        self._criteria.start_date = start
        self._criteria.end_date = end
        return self.apply_filters()

    def clear_filters(self) -> pd.DataFrame:
        self._require_data()
        self._criteria = FilterCriteria()
        return self.apply_filters()

    def apply_filters(self, criteria: Optional[FilterCriteria] = None) -> pd.DataFrame:
        """Return the rows matching the given (or current) criteria."""
        self._require_data()
        crit = criteria or self._criteria
        df = self._data
        if crit.segment_type:
            df = df[df["segment"] == crit.segment_type]
        if crit.start_date is not None:
            df = df[df["trans_date"] >= pd.Timestamp(crit.start_date)]
        if crit.end_date is not None:
            upper = pd.Timestamp(crit.end_date) + pd.Timedelta(days=1)
            df = df[df["trans_date"] < upper]
        return df.copy()

    # ------------------------------------------------------------------
    # Presentation
    # ------------------------------------------------------------------
    def get_table(self, df: Optional[pd.DataFrame] = None) -> pd.DataFrame:
        """Return the display table (readable headers, rows ordered by biz_id and trans_date)."""
        self._require_data()
        source = self._data if df is None else df
        table = source[DISPLAY_COLUMNS].copy()
        table["trans_date"] = table["trans_date"].dt.strftime("%Y-%m-%d")
        table["monetary"] = table["monetary"].astype(float).round(2)
        return table.rename(columns=DISPLAY_HEADERS).reset_index(drop=True)

    def render_table(self, df: Optional[pd.DataFrame] = None) -> str:
        source = self._data if df is None else df
        if source is None or source.empty:
            return "No rows match the current filters."
        return self.get_table(source).to_string(index=False)

    def segment_statistics(self, df: Optional[pd.DataFrame] = None) -> pd.DataFrame:
        """Store count proportion and amount contribution proportion per segment type."""
        self._require_data()
        data = self._data if df is None else df
        segments = self.segment_types()
        total_stores = int(data["store_id"].nunique()) if not data.empty else 0
        total_amount = float(data["amount"].sum()) if not data.empty else 0.0

        if data.empty:
            store_counts = pd.Series(0, index=segments, dtype=float)
            amounts = pd.Series(0.0, index=segments, dtype=float)
        else:
            store_counts = data.groupby("segment")["store_id"].nunique().reindex(segments, fill_value=0).astype(float)
            amounts = data.groupby("segment")["amount"].sum().reindex(segments, fill_value=0.0).astype(float)

        store_prop = store_counts / total_stores if total_stores else store_counts * 0.0
        amount_prop = amounts / total_amount if total_amount else amounts * 0.0

        return pd.DataFrame(
            {
                "segment_type": segments,
                "store_count": store_counts.values.astype(int),
                "store_count_proportion": store_prop.round(4).values,
                "amount": amounts.round(2).values,
                "amount_contribution_proportion": amount_prop.round(4).values,
            }
        )

    def _summary(self, df: pd.DataFrame) -> str:
        crit = self._criteria
        seg = crit.segment_type or "all"
        start = crit.start_date.strftime("%Y-%m-%d") if crit.start_date is not None else "any"
        end = crit.end_date.strftime("%Y-%m-%d") if crit.end_date is not None else "any"
        return f"[segment={seg} | dates={start} .. {end} | rows={len(df)}]"

    def show(self, output: Callable[[str], None] = print):
        df = self.apply_filters()
        output(self._summary(df))
        output(self.render_table(df))

    # ------------------------------------------------------------------
    # Interactive querying
    # ------------------------------------------------------------------
    def run_interactive(
        self,
        input_func: Callable[[str], str] = input,
        output: Callable[[str], None] = print,
    ):
        """Interactive loop: filters are applied and the table is refreshed after each command."""
        self._require_data()
        output(HELP_TEXT)
        self.show(output)

        while True:
            try:
                line = input_func("query> ").strip()
            except (EOFError, KeyboardInterrupt):
                output("")
                break
            if not line:
                continue

            parts = line.split()
            cmd = parts[0].lower()
            rest = line[len(parts[0]):].strip()

            try:
                if cmd in ("quit", "exit", "q"):
                    break
                elif cmd == "help":
                    output(HELP_TEXT)
                    continue
                elif cmd == "segment":
                    if rest.lower() in ("", "all", "*", "none"):
                        self._criteria.segment_type = None
                    else:
                        seg = self._match_segment(rest)
                        if seg is None:
                            output(f"Unknown segment type '{rest}'. Options:")
                            for s in self.segment_types():
                                output(f"  - {s}")
                            continue
                        self._criteria.segment_type = seg
                elif cmd == "dates":
                    if len(parts) == 2 and parts[1].lower() == "all":
                        self._criteria.start_date = None
                        self._criteria.end_date = None
                    elif len(parts) == 3:
                        start = self._parse_date(parts[1])
                        end = self._parse_date(parts[2])
                        if start > end:
                            output("Start date must not be later than end date.")
                            continue
                        self._criteria.start_date = start
                        self._criteria.end_date = end
                    else:
                        output("Usage: dates <start YYYY-MM-DD> <end YYYY-MM-DD> | dates all")
                        continue
                elif cmd == "reset":
                    self._criteria = FilterCriteria()
                elif cmd == "stats":
                    output(self.segment_statistics().to_string(index=False))
                    continue
                elif cmd == "show":
                    pass
                else:
                    output(f"Unknown command '{cmd}'. Type 'help' for the list of commands.")
                    continue
            except ValueError as exc:
                output(f"Error: {exc}")
                continue

            self.show(output)
