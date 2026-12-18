"""Command-line display, tabular output, segment statistics and interactive queries."""

import pandas as pd


class DataDisplay:
    """Presents processed store analytics as tables and supports interactive filtering."""

    ALL_SEGMENTS = [
        "High-Value Customer",
        "Important Retention Customer",
        "Important Development Customer",
        "Important Recovery Customer",
        "General Value Customer",
        "General Retained Customer",
        "General Development Customer",
        "General New Customer",
    ]

    # (source column, displayed header)
    DISPLAY_COLUMNS = [
        ("biz_id", "biz_id"),
        ("trans_date", "trans_date"),
        ("store_id", "store_id"),
        ("brand_name", "brand"),
        ("org_path", "org_path"),
        ("private_domain_type", "private_domain_type"),
        ("segment", "rfm_segment"),
        ("monetary", "avg_monthly_amount"),
        ("value_tag", "value_tag"),
        ("detail_link", "data_detail_link"),
    ]

    HELP_TEXT = (
        "Commands:\n"
        "  help                          show this help\n"
        "  show                          show the current filtered table\n"
        "  stats                         show segment statistics\n"
        "  segments                      list available segment types\n"
        "  segment <name|all>            filter by segment type (e.g. segment High-Value Customer)\n"
        "  dates <YYYY-MM-DD> <YYYY-MM-DD>  filter by transaction date range (inclusive)\n"
        "  dates all                     clear the date filter\n"
        "  reset                         clear all filters\n"
        "  quit | exit                   leave the program"
    )

    def __init__(self):
        self._data = pd.DataFrame()
        self._segment_filter = None
        self._start = None
        self._end = None

    # ----------------------------------------------------------- loading
    def load_processed_data(self, df):
        """Load processed data and print the full table."""
        data = df.copy() if df is not None else pd.DataFrame()
        if "trans_date" in data.columns:
            data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        self._data = data
        self.clear_filters()
        self.show_table()

    # ----------------------------------------------------------- filtering
    def clear_filters(self):
        self._segment_filter = None
        self._start = None
        self._end = None

    def _canonical_segment(self, name):
        target = str(name).strip().lower()
        for seg in self.ALL_SEGMENTS:
            if seg.lower() == target:
                return seg
        if not self._data.empty and "segment" in self._data.columns:
            for seg in self._data["segment"].dropna().unique():
                if str(seg).lower() == target:
                    return str(seg)
        return None

    def filter_by_segment(self, name):
        """Filter the table by a segment type. Returns the filtered DataFrame."""
        canonical = self._canonical_segment(name)
        if canonical is None:
            raise ValueError(f"Unknown segment type: {name}")
        self._segment_filter = canonical
        return self.get_filtered()

    def filter_by_date_range(self, start=None, end=None):
        """Filter by inclusive transaction date range. Returns the filtered DataFrame."""
        start_ts = pd.to_datetime(start) if start else None
        end_ts = pd.to_datetime(end) if end else None
        if start_ts is not None and end_ts is not None and start_ts > end_ts:
            raise ValueError("Start date must not be later than end date")
        self._start = start_ts
        self._end = end_ts
        return self.get_filtered()

    def get_filtered(self):
        df = self._data
        if df.empty:
            return df.copy()
        if self._segment_filter is not None and "segment" in df.columns:
            df = df[df["segment"] == self._segment_filter]
        if self._start is not None and "trans_date" in df.columns:
            df = df[df["trans_date"] >= self._start]
        if self._end is not None and "trans_date" in df.columns:
            df = df[df["trans_date"] < self._end + pd.Timedelta(days=1)]
        return df.copy()

    # ----------------------------------------------------------- statistics
    def segment_statistics(self):
        """Store count proportion and amount contribution proportion per segment."""
        cols = [
            "segment",
            "store_count",
            "store_count_proportion",
            "amount",
            "amount_contribution_proportion",
        ]
        df = self._data
        if df.empty or "segment" not in df.columns:
            return pd.DataFrame(columns=cols)

        total_stores = df["store_id"].nunique()
        total_amount = float(df["amount"].sum())
        grouped = (
            df.groupby("segment")
            .agg(store_count=("store_id", "nunique"), amount=("amount", "sum"))
            .reset_index()
        )
        grouped["store_count_proportion"] = grouped["store_count"] / total_stores
        if total_amount:
            grouped["amount_contribution_proportion"] = grouped["amount"] / total_amount
        else:
            grouped["amount_contribution_proportion"] = 0.0
        grouped["amount"] = grouped["amount"].round(2)
        grouped["store_count_proportion"] = grouped["store_count_proportion"].round(4)
        grouped["amount_contribution_proportion"] = grouped["amount_contribution_proportion"].round(4)
        return grouped[cols]

    # ----------------------------------------------------------- rendering
    def render(self, df):
        if df is None or df.empty:
            return "(no records)"
        view = df.copy()
        if "trans_date" in view.columns:
            view["trans_date"] = pd.to_datetime(view["trans_date"]).dt.strftime("%Y-%m-%d")
        if "monetary" in view.columns:
            view["monetary"] = view["monetary"].astype(float).round(2)
        view = view.sort_values(["biz_id", "trans_date"], kind="mergesort") if {
            "biz_id", "trans_date"}.issubset(view.columns) else view
        sources = [src for src, _ in self.DISPLAY_COLUMNS if src in view.columns]
        view = view[sources].rename(columns=dict(self.DISPLAY_COLUMNS))
        view = view.fillna("")
        return view.to_string(index=False)

    def show_table(self, output_func=print):
        filtered = self.get_filtered()
        output_func(self.render(filtered))
        output_func(f"Records: {len(filtered)} (total loaded: {len(self._data)})")
        self._print_filter_state(output_func)

    def _print_filter_state(self, output_func):
        seg = self._segment_filter or "all"
        start = self._start.strftime("%Y-%m-%d") if self._start is not None else "any"
        end = self._end.strftime("%Y-%m-%d") if self._end is not None else "any"
        output_func(f"Filters -> segment: {seg} | start: {start} | end: {end}")

    def _print_stats(self, output_func):
        stats = self.segment_statistics()
        if stats.empty:
            output_func("(no records)")
            return
        output_func(stats.to_string(index=False))

    # ----------------------------------------------------------- interaction
    def run_interactive(self, input_func=input, output_func=print):
        """Interactive query loop. Filtered results update after every command."""
        output_func("Interactive query mode. Type 'help' for commands.")
        while True:
            try:
                line = input_func("query> ")
            except (EOFError, KeyboardInterrupt):
                output_func("")
                break
            line = (line or "").strip()
            if not line:
                continue
            if not self._handle_command(line, output_func):
                break

    def _handle_command(self, line, output_func):
        """Handle one command. Returns False when the loop should stop."""
        parts = line.split(None, 1)
        cmd = parts[0].lower()
        arg = parts[1].strip() if len(parts) > 1 else ""

        try:
            if cmd in ("quit", "exit"):
                return False
            if cmd == "help":
                output_func(self.HELP_TEXT)
            elif cmd == "show":
                self.show_table(output_func)
            elif cmd == "stats":
                self._print_stats(output_func)
            elif cmd == "segments":
                for seg in self.ALL_SEGMENTS:
                    output_func(f"  {seg}")
            elif cmd == "segment":
                if not arg or arg.lower() == "all":
                    self._segment_filter = None
                else:
                    self.filter_by_segment(arg)
                self.show_table(output_func)
            elif cmd == "dates":
                tokens = arg.split()
                if not tokens or (len(tokens) == 1 and tokens[0].lower() == "all"):
                    self._start = None
                    self._end = None
                elif len(tokens) == 2:
                    self.filter_by_date_range(tokens[0], tokens[1])
                else:
                    raise ValueError("Usage: dates <YYYY-MM-DD> <YYYY-MM-DD> | dates all")
                self.show_table(output_func)
            elif cmd == "reset":
                self.clear_filters()
                self.show_table(output_func)
            else:
                output_func(f"Unknown command: {cmd}. Type 'help' for commands.")
        except (ValueError, TypeError) as exc:
            output_func(f"Error: {exc}")
        return True
