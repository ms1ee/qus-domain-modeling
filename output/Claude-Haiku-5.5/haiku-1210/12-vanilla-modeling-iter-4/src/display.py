"""Command-line tabular display and interactive query for processed store analytics."""

import pandas as pd

DISPLAY_COLUMNS = [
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

DISPLAY_HEADERS = {
    "biz_id": "Business Group",
    "trans_date": "Trans Date",
    "store_id": "Store ID",
    "brand_name": "Brand",
    "org_path": "Org Path",
    "private_domain_type": "Private Domain Type",
    "segment": "RFM Segment",
    "avg_monthly_amount": "Avg Monthly Amount",
    "value_tag": "Value Tag",
    "detail_link": "Data Detail Link",
}

HELP_TEXT = """Commands:
  segment <name>            filter by RFM segment type (e.g. High-Value Customer)
  date <YYYY-MM-DD> <YYYY-MM-DD>   filter by transaction date range
  stats                     show segment statistics
  reset                     clear all filters
  help                      show this help
  quit                      exit"""


class DataDisplay:
    """Presents processed analytics as tables and supports interactive filtering."""

    def __init__(self):
        self.processed_df = None
        self.segment_filter = None
        self.start_date = None
        self.end_date = None

    def load_processed_data(self, df):
        """Load the DataFrame produced by DataProcessor.process_all()."""
        if df is None:
            raise ValueError("df must not be None")
        data = df.copy()
        if "trans_date" in data.columns:
            data["trans_date"] = pd.to_datetime(data["trans_date"])
        self.processed_df = data
        self.segment_filter = None
        self.start_date = None
        self.end_date = None

    # -------------------------------------------------------------- filtering
    def filter_by_segment(self, segment_name, df=None):
        src = self._source(df)
        if src.empty or segment_name is None:
            return src
        mask = src["segment"].astype(str).str.lower() == str(segment_name).strip().lower()
        return src[mask]

    def filter_by_date_range(self, start, end, df=None):
        src = self._source(df)
        if src.empty:
            return src
        start_ts = pd.to_datetime(start)
        end_ts = pd.to_datetime(end)
        mask = (src["trans_date"] >= start_ts) & (src["trans_date"] <= end_ts)
        return src[mask]

    def _source(self, df=None):
        if df is not None:
            return df
        if self.processed_df is None:
            raise ValueError("No processed data loaded. Call load_processed_data first.")
        return self.processed_df

    def current_view(self):
        view = self._source()
        if self.segment_filter:
            view = self.filter_by_segment(self.segment_filter, view)
        if self.start_date and self.end_date:
            view = self.filter_by_date_range(self.start_date, self.end_date, view)
        return view

    # --------------------------------------------------------------- tables
    def build_table(self, df=None):
        src = self._source(df)
        if src.empty:
            return pd.DataFrame(columns=[DISPLAY_HEADERS[c] for c in DISPLAY_COLUMNS])
        table = src.copy()
        table = table.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort")
        table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d")
        table["avg_monthly_amount"] = pd.to_numeric(table["monetary"], errors="coerce").round(2)
        table = table[DISPLAY_COLUMNS].rename(columns=DISPLAY_HEADERS).reset_index(drop=True)
        return table

    def show(self, df=None):
        table = self.build_table(df)
        if table.empty:
            print("No rows match the current filters.")
            return
        pd.set_option("display.max_colwidth", None)
        pd.set_option("display.width", 250)
        print(table.to_string(index=False))
        print(f"\nRows: {len(table)}")

    def show_statistics(self, df=None):
        from data_processor import DataProcessor  # local import avoids a hard cycle
        src = self._source(df)
        stats = DataProcessor().segment_statistics(src)
        if stats.empty:
            print("No segment statistics available.")
            return
        out = stats.copy()
        out["store_count_proportion"] = (out["store_count_proportion"] * 100).round(2).astype(str) + "%"
        out["amount_contribution_proportion"] = (
            out["amount_contribution_proportion"] * 100
        ).round(2).astype(str) + "%"
        out["total_amount"] = out["total_amount"].round(2)
        print(out.to_string(index=False))

    # ---------------------------------------------------------- interaction
    def run_interactive(self, input_func=input, output_func=print):
        if self.processed_df is None:
            raise ValueError("No processed data loaded. Call load_processed_data first.")
        output_func(HELP_TEXT)
        self._print_view(output_func)

        while True:
            try:
                line = input_func("query> ").strip()
            except (EOFError, KeyboardInterrupt):
                output_func("")
                break
            if not line:
                continue
            parts = line.split()
            cmd = parts[0].lower()

            if cmd in ("quit", "exit", "q"):
                break
            elif cmd == "help":
                output_func(HELP_TEXT)
            elif cmd == "segment" and len(parts) >= 2:
                name = " ".join(parts[1:])
                names = set(self.processed_df["segment"].astype(str).str.lower())
                if name.lower() not in names:
                    output_func(f"Unknown segment '{name}'. Available: "
                                + ", ".join(sorted(self.processed_df['segment'].astype(str).unique())))
                    continue
                self.segment_filter = name
                self._print_view(output_func)
            elif cmd == "date" and len(parts) == 3:
                try:
                    start = pd.to_datetime(parts[1])
                    end = pd.to_datetime(parts[2])
                except (ValueError, TypeError):
                    output_func("Invalid date format. Use YYYY-MM-DD.")
                    continue
                if start > end:
                    output_func("Start date must not be after end date.")
                    continue
                self.start_date = start
                self.end_date = end
                self._print_view(output_func)
            elif cmd == "stats":
                self.show_statistics(self.current_view())
            elif cmd == "reset":
                self.segment_filter = None
                self.start_date = None
                self.end_date = None
                self._print_view(output_func)
            else:
                output_func("Unknown command. Type 'help' for the command list.")

    def _print_view(self, output_func):
        view = self.current_view()
        table = self.build_table(view)
        if table.empty:
            output_func("No rows match the current filters.")
            return
        pd.set_option("display.max_colwidth", None)
        pd.set_option("display.width", 250)
        output_func(table.to_string(index=False))
        output_func(f"\nRows: {len(table)}")
