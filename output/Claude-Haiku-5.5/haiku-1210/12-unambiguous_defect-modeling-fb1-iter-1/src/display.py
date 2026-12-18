"""
Command-line display and interactive query for processed store analytics data.
"""

import pandas as pd

try:
    from src.data_processor import DataProcessor
except ImportError:
    from data_processor import DataProcessor


class DataDisplay:
    """Presents processed results in tabular form and supports interactive filtering."""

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

    HELP_TEXT = (
        "Commands:\n"
        "  all                          show all rows\n"
        "  segments                     list available RFM segment types\n"
        "  segment <name>               filter by segment type (e.g. High-Value Customer)\n"
        "  dates <YYYY-MM-DD> <YYYY-MM-DD>  filter by transaction date range\n"
        "  stats                        show segment statistics\n"
        "  help                         show this help\n"
        "  quit                         exit"
    )

    def __init__(self):
        self._df = pd.DataFrame()

    def load_processed_data(self, df):
        """Load the DataFrame produced by DataProcessor.process_all()."""
        self._df = df.copy() if df is not None else pd.DataFrame()

    def _to_table(self, df=None):
        source = self._df if df is None else df
        if source is None or source.empty:
            return pd.DataFrame(columns=self.TABLE_COLUMNS)

        table = source.copy()
        table["trans_date"] = pd.to_datetime(table["trans_date"])
        table = table.sort_values(["biz_id", "trans_date"])
        table["trans_date"] = table["trans_date"].dt.strftime("%Y-%m-%d")
        table = table.rename(columns={"monetary": "avg_monthly_amount"})
        table["avg_monthly_amount"] = table["avg_monthly_amount"].astype(float).round(2)
        return table[self.TABLE_COLUMNS].reset_index(drop=True)

    def format_table(self, df=None) -> str:
        """Return the tabular text representation of the (optionally filtered) data."""
        return self._to_table(df).to_string(index=False)

    def show(self, df=None):
        """Print the (optionally filtered) data as a table."""
        table = self._to_table(df)
        print(f"Rows: {len(table)}")
        print(table.to_string(index=False))

    def filter_by_segment(self, segment, df=None) -> pd.DataFrame:
        source = self._df if df is None else df
        if source is None or source.empty:
            return pd.DataFrame()
        mask = source["segment"].astype(str).str.strip().str.lower() == segment.strip().lower()
        return source[mask]

    def filter_by_date_range(self, start, end, df=None) -> pd.DataFrame:
        source = self._df if df is None else df
        if source is None or source.empty:
            return pd.DataFrame()
        start_ts = pd.to_datetime(start)
        end_ts = pd.to_datetime(end)
        dates = pd.to_datetime(source["trans_date"])
        mask = (dates >= start_ts) & (dates <= end_ts)
        return source[mask]

    def show_segment_statistics(self, df=None):
        source = self._df if df is None else df
        stats = DataProcessor().segment_statistics(source)
        if stats.empty:
            print("No segment statistics available.")
            return
        display = stats.copy()
        display["store_ratio"] = (display["store_ratio"] * 100).round(2).astype(str) + "%"
        display["amount_ratio"] = (display["amount_ratio"] * 100).round(2).astype(str) + "%"
        display["transaction_amount"] = display["transaction_amount"].round(2)
        print(display.to_string(index=False))

    def interactive_query(self, input_func=input):
        """Run an interactive loop; each query re-filters and prints results."""
        print(self.HELP_TEXT)
        self.show()
        while True:
            try:
                raw = input_func("query> ")
            except (EOFError, KeyboardInterrupt):
                print()
                break
            command = raw.strip()
            if not command:
                continue

            parts = command.split(maxsplit=1)
            keyword = parts[0].lower()
            argument = parts[1].strip() if len(parts) > 1 else ""

            if keyword in ("quit", "exit"):
                break
            elif keyword == "help":
                print(self.HELP_TEXT)
            elif keyword == "all":
                self.show()
            elif keyword == "segments":
                if self._df.empty:
                    print("No data loaded.")
                else:
                    for name in sorted(self._df["segment"].dropna().unique()):
                        print(f"  - {name}")
            elif keyword == "segment":
                if not argument:
                    print("Usage: segment <name>")
                    continue
                filtered = self.filter_by_segment(argument)
                if filtered.empty:
                    print(f"No rows for segment '{argument}'.")
                else:
                    self.show(filtered)
            elif keyword == "dates":
                dates = argument.split()
                if len(dates) != 2:
                    print("Usage: dates <YYYY-MM-DD> <YYYY-MM-DD>")
                    continue
                try:
                    filtered = self.filter_by_date_range(dates[0], dates[1])
                except (ValueError, TypeError):
                    print("Invalid date format. Use YYYY-MM-DD.")
                    continue
                if filtered.empty:
                    print("No rows in the given date range.")
                else:
                    self.show(filtered)
            elif keyword == "stats":
                self.show_segment_statistics()
            else:
                print(f"Unknown command: {keyword}. Type 'help' for commands.")
