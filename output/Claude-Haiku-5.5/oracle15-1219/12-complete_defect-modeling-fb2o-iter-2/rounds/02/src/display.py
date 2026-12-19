"""Command-line tabular display and interactive query of processed store analytics."""

import pandas as pd


class DataDisplay:
    """Displays processed results and supports interactive filtering."""

    COLUMN_ORDER = [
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
    COLUMN_LABELS = {
        "biz_id": "Business Group",
        "trans_date": "Transaction Date",
        "store_id": "Store ID",
        "brand_name": "Brand",
        "org_path": "Org Structure",
        "private_domain_type": "Private Domain Type",
        "segment": "RFM Segment",
        "monetary": "Avg Monthly Amount",
        "value_tag": "Value Tag",
        "detail_link": "Data Detail Link",
    }

    def __init__(self):
        self.data = None
        self.segment_filter = None
        self.date_start = None
        self.date_end = None

    def load_processed_data(self, df):
        """Load processed data and display it as a table."""
        self.data = df.copy() if df is not None else pd.DataFrame(columns=self.COLUMN_ORDER)
        self.reset_filters()
        self.show_table(self.get_filtered_data())

    def get_filtered_data(self):
        """Return the data after applying the current segment and date filters."""
        if self.data is None:
            return pd.DataFrame(columns=self.COLUMN_ORDER)
        result = self.data
        if self.segment_filter:
            mask = result["segment"].astype(str).str.lower() == self.segment_filter.lower()
            result = result[mask]
        if self.date_start is not None and self.date_end is not None:
            dates = pd.to_datetime(result["trans_date"])
            result = result[(dates >= self.date_start) & (dates <= self.date_end)]
        return result

    def filter_by_segment(self, segment_name):
        """Set (or clear with None/empty) the segment filter and return the filtered data."""
        self.segment_filter = segment_name if segment_name else None
        return self.get_filtered_data()

    def filter_by_date_range(self, start, end):
        """Set the transaction date range filter (inclusive) and return the filtered data."""
        start_ts = pd.to_datetime(start)
        end_ts = pd.to_datetime(end)
        if start_ts > end_ts:
            raise ValueError("start date must not be later than end date")
        self.date_start = start_ts
        self.date_end = end_ts
        return self.get_filtered_data()

    def reset_filters(self):
        """Clear all filters."""
        self.segment_filter = None
        self.date_start = None
        self.date_end = None
        return self.get_filtered_data()

    def show_table(self, df):
        """Print the table with rows ordered by business group and transaction date."""
        if df is None or df.empty:
            print("No records match the current filters.")
            return

        cols = [c for c in self.COLUMN_ORDER if c in df.columns]
        view = df[cols].copy()
        view = view.sort_values(["biz_id", "trans_date"]).reset_index(drop=True)
        view["trans_date"] = pd.to_datetime(view["trans_date"]).dt.strftime("%Y-%m-%d")
        if "monetary" in view.columns:
            view["monetary"] = pd.to_numeric(view["monetary"], errors="coerce").round(2)
        view = view.rename(columns=self.COLUMN_LABELS)
        print(view.to_string(index=False))
        print(f"Total rows: {len(view)}")

    def list_segments(self):
        """Return the sorted list of segment names present in the data."""
        if self.data is None or self.data.empty or "segment" not in self.data.columns:
            return []
        return sorted(self.data["segment"].dropna().unique().tolist())

    def _print_help(self):
        print("Commands:")
        print("  segments                      list available segment types")
        print("  segment <name>                filter by segment type (e.g. segment High-Value Customer)")
        print("  dates <YYYY-MM-DD> <YYYY-MM-DD>  filter by transaction date range")
        print("  show                          show the current filtered table")
        print("  reset                         clear all filters")
        print("  help                          show this help")
        print("  quit                          exit")

    def run_interactive(self, input_func=input):
        """Run the interactive query loop."""
        self._print_help()
        while True:
            try:
                raw = input_func("query> ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not raw:
                continue

            parts = raw.split(maxsplit=1)
            cmd = parts[0].lower()
            arg = parts[1].strip() if len(parts) > 1 else ""

            if cmd in ("quit", "exit", "q"):
                break
            elif cmd == "help":
                self._print_help()
            elif cmd == "segments":
                segments = self.list_segments()
                if segments:
                    for name in segments:
                        print(f"  - {name}")
                else:
                    print("No segments available.")
            elif cmd == "segment":
                if not arg:
                    print("Usage: segment <name>")
                    continue
                self.filter_by_segment(arg)
                self.show_table(self.get_filtered_data())
            elif cmd == "dates":
                date_parts = arg.split()
                if len(date_parts) != 2:
                    print("Usage: dates <YYYY-MM-DD> <YYYY-MM-DD>")
                    continue
                try:
                    self.filter_by_date_range(date_parts[0], date_parts[1])
                except (ValueError, TypeError) as exc:
                    print(f"Invalid date range: {exc}")
                    continue
                self.show_table(self.get_filtered_data())
            elif cmd == "show":
                self.show_table(self.get_filtered_data())
            elif cmd in ("reset", "all"):
                self.reset_filters()
                self.show_table(self.get_filtered_data())
            else:
                print(f"Unknown command: {cmd}. Type 'help' for the list of commands.")
