"""Command-line presentation and interactive querying of processed results."""

import pandas as pd

REQUIRED_COLUMNS = [
    "biz_id", "trans_date", "store_id", "brand_name", "org_path",
    "private_domain_type", "segment", "monetary", "value_tag", "detail_link", "amount",
]
TABLE_COLUMNS = [
    "biz_id", "trans_date", "store_id", "brand_name", "org_path",
    "private_domain_type", "segment", "avg_monthly_amount", "value_tag", "detail_link",
]

HELP_TEXT = """Commands:
  segments                     list available RFM segment types
  segment <type>               filter by segment type (e.g. segment High-Value Customer)
  dates <start> <end>          filter by transaction date range, format YYYY-MM-DD
  stats                        show store-count and amount-contribution proportions
  reset                        clear all filters
  help                         show this help
  quit                         exit"""


class DataDisplay:
    """Holds processed data, applies interactive filters and renders tables."""

    def __init__(self):
        self.data = None
        self.segment_filter = None
        self.date_start = None
        self.date_end = None

    def load_processed_data(self, df):
        if df is None:
            raise ValueError("Processed data must not be None")
        missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
        if missing:
            raise ValueError(f"Processed data is missing columns: {missing}")
        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        self.data = data.sort_values(["biz_id", "trans_date"]).reset_index(drop=True)
        self.reset_filters()

    def reset_filters(self):
        self.segment_filter = None
        self.date_start = None
        self.date_end = None

    def _check_loaded(self):
        if self.data is None:
            raise RuntimeError("No processed data loaded. Call load_processed_data() first.")

    def filter_by_segment(self, segment):
        self._check_loaded()
        self.segment_filter = segment

    def filter_by_date_range(self, start, end):
        self._check_loaded()
        start_ts = pd.to_datetime(start)
        end_ts = pd.to_datetime(end)
        if start_ts > end_ts:
            raise ValueError("Start date must not be later than end date")
        self.date_start = start_ts
        self.date_end = end_ts

    def filtered_data(self):
        self._check_loaded()
        view = self.data
        if self.segment_filter is not None:
            view = view[view["segment"] == self.segment_filter]
        if self.date_start is not None:
            view = view[view["trans_date"] >= self.date_start]
        if self.date_end is not None:
            view = view[view["trans_date"] <= self.date_end]
        return view

    def build_table(self, df=None):
        """Rows ordered by biz_id and trans_date; detail link is the last column."""
        source = self.filtered_data() if df is None else df
        table = source.sort_values(["biz_id", "trans_date"]).copy()
        table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d")
        table = table.rename(columns={"monetary": "avg_monthly_amount"})
        cols = [c for c in TABLE_COLUMNS if c in table.columns]
        return table[cols].reset_index(drop=True)

    def render(self, df=None):
        table = self.build_table(df)
        if table.empty:
            return "No records match the current filters."
        return table.to_string(index=False)

    def segment_statistics(self):
        self._check_loaded()
        base = self.data
        columns = ["segment", "store_count", "store_ratio", "amount_sum", "amount_ratio"]
        total_stores = base["store_id"].nunique()
        total_amount = float(base["amount"].sum())
        stats = base.groupby("segment").agg(
            store_count=("store_id", "nunique"),
            amount_sum=("amount", "sum"),
        ).reset_index()
        stats["store_ratio"] = (stats["store_count"] / total_stores).round(4)
        stats["amount_ratio"] = (
            (stats["amount_sum"] / total_amount).round(4) if total_amount > 0 else 0.0
        )
        stats["amount_sum"] = stats["amount_sum"].round(2)
        return stats[columns]

    def _known_segments(self):
        self._check_loaded()
        return sorted(self.data["segment"].dropna().unique().tolist())

    def run_interactive(self, input_func=input, output_func=print):
        self._check_loaded()
        output_func(HELP_TEXT)
        output_func(self.render())

        while True:
            try:
                line = input_func("query> ")
            except (EOFError, KeyboardInterrupt):
                output_func("")
                break

            parts = line.strip().split(maxsplit=1)
            if not parts:
                continue
            cmd = parts[0].lower()
            arg = parts[1].strip() if len(parts) > 1 else ""

            if cmd in ("q", "quit", "exit"):
                break
            elif cmd == "help":
                output_func(HELP_TEXT)
                continue
            elif cmd == "segments":
                for name in self._known_segments():
                    output_func(f"  {name}")
                continue
            elif cmd == "segment":
                if not arg:
                    output_func("Usage: segment <type>")
                    continue
                lookup = {s.lower(): s for s in self._known_segments()}
                canonical = lookup.get(arg.lower())
                if canonical is None:
                    output_func(f"Unknown segment '{arg}'. Use 'segments' to list types.")
                    continue
                self.filter_by_segment(canonical)
            elif cmd == "dates":
                date_parts = arg.split()
                if len(date_parts) != 2:
                    output_func("Usage: dates <YYYY-MM-DD> <YYYY-MM-DD>")
                    continue
                try:
                    self.filter_by_date_range(date_parts[0], date_parts[1])
                except (ValueError, TypeError) as exc:
                    output_func(f"Invalid date range: {exc}")
                    continue
            elif cmd == "stats":
                output_func(self.segment_statistics().to_string(index=False))
                continue
            elif cmd == "reset":
                self.reset_filters()
            else:
                output_func(f"Unknown command '{cmd}'. Type 'help' for options.")
                continue

            output_func(self.render())
