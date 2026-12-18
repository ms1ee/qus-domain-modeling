"""Command-line tabular display and interactive query for processed analytics data."""

import pandas as pd

from data_processor import DataProcessor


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

LINK_HEADER = "Data Detail Link"

HELP_TEXT = """Commands:
  segments                  show segment statistics for all stores
  segment <name>            filter rows by RFM segment (e.g. segment High-Value Customer)
  dates <start> <end>       filter by transaction date range, format YYYY-MM-DD
  stats                     show segment statistics for the current filtered view
  reset                     clear all filters
  show                      redisplay the current table
  help                      show this help
  quit                      exit"""


class DataDisplay:
    """Presents processed analytics data as a table with interactive filtering."""

    def __init__(self):
        self.data = pd.DataFrame()
        self.view = pd.DataFrame()
        self.segment_filter = None
        self.start_date = None
        self.end_date = None

    def load_processed_data(self, df):
        if df is None:
            raise ValueError("processed data must not be None")
        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        self.data = data.reset_index(drop=True)
        self.reset_filters()

    def _refresh(self):
        view = self.data
        if self.segment_filter is not None:
            view = DataProcessor.filter_by_segment(view, self.segment_filter)
        view = DataProcessor.filter_by_date_range(view, self.start_date, self.end_date)
        self.view = view

    def reset_filters(self):
        self.segment_filter = None
        self.start_date = None
        self.end_date = None
        self._refresh()

    def set_segment_filter(self, segment):
        self.segment_filter = str(segment).strip()
        self._refresh()
        return len(self.view)

    def set_date_range(self, start, end):
        start_ts = pd.to_datetime(start, format="%Y-%m-%d", errors="coerce")
        end_ts = pd.to_datetime(end, format="%Y-%m-%d", errors="coerce")
        if pd.isna(start_ts) or pd.isna(end_ts):
            raise ValueError("dates must be in YYYY-MM-DD format")
        if start_ts > end_ts:
            raise ValueError("start date must not be later than end date")
        self.start_date = start_ts
        self.end_date = end_ts
        self._refresh()
        return len(self.view)

    def build_table(self, df=None):
        source = self.view if df is None else df
        headers = [
            "biz_id",
            "trans_date",
            "store_id",
            "brand_name",
            "org_path",
            "private_domain_type",
            "segment",
            "avg_monthly_amount",
            "value_tag",
            LINK_HEADER,
        ]
        if source.empty:
            return pd.DataFrame(columns=headers)
        table = source[DISPLAY_COLUMNS].copy()
        table = table.sort_values(["biz_id", "trans_date"], kind="mergesort")
        table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d")
        table["monetary"] = table["monetary"].astype(float).round(2)
        table = table.rename(columns={"monetary": "avg_monthly_amount", "detail_link": LINK_HEADER})
        return table[headers].reset_index(drop=True)

    def render_table(self, df=None):
        table = self.build_table(df)
        if table.empty:
            return "No records match the current filters."
        return table.to_string(index=False)

    def _filter_status(self):
        seg = self.segment_filter if self.segment_filter is not None else "all"
        start = self.start_date.strftime("%Y-%m-%d") if self.start_date is not None else "any"
        end = self.end_date.strftime("%Y-%m-%d") if self.end_date is not None else "any"
        return f"Filters -> segment: {seg} | dates: {start} to {end} | rows: {len(self.view)}"

    def run_interactive(self, input_func=input, output_func=print):
        if self.data.empty:
            output_func("No processed data available.")
            return
        output_func(HELP_TEXT)
        output_func(self._filter_status())
        output_func(self.render_table())

        while True:
            try:
                line = input_func("query> ")
            except (EOFError, KeyboardInterrupt):
                output_func("")
                break

            cmd, _, arg = (line or "").strip().partition(" ")
            cmd = cmd.lower()
            arg = arg.strip()
            try:
                if cmd in ("quit", "exit", "q"):
                    break
                elif cmd in ("help", "h", "?"):
                    output_func(HELP_TEXT)
                    continue
                elif cmd == "segments":
                    stats = DataProcessor.segment_statistics(self.data)
                    output_func(stats.to_string(index=False) if not stats.empty else "No segments.")
                    continue
                elif cmd == "stats":
                    stats = DataProcessor.segment_statistics(self.view)
                    output_func(stats.to_string(index=False) if not stats.empty else "No rows in view.")
                    continue
                elif cmd == "segment":
                    if not arg:
                        output_func("Usage: segment <segment name>")
                        continue
                    self.set_segment_filter(arg)
                elif cmd == "dates":
                    parts = arg.split()
                    if len(parts) != 2:
                        output_func("Usage: dates <YYYY-MM-DD> <YYYY-MM-DD>")
                        continue
                    self.set_date_range(parts[0], parts[1])
                elif cmd == "reset":
                    self.reset_filters()
                elif cmd == "show":
                    pass
                else:
                    output_func(f"Unknown command: {cmd}. Type 'help' for commands.")
                    continue
            except ValueError as exc:
                output_func(f"Error: {exc}")
                continue

            output_func(self._filter_status())
            output_func(self.render_table())
