"""Command-line tabular display and interactive querying of processed results."""

import pandas as pd


class DataDisplay:
    """Presents processed store-transaction data as tables and supports filtering."""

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

    def __init__(self):
        self._df = pd.DataFrame()
        self._segment_filter = None
        self._start_date = None
        self._end_date = None

    # ----------------------------------------------------------------- loading
    def load_processed_data(self, df):
        if df is None:
            df = pd.DataFrame()
        self._df = df.copy().reset_index(drop=True)
        if "trans_date" in self._df.columns and not self._df.empty:
            self._df["trans_date"] = pd.to_datetime(self._df["trans_date"], errors="coerce")
        self.clear_filters()

    # ----------------------------------------------------------------- filters
    def filter_by_segment(self, segment):
        if segment is None or not str(segment).strip():
            self._segment_filter = None
        else:
            self._segment_filter = str(segment).strip()

    def filter_by_date_range(self, start=None, end=None):
        self._start_date = pd.to_datetime(start, format="%Y-%m-%d") if start else None
        self._end_date = pd.to_datetime(end, format="%Y-%m-%d") if end else None

    def clear_filters(self):
        self._segment_filter = None
        self._start_date = None
        self._end_date = None

    def available_segments(self):
        if self._df.empty or "segment" not in self._df.columns:
            return []
        return sorted(self._df["segment"].dropna().unique().tolist())

    def get_filtered_data(self):
        df = self._df
        if df.empty:
            return df
        if self._segment_filter:
            df = df[df["segment"].astype(str).str.lower() == self._segment_filter.lower()]
        if self._start_date is not None:
            df = df[df["trans_date"] >= self._start_date]
        if self._end_date is not None:
            df = df[df["trans_date"] <= self._end_date]
        return df

    # ----------------------------------------------------------------- tables
    def build_table(self, df=None):
        if df is None:
            df = self.get_filtered_data()
        if df is None or df.empty:
            return pd.DataFrame(columns=[self.COLUMN_LABELS[c] for c in self.DISPLAY_COLUMNS])
        cols = [c for c in self.DISPLAY_COLUMNS if c in df.columns]
        table = df[cols].sort_values(["biz_id", "trans_date"], kind="mergesort").copy()
        table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d")
        if "monetary" in table.columns:
            table["monetary"] = table["monetary"].astype(float).round(2)
        return table.rename(columns=self.COLUMN_LABELS).reset_index(drop=True)

    def render_table(self, df=None):
        table = self.build_table(df)
        if table.empty:
            return "No records match the current filters."
        with pd.option_context(
            "display.max_colwidth", None,
            "display.width", 320,
            "display.max_columns", None,
        ):
            text = table.to_string(index=False)
        return f"{text}\n({len(table)} rows)"

    def segment_statistics(self):
        """Store-count and amount-contribution proportions for each segment type."""
        columns = ["segment", "store_count", "store_ratio_pct", "amount_total", "amount_ratio_pct"]
        df = self._df
        if df.empty or "segment" not in df.columns:
            return pd.DataFrame(columns=columns)

        stores = df.drop_duplicates("store_id")[["store_id", "segment"]]
        total_stores = len(stores)
        store_count = stores.groupby("segment")["store_id"].nunique()
        amount_total = df.groupby("segment")["amount"].sum()
        stats = pd.DataFrame({"store_count": store_count, "amount_total": amount_total}).fillna(0)
        total_amount = float(df["amount"].sum())

        stats["store_ratio_pct"] = (stats["store_count"] / total_stores * 100).round(2) \
            if total_stores else 0.0
        stats["amount_ratio_pct"] = (stats["amount_total"] / total_amount * 100).round(2) \
            if total_amount else 0.0
        stats = stats.reset_index()
        stats["store_count"] = stats["store_count"].astype(int)
        stats["amount_total"] = stats["amount_total"].round(2)
        return stats[columns].sort_values("store_count", ascending=False).reset_index(drop=True)

    def render_segment_statistics(self):
        stats = self.segment_statistics()
        if stats.empty:
            return "No segment statistics available."
        return stats.to_string(index=False)

    # ------------------------------------------------------------ interaction
    def _print_help(self, output):
        output(
            "Commands:\n"
            "  list                       show the table for the current filters\n"
            "  segments                   show segment store/amount proportions\n"
            "  segment <name>             filter by RFM segment, e.g. segment High-Value Customer\n"
            "  dates <start> <end>        filter by trans_date range, format YYYY-MM-DD\n"
            "  reset                      clear all filters\n"
            "  help                       show this help\n"
            "  quit                       exit"
        )

    def run_interactive(self, input_func=input, output_func=print):
        output = output_func
        output("Interactive query. Type 'help' for commands.")
        output(self.render_table())

        while True:
            try:
                line = input_func("query> ")
            except (EOFError, KeyboardInterrupt):
                output("")
                break
            if line is None:
                break
            line = line.strip()
            if not line:
                continue

            parts = line.split(None, 1)
            cmd = parts[0].lower()
            arg = parts[1].strip() if len(parts) > 1 else ""

            if cmd in ("quit", "exit", "q"):
                break
            elif cmd == "help":
                self._print_help(output)
            elif cmd == "list":
                output(self.render_table())
            elif cmd == "segments":
                output(self.render_segment_statistics())
            elif cmd == "segment":
                if not arg:
                    output("Usage: segment <name>. Available: " + ", ".join(self.available_segments()))
                    continue
                self.filter_by_segment(arg)
                known = {s.lower() for s in self.available_segments()}
                if arg.lower() not in known:
                    output("Warning: unknown segment. Available: " + ", ".join(self.available_segments()))
                output(self.render_table())
            elif cmd == "dates":
                args = arg.split()
                if len(args) != 2:
                    output("Usage: dates <start YYYY-MM-DD> <end YYYY-MM-DD>")
                    continue
                try:
                    self.filter_by_date_range(args[0], args[1])
                except (ValueError, TypeError):
                    output("Invalid date format. Use YYYY-MM-DD.")
                    continue
                output(self.render_table())
            elif cmd == "reset":
                self.clear_filters()
                output(self.render_table())
            else:
                output(f"Unknown command: {cmd}. Type 'help' for commands.")
