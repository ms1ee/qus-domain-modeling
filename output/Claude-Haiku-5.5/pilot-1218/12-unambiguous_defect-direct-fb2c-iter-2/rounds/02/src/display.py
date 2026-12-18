"""Command-line tabular display and interactive query for processed store data."""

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

HELP_TEXT = """Commands:
  show                          Show the table with current filters
  segments                      List available RFM segment types
  segment <name>                Filter by segment type (e.g. segment High-Value Customer)
  dates <YYYY-MM-DD> <YYYY-MM-DD>  Filter by transaction date range
  stats                         Show segment statistics (store and amount proportions)
  reset                         Clear all filters
  help                          Show this help
  quit                          Exit"""


class DataDisplay:
    """Renders processed transactions and supports interactive filtering."""

    def __init__(self):
        self._df = pd.DataFrame()
        self._segment = None
        self._start = None
        self._end = None

    def load_processed_data(self, df):
        data = df.copy() if df is not None else pd.DataFrame()
        if not data.empty and "trans_date" in data.columns:
            data["trans_date"] = pd.to_datetime(data["trans_date"])
        self._df = data
        self.reset_filters()

    def reset_filters(self):
        self._segment = None
        self._start = None
        self._end = None

    def _apply_filters(self):
        df = self._df
        if df.empty:
            return df
        mask = pd.Series(True, index=df.index)
        if self._segment:
            mask &= df["segment"].astype(str).str.lower() == self._segment.lower()
        if self._start is not None:
            mask &= df["trans_date"] >= self._start
        if self._end is not None:
            mask &= df["trans_date"] <= self._end
        result = df[mask]
        return result.sort_values(["biz_id", "trans_date", "store_id"]).reset_index(drop=True)

    def filter_by_segment(self, segment):
        """Set segment filter (None or empty clears it) and return filtered rows."""
        text = (segment or "").strip()
        self._segment = text if text else None
        return self._apply_filters()

    def filter_by_date_range(self, start, end):
        """Set transaction date range filter and return filtered rows."""
        start_ts = pd.to_datetime(start) if start else None
        end_ts = pd.to_datetime(end) if end else None
        if start_ts is not None and end_ts is not None and start_ts > end_ts:
            raise ValueError("Start date must not be later than end date.")
        self._start = start_ts
        self._end = end_ts
        return self._apply_filters()

    def get_filtered_data(self):
        return self._apply_filters()

    def format_table(self, df):
        if df is None or df.empty:
            return "No records match the current filters."
        view = pd.DataFrame(
            {
                "biz_id": df["biz_id"],
                "trans_date": pd.to_datetime(df["trans_date"]).dt.strftime("%Y-%m-%d"),
                "store_id": df["store_id"],
                "brand_name": df["brand_name"],
                "org_path": df["org_path"],
                "private_domain_type": df["private_domain_type"],
                "rfm_segment": df["segment"],
                "avg_monthly_amount": df["monetary"].round(2),
                "value_tag": df["value_tag"],
                "Data Detail Link": df["detail_link"],
            }
        )
        return view.to_string(index=False)

    def show_table(self):
        df = self._apply_filters()
        print(self.format_table(df))
        print(f"\nRows: {len(df)} | Stores: {df['store_id'].nunique() if not df.empty else 0}")
        return df

    def segment_statistics(self):
        """Store count proportion and transaction amount contribution per segment."""
        df = self._df
        columns = ["segment", "store_count", "store_ratio", "amount_total", "amount_ratio"]
        if df.empty:
            return pd.DataFrame(columns=columns)
        total_stores = df["store_id"].nunique()
        total_amount = float(df["amount"].sum())
        grouped = df.groupby("segment").agg(
            store_count=("store_id", "nunique"),
            amount_total=("amount", "sum"),
        )
        grouped["store_ratio"] = grouped["store_count"] / total_stores if total_stores else 0.0
        grouped["amount_ratio"] = (
            grouped["amount_total"] / total_amount if total_amount else 0.0
        )
        grouped = grouped.sort_values("store_count", ascending=False).reset_index()
        grouped["store_ratio"] = grouped["store_ratio"].round(4)
        grouped["amount_ratio"] = grouped["amount_ratio"].round(4)
        grouped["amount_total"] = grouped["amount_total"].round(2)
        return grouped[columns]

    def _print_segments(self):
        if self._df.empty:
            print("No data loaded.")
            return
        for name in sorted(self._df["segment"].dropna().unique()):
            print(f"  - {name}")

    def run_interactive(self):
        print(HELP_TEXT)
        self.show_table()
        while True:
            try:
                line = input("\nquery> ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line:
                continue
            parts = line.split()
            cmd = parts[0].lower()
            try:
                if cmd in ("quit", "exit", "q"):
                    break
                elif cmd == "help":
                    print(HELP_TEXT)
                elif cmd == "show":
                    self.show_table()
                elif cmd == "segments":
                    self._print_segments()
                elif cmd == "segment":
                    name = line[len(parts[0]):].strip()
                    self.filter_by_segment(name)
                    self.show_table()
                elif cmd == "dates":
                    if len(parts) != 3:
                        print("Usage: dates <YYYY-MM-DD> <YYYY-MM-DD>")
                        continue
                    self.filter_by_date_range(parts[1], parts[2])
                    self.show_table()
                elif cmd == "reset":
                    self.reset_filters()
                    self.show_table()
                elif cmd == "stats":
                    stats = self.segment_statistics()
                    print(stats.to_string(index=False) if not stats.empty else "No data loaded.")
                else:
                    print(f"Unknown command: {cmd}. Type 'help' for the command list.")
            except ValueError as exc:
                print(f"Invalid input: {exc}")
        print("Bye.")
