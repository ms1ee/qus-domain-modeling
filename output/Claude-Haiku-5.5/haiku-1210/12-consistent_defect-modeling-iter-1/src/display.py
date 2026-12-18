"""Command-line display and interactive querying of processed store analytics."""

import pandas as pd

from data_processor import DataProcessor

COLUMN_MAP = [
    ("biz_id", "Business Group"),
    ("trans_date", "Trans Date"),
    ("store_id", "Store ID"),
    ("brand_name", "Brand"),
    ("org_path", "Org Structure"),
    ("private_domain_type", "Private Domain"),
    ("segment", "RFM Segment"),
    ("monetary", "Avg Monthly Amount"),
    ("value_tag", "Value Tag"),
    ("detail_link", "Data Detail Link"),
]

HELP_TEXT = """Commands:
  show                       Display the current (filtered) table
  segments                   List available segment types
  segment <name>             Filter rows by RFM segment type (case-insensitive)
  dates <start> <end>        Filter by trans_date range, YYYY-MM-DD (either may be '-')
  stats                      Show segment store-count and amount-contribution proportions
  reset                      Clear all filters
  help                       Show this help
  quit                       Exit"""


class DataDisplay:
    """Holds processed data and renders filtered tables for the command line."""

    def __init__(self):
        self._data = pd.DataFrame()
        self._segment_filter = None
        self._start_date = None
        self._end_date = None

    # ---------------------------------------------------------------- data
    def load_processed_data(self, df):
        data = df.copy() if df is not None else pd.DataFrame()
        if not data.empty and "trans_date" in data.columns:
            data["trans_date"] = pd.to_datetime(data["trans_date"])
            data = data.sort_values(["biz_id", "trans_date"]) if "biz_id" in data.columns \
                else data.sort_values("trans_date")
        self._data = data.reset_index(drop=True)
        self.reset_filters()

    def reset_filters(self):
        self._segment_filter = None
        self._start_date = None
        self._end_date = None

    def filter_by_segment(self, segment):
        self._segment_filter = segment if segment else None
        return self.filtered_data()

    def filter_by_date_range(self, start=None, end=None):
        self._start_date = pd.Timestamp(start) if start else None
        self._end_date = pd.Timestamp(end) if end else None
        return self.filtered_data()

    def filtered_data(self):
        df = self._data
        if df.empty:
            return df
        mask = pd.Series(True, index=df.index)
        if self._segment_filter and "segment" in df.columns:
            mask &= df["segment"].astype(str).str.lower() == self._segment_filter.lower()
        if self._start_date is not None:
            mask &= df["trans_date"] >= self._start_date
        if self._end_date is not None:
            mask &= df["trans_date"] <= self._end_date
        return df[mask]

    def available_segments(self):
        if self._data.empty or "segment" not in self._data.columns:
            return []
        return sorted(self._data["segment"].dropna().unique().tolist())

    # ------------------------------------------------------------ rendering
    def build_table(self, df=None):
        source = self.filtered_data() if df is None else df
        cols = [c for c, _ in COLUMN_MAP if c in source.columns]
        table = source[cols].copy()
        if "trans_date" in table.columns:
            table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d")
        if "monetary" in table.columns:
            table["monetary"] = table["monetary"].round(2)
        return table.rename(columns=dict(COLUMN_MAP))

    def render_table(self, df=None):
        table = self.build_table(df)
        if table.empty:
            return "No matching records."
        return table.to_string(index=False)

    def render_statistics(self, stats):
        if stats is None or stats.empty:
            return "No statistics available."
        view = stats.copy()
        view["store_count_proportion"] = (view["store_count_proportion"] * 100).round(2).astype(str) + "%"
        view["amount_contribution_proportion"] = (
            view["amount_contribution_proportion"] * 100
        ).round(2).astype(str) + "%"
        view["total_amount"] = view["total_amount"].round(2)
        return view.to_string(index=False)

    def print_table(self):
        print(self.render_table())
        print(f"\nRows: {len(self.filtered_data())} of {len(self._data)}")

    # ---------------------------------------------------------- interaction
    def interactive_session(self, input_func=input, output_func=print):
        output_func("Interactive query mode. Type 'help' for commands.")
        self._print_state(output_func)
        while True:
            try:
                raw = input_func("query> ")
            except (EOFError, KeyboardInterrupt):
                output_func("")
                break
            line = raw.strip()
            if not line:
                continue
            parts = line.split()
            command = parts[0].lower()

            if command in ("quit", "exit", "q"):
                break
            elif command == "help":
                output_func(HELP_TEXT)
            elif command == "show":
                self._print_state(output_func)
            elif command == "segments":
                segs = self.available_segments()
                output_func("\n".join(segs) if segs else "No segments available.")
            elif command == "segment":
                name = line[len(parts[0]):].strip()
                if not name:
                    self.filter_by_segment(None)
                    output_func("Segment filter cleared.")
                else:
                    known = {s.lower(): s for s in self.available_segments()}
                    if name.lower() not in known:
                        output_func(f"Unknown segment '{name}'. Use 'segments' to list options.")
                        continue
                    self.filter_by_segment(known[name.lower()])
                self._print_state(output_func)
            elif command == "dates":
                if len(parts) != 3:
                    output_func("Usage: dates <start YYYY-MM-DD|-> <end YYYY-MM-DD|->")
                    continue
                start = None if parts[1] == "-" else parts[1]
                end = None if parts[2] == "-" else parts[2]
                try:
                    if start:
                        pd.Timestamp(start)
                    if end:
                        pd.Timestamp(end)
                except ValueError:
                    output_func("Invalid date format. Use YYYY-MM-DD.")
                    continue
                self.filter_by_date_range(start, end)
                self._print_state(output_func)
            elif command == "stats":
                stats = DataProcessor.segment_statistics(self.filtered_data())
                output_func(self.render_statistics(stats))
            elif command == "reset":
                self.reset_filters()
                self._print_state(output_func)
            else:
                output_func(f"Unknown command '{command}'. Type 'help' for commands.")

    def _print_state(self, output_func):
        output_func(self.render_table())
        output_func(f"\nRows: {len(self.filtered_data())} of {len(self._data)}")
