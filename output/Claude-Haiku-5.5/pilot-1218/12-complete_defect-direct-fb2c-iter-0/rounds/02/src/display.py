"""Command-line display and interactive querying of processed store analytics."""
import pandas as pd


class DataDisplay:
    """Presents processed results as tables and supports interactive filtering."""

    SOURCE_COLUMNS = [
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
    DISPLAY_LABELS = {
        "trans_date": "trans_date",
        "monetary": "avg_monthly_amount",
        "segment": "rfm_segment",
        "detail_link": "Data Detail Link",
    }

    def __init__(self):
        self._data = pd.DataFrame()
        self._segment = None
        self._start = None
        self._end = None

    def load_processed_data(self, df):
        """Load the output of DataProcessor.process_all()."""
        data = df.copy() if df is not None else pd.DataFrame()
        if "trans_date" in data.columns:
            data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        self._data = data
        self._segment = None
        self._start = None
        self._end = None

    # ------------------------------------------------------------------ #
    # Filtering
    # ------------------------------------------------------------------ #
    def filter_by_segment(self, segment):
        self._segment = None if segment is None or str(segment).strip() == "" else str(segment).strip()

    def filter_by_date_range(self, start=None, end=None):
        self._start = pd.to_datetime(start) if start else None
        self._end = pd.to_datetime(end) if end else None

    def reset_filters(self):
        self._segment = None
        self._start = None
        self._end = None

    def filtered_data(self):
        view = self._data
        if view.empty:
            return view
        if self._segment is not None and "segment" in view.columns:
            view = view[view["segment"].astype(str).str.lower() == self._segment.lower()]
        if self._start is not None:
            view = view[view["trans_date"] >= self._start]
        if self._end is not None:
            view = view[view["trans_date"] <= self._end]
        return view

    # ------------------------------------------------------------------ #
    # Rendering
    # ------------------------------------------------------------------ #
    def build_table(self, df=None):
        """Build the display table organised by biz_id and trans_date."""
        src = self.filtered_data() if df is None else df
        cols = [c for c in self.SOURCE_COLUMNS if c in src.columns]
        if src.empty or not cols:
            return pd.DataFrame(columns=[self.DISPLAY_LABELS.get(c, c) for c in cols])

        sort_cols = [c for c in ["biz_id", "trans_date"] if c in src.columns]
        table = src[cols].sort_values(sort_cols, kind="mergesort").reset_index(drop=True)
        if "trans_date" in table.columns:
            table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d")
        if "monetary" in table.columns:
            table["monetary"] = table["monetary"].round(2)
        return table.rename(columns=self.DISPLAY_LABELS)

    def render(self, df=None):
        table = self.build_table(df)
        if table.empty:
            return "No matching records."
        return table.to_string(index=False)

    def show_table(self):
        print(self.render())
        print(f"\nRows: {len(self.build_table())}")

    def show_segment_statistics(self):
        if self._data.empty or "segment" not in self._data.columns:
            print("No segment statistics available.")
            return
        stats = self._data.groupby("segment").agg(
            store_count=("store_id", "nunique"),
            amount_total=("amount", "sum"),
        ).reset_index()
        total_stores = stats["store_count"].sum()
        total_amount = stats["amount_total"].sum()
        stats["store_ratio"] = (stats["store_count"] / total_stores).round(4) if total_stores else 0.0
        stats["amount_ratio"] = (stats["amount_total"] / total_amount).round(4) if total_amount else 0.0
        print(stats.sort_values("store_count", ascending=False).to_string(index=False))

    def _print_help(self):
        print(
            "Commands:\n"
            "  show                      - show the current filtered table\n"
            "  segment <name>            - filter by segment, e.g. segment High-Value Customer\n"
            "  dates <start> <end>       - filter by transaction date range (YYYY-MM-DD)\n"
            "  stats                     - show segment statistics\n"
            "  reset                     - clear all filters\n"
            "  help                      - show this help\n"
            "  quit                      - exit"
        )

    def run_interactive(self):
        """Interactive command loop with real-time filtered table updates."""
        print("Retail Brand High-Value Store Operations Analytics")
        self._print_help()
        self.show_table()
        while True:
            try:
                raw = input("\n> ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not raw:
                continue
            parts = raw.split()
            cmd = parts[0].lower()
            args = raw[len(parts[0]):].strip()

            if cmd in ("quit", "exit", "q"):
                break
            elif cmd == "help":
                self._print_help()
            elif cmd == "show":
                self.show_table()
            elif cmd == "segment":
                if not args:
                    print("Usage: segment <name>")
                    continue
                self.filter_by_segment(args)
                self.show_table()
            elif cmd == "dates":
                if len(parts) != 3:
                    print("Usage: dates <start YYYY-MM-DD> <end YYYY-MM-DD>")
                    continue
                try:
                    self.filter_by_date_range(parts[1], parts[2])
                except (ValueError, TypeError):
                    print("Invalid date format. Use YYYY-MM-DD.")
                    continue
                self.show_table()
            elif cmd == "stats":
                self.show_segment_statistics()
            elif cmd == "reset":
                self.reset_filters()
                self.show_table()
            else:
                print(f"Unknown command: {cmd}. Type 'help' for the command list.")
