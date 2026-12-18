"""Command-line table display, statistics and interactive querying."""

import pandas as pd


TABLE_COLUMNS = [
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

HELP_TEXT = """Commands:
  help                     Show this help
  segments                 List segment types with record counts
  stats                    Show segment statistics
  segment <name>           Filter by segment type (use 'segment all' to clear)
  dates <start> <end>      Filter by transaction date range, YYYY-MM-DD (use 'dates all' to clear)
  reset                    Clear all filters
  show                     Show the current filtered table
  quit                     Exit"""


class DataDisplay:
    """Presents processed analytics data as tables and supports interactive filtering."""

    def __init__(self):
        self.processed_df = None
        self.view_df = None
        self.segment_filter = None
        self.date_filter = None

    def load_processed_data(self, df):
        if df is None:
            raise ValueError("Processed data must not be None.")
        self.processed_df = df.copy()
        self.view_df = self.processed_df.copy()
        self.segment_filter = None
        self.date_filter = None

    def _require_data(self):
        if self.processed_df is None:
            raise ValueError("No processed data loaded. Call load_processed_data() first.")

    def _source(self, df=None):
        self._require_data()
        return self.processed_df if df is None else df

    # ------------------------------------------------------------ table output
    def build_table(self, df=None):
        """Return a display-ready table grouped by biz_id and trans_date."""
        data = self._source(df)
        labels = [COLUMN_LABELS[c] for c in TABLE_COLUMNS]
        if data is None or data.empty:
            return pd.DataFrame(columns=labels)
        cols = [c for c in TABLE_COLUMNS if c in data.columns]
        table = data.copy()
        table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d")
        sort_cols = [c for c in ["biz_id", "trans_date"] if c in table.columns]
        table = table.sort_values(sort_cols, kind="mergesort")[cols]
        if "monetary" in table.columns:
            table["monetary"] = pd.to_numeric(table["monetary"], errors="coerce").round(2)
        return table.rename(columns=COLUMN_LABELS).reset_index(drop=True)

    def display_table(self, df=None):
        table = self.build_table(df)
        print()
        if table.empty:
            print("No records to display.")
            return
        print(table.to_string(index=False))
        print(f"\nTotal rows: {len(table)}")

    # -------------------------------------------------------------- statistics
    def segment_statistics(self, df=None):
        """Store count and transaction amount share per segment type."""
        data = self._source(df)
        columns = ["segment", "store_count", "store_share_pct", "amount_total", "amount_share_pct"]
        if data is None or data.empty:
            return pd.DataFrame(columns=columns)
        total_stores = data["store_id"].nunique()
        total_amount = float(pd.to_numeric(data["amount"], errors="coerce").sum())
        grouped = data.groupby("segment").agg(
            store_count=("store_id", "nunique"),
            amount_total=("amount", "sum"),
        ).reset_index()
        grouped["store_share_pct"] = grouped["store_count"] / total_stores * 100.0
        if total_amount:
            grouped["amount_share_pct"] = grouped["amount_total"] / total_amount * 100.0
        else:
            grouped["amount_share_pct"] = 0.0
        grouped = grouped.sort_values("store_count", ascending=False, kind="mergesort")
        grouped = grouped.round(2).reset_index(drop=True)
        return grouped[columns]

    def display_statistics(self, df=None):
        stats = self.segment_statistics(df)
        print()
        print("Segment statistics:")
        if stats.empty:
            print("No records to summarize.")
            return
        print(stats.to_string(index=False))

    # --------------------------------------------------------------- filtering
    def filter_by_segment(self, segment, df=None):
        data = self._source(df)
        if data is None or data.empty:
            return data
        target = str(segment).strip().lower()
        mask = data["segment"].astype(str).str.strip().str.lower() == target
        return data[mask].copy()

    def filter_by_date_range(self, start=None, end=None, df=None):
        data = self._source(df)
        if data is None or data.empty:
            return data
        dates = pd.to_datetime(data["trans_date"]).dt.normalize()
        mask = pd.Series(True, index=data.index)
        if start is not None:
            mask &= dates >= pd.to_datetime(start).normalize()
        if end is not None:
            mask &= dates <= pd.to_datetime(end).normalize()
        return data[mask].copy()

    def _apply_filters(self):
        data = self._source()
        if self.segment_filter:
            data = self.filter_by_segment(self.segment_filter, data)
        if self.date_filter:
            start, end = self.date_filter
            data = self.filter_by_date_range(start, end, data)
        self.view_df = data

    def _status_text(self):
        seg = self.segment_filter if self.segment_filter else "all"
        if self.date_filter:
            start, end = self.date_filter
            date_text = f"{start.strftime('%Y-%m-%d')} to {end.strftime('%Y-%m-%d')}"
        else:
            date_text = "all"
        return f"Active filters -> segment: {seg}; dates: {date_text}"

    # ------------------------------------------------------------- interaction
    def interactive_session(self, input_func=input, output_func=print):
        self._require_data()
        output_func("Interactive mode. Type 'help' for commands.")
        self._apply_filters()
        self._show_view(output_func)
        while True:
            try:
                raw = input_func("query> ")
            except (EOFError, KeyboardInterrupt):
                output_func("")
                break
            line = (raw or "").strip()
            if not line:
                continue
            parts = line.split(maxsplit=1)
            cmd = parts[0].lower()
            arg = parts[1].strip() if len(parts) > 1 else ""

            if cmd in ("quit", "exit", "q"):
                break
            elif cmd == "help":
                output_func(HELP_TEXT)
            elif cmd == "segments":
                counts = self.processed_df.groupby("segment")["store_id"].nunique()
                output_func("Segment types (store counts):")
                for name, count in counts.sort_values(ascending=False).items():
                    output_func(f"  {name}: {count}")
            elif cmd == "stats":
                self.display_statistics()
            elif cmd == "segment":
                if not arg:
                    output_func("Usage: segment <name> | segment all")
                    continue
                if arg.lower() == "all":
                    self.segment_filter = None
                else:
                    self.segment_filter = arg
                self._apply_filters()
                self._show_view(output_func)
            elif cmd == "dates":
                tokens = arg.split()
                if len(tokens) == 1 and tokens[0].lower() == "all":
                    self.date_filter = None
                elif len(tokens) == 2:
                    try:
                        start = pd.to_datetime(tokens[0])
                        end = pd.to_datetime(tokens[1])
                    except (ValueError, TypeError):
                        output_func("Invalid date format. Use YYYY-MM-DD.")
                        continue
                    if start > end:
                        output_func("Start date must not be after end date.")
                        continue
                    self.date_filter = (start, end)
                else:
                    output_func("Usage: dates <start YYYY-MM-DD> <end YYYY-MM-DD> | dates all")
                    continue
                self._apply_filters()
                self._show_view(output_func)
            elif cmd == "reset":
                self.segment_filter = None
                self.date_filter = None
                self._apply_filters()
                self._show_view(output_func)
            elif cmd == "show":
                self._show_view(output_func)
            else:
                output_func(f"Unknown command: {cmd}. Type 'help' for commands.")

    def _show_view(self, output_func=print):
        output_func("")
        output_func(self._status_text())
        if self.view_df is None or self.view_df.empty:
            output_func("No records match the current filters.")
            return
        table = self.build_table(self.view_df)
        output_func(table.to_string(index=False))
        output_func(f"Total rows: {len(table)}")
