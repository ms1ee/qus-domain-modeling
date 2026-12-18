"""Command-line tabular display and interactive filtering of processed results."""

import pandas as pd

TABLE_HEADERS = [
    ("biz_id", "Business Group"),
    ("trans_date", "Transaction Date"),
    ("store_id", "Store ID"),
    ("brand_name", "Brand"),
    ("org_path", "Org Structure"),
    ("private_domain_type", "Private Domain Type"),
    ("segment", "RFM Segment"),
    ("monetary", "Avg Monthly Amount"),
    ("value_tag", "Value Tag"),
    ("detail_link", "Data Detail Link"),
]

HELP_TEXT = """Commands:
  show                          Show the current (filtered) table
  segments                      List available segment types
  segment <name>                Filter by segment type (e.g. High-Value Customer)
  date <YYYY-MM-DD> <YYYY-MM-DD>  Filter by transaction date range (inclusive)
  stats                         Show segment statistics
  reset                         Clear all filters
  help                          Show this help
  quit                          Exit
"""


class DataDisplay:
    """Holds processed data and renders filtered tables for the command line."""

    def __init__(self):
        self._df = None
        self._view = None

    def load_processed_data(self, df):
        self._df = df.copy()
        self._view = self._df.copy()

    def reset_filter(self):
        if self._df is not None:
            self._view = self._df.copy()
        return self._view

    def current_view(self):
        return self._view

    def segment_names(self):
        if self._df is None or self._df.empty:
            return []
        return sorted(self._df["segment"].dropna().unique().tolist())

    def filter_by_segment(self, segment):
        if self._df is None:
            raise ValueError("No processed data loaded")
        target = str(segment).strip().lower()
        self._view = self._df[self._df["segment"].astype(str).str.lower() == target].copy()
        return self._view

    def filter_by_date_range(self, start, end):
        if self._df is None:
            raise ValueError("No processed data loaded")
        start_ts = pd.to_datetime(start)
        end_ts = pd.to_datetime(end)
        if start_ts > end_ts:
            raise ValueError("start date must not be later than end date")
        dates = pd.to_datetime(self._df["trans_date"])
        self._view = self._df[(dates >= start_ts) & (dates <= end_ts)].copy()
        return self._view

    def build_table(self, df=None):
        source = self._view if df is None else df
        headers = [header for _, header in TABLE_HEADERS]
        if source is None or source.empty:
            return pd.DataFrame(columns=headers)
        t = source.sort_values(["biz_id", "trans_date"], kind="mergesort").copy()
        dates = pd.to_datetime(t["trans_date"])
        table = pd.DataFrame({
            "Business Group": t["biz_id"].to_numpy(),
            "Transaction Date": dates.dt.strftime("%Y-%m-%d").to_numpy(),
            "Store ID": t["store_id"].to_numpy(),
            "Brand": t["brand_name"].to_numpy(),
            "Org Structure": t["org_path"].to_numpy(),
            "Private Domain Type": t["private_domain_type"].to_numpy(),
            "RFM Segment": t["segment"].to_numpy(),
            "Avg Monthly Amount": t["monetary"].astype(float).round(2).to_numpy(),
            "Value Tag": t["value_tag"].to_numpy(),
            "Data Detail Link": t["detail_link"].to_numpy(),
        })
        return table.reset_index(drop=True)

    def render_table(self, df=None):
        table = self.build_table(df)
        if table.empty:
            return "No records match the current filter."
        return f"{len(table)} record(s)\n" + table.to_string(index=False)

    def render_stats(self, stats_df):
        if stats_df is None or stats_df.empty:
            return "No segment statistics available."
        out = stats_df.copy()
        out["store_ratio"] = (out["store_ratio"] * 100).round(2).astype(str) + "%"
        out["amount_ratio"] = (out["amount_ratio"] * 100).round(2).astype(str) + "%"
        out["amount_total"] = out["amount_total"].round(2)
        out = out.rename(columns={
            "segment": "Segment",
            "store_count": "Stores",
            "store_ratio": "Store %",
            "amount_total": "Total Amount",
            "amount_ratio": "Amount %",
        })
        return out.to_string(index=False)

    def interactive_session(self, stats_df=None, input_func=input, output_func=print):
        """Interactive loop for filtering by segment or date range."""
        output_func("Interactive query mode. Type 'help' for commands.")
        output_func(self.render_table())
        while True:
            try:
                line = input_func("\nquery> ")
            except (EOFError, KeyboardInterrupt):
                output_func("\nExiting.")
                break
            parts = line.strip().split()
            if not parts:
                continue
            cmd = parts[0].lower()
            try:
                if cmd in ("quit", "exit", "q"):
                    output_func("Exiting.")
                    break
                elif cmd == "help":
                    output_func(HELP_TEXT)
                elif cmd == "show":
                    output_func(self.render_table())
                elif cmd == "segments":
                    for name in self.segment_names():
                        output_func(f"  - {name}")
                elif cmd == "segment":
                    name = " ".join(parts[1:])
                    if not name:
                        output_func("Usage: segment <name>")
                        continue
                    self.filter_by_segment(name)
                    output_func(self.render_table())
                elif cmd == "date":
                    if len(parts) != 3:
                        output_func("Usage: date <YYYY-MM-DD> <YYYY-MM-DD>")
                        continue
                    self.filter_by_date_range(parts[1], parts[2])
                    output_func(self.render_table())
                elif cmd == "stats":
                    output_func(self.render_stats(stats_df))
                elif cmd == "reset":
                    self.reset_filter()
                    output_func(self.render_table())
                else:
                    output_func(f"Unknown command: {cmd}. Type 'help' for commands.")
            except ValueError as exc:
                output_func(f"Error: {exc}")
