"""Command-line display and interactive query for processed store analytics."""

import pandas as pd

REQUIRED_COLUMNS = [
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

HEADER_NAMES = {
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

HELP_TEXT = """Commands:
  all                         show all records
  segment <segment name>      filter by RFM segment type (e.g. High-Value Customer)
  dates <YYYY-MM-DD> <YYYY-MM-DD>  filter by transaction date range (inclusive)
  stats                       show segment statistics
  help                        show this help
  quit                        exit"""


class DataDisplay:
    """Presents processed analytics as tables and supports interactive queries."""

    def __init__(self):
        self._data = None
        self._segment_stats = None

    def load_processed_data(self, df):
        """Load processed data and print the organized table."""
        if df is None:
            raise ValueError("processed data is None")
        missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
        if missing:
            raise ValueError(f"processed data is missing columns: {missing}")

        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data = data.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort")
        self._data = data.reset_index(drop=True)
        self._print_table(self._data)

    def show_segment_statistics(self, stats_df):
        """Print segment statistics table."""
        self._segment_stats = stats_df
        print("\n=== RFM Segment Statistics ===")
        if stats_df is None or len(stats_df) == 0:
            print("No segment statistics available.")
            return
        show = stats_df.copy()
        show["store_ratio"] = (show["store_ratio"] * 100).round(2).astype(str) + "%"
        show["amount_ratio"] = (show["amount_ratio"] * 100).round(2).astype(str) + "%"
        show["amount_total"] = show["amount_total"].round(2)
        show = show.rename(
            columns={
                "segment": "Segment",
                "store_count": "Store Count",
                "store_ratio": "Store Proportion",
                "amount_total": "Total Amount",
                "amount_ratio": "Amount Contribution",
            }
        )
        print(show.to_string(index=False))

    def filter_by_segment(self, segment_name):
        if self._data is None:
            return pd.DataFrame()
        target = str(segment_name).strip().lower()
        mask = self._data["segment"].astype(str).str.strip().str.lower() == target
        return self._data[mask].reset_index(drop=True)

    def filter_by_date_range(self, start, end):
        if self._data is None:
            return pd.DataFrame()
        start_ts = pd.to_datetime(start)
        end_ts = pd.to_datetime(end) + pd.Timedelta(days=1)
        td = self._data["trans_date"]
        mask = (td >= start_ts) & (td < end_ts)
        return self._data[mask].reset_index(drop=True)

    def run_interactive(self):
        """Interactive query loop; each query prints the filtered table."""
        if self._data is None:
            print("No processed data loaded.")
            return
        print(HELP_TEXT)
        current = self._data
        while True:
            try:
                line = input("query> ").strip()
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
            elif cmd == "all":
                current = self._data
                self._print_table(current)
            elif cmd == "segment":
                if not arg:
                    print("Usage: segment <segment name>")
                    continue
                current = self.filter_by_segment(arg)
                self._print_table(current)
            elif cmd == "dates":
                parts = arg.split()
                if len(parts) != 2:
                    print("Usage: dates <YYYY-MM-DD> <YYYY-MM-DD>")
                    continue
                try:
                    current = self.filter_by_date_range(parts[0], parts[1])
                except (ValueError, TypeError):
                    print("Invalid date format. Use YYYY-MM-DD.")
                    continue
                self._print_table(current)
            elif cmd == "stats":
                self.show_segment_statistics(self._segment_stats)
            else:
                print(f"Unknown command: {cmd}")
                print(HELP_TEXT)

    def _print_table(self, df):
        if df is None or len(df) == 0:
            print("No matching records.")
            return
        cols = REQUIRED_COLUMNS
        show = df[cols].copy()
        show["trans_date"] = pd.to_datetime(show["trans_date"]).dt.strftime("%Y-%m-%d")
        show["monetary"] = pd.to_numeric(show["monetary"], errors="coerce").round(2)
        show = show.rename(columns=HEADER_NAMES)
        print()
        with pd.option_context("display.max_colwidth", None, "display.width", 250):
            print(show.to_string(index=False))
        print(f"\nRows: {len(show)}")
