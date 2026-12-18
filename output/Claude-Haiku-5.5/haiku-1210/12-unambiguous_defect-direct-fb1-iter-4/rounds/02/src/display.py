"""Command-line display and interactive query of processed store analytics."""

import pandas as pd

REQUIRED_DISPLAY_COLUMNS = [
    "biz_id", "trans_date", "store_id", "brand_name", "org_path",
    "private_domain_type", "segment", "monetary", "value_tag",
    "detail_link", "amount",
]

HELP_TEXT = """Commands:
  show                          show the current filtered table
  segment <name>                filter by RFM segment type (or 'segment all' to clear)
  dates <YYYY-MM-DD> <YYYY-MM-DD>  filter transactions by date range (inclusive)
  stats                         show segment store-count and amount-contribution proportions
  reset                         clear all filters
  help                          show this help
  quit                          exit"""


class DataDisplay:
    """Renders the processed table and supports interactive filtering."""

    def __init__(self, interactive=False, input_func=None, output_func=None):
        self.interactive = interactive
        self._input = input_func or input
        self._print = output_func or print
        self.data = None
        self.segment_filter = None
        self.start_date = None
        self.end_date = None

    def load_processed_data(self, df):
        """Load processed data and render the table. Does not block on input."""
        missing = [c for c in REQUIRED_DISPLAY_COLUMNS if c not in df.columns]
        if missing:
            raise ValueError(f"Processed data is missing columns: {missing}")

        self.data = df.copy()
        self.data["trans_date"] = pd.to_datetime(self.data["trans_date"])
        self.data = self.data.sort_values(["biz_id", "trans_date"], kind="mergesort").reset_index(drop=True)
        self.segment_filter = None
        self.start_date = None
        self.end_date = None

        self.refresh()

    def filtered_data(self):
        if self.data is None:
            return pd.DataFrame()
        df = self.data
        if self.segment_filter is not None:
            df = df[df["segment"].str.lower() == self.segment_filter.lower()]
        if self.start_date is not None:
            df = df[df["trans_date"] >= self.start_date]
        if self.end_date is not None:
            df = df[df["trans_date"] < self.end_date + pd.Timedelta(days=1)]
        return df

    def refresh(self):
        self.render_table(self.filtered_data())

    def render_table(self, df):
        if df is None or df.empty:
            self._print("No records match the current filters.")
            return

        table = df[
            [
                "biz_id", "trans_date", "store_id", "brand_name", "org_path",
                "private_domain_type", "segment", "monetary", "value_tag", "detail_link",
            ]
        ].copy()
        table["trans_date"] = table["trans_date"].dt.strftime("%Y-%m-%d")
        table["monetary"] = table["monetary"].astype(float).round(2)
        table = table.rename(
            columns={
                "biz_id": "Business Group",
                "trans_date": "Trans Date",
                "store_id": "Store ID",
                "brand_name": "Brand",
                "org_path": "Org Structure",
                "private_domain_type": "Private Domain Type",
                "segment": "RFM Segment",
                "monetary": "Avg Monthly Amount",
                "value_tag": "Value Tag",
                "detail_link": "Data Detail Link",
            }
        )
        self._print(f"Rows: {len(table)}")
        self._print(table.to_string(index=False))

    def segment_statistics(self, df):
        """Store-count proportion and transaction-amount contribution per segment."""
        if df is None or df.empty:
            return pd.DataFrame(columns=["segment", "store_count", "store_ratio", "amount_sum", "amount_ratio"])

        total_stores = df["store_id"].nunique()
        total_amount = float(df["amount"].sum())
        grouped = (
            df.groupby("segment")
            .agg(store_count=("store_id", "nunique"), amount_sum=("amount", "sum"))
            .reset_index()
        )
        grouped["store_ratio"] = grouped["store_count"] / total_stores * 100.0 if total_stores else 0.0
        grouped["amount_ratio"] = (
            grouped["amount_sum"] / total_amount * 100.0 if total_amount else 0.0
        )
        grouped["store_ratio"] = grouped["store_ratio"].round(2)
        grouped["amount_ratio"] = grouped["amount_ratio"].round(2)
        grouped["amount_sum"] = grouped["amount_sum"].round(2)
        return grouped

    def run_interactive(self):
        """Interactive query loop. Must be called explicitly after loading data."""
        if self.data is None:
            raise RuntimeError("No data loaded. Call load_processed_data() first.")
        self._print(HELP_TEXT)
        while True:
            try:
                raw = self._input("query> ")
            except (EOFError, KeyboardInterrupt, OSError):
                self._print("")
                break

            parts = raw.strip().split()
            if not parts:
                continue
            cmd = parts[0].lower()

            if cmd in ("quit", "exit", "q"):
                break
            elif cmd == "help":
                self._print(HELP_TEXT)
            elif cmd == "show":
                self.refresh()
            elif cmd == "segment":
                if len(parts) < 2:
                    self._print("Usage: segment <name> | segment all")
                    continue
                name = " ".join(parts[1:])
                if name.lower() == "all":
                    self.segment_filter = None
                else:
                    valid = {s.lower(): s for s in self.data["segment"].unique()}
                    if name.lower() not in valid:
                        self._print(f"Unknown segment '{name}'. Available: {sorted(valid.values())}")
                        continue
                    self.segment_filter = valid[name.lower()]
                self.refresh()
            elif cmd == "dates":
                if len(parts) != 3:
                    self._print("Usage: dates <YYYY-MM-DD> <YYYY-MM-DD>")
                    continue
                try:
                    start = pd.to_datetime(parts[1])
                    end = pd.to_datetime(parts[2])
                except (ValueError, TypeError):
                    self._print("Invalid date format. Use YYYY-MM-DD.")
                    continue
                if start > end:
                    self._print("Start date must not be later than end date.")
                    continue
                self.start_date = start.normalize()
                self.end_date = end.normalize()
                self.refresh()
            elif cmd == "stats":
                stats = self.segment_statistics(self.filtered_data())
                if stats.empty:
                    self._print("No records match the current filters.")
                else:
                    self._print(stats.to_string(index=False))
            elif cmd == "reset":
                self.segment_filter = None
                self.start_date = None
                self.end_date = None
                self.refresh()
            else:
                self._print(f"Unknown command '{cmd}'. Type 'help' for usage.")
