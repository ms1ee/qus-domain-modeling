"""Command-line tabular display and interactive query for processed data."""

from __future__ import annotations

import pandas as pd

try:
    from data_processor import DataProcessor, SEGMENT_TYPES
except ImportError:  # pragma: no cover - fallback when imported as a package module
    from src.data_processor import DataProcessor, SEGMENT_TYPES

DISPLAY_COLUMNS = {
    "biz_id": "Business Group",
    "trans_date": "Trans Date",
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
  show                      Display the table with current filters
  segments                  List available RFM segment types
  segment <name>            Filter by segment type (e.g. segment High-Value Customer)
  dates <start> <end>       Filter by transaction date range (YYYY-MM-DD, inclusive)
  stats                     Show segment statistics (store and amount proportions)
  clear                     Remove all filters
  help                      Show this help
  quit                      Exit"""


class DataDisplay:
    """Renders processed store transaction data and handles interactive queries."""

    def __init__(self):
        self.processed_df = pd.DataFrame()
        self.segment_filter = None
        self.start_date = None
        self.end_date = None

    def load_processed_data(self, df: pd.DataFrame):
        """Load the output of DataProcessor.process_all() and display it as a table."""
        self.processed_df = df.copy() if df is not None else pd.DataFrame()
        if not self.processed_df.empty and "trans_date" in self.processed_df.columns:
            self.processed_df["trans_date"] = pd.to_datetime(self.processed_df["trans_date"])
        self.clear_filters()
        if self.processed_df.empty:
            print("No processed records to display.")
            return
        self.show_table()

    # ------------------------------------------------------------------
    # Filtering
    # ------------------------------------------------------------------

    def get_filtered_data(self) -> pd.DataFrame:
        df = self.processed_df
        if df is None or df.empty:
            return pd.DataFrame() if df is None else df
        if self.segment_filter and "segment" in df.columns:
            df = DataProcessor.filter_by_segment(df, self.segment_filter)
        if "trans_date" in df.columns:
            if self.start_date is not None:
                df = df[df["trans_date"] >= self.start_date]
            if self.end_date is not None:
                df = df[df["trans_date"] <= self.end_date]
        return df

    def set_segment_filter(self, name: str) -> bool:
        matches = [s for s in SEGMENT_TYPES if s.lower() == name.strip().lower()]
        if not matches:
            print(f"Unknown segment type: '{name}'. Use 'segments' to list valid types.")
            return False
        self.segment_filter = matches[0]
        return True

    def set_date_range(self, start: str, end: str) -> bool:
        try:
            start_ts = pd.to_datetime(start, format="%Y-%m-%d")
            end_ts = pd.to_datetime(end, format="%Y-%m-%d")
        except (ValueError, TypeError):
            print("Dates must be in YYYY-MM-DD format.")
            return False
        if start_ts > end_ts:
            print("Start date must not be later than end date.")
            return False
        self.start_date = start_ts
        self.end_date = end_ts
        return True

    def clear_filters(self):
        self.segment_filter = None
        self.start_date = None
        self.end_date = None

    # ------------------------------------------------------------------
    # Rendering
    # ------------------------------------------------------------------

    def build_table(self, df: pd.DataFrame) -> pd.DataFrame:
        present = [c for c in DISPLAY_COLUMNS if df is not None and c in df.columns]
        if df is None or df.empty or not present:
            return pd.DataFrame(columns=[DISPLAY_COLUMNS[c] for c in DISPLAY_COLUMNS])

        table = df.copy()
        sort_cols = [c for c in ("biz_id", "trans_date") if c in table.columns]
        if sort_cols:
            if "trans_date" in sort_cols:
                table["trans_date"] = pd.to_datetime(table["trans_date"])
            table = table.sort_values(sort_cols, kind="mergesort")
        if "trans_date" in table.columns:
            table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d")
        if "monetary" in table.columns:
            table["monetary"] = pd.to_numeric(table["monetary"], errors="coerce").round(2)
        table = table[present].rename(columns=DISPLAY_COLUMNS)
        return table.reset_index(drop=True)

    def render_table(self, df: pd.DataFrame = None) -> str:
        if df is None:
            df = self.get_filtered_data()
        table = self.build_table(df)
        if table.empty:
            return "No records match the current filters."
        with pd.option_context("display.max_colwidth", None,
                               "display.width", 400,
                               "display.max_columns", None):
            return table.to_string(index=False)

    def _filter_status(self) -> str:
        parts = []
        if self.segment_filter:
            parts.append(f"segment={self.segment_filter}")
        if self.start_date is not None:
            parts.append(f"start={self.start_date.strftime('%Y-%m-%d')}")
        if self.end_date is not None:
            parts.append(f"end={self.end_date.strftime('%Y-%m-%d')}")
        return ", ".join(parts) if parts else "none"

    def show_table(self, df: pd.DataFrame = None):
        if df is None:
            df = self.get_filtered_data()
        rows = 0 if df is None else len(df)
        print(f"\nFilters: {self._filter_status()}  |  Rows: {rows}")
        print(self.render_table(df))
        print()

    def show_statistics(self):
        if self.processed_df is None or self.processed_df.empty \
                or not {"store_id", "segment", "amount"}.issubset(self.processed_df.columns):
            print("No statistics available.")
            return
        stats = DataProcessor.calculate_segment_statistics(self.processed_df)
        if stats.empty:
            print("No statistics available.")
            return
        out = stats.copy()
        out["store_count_proportion"] = (out["store_count_proportion"] * 100).round(2).astype(str) + "%"
        out["amount_contribution_proportion"] = (
            out["amount_contribution_proportion"] * 100
        ).round(2).astype(str) + "%"
        out = out.rename(columns={
            "segment_type": "Segment Type",
            "store_count_proportion": "Store Share",
            "amount_contribution_proportion": "Amount Share",
        })
        print("\nSegment statistics:")
        print(out.to_string(index=False))
        print()

    def show_segments(self):
        print("\nAvailable segment types:")
        for seg in SEGMENT_TYPES:
            print(f"  - {seg}")
        print()

    # ------------------------------------------------------------------
    # Interactive loop
    # ------------------------------------------------------------------

    def run_interactive(self, input_func=input):
        print(HELP_TEXT)
        while True:
            try:
                line = input_func("query> ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line:
                continue
            cmd, _, arg = line.partition(" ")
            cmd = cmd.lower()
            arg = arg.strip()

            if cmd in ("quit", "exit", "q"):
                break
            elif cmd == "help":
                print(HELP_TEXT)
            elif cmd == "show":
                self.show_table()
            elif cmd == "segments":
                self.show_segments()
            elif cmd == "stats":
                self.show_statistics()
            elif cmd == "segment":
                if not arg:
                    print("Usage: segment <name>")
                elif self.set_segment_filter(arg):
                    self.show_table()
            elif cmd == "dates":
                parts = arg.split()
                if len(parts) != 2:
                    print("Usage: dates <start YYYY-MM-DD> <end YYYY-MM-DD>")
                elif self.set_date_range(parts[0], parts[1]):
                    self.show_table()
            elif cmd == "clear":
                self.clear_filters()
                self.show_table()
            else:
                print(f"Unknown command: '{cmd}'. Type 'help' for the command list.")
