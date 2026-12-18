"""Command-line display and interactive querying of processed store analytics."""
import pandas as pd


class DataDisplay:
    """Renders processed results as tables and supports interactive filtering."""

    COLUMN_LABELS = {
        "biz_id": "Biz ID",
        "trans_date": "Trans Date",
        "store_id": "Store ID",
        "brand_name": "Brand",
        "org_path": "Org Path",
        "private_domain_type": "Private Domain Type",
        "segment": "RFM Segment",
        "monetary": "Avg Monthly Amount",
        "value_tag": "Value Tag",
        "detail_link": "Data Detail Link",
    }

    def __init__(self):
        self.processed_df = pd.DataFrame()
        self.filtered_df = pd.DataFrame()
        self.filter_desc = "all records"

    def load_processed_data(self, df):
        self.processed_df = df.copy() if df is not None else pd.DataFrame()
        self.filtered_df = self.processed_df
        self.filter_desc = "all records"

    def get_segment_types(self):
        if self.processed_df.empty or "segment" not in self.processed_df.columns:
            return []
        return sorted(self.processed_df["segment"].dropna().unique().tolist())

    def filter_by_segment(self, segment):
        if self.processed_df.empty:
            self.filtered_df = self.processed_df
            return self.filtered_df
        target = str(segment).strip().lower()
        mask = self.processed_df["segment"].astype(str).str.strip().str.lower() == target
        self.filtered_df = self.processed_df[mask]
        self.filter_desc = f"segment = {segment}"
        return self.filtered_df

    def filter_by_date_range(self, start, end):
        start_ts = pd.to_datetime(start).normalize()
        end_ts = pd.to_datetime(end).normalize()
        if start_ts > end_ts:
            raise ValueError("Start date must not be later than end date.")
        if self.processed_df.empty:
            self.filtered_df = self.processed_df
            return self.filtered_df
        dates = pd.to_datetime(self.processed_df["trans_date"]).dt.normalize()
        mask = (dates >= start_ts) & (dates <= end_ts)
        self.filtered_df = self.processed_df[mask]
        self.filter_desc = f"date {start_ts:%Y-%m-%d} to {end_ts:%Y-%m-%d}"
        return self.filtered_df

    def reset_filter(self):
        self.filtered_df = self.processed_df
        self.filter_desc = "all records"
        return self.filtered_df

    def build_table(self, df=None):
        source = self.filtered_df if df is None else df
        labels = list(self.COLUMN_LABELS.values())
        if source is None or source.empty:
            return pd.DataFrame(columns=labels)
        table = source[list(self.COLUMN_LABELS.keys())].copy()
        table = table.sort_values(["biz_id", "trans_date"], kind="mergesort")
        table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d")
        table["monetary"] = table["monetary"].round(2)
        return table.rename(columns=self.COLUMN_LABELS).reset_index(drop=True)

    def render_table(self, df=None):
        table = self.build_table(df)
        if table.empty:
            return f"[{self.filter_desc}] No records match the current filter."
        return f"[{self.filter_desc}] {len(table)} row(s)\n" + table.to_string(index=False)

    def segment_statistics(self, df=None):
        source = self.filtered_df if df is None else df
        columns = ["segment", "store_count", "store_ratio", "amount_total", "amount_ratio"]
        if source is None or source.empty:
            return pd.DataFrame(columns=columns)
        total_stores = source["store_id"].nunique()
        total_amount = source["amount"].sum()
        grouped = (
            source.groupby("segment")
            .agg(
                store_count=("store_id", "nunique"),
                amount_total=("amount", "sum"),
            )
            .reset_index()
        )
        grouped["store_ratio"] = grouped["store_count"] / total_stores if total_stores else 0.0
        grouped["amount_ratio"] = (
            grouped["amount_total"] / total_amount if total_amount else 0.0
        )
        return grouped[columns].sort_values("store_count", ascending=False).reset_index(drop=True)

    def render_statistics(self, df=None):
        stats = self.segment_statistics(df)
        if stats.empty:
            return "No segment statistics available for the current filter."
        shown = stats.copy()
        shown["store_ratio"] = (shown["store_ratio"] * 100).round(2).astype(str) + "%"
        shown["amount_ratio"] = (shown["amount_ratio"] * 100).round(2).astype(str) + "%"
        shown["amount_total"] = shown["amount_total"].round(2)
        shown = shown.rename(
            columns={
                "segment": "RFM Segment",
                "store_count": "Store Count",
                "store_ratio": "Store Share",
                "amount_total": "Total Amount",
                "amount_ratio": "Amount Contribution",
            }
        )
        return shown.to_string(index=False)

    def interactive_session(self, input_func=input, output_func=print):
        help_text = (
            "Commands:\n"
            "  segment <name>            filter by RFM segment type\n"
            "  date <YYYY-MM-DD> <YYYY-MM-DD>  filter by transaction date range\n"
            "  stats                     segment store/amount proportions\n"
            "  segments                  list segment types\n"
            "  show                      show current results\n"
            "  reset                     clear filters\n"
            "  help                      show this help\n"
            "  quit                      exit"
        )
        output_func(help_text)
        output_func(self.render_table())

        while True:
            try:
                raw = input_func("query> ")
            except (EOFError, KeyboardInterrupt):
                output_func("")
                break

            command, _, argument = raw.strip().partition(" ")
            command = command.lower()
            argument = argument.strip()

            if command in ("quit", "exit"):
                break
            if command == "help":
                output_func(help_text)
            elif command == "segments":
                types = self.get_segment_types()
                output_func("\n".join(types) if types else "No segment types available.")
            elif command == "segment":
                if not argument:
                    output_func("Usage: segment <name>. Available: " + ", ".join(self.get_segment_types()))
                    continue
                self.filter_by_segment(argument)
                output_func(self.render_table())
            elif command == "date":
                parts = argument.split()
                if len(parts) != 2:
                    output_func("Usage: date <YYYY-MM-DD> <YYYY-MM-DD>")
                    continue
                try:
                    self.filter_by_date_range(parts[0], parts[1])
                except (ValueError, TypeError) as exc:
                    output_func(f"Invalid date range: {exc}")
                    continue
                output_func(self.render_table())
            elif command == "stats":
                output_func(self.render_statistics())
            elif command in ("show", "reset"):
                self.reset_filter()
                output_func(self.render_table())
            elif command == "":
                continue
            else:
                output_func(f"Unknown command: {command}. Type 'help' for options.")
