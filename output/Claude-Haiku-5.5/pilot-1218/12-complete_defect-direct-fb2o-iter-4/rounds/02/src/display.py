"""Command-line display and interactive querying of processed store data."""

import pandas as pd


class DataDisplay:
    """Shows processed transaction data as a table and supports interactive filtering."""

    TABLE_COLUMNS = {
        "biz_id": "biz_id",
        "trans_date": "trans_date",
        "store_id": "store_id",
        "brand_name": "brand_name",
        "org_path": "org_path",
        "private_domain_type": "private_domain_type",
        "segment": "rfm_segment",
        "monetary": "avg_monthly_amount",
        "value_tag": "value_tag",
        "detail_link": "Data Detail Link",
    }

    MENU = """
---------------- High-Value Store Analytics ----------------
 1) Set segment filter (e.g. High-Value Customer)
 2) Set date range filter (YYYY-MM-DD to YYYY-MM-DD, blank = open)
 3) Clear all filters
 4) Show table
 5) Show segment statistics
 6) Exit
------------------------------------------------------------"""

    def __init__(self):
        self.data = None
        self.segment_filter = None
        self.start_date = None
        self.end_date = None
        self.stats_df = None

    def load_processed_data(self, df):
        self.data = df.copy() if df is not None else None
        self.segment_filter = None
        self.start_date = None
        self.end_date = None

    def set_statistics(self, stats_df):
        self.stats_df = stats_df

    # ------------------------------------------------------------------
    # Filtering
    # ------------------------------------------------------------------
    def filter_by_segment(self, df, segment):
        if segment is None or str(segment).strip() == "":
            return df
        target = str(segment).strip().lower()
        return df[df["segment"].astype(str).str.lower() == target]

    def filter_by_date_range(self, df, start=None, end=None):
        dates = pd.to_datetime(df["trans_date"], errors="coerce")
        mask = pd.Series(True, index=df.index)
        if start:
            mask &= dates >= pd.to_datetime(start)
        if end:
            mask &= dates <= pd.to_datetime(end)
        return df[mask]

    def get_filtered_data(self):
        if self.data is None:
            return pd.DataFrame()
        df = self.data
        df = self.filter_by_segment(df, self.segment_filter)
        df = self.filter_by_date_range(df, self.start_date, self.end_date)
        return df

    # ------------------------------------------------------------------
    # Rendering
    # ------------------------------------------------------------------
    def build_table(self, df):
        if df is None or df.empty:
            return pd.DataFrame(columns=list(self.TABLE_COLUMNS.values()))
        table = df.sort_values(["biz_id", "trans_date"], kind="mergesort").copy()
        table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d")
        table = table[list(self.TABLE_COLUMNS.keys())].rename(columns=self.TABLE_COLUMNS)
        table["avg_monthly_amount"] = table["avg_monthly_amount"].astype(float).round(2)
        return table.reset_index(drop=True)

    def print_table(self, df=None):
        if df is None:
            df = self.get_filtered_data()
        table = self.build_table(df)
        if table.empty:
            print("No records match the current filters.")
            return
        with pd.option_context("display.max_rows", None,
                               "display.max_columns", None,
                               "display.width", 400,
                               "display.max_colwidth", None):
            print(table.to_string(index=False))
        print(f"\nTotal rows: {len(table)}")

    def print_statistics(self):
        if self.stats_df is None or self.stats_df.empty:
            print("No segment statistics available.")
            return
        with pd.option_context("display.max_columns", None, "display.width", 200):
            print(self.stats_df.to_string(index=False))

    # ------------------------------------------------------------------
    # Interaction
    # ------------------------------------------------------------------
    def _print_status(self):
        seg = self.segment_filter if self.segment_filter else "ALL"
        start = self.start_date if self.start_date else "open"
        end = self.end_date if self.end_date else "open"
        print(f"Current filters -> segment: {seg} | date range: {start} to {end}")

    def interactive(self):
        if self.data is None:
            print("No processed data loaded.")
            return
        print(self.MENU)
        while True:
            self._print_status()
            try:
                choice = input("Select option: ").strip()
            except EOFError:
                print()
                break

            if choice == "1":
                segments = sorted(self.data["segment"].dropna().unique())
                print("Available segments: " + "; ".join(segments))
                try:
                    value = input("Segment name (blank = all): ").strip()
                except EOFError:
                    break
                self.segment_filter = value or None
                self.print_table()
            elif choice == "2":
                try:
                    raw = input("Date range 'start end' (YYYY-MM-DD, blank = open): ").strip()
                except EOFError:
                    break
                parts = raw.split()
                try:
                    start = parts[0] if len(parts) > 0 else None
                    end = parts[1] if len(parts) > 1 else None
                    if start:
                        pd.to_datetime(start)
                    if end:
                        pd.to_datetime(end)
                except (ValueError, TypeError):
                    print("Invalid date format. Use YYYY-MM-DD.")
                    continue
                self.start_date, self.end_date = start, end
                self.print_table()
            elif choice == "3":
                self.segment_filter = None
                self.start_date = None
                self.end_date = None
                print("Filters cleared.")
                self.print_table()
            elif choice == "4":
                self.print_table()
            elif choice == "5":
                self.print_statistics()
            elif choice == "6":
                break
            else:
                print("Unknown option, please choose 1-6.")
