"""Command-line display, drill-down links and interactive querying."""

import pandas as pd


class DataDisplay:
    TABLE_COLUMNS = [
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
    TABLE_HEADERS = {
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
    STATS_COLUMNS = ["segment", "store_count", "store_ratio", "amount_sum", "amount_ratio"]

    HELP_TEXT = (
        "Commands:\n"
        "  segment <name>        filter by RFM segment (e.g. segment High-Value Customer)\n"
        "  dates <start> <end>   filter by transaction date range, format YYYY-MM-DD\n"
        "  segments              show segment statistics (store and amount proportions)\n"
        "  show                  clear all filters and show the full table\n"
        "  help                  show this help\n"
        "  quit                  exit"
    )

    def __init__(self):
        self.processed_df = pd.DataFrame()
        self.segment_filter = None
        self.start_date = None
        self.end_date = None

    # ------------------------------------------------------------------ #
    # Data loading and filters
    # ------------------------------------------------------------------ #
    def load_processed_data(self, df):
        if df is None:
            raise ValueError("processed data must not be None")
        data = df.copy()
        if "trans_date" in data.columns:
            data["trans_date"] = pd.to_datetime(data["trans_date"])
        self.processed_df = data
        self.reset_filters()

    def reset_filters(self):
        self.segment_filter = None
        self.start_date = None
        self.end_date = None

    def set_segment_filter(self, segment):
        segment = (segment or "").strip()
        self.segment_filter = segment or None

    def set_date_range(self, start, end):
        try:
            start_ts = pd.to_datetime(start, format="%Y-%m-%d")
            end_ts = pd.to_datetime(end, format="%Y-%m-%d")
        except (ValueError, TypeError) as exc:
            raise ValueError("dates must use the format YYYY-MM-DD") from exc
        if start_ts > end_ts:
            raise ValueError("start date must not be later than end date")
        self.start_date = start_ts
        self.end_date = end_ts

    def get_filtered_data(self):
        data = self.processed_df
        if data is None or data.empty:
            return pd.DataFrame(columns=self.processed_df.columns)
        if self.segment_filter:
            segments = data["segment"].astype(str).str.lower()
            data = data[segments == self.segment_filter.lower()]
        if self.start_date is not None:
            data = data[data["trans_date"] >= self.start_date]
        if self.end_date is not None:
            data = data[data["trans_date"] <= self.end_date]
        return data

    # ------------------------------------------------------------------ #
    # Statistics and tables
    # ------------------------------------------------------------------ #
    def get_segment_statistics(self):
        data = self.processed_df
        if data is None or data.empty:
            return pd.DataFrame(columns=self.STATS_COLUMNS)

        total_stores = max(int(data["store_id"].nunique()), 1)
        total_amount = float(data["amount"].sum())

        stats = (data.groupby("segment")
                 .agg(store_count=("store_id", "nunique"),
                      amount_sum=("amount", "sum"))
                 .reset_index())
        stats["store_ratio"] = (stats["store_count"] / total_stores).round(4)
        if total_amount:
            stats["amount_ratio"] = (stats["amount_sum"] / total_amount).round(4)
        else:
            stats["amount_ratio"] = 0.0
        return stats[self.STATS_COLUMNS].reset_index(drop=True)

    def build_table(self, df=None):
        headers = [self.TABLE_HEADERS[c] for c in self.TABLE_COLUMNS]
        data = self.get_filtered_data() if df is None else df
        if data is None or data.empty:
            return pd.DataFrame(columns=headers)

        table = data[self.TABLE_COLUMNS].copy()
        table = table.sort_values(["biz_id", "trans_date"], kind="mergesort")
        table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d")
        table["monetary"] = pd.to_numeric(table["monetary"], errors="coerce").round(2)
        table = table.rename(columns=self.TABLE_HEADERS)
        return table.reset_index(drop=True)

    def render(self, df=None):
        table = self.build_table(df)
        if table.empty:
            return "No records match the current filters."
        return table.to_string(index=False, max_colwidth=None)

    def describe_filters(self):
        parts = []
        if self.segment_filter:
            parts.append(f"segment={self.segment_filter}")
        if self.start_date is not None and self.end_date is not None:
            parts.append(f"dates={self.start_date.strftime('%Y-%m-%d')}"
                         f"..{self.end_date.strftime('%Y-%m-%d')}")
        return ", ".join(parts) if parts else "none"

    # ------------------------------------------------------------------ #
    # Interactive query loop
    # ------------------------------------------------------------------ #
    def run_interactive(self, input_func=input, output_func=print):
        output_func("High-value store operations table")
        output_func(self.HELP_TEXT)
        output_func("")
        output_func(self.render())

        while True:
            try:
                raw = input_func("query> ")
            except (EOFError, KeyboardInterrupt):
                output_func("Exiting.")
                break

            command, _, argument = (raw or "").strip().partition(" ")
            command = command.lower()
            argument = argument.strip()

            if command in ("quit", "exit", "q"):
                output_func("Exiting.")
                break
            elif command == "help":
                output_func(self.HELP_TEXT)
            elif command in ("show", "clear"):
                self.reset_filters()
                output_func(self.render())
            elif command == "segments":
                stats = self.get_segment_statistics()
                output_func(stats.to_string(index=False) if not stats.empty
                            else "No segment statistics available.")
            elif command == "segment":
                if not argument:
                    output_func("Usage: segment <name>")
                    continue
                self.set_segment_filter(argument)
                output_func(f"Filters: {self.describe_filters()}")
                output_func(self.render())
            elif command == "dates":
                parts = argument.split()
                if len(parts) != 2:
                    output_func("Usage: dates <start YYYY-MM-DD> <end YYYY-MM-DD>")
                    continue
                try:
                    self.set_date_range(parts[0], parts[1])
                except ValueError as exc:
                    output_func(f"Invalid date range: {exc}")
                    continue
                output_func(f"Filters: {self.describe_filters()}")
                output_func(self.render())
            else:
                output_func(f"Unknown command: {command!r}. Type 'help' for commands.")
