"""Command-line display and interactive query of processed store analytics."""
import pandas as pd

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

# Header labels used only when printing; the underlying data keeps original names.
PRINT_HEADERS = {"monetary": "avg_monthly_amount"}

HELP_TEXT = """Commands:
  show                          Show the current table
  segments                      Show segment statistics (store and amount proportions)
  segment <name>                Filter by segment type (case-insensitive, partial match ok)
  dates <YYYY-MM-DD> <YYYY-MM-DD>  Filter transactions by date range (inclusive)
  reset                         Clear all filters
  help                          Show this help
  quit                          Exit"""


class DataDisplay:
    """Presents processed analytics as a table and supports interactive filtering."""

    def __init__(self):
        self.data = None
        self.current_view = None

    def load_processed_data(self, df):
        """Load processed data, display the table and start the interactive query loop."""
        if df is None or not isinstance(df, pd.DataFrame):
            raise ValueError("A processed pandas DataFrame is required.")
        self.data = self.prepare_table(df)
        self.current_view = self.data
        self.show_table(self.current_view)
        self.run_interactive()

    def prepare_table(self, df):
        """Copy the processed data, sorted by business group and transaction date.

        Values and columns are preserved exactly as produced by the processor.
        """
        table = df.copy()
        if "trans_date" in table.columns:
            table["trans_date"] = pd.to_datetime(table["trans_date"])
        sort_cols = [c for c in ["biz_id", "trans_date"] if c in table.columns]
        if sort_cols:
            table = table.sort_values(sort_cols, kind="mergesort")
        return table.reset_index(drop=True)

    def format_table(self, df):
        """Render the table for printing (display-only formatting)."""
        if df is None or df.empty:
            return "(no matching records)"
        view = df.copy()
        if "trans_date" in view.columns:
            view["trans_date"] = pd.to_datetime(view["trans_date"]).dt.strftime("%Y-%m-%d")
        if "monetary" in view.columns:
            view["monetary"] = pd.to_numeric(view["monetary"], errors="coerce").round(2)
        cols = [c for c in DISPLAY_COLUMNS if c in view.columns]
        view = view[cols].rename(columns=PRINT_HEADERS)
        return view.to_string(index=False)

    def show_table(self, df):
        print(self.format_table(df))
        print(f"Rows: {0 if df is None else len(df)}")

    def filter_by_segment(self, df, segment):
        if df is None:
            return pd.DataFrame()
        if df.empty or "segment" not in df.columns:
            return df.iloc[0:0]
        seg = str(segment).strip().lower()
        seg_lower = df["segment"].astype(str).str.lower()
        exact = df[seg_lower == seg]
        if not exact.empty:
            return exact
        return df[seg_lower.str.contains(seg, regex=False)]

    def filter_by_date_range(self, df, start, end):
        if df is None or df.empty:
            return df
        start_ts = pd.to_datetime(start)
        end_ts = pd.to_datetime(end)
        dates = pd.to_datetime(df["trans_date"])
        return df[(dates >= start_ts) & (dates <= end_ts)]

    def segment_statistics(self, df):
        """Store count and transaction amount contribution proportions per segment."""
        columns = ["segment", "store_count", "store_ratio", "amount", "amount_ratio"]
        if df is None or df.empty or "segment" not in df.columns:
            return pd.DataFrame(columns=columns)
        total_stores = df["store_id"].nunique()
        total_amount = pd.to_numeric(df["amount"], errors="coerce").sum()
        stats = (
            df.groupby("segment")
            .agg(store_count=("store_id", "nunique"), amount=("amount", "sum"))
            .reset_index()
        )
        stats["store_ratio"] = stats["store_count"] / total_stores if total_stores else 0.0
        stats["amount_ratio"] = stats["amount"] / total_amount if total_amount else 0.0
        stats["store_ratio"] = stats["store_ratio"].round(4)
        stats["amount_ratio"] = stats["amount_ratio"].round(4)
        return stats[columns].sort_values("store_count", ascending=False).reset_index(drop=True)

    def run_interactive(self):
        print(HELP_TEXT)
        while True:
            try:
                line = input("query> ")
            except (EOFError, KeyboardInterrupt, OSError, RuntimeError):
                # No usable interactive stdin (piped, closed, or captured): end the session.
                print()
                break
            should_exit = self._handle_command(line)
            if should_exit:
                break

    def _handle_command(self, line):
        """Handle one interactive command. Returns True when the session should end."""
        parts = line.strip().split()
        if not parts:
            return False
        cmd = parts[0].lower()
        args = parts[1:]

        if cmd in ("quit", "exit", "q"):
            return True
        if cmd == "help":
            print(HELP_TEXT)
        elif cmd == "show":
            self.show_table(self.current_view)
        elif cmd == "segments":
            print(self.segment_statistics(self.current_view).to_string(index=False))
        elif cmd == "segment":
            if not args:
                print("Usage: segment <name>")
            else:
                name = " ".join(args)
                filtered = self.filter_by_segment(self.current_view, name)
                if filtered.empty:
                    print(f"No records for segment matching '{name}'.")
                self.current_view = filtered
                self.show_table(self.current_view)
        elif cmd == "dates":
            if len(args) != 2:
                print("Usage: dates <YYYY-MM-DD> <YYYY-MM-DD>")
            else:
                try:
                    filtered = self.filter_by_date_range(self.current_view, args[0], args[1])
                except (ValueError, TypeError) as exc:
                    print(f"Invalid date: {exc}")
                    return False
                self.current_view = filtered
                self.show_table(self.current_view)
        elif cmd == "reset":
            self.current_view = self.data
            self.show_table(self.current_view)
        else:
            print(f"Unknown command: {cmd}. Type 'help' for options.")
        return False
