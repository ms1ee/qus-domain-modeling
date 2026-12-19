"""Command-line tabular display and interactive query for processed results."""

import pandas as pd

from data_processor import DataProcessor

TABLE_COLUMNS = [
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

TABLE_HEADERS = {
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
  segments                     show segment statistics (store and amount proportions)
  segment <name>               filter by RFM segment type (use 'segment all' to clear)
  dates <YYYY-MM-DD> <YYYY-MM-DD>  filter by transaction date range
  reset                        clear all filters
  show                         show the table with current filters
  help                         show this help
  quit                         exit"""


class DataDisplay:
    """Holds processed data, applies filters and renders the result table."""

    def __init__(self):
        self._data = pd.DataFrame()
        self._segment = None
        self._start = None
        self._end = None

    def load_processed_data(self, df):
        d = pd.DataFrame() if df is None else df.copy()
        if "trans_date" in d.columns:
            d["trans_date"] = pd.to_datetime(d["trans_date"])
        self._data = d
        self.reset_filters()

    def available_segments(self):
        if self._data.empty or "segment" not in self._data.columns:
            return []
        return sorted(self._data["segment"].dropna().unique().tolist())

    def set_segment_filter(self, segment):
        self._segment = None if segment in (None, "", "all") else segment

    def set_date_range(self, start=None, end=None):
        self._start = None if start is None else pd.Timestamp(start)
        self._end = None if end is None else pd.Timestamp(end)

    def reset_filters(self):
        self._segment = None
        self._start = None
        self._end = None

    def get_filtered_data(self):
        d = self._data
        if d.empty:
            return d.copy()
        if self._segment is not None:
            d = DataProcessor.filter_by_segment(d, self._segment)
        if self._start is not None:
            d = d[d["trans_date"] >= self._start]
        if self._end is not None:
            d = d[d["trans_date"] <= self._end]
        sort_cols = [c for c in ["biz_id", "trans_date", "store_id"] if c in d.columns]
        return d.sort_values(sort_cols).reset_index(drop=True)

    def format_table(self, df=None):
        if df is None:
            df = self.get_filtered_data()
        if df.empty:
            return "(no matching records)"
        cols = [c for c in TABLE_COLUMNS if c in df.columns]
        t = df[cols].copy()
        if "trans_date" in t.columns:
            t["trans_date"] = pd.to_datetime(t["trans_date"]).dt.strftime("%Y-%m-%d")
        if "monetary" in t.columns:
            t["monetary"] = t["monetary"].astype(float).round(2)
        t = t.rename(columns=TABLE_HEADERS)
        return t.to_string(index=False)

    def format_segment_statistics(self):
        stats = DataProcessor.segment_statistics(self._data)
        if stats.empty:
            return "(no segment statistics available)"
        t = stats.copy()
        t["store_count_proportion"] = (t["store_count_proportion"] * 100).round(2).astype(str) + "%"
        t["amount_contribution_proportion"] = (
            (t["amount_contribution_proportion"] * 100).round(2).astype(str) + "%"
        )
        t["amount"] = t["amount"].round(2)
        return t.to_string(index=False)

    def show(self, df=None, output_func=print):
        output_func(self.format_table(df))

    def _status(self):
        seg = self._segment if self._segment is not None else "all"
        start = self._start.strftime("%Y-%m-%d") if self._start is not None else "any"
        end = self._end.strftime("%Y-%m-%d") if self._end is not None else "any"
        return f"[filters] segment={seg}, start={start}, end={end}"

    def run_interactive(self, input_func=input, output_func=print):
        output_func(HELP_TEXT)
        if self._data.empty:
            output_func("No processed records are available.")
            return
        self.show(output_func=output_func)
        while True:
            try:
                line = input_func("query> ")
            except (EOFError, KeyboardInterrupt):
                output_func("")
                break
            line = (line or "").strip()
            if not line:
                continue
            parts = line.split()
            cmd = parts[0].lower()

            if cmd in ("quit", "exit", "q"):
                break
            elif cmd == "help":
                output_func(HELP_TEXT)
            elif cmd == "segments":
                output_func(self.format_segment_statistics())
            elif cmd == "segment":
                name = line[len(parts[0]):].strip()
                if name.lower() in ("", "all"):
                    self.set_segment_filter(None)
                elif name not in self.available_segments():
                    output_func(f"Unknown segment '{name}'. Available: {', '.join(self.available_segments())}")
                    continue
                else:
                    self.set_segment_filter(name)
                output_func(self._status())
                self.show(output_func=output_func)
            elif cmd == "dates":
                if len(parts) != 3:
                    output_func("Usage: dates <YYYY-MM-DD> <YYYY-MM-DD>")
                    continue
                try:
                    start = pd.Timestamp(parts[1])
                    end = pd.Timestamp(parts[2])
                except (ValueError, TypeError):
                    output_func("Invalid date format. Use YYYY-MM-DD.")
                    continue
                if start > end:
                    output_func("Start date must not be after end date.")
                    continue
                self.set_date_range(start, end)
                output_func(self._status())
                self.show(output_func=output_func)
            elif cmd == "reset":
                self.reset_filters()
                output_func(self._status())
                self.show(output_func=output_func)
            elif cmd == "show":
                output_func(self._status())
                self.show(output_func=output_func)
            else:
                output_func(f"Unknown command '{parts[0]}'.")
                output_func(HELP_TEXT)
