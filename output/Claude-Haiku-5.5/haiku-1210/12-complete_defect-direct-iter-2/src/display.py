"""Command-line display and interactive querying of processed store analytics."""

import pandas as pd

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
  help                         show this help
  show                         show the table with current filters
  segments                     list available segment types
  segment <name>               filter by segment type (e.g. segment High-Value Customer)
  segment all                  clear the segment filter
  dates <start> <end>          filter by trans_date range (YYYY-MM-DD YYYY-MM-DD)
  dates all                    clear the date filter
  stats                        show segment store-count and amount proportions
  reset                        clear all filters
  quit                         exit"""


class DataDisplay:
    """Holds processed data, applies filters and renders tables in the terminal."""

    def __init__(self):
        self.processed_df = None
        self.segment_filter = None
        self.start_date = None
        self.end_date = None

    def load_processed_data(self, df):
        if df is None:
            raise ValueError("processed data is None")
        missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
        if missing:
            raise ValueError(f"processed data missing columns: {missing}")
        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        self.processed_df = data
        self.clear_filters()

    # ----------------------------------------------------------- filters
    def available_segments(self):
        if self.processed_df is None or self.processed_df.empty:
            return []
        return sorted(self.processed_df["segment"].dropna().unique().tolist())

    def set_segment_filter(self, segment):
        if segment is None:
            self.segment_filter = None
            return
        matches = [s for s in self.available_segments() if s.lower() == str(segment).strip().lower()]
        if not matches:
            raise ValueError(f"Unknown segment '{segment}'. Available: {self.available_segments()}")
        self.segment_filter = matches[0]

    def set_date_range(self, start=None, end=None):
        start_ts = pd.to_datetime(start) if start else None
        end_ts = pd.to_datetime(end) if end else None
        if start_ts is not None and end_ts is not None and start_ts > end_ts:
            raise ValueError("start date is later than end date")
        self.start_date = start_ts
        self.end_date = end_ts

    def clear_filters(self):
        self.segment_filter = None
        self.start_date = None
        self.end_date = None

    def get_filtered_data(self):
        if self.processed_df is None or self.processed_df.empty:
            return pd.DataFrame(columns=DISPLAY_COLUMNS)
        d = self.processed_df
        if self.segment_filter is not None:
            d = d[d["segment"] == self.segment_filter]
        if self.start_date is not None:
            d = d[d["trans_date"] >= self.start_date]
        if self.end_date is not None:
            d = d[d["trans_date"] < self.end_date + pd.Timedelta(days=1)]
        d = d.sort_values(["biz_id", "trans_date"], kind="mergesort")
        return d[DISPLAY_COLUMNS].reset_index(drop=True)

    # ----------------------------------------------------------- rendering
    def format_table(self, df=None):
        if df is None:
            df = self.get_filtered_data()
        if df.empty:
            return "No records match the current filters."
        view = df.copy()
        view["trans_date"] = pd.to_datetime(view["trans_date"]).dt.strftime("%Y-%m-%d")
        view["monetary"] = view["monetary"].round(2)
        return view.to_string(index=False)

    def display_table(self):
        print(self.format_table())

    def segment_statistics(self):
        if self.processed_df is None or self.processed_df.empty:
            return pd.DataFrame(columns=["segment", "store_count", "store_ratio_pct",
                                         "amount_sum", "amount_ratio_pct"])
        d = self.processed_df
        total_stores = d["store_id"].nunique()
        total_amount = d["amount"].sum()
        stats = d.groupby("segment").agg(
            store_count=("store_id", "nunique"),
            amount_sum=("amount", "sum"),
        ).reset_index()
        stats["store_ratio_pct"] = (stats["store_count"] / total_stores * 100).round(2)
        stats["amount_ratio_pct"] = (stats["amount_sum"] / total_amount * 100).round(2)
        stats["amount_sum"] = stats["amount_sum"].round(2)
        return stats[["segment", "store_count", "store_ratio_pct",
                      "amount_sum", "amount_ratio_pct"]]

    def display_segment_statistics(self):
        stats = self.segment_statistics()
        if stats.empty:
            print("No data available.")
        else:
            print(stats.to_string(index=False))

    # --------------------------------------------------------- interaction
    def run_interactive(self, input_func=input, output=print):
        output(HELP_TEXT)
        self.display_table()
        while True:
            try:
                raw = input_func("\nquery> ")
            except (EOFError, KeyboardInterrupt):
                output("")
                break
            line = (raw or "").strip()
            if not line:
                continue
            parts = line.split(maxsplit=1)
            cmd = parts[0].lower()
            arg = parts[1].strip() if len(parts) > 1 else ""
            try:
                if cmd in ("quit", "exit"):
                    break
                elif cmd == "help":
                    output(HELP_TEXT)
                elif cmd == "show":
                    output(self.format_table())
                elif cmd == "segments":
                    for name in self.available_segments():
                        output(f"  {name}")
                elif cmd == "segment":
                    if not arg or arg.lower() == "all":
                        self.set_segment_filter(None)
                    else:
                        self.set_segment_filter(arg)
                    output(self.format_table())
                elif cmd == "dates":
                    tokens = arg.split()
                    if not tokens or tokens[0].lower() == "all":
                        self.set_date_range(None, None)
                    elif len(tokens) == 2:
                        self.set_date_range(tokens[0], tokens[1])
                    else:
                        raise ValueError("usage: dates <start YYYY-MM-DD> <end YYYY-MM-DD>")
                    output(self.format_table())
                elif cmd == "stats":
                    self.display_segment_statistics()
                elif cmd == "reset":
                    self.clear_filters()
                    output(self.format_table())
                else:
                    output(f"Unknown command: {cmd}. Type 'help'.")
            except ValueError as exc:
                output(f"Error: {exc}")
