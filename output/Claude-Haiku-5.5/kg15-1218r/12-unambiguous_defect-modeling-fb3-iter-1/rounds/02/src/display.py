"""Command-line tabular display and interactive query of processed store analytics."""

import pandas as pd

HELP_TEXT = """
Commands:
  segment <name>        Filter by RFM segment type (e.g. segment High-Value Customer)
  dates <start> <end>   Filter by transaction date range, YYYY-MM-DD (inclusive)
  segments              Show segment statistics (store count and amount proportions)
  all                   Reset filters and show all rows
  help                  Show this help
  quit                  Exit
"""


class DataDisplay:
    """Displays processed data in tabular form and supports interactive filtering."""

    TABLE_COLUMNS = [
        "biz_id", "trans_date", "store_id", "brand_name", "org_path",
        "private_domain_type", "segment", "monetary", "value_tag", "detail_link",
    ]

    def __init__(self):
        self._data = pd.DataFrame()
        self._view = pd.DataFrame()

    def load_processed_data(self, df):
        """Store processed data and print it as a table."""
        data = pd.DataFrame() if df is None else df.copy()
        if "trans_date" in data.columns:
            data["trans_date"] = pd.to_datetime(data["trans_date"])
        sort_cols = [c for c in ["biz_id", "trans_date"] if c in data.columns]
        if sort_cols and not data.empty:
            data = data.sort_values(sort_cols, kind="mergesort").reset_index(drop=True)
        self._data = data
        self._view = data
        self.show_table(self._view)

    def show_table(self, df=None):
        """Print a DataFrame in the standard display layout."""
        if df is None:
            df = self._view
        if df is None or df.empty:
            print("No records to display.")
            return
        table = df.copy()
        if "trans_date" in table.columns:
            table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d")
        table = table.rename(columns={"monetary": "avg_monthly_amount"})
        columns = [c for c in self.TABLE_COLUMNS if c in table.columns]
        columns = [("avg_monthly_amount" if c == "monetary" else c) for c in columns]
        table = table[columns]
        print(table.to_string(index=False))
        print(f"\nRows: {len(table)}")

    def filter_by_segment(self, segment_name):
        """Return rows whose segment matches the name (case-insensitive)."""
        if self._data.empty or "segment" not in self._data.columns:
            return self._data.iloc[0:0]
        target = str(segment_name).strip().lower()
        mask = self._data["segment"].astype(str).str.strip().str.lower() == target
        return self._data[mask]

    def filter_by_date_range(self, start, end):
        """Return rows with trans_date in [start, end] (inclusive)."""
        if self._data.empty:
            return self._data
        start_ts = pd.Timestamp(start)
        end_ts = pd.Timestamp(end)
        dates = pd.to_datetime(self._data["trans_date"])
        return self._data[(dates >= start_ts) & (dates <= end_ts)]

    def segment_statistics(self, df=None):
        """Store count proportion and transaction amount contribution per segment."""
        data = self._data if df is None else df
        columns = ["segment", "store_count", "store_ratio", "amount_total", "amount_ratio"]
        if data is None or data.empty or "segment" not in data.columns:
            return pd.DataFrame(columns=columns)

        total_stores = data["store_id"].nunique()
        total_amount = float(data["amount"].sum())
        grouped = data.groupby("segment").agg(
            store_count=("store_id", "nunique"),
            amount_total=("amount", "sum"),
        ).reset_index()
        grouped["store_ratio"] = grouped["store_count"] / max(total_stores, 1)
        grouped["amount_ratio"] = grouped["amount_total"] / total_amount if total_amount else 0.0
        grouped["store_ratio"] = grouped["store_ratio"].round(4)
        grouped["amount_ratio"] = pd.Series(grouped["amount_ratio"]).round(4)
        return grouped[columns]

    def interactive_query(self, input_func=input):
        """Interactive loop for filtering results by segment or date range."""
        print(HELP_TEXT)
        while True:
            try:
                raw = input_func("query> ")
            except (EOFError, KeyboardInterrupt):
                print()
                break
            command = str(raw).strip()
            if not command:
                continue
            parts = command.split(maxsplit=1)
            op = parts[0].lower()
            arg = parts[1].strip() if len(parts) > 1 else ""

            if op in ("quit", "exit", "q"):
                break
            elif op == "help":
                print(HELP_TEXT)
            elif op == "all":
                self._view = self._data
                self.show_table(self._view)
            elif op == "segments":
                stats = self.segment_statistics()
                if stats.empty:
                    print("No records to display.")
                else:
                    print(stats.to_string(index=False))
            elif op == "segment":
                if not arg:
                    print("Usage: segment <name>")
                    continue
                self._view = self.filter_by_segment(arg)
                self.show_table(self._view)
            elif op == "dates":
                args = arg.split()
                if len(args) != 2:
                    print("Usage: dates <start YYYY-MM-DD> <end YYYY-MM-DD>")
                    continue
                try:
                    self._view = self.filter_by_date_range(args[0], args[1])
                except (ValueError, TypeError):
                    print("Invalid date format. Use YYYY-MM-DD.")
                    continue
                self.show_table(self._view)
            else:
                print(f"Unknown command: {op}. Type 'help' for available commands.")
