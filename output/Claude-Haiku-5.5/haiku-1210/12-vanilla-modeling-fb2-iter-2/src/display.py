"""Command-line tabular display, segment statistics and interactive querying."""
import pandas as pd

SEGMENT_NAMES = [
    "High-Value Customer",
    "Important Retention Customer",
    "Important Development Customer",
    "Important Recovery Customer",
    "General Value Customer",
    "General Retained Customer",
    "General Development Customer",
    "General New Customer",
]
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
    "amount",
]
HELP_TEXT = """Commands:
  help                         show this help
  show                         show the current filtered table
  segments                     show segment statistics (store and amount proportions)
  segment <name>|all           filter by segment type (e.g. segment High-Value Customer)
  dates <start> <end>|all      filter by transaction date range (YYYY-MM-DD)
  reset                        clear all filters
  quit                         exit"""


class DataDisplay:
    """Displays processed store analytics and supports interactive filtering."""

    def __init__(self):
        self.processed_df = None
        self.current_df = None
        self._segment_filter = None
        self._date_range = None

    def load_processed_data(self, df):
        """Load the output of DataProcessor.process_all()."""
        missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
        if missing:
            raise ValueError(f"Processed data is missing columns: {missing}")
        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        self.processed_df = data.reset_index(drop=True)
        self._segment_filter = None
        self._date_range = None
        self._apply_filters()

    def _apply_filters(self):
        if self.processed_df is None:
            raise ValueError("No processed data loaded.")
        mask = pd.Series(True, index=self.processed_df.index)
        if self._segment_filter is not None:
            mask &= self.processed_df["segment"] == self._segment_filter
        if self._date_range is not None:
            start, end = self._date_range
            dates = self.processed_df["trans_date"].dt.normalize()
            mask &= (dates >= start) & (dates <= end)
        filtered = self.processed_df[mask]
        self.current_df = filtered.sort_values(
            ["biz_id", "trans_date", "store_id"], kind="mergesort"
        ).reset_index(drop=True)
        return self.current_df

    def filter_by_segment(self, segment):
        """Filter by segment type; pass None to clear the segment filter."""
        if segment is not None and segment not in SEGMENT_NAMES:
            raise ValueError(f"Unknown segment type: {segment}")
        self._segment_filter = segment
        return self._apply_filters()

    def filter_by_date_range(self, start, end):
        """Filter by inclusive date range; pass None for both to clear."""
        if start is None or end is None:
            self._date_range = None
            return self._apply_filters()
        try:
            s = pd.Timestamp(start).normalize()
            e = pd.Timestamp(end).normalize()
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Invalid date: {exc}") from exc
        if s > e:
            raise ValueError("Start date must not be later than end date.")
        self._date_range = (s, e)
        return self._apply_filters()

    def clear_filters(self):
        self._segment_filter = None
        self._date_range = None
        return self._apply_filters()

    def segment_statistics(self):
        """Store count and transaction amount proportions per segment type."""
        columns = ["segment", "store_count", "store_ratio_pct", "transaction_amount", "amount_ratio_pct"]
        df = self.processed_df
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)
        stores = df.drop_duplicates("store_id")[["store_id", "segment"]]
        total_stores = len(stores)
        store_counts = stores["segment"].value_counts().reindex(SEGMENT_NAMES, fill_value=0)
        amounts = df.groupby("segment")["amount"].sum().reindex(SEGMENT_NAMES, fill_value=0.0)
        total_amount = float(df["amount"].sum())
        store_ratio = (store_counts / total_stores * 100).round(2) if total_stores else store_counts * 0.0
        amount_ratio = (amounts / total_amount * 100).round(2) if total_amount else amounts * 0.0
        return pd.DataFrame(
            {
                "segment": SEGMENT_NAMES,
                "store_count": store_counts.to_numpy(),
                "store_ratio_pct": store_ratio.to_numpy(),
                "transaction_amount": amounts.round(2).to_numpy(),
                "amount_ratio_pct": amount_ratio.to_numpy(),
            },
            columns=columns,
        )

    def format_table(self, df=None):
        """Format rows as a text table with a trailing Data Detail Link column."""
        if df is None:
            df = self.current_df
        if df is None or df.empty:
            return "No matching records."
        view = pd.DataFrame(
            {
                "Biz ID": df["biz_id"].to_numpy(),
                "Trans Date": pd.to_datetime(df["trans_date"]).dt.strftime("%Y-%m-%d").to_numpy(),
                "Store ID": df["store_id"].to_numpy(),
                "Brand": df["brand_name"].to_numpy(),
                "Org Path": df["org_path"].to_numpy(),
                "Private Domain": df["private_domain_type"].to_numpy(),
                "RFM Segment": df["segment"].to_numpy(),
                "Avg Monthly Amount": df["monetary"].astype(float).round(2).to_numpy(),
                "Value Tag": df["value_tag"].to_numpy(),
                "Data Detail Link": df["detail_link"].to_numpy(),
            }
        )
        return view.to_string(index=False)

    def format_statistics(self):
        stats = self.segment_statistics()
        if stats.empty:
            return "No processed data available."
        view = stats.copy()
        view["store_ratio_pct"] = view["store_ratio_pct"].map(lambda x: f"{x:.2f}%")
        view["amount_ratio_pct"] = view["amount_ratio_pct"].map(lambda x: f"{x:.2f}%")
        view["transaction_amount"] = view["transaction_amount"].map(lambda x: f"{x:,.2f}")
        view.columns = ["Segment", "Stores", "Store %", "Transaction Amount", "Amount %"]
        return view.to_string(index=False)

    def show(self, df=None, output_func=print):
        output_func(self.format_table(df))

    def _resolve_segment(self, text):
        for name in SEGMENT_NAMES:
            if name.lower() == text.strip().lower():
                return name
        raise ValueError(f"Unknown segment type: {text}. Use 'segments' to list types.")

    def run_interactive(self, input_func=input, output_func=print):
        """Run the interactive query loop."""
        output_func(HELP_TEXT)
        self.show(output_func=output_func)
        while True:
            try:
                line = input_func("query> ").strip()
            except (EOFError, KeyboardInterrupt):
                output_func("")
                break
            if not line:
                continue
            parts = line.split(maxsplit=1)
            cmd = parts[0].lower()
            arg = parts[1].strip() if len(parts) > 1 else ""
            try:
                if cmd in ("quit", "exit", "q"):
                    break
                elif cmd == "help":
                    output_func(HELP_TEXT)
                elif cmd == "show":
                    self.show(output_func=output_func)
                elif cmd == "segments":
                    output_func(self.format_statistics())
                elif cmd == "segment":
                    if arg == "" or arg.lower() == "all":
                        self.filter_by_segment(None)
                    else:
                        self.filter_by_segment(self._resolve_segment(arg))
                    self.show(output_func=output_func)
                elif cmd == "dates":
                    if arg == "" or arg.lower() == "all":
                        self.filter_by_date_range(None, None)
                    else:
                        date_parts = arg.split()
                        if len(date_parts) != 2:
                            raise ValueError("Usage: dates <start YYYY-MM-DD> <end YYYY-MM-DD>|all")
                        self.filter_by_date_range(date_parts[0], date_parts[1])
                    self.show(output_func=output_func)
                elif cmd == "reset":
                    self.clear_filters()
                    self.show(output_func=output_func)
                else:
                    output_func(f"Unknown command: {cmd}. Type 'help' for commands.")
            except ValueError as exc:
                output_func(f"Error: {exc}")
