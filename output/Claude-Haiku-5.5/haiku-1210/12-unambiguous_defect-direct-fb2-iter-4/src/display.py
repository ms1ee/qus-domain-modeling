"""Command-line display and interactive querying of processed store data."""

import pandas as pd


class DataDisplay:
    """Shows processed results as tables and supports interactive filtering."""

    TABLE_COLUMNS = [
        "biz_id",
        "trans_date",
        "store_id",
        "brand_name",
        "org_path",
        "private_domain_type",
        "segment",
        "avg_monthly_amount",
        "value_tag",
        "detail_link",
    ]

    HELP_TEXT = (
        "Commands:\n"
        "  show                       show the current filtered table\n"
        "  segments                   list available RFM segment types\n"
        "  segment <name>             filter by segment type (e.g. High-Value Customer)\n"
        "  dates <start> <end>        filter by transaction date range (YYYY-MM-DD)\n"
        "  stats                      segment store-count and amount proportions\n"
        "  reset                      clear all filters\n"
        "  help                       show this help\n"
        "  quit                       exit\n"
    )

    def __init__(self):
        self._data = pd.DataFrame()
        self._segment = None
        self._start = None
        self._end = None

    # ------------------------------------------------------------------ #
    # Loading and filtering
    # ------------------------------------------------------------------ #
    def load_processed_data(self, df):
        self._data = df.copy() if df is not None else pd.DataFrame()
        self._segment = None
        self._start = None
        self._end = None

    def _source(self, df=None):
        return self._data if df is None else df

    def filter_by_segment(self, segment, df=None):
        base = self._source(df)
        if base.empty or "segment" not in base.columns:
            return base.iloc[0:0]
        return base[base["segment"] == segment]

    def filter_by_date_range(self, start=None, end=None, df=None):
        base = self._source(df)
        if base.empty or "trans_date" not in base.columns:
            return base.iloc[0:0]
        dates = pd.to_datetime(base["trans_date"])
        mask = pd.Series(True, index=base.index)
        if start is not None:
            mask &= dates >= pd.Timestamp(start)
        if end is not None:
            mask &= dates <= pd.Timestamp(end)
        return base[mask]

    def _current_view(self):
        view = self._data
        if self._segment is not None:
            view = self.filter_by_segment(self._segment, df=view)
        if self._start is not None or self._end is not None:
            view = self.filter_by_date_range(self._start, self._end, df=view)
        return view

    # ------------------------------------------------------------------ #
    # Table building and statistics
    # ------------------------------------------------------------------ #
    def build_table(self, df=None):
        base = self._source(df)
        if base.empty:
            return pd.DataFrame(columns=self.TABLE_COLUMNS)

        table = base.copy()
        table["trans_date"] = pd.to_datetime(table["trans_date"])
        table = table.sort_values(["biz_id", "trans_date"], kind="mergesort")
        table["avg_monthly_amount"] = table["monetary"].astype(float).round(2)
        table["trans_date"] = table["trans_date"].dt.strftime("%Y-%m-%d")
        return table[self.TABLE_COLUMNS].reset_index(drop=True)

    def segment_statistics(self, df=None):
        base = self._source(df)
        columns = ["segment", "store_count", "store_share_pct", "amount_total", "amount_share_pct"]
        if base.empty:
            return pd.DataFrame(columns=columns)

        total_stores = base["store_id"].nunique()
        total_amount = float(base["amount"].sum())
        grouped = base.groupby("segment").agg(
            store_count=("store_id", "nunique"),
            amount_total=("amount", "sum"),
        ).reset_index()
        grouped["store_share_pct"] = (grouped["store_count"] / total_stores * 100).round(2)
        grouped["amount_total"] = grouped["amount_total"].round(2)
        grouped["amount_share_pct"] = (
            grouped["amount_total"] / total_amount * 100 if total_amount else 0.0
        )
        grouped["amount_share_pct"] = grouped["amount_share_pct"].round(2)
        grouped = grouped.sort_values("store_share_pct", ascending=False)
        return grouped[columns].reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # Printing
    # ------------------------------------------------------------------ #
    def show(self, df=None):
        table = self.build_table(self._current_view() if df is None else df)
        if table.empty:
            print("No records match the current filters.")
            return
        print(table.to_string(index=False, max_colwidth=None))
        print(f"\nRows: {len(table)}")

    def _print_stats(self):
        stats = self.segment_statistics(self._current_view())
        if stats.empty:
            print("No statistics available.")
            return
        print(stats.to_string(index=False))

    def _segment_names(self):
        if self._data.empty or "segment" not in self._data.columns:
            return []
        return sorted(self._data["segment"].dropna().unique().tolist())

    # ------------------------------------------------------------------ #
    # Interactive loop
    # ------------------------------------------------------------------ #
    def run_interactive(self):
        print(self.HELP_TEXT)
        self.show()
        while True:
            try:
                raw = input("query> ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not raw:
                continue

            cmd, _, arg = raw.partition(" ")
            cmd = cmd.lower()
            arg = arg.strip()

            if cmd in ("quit", "exit", "q"):
                break
            elif cmd == "help":
                print(self.HELP_TEXT)
            elif cmd == "show":
                self.show()
            elif cmd == "segments":
                names = self._segment_names()
                print("\n".join(names) if names else "No segments available.")
            elif cmd == "segment":
                self._handle_segment(arg)
            elif cmd == "dates":
                self._handle_dates(arg)
            elif cmd == "stats":
                self._print_stats()
            elif cmd == "reset":
                self._segment = None
                self._start = None
                self._end = None
                self.show()
            else:
                print(f"Unknown command: {cmd}. Type 'help' for the command list.")

    def _handle_segment(self, arg):
        if not arg:
            print("Usage: segment <name>")
            return
        names = self._segment_names()
        matched = [n for n in names if n.lower() == arg.lower()]
        if not matched:
            print(f"Unknown segment '{arg}'. Available segments:")
            for n in names:
                print(f"  - {n}")
            return
        self._segment = matched[0]
        self.show()

    def _handle_dates(self, arg):
        parts = arg.split()
        if len(parts) != 2:
            print("Usage: dates <start YYYY-MM-DD> <end YYYY-MM-DD>")
            return
        try:
            start = pd.Timestamp(parts[0])
            end = pd.Timestamp(parts[1])
        except (ValueError, TypeError):
            print("Invalid date format. Use YYYY-MM-DD.")
            return
        if start > end:
            print("Start date must not be later than end date.")
            return
        self._start = start
        self._end = end
        self.show()
