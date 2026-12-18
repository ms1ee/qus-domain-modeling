"""Command-line display and interactive querying of processed store analytics."""
import pandas as pd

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


class DataDisplay:
    """Displays processed data as a table and supports interactive filtering."""

    def __init__(self):
        self.data = None
        self.filtered = None
        self._segment = None
        self._start = None
        self._end = None

    def load_processed_data(self, df):
        self.data = df.copy() if df is not None else pd.DataFrame()
        self._segment = None
        self._start = None
        self._end = None
        self._apply_filters()

    # ----------------------------------------------------------- filtering
    def _apply_filters(self):
        if self.data is None or self.data.empty:
            self.filtered = pd.DataFrame() if self.data is None else self.data.copy()
            return
        result = self.data
        if self._segment is not None:
            result = result[result["segment"].astype(str).str.lower() == self._segment.lower()]
        dates = pd.to_datetime(result["trans_date"])
        if self._start is not None:
            result = result[dates >= self._start]
            dates = pd.to_datetime(result["trans_date"])
        if self._end is not None:
            result = result[dates <= self._end]
        self.filtered = result.copy()

    def filter_by_segment(self, segment):
        """Filter by segment type (None or empty clears the filter)."""
        self._segment = segment if segment else None
        self._apply_filters()
        return self.filtered

    def filter_by_date_range(self, start=None, end=None):
        """Filter by inclusive transaction date range (YYYY-MM-DD strings or None)."""
        self._start = pd.to_datetime(start) if start else None
        self._end = pd.to_datetime(end) if end else None
        self._apply_filters()
        return self.filtered

    def reset_filters(self):
        self._segment = None
        self._start = None
        self._end = None
        self._apply_filters()
        return self.filtered

    # ----------------------------------------------------------- building
    def build_table(self, df=None):
        source = self.filtered if df is None else df
        if source is None or source.empty:
            return pd.DataFrame(columns=list(COLUMN_LABELS.values()))
        table = source.sort_values(["biz_id", "trans_date"]).copy()
        table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d")
        table = table[list(COLUMN_LABELS.keys())].rename(columns=COLUMN_LABELS)
        return table.reset_index(drop=True)

    def segment_statistics(self):
        """Store count proportion and transaction amount contribution per segment."""
        if self.data is None or self.data.empty:
            return pd.DataFrame(columns=["segment", "store_count", "store_ratio", "amount_total", "amount_ratio"])
        total_stores = self.data["store_id"].nunique()
        total_amount = float(self.data["amount"].sum())
        stats = self.data.groupby("segment").agg(
            store_count=("store_id", "nunique"),
            amount_total=("amount", "sum"),
        ).reset_index()
        stats["store_ratio"] = stats["store_count"] / total_stores if total_stores else 0.0
        stats["amount_ratio"] = stats["amount_total"] / total_amount if total_amount else 0.0
        return stats[["segment", "store_count", "store_ratio", "amount_total", "amount_ratio"]]

    # ----------------------------------------------------------- output
    def show_table(self):
        pd.set_option("display.max_columns", None)
        pd.set_option("display.width", 300)
        pd.set_option("display.max_colwidth", None)
        table = self.build_table()
        print(f"\nRecords shown: {len(table)}")
        if table.empty:
            print("No records match the current filters.")
        else:
            print(table.to_string(index=False))
        print()

    def show_segment_statistics(self):
        stats = self.segment_statistics()
        pd.set_option("display.width", 300)
        print("\nSegment statistics:")
        if stats.empty:
            print("No data.")
        else:
            print(stats.to_string(index=False, float_format=lambda v: f"{v:.2%}" if v <= 1 else f"{v:,.2f}"))
        print()

    def _print_filter_state(self):
        seg = self._segment if self._segment else "All"
        start = self._start.strftime("%Y-%m-%d") if self._start is not None else "Open"
        end = self._end.strftime("%Y-%m-%d") if self._end is not None else "Open"
        print(f"Current filters -> segment: {seg} | date range: {start} to {end}")

    # ----------------------------------------------------------- interaction
    def run_interactive(self):
        menu = (
            "\nCommands:\n"
            "  1. Show table\n"
            "  2. Filter by segment type\n"
            "  3. Filter by date range (YYYY-MM-DD)\n"
            "  4. Show segment statistics\n"
            "  5. Reset filters\n"
            "  q. Quit\n"
        )
        segments = []
        if self.data is not None and not self.data.empty:
            segments = sorted(self.data["segment"].dropna().astype(str).unique().tolist())
        try:
            self.show_table()
            while True:
                print(menu)
                choice = input("Select an option: ").strip().lower()
                if choice in ("q", "quit", "exit"):
                    break
                elif choice == "1":
                    self._print_filter_state()
                    self.show_table()
                elif choice == "2":
                    print("Available segment types:")
                    for idx, name in enumerate(segments, start=1):
                        print(f"  {idx}. {name}")
                    raw = input("Enter segment name or number (blank = all): ").strip()
                    if raw.isdigit() and 1 <= int(raw) <= len(segments):
                        raw = segments[int(raw) - 1]
                    if raw and raw.lower() not in [s.lower() for s in segments]:
                        print("Unknown segment type.")
                        continue
                    self.filter_by_segment(raw)
                    self._print_filter_state()
                    self.show_table()
                elif choice == "3":
                    start = input("Start date (YYYY-MM-DD, blank = open): ").strip()
                    end = input("End date (YYYY-MM-DD, blank = open): ").strip()
                    try:
                        if start:
                            pd.to_datetime(start, format="%Y-%m-%d")
                        if end:
                            pd.to_datetime(end, format="%Y-%m-%d")
                    except ValueError:
                        print("Invalid date format. Use YYYY-MM-DD.")
                        continue
                    self.filter_by_date_range(start or None, end or None)
                    self._print_filter_state()
                    self.show_table()
                elif choice == "4":
                    self.show_segment_statistics()
                elif choice == "5":
                    self.reset_filters()
                    self.show_table()
                else:
                    print("Unknown command.")
        except (EOFError, KeyboardInterrupt):
            print("\nExiting.")
