"""Command-line display and interactive querying of processed store analytics."""

import pandas as pd

from data_processor import DataProcessor


class DataDisplay:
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

    HELP_TEXT = (
        "Commands:\n"
        "  segment <name>            filter by RFM segment type (e.g. High-Value Customer)\n"
        "  dates <start> <end>       filter by transaction date range (YYYY-MM-DD)\n"
        "  reset                     clear all filters\n"
        "  segments                  list available segment types\n"
        "  stats                     show segment store/amount proportions\n"
        "  help                      show this help\n"
        "  quit                      exit"
    )

    def __init__(self):
        self.processed_df = None
        self.filtered_df = None
        self._segment_filter = None
        self._date_range = None

    def load_processed_data(self, df):
        """Load the output of DataProcessor.process_all() and display it."""
        if df is None:
            raise ValueError("processed data is None")
        missing = [c for c in self.DISPLAY_COLUMNS if c not in df.columns]
        if missing:
            raise ValueError(f"processed data is missing columns: {missing}")
        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        self.processed_df = data
        self._segment_filter = None
        self._date_range = None
        self._apply_filters()
        self.show()

    def _apply_filters(self):
        if self.processed_df is None:
            self.filtered_df = None
            return
        result = self.processed_df
        if self._segment_filter is not None:
            result = result[result["segment"] == self._segment_filter]
        if self._date_range is not None:
            start, end = self._date_range
            result = result[(result["trans_date"] >= start) & (result["trans_date"] <= end)]
        self.filtered_df = result.copy()

    def filter_by_segment(self, segment):
        if self.processed_df is None:
            raise RuntimeError("No processed data loaded.")
        name = str(segment).strip()
        available = {s: s for s in self.processed_df["segment"].unique()}
        lookup = {s.lower(): s for s in available}
        if name.lower() not in lookup:
            raise ValueError(
                f"unknown segment '{name}'. Available: {', '.join(sorted(available))}"
            )
        self._segment_filter = lookup[name.lower()]
        self._apply_filters()
        return self.filtered_df.copy()

    def filter_by_date_range(self, start, end):
        if self.processed_df is None:
            raise RuntimeError("No processed data loaded.")
        start_ts = pd.to_datetime(start)
        end_ts = pd.to_datetime(end)
        if pd.isna(start_ts) or pd.isna(end_ts):
            raise ValueError("invalid date")
        if start_ts > end_ts:
            raise ValueError("start date is after end date")
        self._date_range = (start_ts, end_ts)
        self._apply_filters()
        return self.filtered_df.copy()

    def reset_filters(self):
        self._segment_filter = None
        self._date_range = None
        self._apply_filters()
        return self.filtered_df.copy() if self.filtered_df is not None else None

    def render_table(self, df=None):
        if df is None:
            df = self.filtered_df
        if df is None or df.empty:
            return "(no records)"
        view = df.sort_values(["biz_id", "trans_date"])[self.DISPLAY_COLUMNS].copy()
        view["trans_date"] = pd.to_datetime(view["trans_date"]).dt.strftime("%Y-%m-%d")
        view["monetary"] = view["monetary"].astype(float).round(2)
        view = view.rename(columns=self.COLUMN_LABELS)
        return view.to_string(index=False)

    def show(self):
        if self.filtered_df is None:
            print("No data to display.")
            return
        print(f"Records shown: {len(self.filtered_df)} of {len(self.processed_df)}")
        print(self.render_table(self.filtered_df))

    def run_interactive(self, input_func=input, output_func=print):
        """Simple interactive query loop."""
        output_func(self.HELP_TEXT)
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
            try:
                if cmd in ("quit", "exit", "q"):
                    break
                elif cmd == "help":
                    output_func(self.HELP_TEXT)
                elif cmd == "segment" and len(parts) >= 2:
                    self.filter_by_segment(" ".join(parts[1:]))
                    self.show()
                elif cmd == "dates" and len(parts) == 3:
                    self.filter_by_date_range(parts[1], parts[2])
                    self.show()
                elif cmd == "reset":
                    self.reset_filters()
                    self.show()
                elif cmd == "segments":
                    if self.processed_df is not None:
                        for name in sorted(self.processed_df["segment"].unique()):
                            output_func(f"  {name}")
                elif cmd == "stats":
                    stats = DataProcessor.segment_statistics(self.processed_df)
                    if stats.empty:
                        output_func("No statistics available.")
                    else:
                        view = stats.copy()
                        view["store_count_proportion"] = (view["store_count_proportion"] * 100).round(2)
                        view["amount_contribution_proportion"] = (
                            view["amount_contribution_proportion"] * 100
                        ).round(2)
                        view["transaction_amount"] = view["transaction_amount"].round(2)
                        output_func(view.to_string(index=False))
                else:
                    output_func("Unknown command. Type 'help' for usage.")
            except (ValueError, RuntimeError) as exc:
                output_func(f"Error: {exc}")
