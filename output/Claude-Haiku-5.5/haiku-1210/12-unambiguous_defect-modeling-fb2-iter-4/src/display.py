"""Command-line tabular display and interactive query of processed store data."""

import pandas as pd

from config import SEGMENT_NAMES
from data_processor import compute_segment_statistics

DISPLAY_COLUMNS = ["biz_id", "trans_date", "store_id", "brand_name", "org_path",
                   "private_domain_type", "segment", "monetary", "value_tag", "detail_link"]
HEADERS = {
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
HELP_TEXT = """Commands:
  segment <name>            filter by RFM segment type (e.g. segment High-Value Customer)
  segment                   clear the segment filter
  dates <start> <end>       filter transaction dates (YYYY-MM-DD); use '-' for an open bound
  dates                     clear the date filter
  reset                     clear all filters
  segments                  show segment statistics
  show                      redisplay the current table
  help                      show this help
  quit                      exit"""


class DataDisplay:
    """Holds processed data, applies interactive filters and renders tables."""

    def __init__(self):
        self.data = pd.DataFrame()
        self.segment_filter = None
        self.start_date = None
        self.end_date = None

    def load_processed_data(self, df):
        self.data = pd.DataFrame() if df is None else df.copy()
        if "trans_date" in self.data.columns:
            self.data["trans_date"] = pd.to_datetime(self.data["trans_date"], errors="coerce")
        self.reset_filters()

    def reset_filters(self):
        self.segment_filter = None
        self.start_date = None
        self.end_date = None

    def filter_by_segment(self, segment):
        self.segment_filter = segment

    def filter_by_date_range(self, start=None, end=None):
        self.start_date = pd.Timestamp(start) if start else None
        self.end_date = pd.Timestamp(end) if end else None

    def get_filtered_data(self):
        df = self.data
        if df.empty:
            return df
        if self.segment_filter:
            df = df[df["segment"] == self.segment_filter]
        if self.start_date is not None:
            df = df[df["trans_date"] >= self.start_date]
        if self.end_date is not None:
            df = df[df["trans_date"] <= self.end_date]
        return df

    def build_table(self, df=None):
        """Rows sorted by business group and transaction date; detail link as the last column."""
        source = self.get_filtered_data() if df is None else df
        if source is None or source.empty:
            return pd.DataFrame(columns=[HEADERS[c] for c in DISPLAY_COLUMNS])
        cols = [c for c in DISPLAY_COLUMNS if c in source.columns]
        table = source[cols].sort_values(["biz_id", "trans_date"], kind="mergesort")
        table = table.reset_index(drop=True)
        table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d")
        if "monetary" in table.columns:
            table["monetary"] = table["monetary"].astype(float).round(2)
        return table.rename(columns=HEADERS)

    def render_table(self, df=None):
        table = self.build_table(df)
        if table.empty:
            return "No records match the current filter."
        return table.to_string(index=False)

    def segment_report(self):
        stats = compute_segment_statistics(self.data)
        if stats.empty:
            return "No segment statistics available."
        return stats.to_string(index=False)

    def _status_line(self):
        seg = self.segment_filter or "all"
        start = self.start_date.strftime("%Y-%m-%d") if self.start_date is not None else "open"
        end = self.end_date.strftime("%Y-%m-%d") if self.end_date is not None else "open"
        return f"Filters -> segment: {seg} | dates: {start} to {end} | rows: {len(self.get_filtered_data())}"

    def _match_segment(self, name):
        target = name.strip().lower()
        for seg in SEGMENT_NAMES:
            if seg.lower() == target:
                return seg
        return None

    @staticmethod
    def _parse_date_arg(token):
        if token == "-":
            return None
        return pd.Timestamp(token)

    def run_interactive(self, input_func=input, output_func=print):
        out = output_func
        out("Interactive query. Type 'help' for commands.")
        out(self._status_line())
        out(self.render_table())

        while True:
            try:
                raw = input_func("query> ")
            except (EOFError, KeyboardInterrupt):
                out("")
                break
            cmd = (raw or "").strip()
            if not cmd:
                continue
            lower = cmd.lower()

            if lower in ("quit", "exit", "q"):
                break
            elif lower == "help":
                out(HELP_TEXT)
                continue
            elif lower == "reset":
                self.reset_filters()
            elif lower == "segments":
                out(self.segment_report())
                continue
            elif lower == "show":
                pass
            elif lower == "segment" or lower.startswith("segment "):
                name = cmd[len("segment"):].strip()
                if not name:
                    self.filter_by_segment(None)
                else:
                    matched = self._match_segment(name)
                    if matched is None:
                        out(f"Unknown segment '{name}'. Valid types: {', '.join(SEGMENT_NAMES)}")
                        continue
                    self.filter_by_segment(matched)
            elif lower == "dates" or lower.startswith("dates "):
                parts = cmd.split()
                if len(parts) == 1:
                    self.filter_by_date_range(None, None)
                elif len(parts) == 3:
                    try:
                        start = self._parse_date_arg(parts[1])
                        end = self._parse_date_arg(parts[2])
                    except (ValueError, TypeError):
                        out("Invalid date format. Use YYYY-MM-DD.")
                        continue
                    if start is not None and end is not None and start > end:
                        out("Start date must not be later than end date.")
                        continue
                    self.start_date = start
                    self.end_date = end
                else:
                    out("Usage: dates <start> <end>  (YYYY-MM-DD or '-')")
                    continue
            else:
                out(f"Unknown command: {cmd}. Type 'help' for commands.")
                continue

            out(self._status_line())
            out(self.render_table())
