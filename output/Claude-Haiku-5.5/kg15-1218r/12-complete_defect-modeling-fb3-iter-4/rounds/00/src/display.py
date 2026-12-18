"""Command-line display and interactive querying of processed store data."""

import pandas as pd

from data_processor import SEGMENT_ORDER, compute_segment_statistics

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
DISPLAY_HEADERS = {"monetary": "avg_monthly_amount"}

HELP_TEXT = """Commands:
  show                          show the current filtered table
  segments                      list segment types with record counts
  segment <name>                filter by segment type (e.g. High-Value Customer)
  segment all                   clear the segment filter
  dates <YYYY-MM-DD> <YYYY-MM-DD>  filter transaction date range (inclusive)
  dates all                     clear the date filter
  reset                         clear all filters
  stats                         show segment statistics
  help                          show this help
  quit / exit                   leave the program"""


class DataDisplay:
    """Presents processed data as a table and supports interactive filtering."""

    def __init__(self):
        self._data = pd.DataFrame()
        self._segment_filter = None
        self._date_start = None
        self._date_end = None

    def load_processed_data(self, df):
        if df is None:
            df = pd.DataFrame()
        data = df.copy()
        if "trans_date" in data.columns:
            data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        self._data = data
        self._segment_filter = None
        self._date_start = None
        self._date_end = None

    # ------------------------------------------------------------------ #
    def filter_by_segment(self, segment):
        """Set the segment filter (None clears it) and return filtered data."""
        if segment is None or str(segment).strip().lower() in ("", "all"):
            self._segment_filter = None
        else:
            self._segment_filter = self._match_segment(str(segment))
        return self.get_filtered_data()

    def filter_by_date_range(self, start, end):
        """Set the inclusive date range (None clears it) and return filtered data."""
        if start is None and end is None:
            self._date_start = None
            self._date_end = None
        else:
            self._date_start = pd.to_datetime(start) if start is not None else None
            self._date_end = pd.to_datetime(end) if end is not None else None
        return self.get_filtered_data()

    def reset_filters(self):
        self._segment_filter = None
        self._date_start = None
        self._date_end = None
        return self.get_filtered_data()

    def get_filtered_data(self):
        data = self._data
        if data.empty:
            return data.copy()
        mask = pd.Series(True, index=data.index)
        if self._segment_filter is not None and "segment" in data.columns:
            mask &= data["segment"] == self._segment_filter
        if self._date_start is not None and "trans_date" in data.columns:
            mask &= data["trans_date"] >= self._date_start
        if self._date_end is not None and "trans_date" in data.columns:
            mask &= data["trans_date"] <= self._date_end
        return data[mask].copy()

    def _match_segment(self, text):
        text_norm = text.strip().lower()
        names = list(SEGMENT_ORDER)
        for name in names:
            if name.lower() == text_norm:
                return name
        for name in names:
            if text_norm in name.lower():
                return name
        return text.strip()

    # ------------------------------------------------------------------ #
    def build_table(self, df):
        if df is None or df.empty:
            return "No records match the current filters."
        cols = [c for c in DISPLAY_COLUMNS if c in df.columns]
        table = df[cols].copy()
        table = table.sort_values(["biz_id", "trans_date"], kind="mergesort")
        if "trans_date" in table.columns:
            table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d")
        if "monetary" in table.columns:
            table["monetary"] = table["monetary"].round(2)
        table = table.rename(columns=DISPLAY_HEADERS)
        return table.to_string(index=False)

    def show_table(self, df=None):
        data = self.get_filtered_data() if df is None else df
        print(self.build_table(data))
        print(f"\nRows: {len(data)}")

    def show_segment_statistics(self, df=None):
        data = self._data if df is None else df
        stats = compute_segment_statistics(data)
        if stats.empty:
            print("No segment statistics available.")
            return
        stats = stats.copy()
        stats["store_count_proportion"] = (stats["store_count_proportion"] * 100).round(2)
        stats["amount_contribution_proportion"] = (
            stats["amount_contribution_proportion"] * 100
        ).round(2)
        stats["amount_total"] = stats["amount_total"].round(2)
        print(stats.to_string(index=False))

    def show_segment_list(self):
        if self._data.empty or "segment" not in self._data.columns:
            print("No segments available.")
            return
        counts = self._data.drop_duplicates(subset=["store_id"])["segment"].value_counts()
        for name in SEGMENT_ORDER:
            print(f"  {name}: {int(counts.get(name, 0))} store(s)")

    # ------------------------------------------------------------------ #
    def run_interactive(self, input_func=input):
        print("\nInteractive query mode. Type 'help' for commands.")
        self.show_table()
        while True:
            try:
                line = input_func("\nquery> ")
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if line is None:
                break
            line = line.strip()
            if not line:
                continue
            parts = line.split()
            cmd = parts[0].lower()
            args = parts[1:]

            if cmd in ("quit", "exit", "q"):
                break
            elif cmd == "help":
                print(HELP_TEXT)
            elif cmd == "show":
                self.show_table()
            elif cmd == "segments":
                self.show_segment_list()
            elif cmd == "segment":
                if not args:
                    print("Usage: segment <name> | segment all")
                    continue
                self.filter_by_segment(" ".join(args))
                self.show_table()
            elif cmd == "dates":
                if len(args) == 1 and args[0].lower() == "all":
                    self.filter_by_date_range(None, None)
                    self.show_table()
                    continue
                if len(args) != 2:
                    print("Usage: dates <YYYY-MM-DD> <YYYY-MM-DD> | dates all")
                    continue
                start = pd.to_datetime(args[0], errors="coerce")
                end = pd.to_datetime(args[1], errors="coerce")
                if pd.isna(start) or pd.isna(end):
                    print("Invalid date format. Use YYYY-MM-DD.")
                    continue
                if start > end:
                    print("Start date must not be later than end date.")
                    continue
                self.filter_by_date_range(start, end)
                self.show_table()
            elif cmd == "reset":
                self.reset_filters()
                self.show_table()
            elif cmd == "stats":
                self.show_segment_statistics()
            else:
                print(f"Unknown command: {cmd}. Type 'help' for commands.")
