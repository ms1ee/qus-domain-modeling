"""Command-line tabular display and interactive query for processed data."""

import pandas as pd

DISPLAY_COLUMNS = [
    ("biz_id", "Business Group"),
    ("trans_date", "Trans Date"),
    ("store_id", "Store ID"),
    ("brand_name", "Brand"),
    ("org_path", "Org Structure"),
    ("private_domain_type", "Private Domain"),
    ("segment", "RFM Segment"),
    ("monetary", "Avg Monthly Amount"),
    ("value_tag", "Value Tag"),
    ("detail_link", "Data Detail Link"),
]

HELP_TEXT = """Commands:
  all                         show all processed records
  segment <segment name>      filter by RFM segment, e.g. segment High-Value Customer
  dates <start> <end>         filter by trans_date range (YYYY-MM-DD); use '-' to leave open
  stats                       show segment statistics (store and amount proportions)
  segments                    list available segment names
  help                        show this help
  quit                        exit
"""


class DataDisplay:
    """Holds processed data and renders filtered tables."""

    def __init__(self):
        self.data = pd.DataFrame()

    def load_processed_data(self, df):
        data = df.copy() if df is not None else pd.DataFrame()
        if not data.empty and "trans_date" in data.columns:
            data["trans_date"] = pd.to_datetime(data["trans_date"])
        self.data = data

    # ------------------------------------------------------------------ #
    # Filters and statistics
    # ------------------------------------------------------------------ #
    def filter_by_segment(self, segment_name, df=None):
        source = self.data if df is None else df
        if source.empty or "segment" not in source.columns:
            return source.iloc[0:0].copy()
        target = str(segment_name).strip().lower()
        mask = source["segment"].astype(str).str.strip().str.lower() == target
        return source[mask].copy()

    def filter_by_date_range(self, start=None, end=None, df=None):
        source = self.data if df is None else df
        if source.empty:
            return source.copy()
        result = source
        if start is not None:
            result = result[result["trans_date"] >= pd.Timestamp(start)]
        if end is not None:
            result = result[result["trans_date"] <= pd.Timestamp(end)]
        return result.copy()

    def list_segments(self, df=None):
        source = self.data if df is None else df
        if source.empty or "segment" not in source.columns:
            return []
        return sorted(source["segment"].dropna().unique().tolist())

    def segment_statistics(self, df=None):
        """Store count proportion and transaction amount contribution per segment."""
        source = self.data if df is None else df
        columns = ["segment", "store_count", "store_ratio", "amount_total", "amount_ratio"]
        if source.empty or "segment" not in source.columns:
            return pd.DataFrame(columns=columns)

        grouped = source.groupby("segment").agg(
            store_count=("store_id", "nunique"),
            amount_total=("amount", "sum"),
        ).reset_index()

        total_stores = grouped["store_count"].sum()
        total_amount = grouped["amount_total"].sum()
        grouped["store_ratio"] = grouped["store_count"] / total_stores if total_stores else 0.0
        grouped["amount_ratio"] = grouped["amount_total"] / total_amount if total_amount else 0.0
        grouped["store_ratio"] = grouped["store_ratio"].round(4)
        grouped["amount_ratio"] = grouped["amount_ratio"].round(4)
        grouped["amount_total"] = grouped["amount_total"].round(2)
        return grouped[columns].sort_values("store_count", ascending=False).reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # Rendering
    # ------------------------------------------------------------------ #
    def format_table(self, df=None):
        source = self.data if df is None else df
        if source is None or source.empty:
            return "No records to display."

        view = source.sort_values(["biz_id", "trans_date"], kind="mergesort").copy()
        view["trans_date"] = pd.to_datetime(view["trans_date"]).dt.strftime("%Y-%m-%d")
        if "monetary" in view.columns:
            view["monetary"] = view["monetary"].astype(float).round(2)

        cols = [src for src, _ in DISPLAY_COLUMNS if src in view.columns]
        headers = {src: dst for src, dst in DISPLAY_COLUMNS}
        out = view[cols].rename(columns=headers)
        return out.to_string(index=False)

    def show(self, df=None):
        print(self.format_table(df))

    def format_statistics(self, df=None):
        stats = self.segment_statistics(df)
        if stats.empty:
            return "No segment statistics available."
        out = stats.copy()
        out["store_ratio"] = (out["store_ratio"] * 100).round(2).astype(str) + "%"
        out["amount_ratio"] = (out["amount_ratio"] * 100).round(2).astype(str) + "%"
        out = out.rename(
            columns={
                "segment": "RFM Segment",
                "store_count": "Store Count",
                "store_ratio": "Store Share",
                "amount_total": "Total Amount",
                "amount_ratio": "Amount Share",
            }
        )
        return out.to_string(index=False)

    # ------------------------------------------------------------------ #
    # Interactive query
    # ------------------------------------------------------------------ #
    def run_interactive(self, input_func=input, output_func=print):
        if self.data.empty:
            output_func("No processed data loaded.")
            return

        output_func("Loaded {} transaction records.".format(len(self.data)))
        output_func(HELP_TEXT)
        view = self.data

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
            elif cmd == "all":
                view = self.data
                output_func(self.format_table(view))
            elif cmd == "segment":
                name = line[len(parts[0]):].strip()
                if not name:
                    output_func("Usage: segment <segment name>")
                    continue
                view = self.filter_by_segment(name)
                if view.empty:
                    output_func("No records for segment '{}'. Available: {}".format(
                        name, ", ".join(self.list_segments())))
                else:
                    output_func(self.format_table(view))
            elif cmd == "dates":
                if len(parts) != 3:
                    output_func("Usage: dates <start YYYY-MM-DD> <end YYYY-MM-DD>  (use '-' for open bounds)")
                    continue
                try:
                    start = None if parts[1] == "-" else pd.Timestamp(parts[1])
                    end = None if parts[2] == "-" else pd.Timestamp(parts[2])
                except (ValueError, TypeError):
                    output_func("Invalid date format. Use YYYY-MM-DD.")
                    continue
                view = self.filter_by_date_range(start, end)
                if view.empty:
                    output_func("No records in the given date range.")
                else:
                    output_func(self.format_table(view))
            elif cmd == "stats":
                output_func(self.format_statistics(view))
            elif cmd == "segments":
                output_func("Segments: " + ", ".join(self.list_segments()))
            else:
                output_func("Unknown command: {}. Type 'help' for options.".format(cmd))
