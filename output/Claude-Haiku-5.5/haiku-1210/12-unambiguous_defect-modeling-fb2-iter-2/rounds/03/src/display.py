"""Command-line display, drill-down links and interactive filtering of processed data."""

import pandas as pd


class DataDisplay:
    """Shows processed store analytics as a table and supports interactive queries."""

    COLUMN_MAP = [
        ("biz_id", "Biz ID"),
        ("trans_date", "Trans Date"),
        ("store_id", "Store ID"),
        ("brand_name", "Brand"),
        ("org_path", "Org Path"),
        ("private_domain_type", "Private Domain"),
        ("segment", "RFM Segment"),
        ("monetary", "Avg Monthly Amount"),
        ("value_tag", "Value Tag"),
        ("detail_link", "Data Detail Link"),
    ]
    STAT_COLUMNS = ["segment", "store_count", "store_ratio", "amount_total", "amount_ratio"]

    def __init__(self):
        self._data = pd.DataFrame()
        self._segment_filter = None
        self._start_date = None
        self._end_date = None

    # ----------------------------------------------------------------- loading
    def load_processed_data(self, df):
        """Load the output of DataProcessor.process_all() and reset filters."""
        if df is None:
            df = pd.DataFrame()
        data = df.copy()
        if not data.empty and "trans_date" in data.columns:
            data["trans_date"] = pd.to_datetime(data["trans_date"])
            sort_cols = [c for c in ["biz_id", "trans_date"] if c in data.columns]
            data = data.sort_values(sort_cols, kind="mergesort").reset_index(drop=True)
        self._data = data
        self.clear_filters()

    def clear_filters(self):
        self._segment_filter = None
        self._start_date = None
        self._end_date = None

    # --------------------------------------------------------------- filtering
    def get_available_segments(self):
        if self._data.empty or "segment" not in self._data.columns:
            return []
        return sorted(self._data["segment"].dropna().unique().tolist())

    def get_filtered_data(self):
        df = self._data.copy()
        if df.empty:
            return df
        if self._segment_filter is not None and "segment" in df.columns:
            df = df[df["segment"] == self._segment_filter]
        if self._start_date is not None:
            df = df[df["trans_date"] >= self._start_date]
        if self._end_date is not None:
            df = df[df["trans_date"] <= self._end_date]
        return df.reset_index(drop=True)

    def filter_by_segment(self, segment):
        """Filter by RFM segment type (None clears the segment filter)."""
        self._segment_filter = segment if segment else None
        return self.get_filtered_data()

    def filter_by_date_range(self, start, end):
        """Filter by transaction date range; None or '-' leaves a bound open."""
        self._start_date = self._parse_date(start)
        self._end_date = self._parse_date(end)
        return self.get_filtered_data()

    @staticmethod
    def _parse_date(value):
        if value is None:
            return None
        text = str(value).strip()
        if text in ("", "-"):
            return None
        return pd.Timestamp(text).normalize()

    # ------------------------------------------------------------- formatting
    def build_table(self, df):
        """Rows ordered by biz_id and trans_date with display headers and dates as YYYY-MM-DD."""
        columns = [src for src, _ in self.COLUMN_MAP if src in df.columns]
        headers = {src: dst for src, dst in self.COLUMN_MAP}
        table = df[columns].copy()
        if "trans_date" in table.columns:
            table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d")
        if "monetary" in table.columns:
            table["monetary"] = pd.to_numeric(table["monetary"], errors="coerce").round(2)
        return table.rename(columns=headers)

    def format_table(self, df):
        if df.empty:
            return "No records match the current filters."
        table = self.build_table(df)
        return table.to_string(index=False)

    def segment_statistics(self, df):
        """Store-count and amount-contribution proportions per segment."""
        if df.empty or "segment" not in df.columns:
            return pd.DataFrame(columns=self.STAT_COLUMNS)

        stores = df.drop_duplicates(subset=["store_id"], keep="first")
        store_count = stores.groupby("segment").size()
        amount_total = df.groupby("segment")["amount"].sum()
        out = pd.DataFrame({"store_count": store_count, "amount_total": amount_total}).fillna(0)
        total_stores = out["store_count"].sum()
        total_amount = out["amount_total"].sum()
        out["store_ratio"] = out["store_count"] / total_stores if total_stores else 0.0
        out["amount_ratio"] = out["amount_total"] / total_amount if total_amount else 0.0
        out = out.reset_index()
        out["store_ratio"] = (out["store_ratio"] * 100).round(2)
        out["amount_ratio"] = (out["amount_ratio"] * 100).round(2)
        out["amount_total"] = out["amount_total"].round(2)
        out = out.rename(
            columns={
                "store_ratio": "store_ratio_pct",
                "amount_ratio": "amount_ratio_pct",
            }
        )
        return out[["segment", "store_count", "store_ratio_pct", "amount_total", "amount_ratio_pct"]]

    def render(self, output_func=print):
        df = self.get_filtered_data()
        output_func(f"Records: {len(df)} / {len(self._data)}")
        output_func(f"Filters -> segment: {self._segment_filter or 'ALL'}, "
                    f"start: {self._fmt_bound(self._start_date)}, "
                    f"end: {self._fmt_bound(self._end_date)}")
        output_func(self.format_table(df))

    @staticmethod
    def _fmt_bound(value):
        return value.strftime("%Y-%m-%d") if value is not None else "-"

    def render_statistics(self, output_func=print):
        df = self.get_filtered_data()
        stats = self.segment_statistics(df)
        if stats.empty:
            output_func("No segment statistics available.")
            return
        output_func(stats.to_string(index=False))

    # ------------------------------------------------------------ interaction
    def _print_help(self, output_func=print):
        output_func("Commands:")
        output_func("  show                         - show the current filtered table")
        output_func("  segment <name>               - filter by RFM segment (no name clears it)")
        output_func("  dates <start> <end>          - filter by date range YYYY-MM-DD ('-' = open)")
        output_func("  stats                        - segment store/amount proportions")
        output_func("  segments                     - list available segment types")
        output_func("  reset                        - clear all filters")
        output_func("  help                         - show this help")
        output_func("  quit                         - exit")

    def run_interactive(self, input_func=input, output_func=print):
        """Interactive query loop; every command re-renders the filtered table."""
        if self._data.empty:
            output_func("No processed data to display.")
            return
        self.render(output_func)
        self._print_help(output_func)
        while True:
            try:
                line = input_func("query> ")
            except (EOFError, KeyboardInterrupt):
                output_func("")
                break
            line = (line or "").strip()
            if not line:
                continue
            cmd, _, rest = line.partition(" ")
            cmd = cmd.lower()
            rest = rest.strip()

            if cmd in ("quit", "exit", "q"):
                break
            elif cmd == "help":
                self._print_help(output_func)
            elif cmd in ("show", "list"):
                self.render(output_func)
            elif cmd == "segment":
                if rest and rest not in self.get_available_segments():
                    output_func(f"Warning: '{rest}' is not a known segment type.")
                self.filter_by_segment(rest)
                self.render(output_func)
            elif cmd == "dates":
                parts = rest.split()
                if len(parts) != 2:
                    output_func("Usage: dates <start YYYY-MM-DD|-> <end YYYY-MM-DD|->")
                    continue
                try:
                    self.filter_by_date_range(parts[0], parts[1])
                except ValueError:
                    output_func("Invalid date format. Use YYYY-MM-DD.")
                    continue
                self.render(output_func)
            elif cmd == "stats":
                self.render_statistics(output_func)
            elif cmd == "segments":
                for name in self.get_available_segments():
                    output_func(f"  {name}")
            elif cmd == "reset":
                self.clear_filters()
                self.render(output_func)
            else:
                output_func(f"Unknown command: {cmd}. Type 'help' for the command list.")
