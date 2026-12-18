"""Command-line table display and interactive filtering of processed results."""

import pandas as pd


class DataDisplay:
    """Shows processed store analytics as a table and supports interactive queries."""

    TABLE_COLUMNS = [
        "biz_id",
        "trans_date",
        "store_id",
        "brand_name",
        "org_path",
        "private_domain_type",
        "segment",
        "avg_monthly_amount",
        "value_tag",
        "detail_link",
    ]

    HELP_TEXT = """
Commands:
  show                       Show the current filtered table
  segments                   List available segment types
  segment <name>             Filter by segment type (e.g. High-Value Customer)
  dates <start> <end>        Filter by transaction date range (YYYY-MM-DD)
  reset                      Clear all filters
  link <row>                 Print the detail link of a table row
  help                       Show this help
  quit                       Exit
"""

    def __init__(self):
        self.data = None
        self.segment_filter = None
        self.date_start = None
        self.date_end = None

    # ------------------------------------------------------------ loading
    def load_processed_data(self, df):
        """Load the DataFrame produced by DataProcessor.process_all()."""
        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        if "monetary" in data.columns:
            data = data.rename(columns={"monetary": "avg_monthly_amount"})
        data = data.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort")
        self.data = data.reset_index(drop=True)
        self.segment_filter = None
        self.date_start = None
        self.date_end = None

    # ------------------------------------------------------------ filters
    def available_segments(self):
        if self.data is None or self.data.empty or "segment" not in self.data.columns:
            return []
        return sorted(self.data["segment"].dropna().unique().tolist())

    def filter_by_segment(self, segment_name):
        """Set a segment filter (case-insensitive). None clears it. Returns filtered rows."""
        if segment_name is None or not str(segment_name).strip():
            self.segment_filter = None
        else:
            wanted = str(segment_name).strip().lower()
            matches = [s for s in self.available_segments() if s.lower() == wanted]
            if not matches:
                raise ValueError(
                    f"Unknown segment '{segment_name}'. Available: {self.available_segments()}"
                )
            self.segment_filter = matches[0]
        return self.get_filtered_data()

    def filter_by_date_range(self, start, end):
        """Set a transaction date range (inclusive). None clears it. Returns filtered rows."""
        if start is None and end is None:
            self.date_start = None
            self.date_end = None
        else:
            self.date_start = pd.Timestamp(start) if start is not None else None
            self.date_end = pd.Timestamp(end) if end is not None else None
            if self.date_start is not None and self.date_end is not None and self.date_start > self.date_end:
                raise ValueError("Start date is after end date.")
        return self.get_filtered_data()

    def reset_filters(self):
        self.segment_filter = None
        self.date_start = None
        self.date_end = None
        return self.get_filtered_data()

    def get_filtered_data(self):
        if self.data is None:
            return pd.DataFrame(columns=self.TABLE_COLUMNS)
        df = self.data
        if self.segment_filter is not None:
            df = df[df["segment"] == self.segment_filter]
        if self.date_start is not None:
            df = df[df["trans_date"] >= self.date_start]
        if self.date_end is not None:
            df = df[df["trans_date"] <= self.date_end]
        return df.reset_index(drop=True)

    # ------------------------------------------------------------ rendering
    def build_table(self, df=None):
        if df is None:
            df = self.get_filtered_data()
        table = df.reindex(columns=self.TABLE_COLUMNS).copy()
        table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d")
        table["avg_monthly_amount"] = pd.to_numeric(
            table["avg_monthly_amount"], errors="coerce"
        ).round(2)
        return table

    def render_table(self, df=None):
        table = self.build_table(df)
        if table.empty:
            return "No records match the current filters."
        return table.to_string(index=False)

    def _print_status(self):
        seg = self.segment_filter if self.segment_filter else "all"
        start = self.date_start.strftime("%Y-%m-%d") if self.date_start is not None else "any"
        end = self.date_end.strftime("%Y-%m-%d") if self.date_end is not None else "any"
        print(f"Filters -> segment: {seg} | dates: {start} to {end} | rows: {len(self.get_filtered_data())}")

    # ------------------------------------------------------------ interaction
    def run_interactive(self):
        """Interactive command loop for filtering and viewing results."""
        if self.data is None:
            print("No processed data loaded.")
            return
        print(self.HELP_TEXT)
        print(self.render_table())
        while True:
            try:
                line = input("\nquery> ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line:
                continue
            parts = line.split()
            command = parts[0].lower()
            argument = line[len(parts[0]):].strip()
            try:
                if command in ("quit", "exit", "q"):
                    break
                elif command == "help":
                    print(self.HELP_TEXT)
                elif command == "show":
                    self._print_status()
                    print(self.render_table())
                elif command == "segments":
                    for name in self.available_segments():
                        print(f"  - {name}")
                elif command == "segment":
                    self.filter_by_segment(argument if argument else None)
                    self._print_status()
                    print(self.render_table())
                elif command == "dates":
                    if len(parts) != 3:
                        print("Usage: dates <start YYYY-MM-DD> <end YYYY-MM-DD>")
                        continue
                    self.filter_by_date_range(parts[1], parts[2])
                    self._print_status()
                    print(self.render_table())
                elif command == "reset":
                    self.reset_filters()
                    self._print_status()
                    print(self.render_table())
                elif command == "link":
                    if len(parts) != 2 or not parts[1].isdigit():
                        print("Usage: link <row number>")
                        continue
                    filtered = self.get_filtered_data()
                    index = int(parts[1]) - 1
                    if index < 0 or index >= len(filtered):
                        print("Row number out of range.")
                        continue
                    print(filtered.loc[index, "detail_link"])
                else:
                    print(f"Unknown command '{command}'. Type 'help' for options.")
            except ValueError as exc:
                print(f"Error: {exc}")
        print("Goodbye.")
