"""Command-line tabular display and interactive filtering of processed results."""

import pandas as pd


class DataDisplay:
    """Presents processed high-value store data as tables and supports interactive queries."""

    # (internal column, display label) in display order; detail link is the last column
    DISPLAY_COLUMNS = [
        ("biz_id", "Business Group"),
        ("trans_date", "Transaction Date"),
        ("store_id", "Store ID"),
        ("brand_name", "Brand"),
        ("org_path", "Org Path"),
        ("private_domain_type", "Private Domain Type"),
        ("segment", "RFM Segment"),
        ("monetary", "Avg Monthly Amount"),
        ("value_tag", "Value Tag"),
        ("detail_link", "Data Detail Link"),
    ]

    def __init__(self):
        self.processed = pd.DataFrame()
        self.current = pd.DataFrame()
        self.segment_filter = None
        self.start_date = None
        self.end_date = None

    # ------------------------------------------------------------- data loading
    def load_processed_data(self, df):
        data = df.copy()
        if "trans_date" in data.columns:
            data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        self.processed = data
        self.reset_filters()

    def reset_filters(self):
        self.segment_filter = None
        self.start_date = None
        self.end_date = None
        self.current = self.processed.copy()
        return self.current

    # ---------------------------------------------------------------- filtering
    def filter_data(self, segment=None, start_date=None, end_date=None):
        """Filter by segment type and/or transaction date range (inclusive). Returns filtered DataFrame."""
        df = self.processed
        seg = None if segment is None or str(segment).strip().lower() in ("", "all") else str(segment).strip()
        start = None if not start_date or str(start_date).strip().lower() == "all" else str(start_date).strip()
        end = None if not end_date or str(end_date).strip().lower() == "all" else str(end_date).strip()

        if seg is not None and not df.empty:
            df = df[df["segment"].astype(str).str.lower() == seg.lower()]
        if start is not None and not df.empty:
            df = df[df["trans_date"] >= pd.to_datetime(start)]
        if end is not None and not df.empty:
            df = df[df["trans_date"] <= pd.to_datetime(end)]

        self.segment_filter = seg
        self.start_date = start
        self.end_date = end
        self.current = df.copy()
        return self.current

    # ------------------------------------------------------------------ tables
    def build_table(self, df=None):
        source = self.current if df is None else df
        labels = [label for _, label in self.DISPLAY_COLUMNS]
        if source is None or source.empty:
            return pd.DataFrame(columns=labels)

        table = source.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort")
        out = table[[col for col, _ in self.DISPLAY_COLUMNS]].copy()
        out["trans_date"] = pd.to_datetime(out["trans_date"]).dt.strftime("%Y-%m-%d")
        out["monetary"] = out["monetary"].astype(float).round(2)
        out = out.rename(columns=dict(self.DISPLAY_COLUMNS))
        return out.reset_index(drop=True)

    def show_table(self, df=None):
        table = self.build_table(df)
        print(f"Rows: {len(table)}")
        if table.empty:
            print("No matching records.")
        else:
            print(table.to_string(index=False))

    # -------------------------------------------------------------- statistics
    def segment_statistics(self, df=None):
        """Store count proportion and transaction amount contribution proportion per segment."""
        source = self.processed if df is None else df
        columns = ["segment", "store_count", "store_ratio", "amount_total", "amount_ratio"]
        if source is None or source.empty:
            return pd.DataFrame(columns=columns)

        total_stores = source["store_id"].nunique()
        total_amount = float(source["amount"].sum())
        grouped = (
            source.groupby("segment")
            .agg(store_count=("store_id", "nunique"), amount_total=("amount", "sum"))
            .reset_index()
        )
        grouped["store_ratio"] = grouped["store_count"] / total_stores if total_stores else 0.0
        grouped["amount_ratio"] = grouped["amount_total"] / total_amount if total_amount else 0.0
        grouped = grouped.sort_values("store_count", ascending=False).reset_index(drop=True)
        return grouped[columns]

    def show_segment_statistics(self, df=None):
        stats = self.segment_statistics(df)
        if stats.empty:
            print("No segment statistics available.")
            return
        view = stats.copy()
        view["store_ratio"] = (view["store_ratio"] * 100).round(2).astype(str) + "%"
        view["amount_ratio"] = (view["amount_ratio"] * 100).round(2).astype(str) + "%"
        view["amount_total"] = view["amount_total"].round(2)
        print(view.to_string(index=False))

    # ------------------------------------------------------ interactive session
    HELP_TEXT = (
        "Commands:\n"
        "  help                       show this help\n"
        "  show                       show the table with current filters\n"
        "  segments                   list segment types with statistics\n"
        "  segment <name|all>         filter by segment type (e.g. segment High-Value Customer)\n"
        "  dates <start> <end>        filter by date range YYYY-MM-DD (use 'all' for open bound)\n"
        "  reset                      clear all filters\n"
        "  quit                       exit"
    )

    def _apply_filters(self):
        return self.filter_data(self.segment_filter, self.start_date, self.end_date)

    def run_interactive(self, input_func=input, output_func=print):
        output_func("Interactive query mode. Type 'help' for commands.")
        self._apply_filters()
        self._print_table(output_func)

        while True:
            try:
                raw = input_func("query> ")
            except (EOFError, KeyboardInterrupt):
                output_func("")
                break
            if raw is None:
                break
            parts = raw.strip().split(maxsplit=1)
            if not parts:
                continue
            cmd = parts[0].lower()
            arg = parts[1].strip() if len(parts) > 1 else ""

            if cmd in ("quit", "exit", "q"):
                break
            elif cmd == "help":
                output_func(self.HELP_TEXT)
            elif cmd == "show":
                self._print_table(output_func)
            elif cmd == "segments":
                self._print_stats(output_func)
            elif cmd == "segment":
                if not arg:
                    output_func("Usage: segment <name|all>")
                    continue
                valid = set(self.processed["segment"].astype(str).unique()) if not self.processed.empty else set()
                if arg.lower() != "all" and arg.lower() not in {v.lower() for v in valid}:
                    output_func(f"Unknown segment '{arg}'. Available: {', '.join(sorted(valid))}")
                    continue
                self.segment_filter = None if arg.lower() == "all" else arg
                self._apply_filters()
                self._print_table(output_func)
            elif cmd == "dates":
                dates = arg.split()
                if len(dates) != 2:
                    output_func("Usage: dates <start YYYY-MM-DD> <end YYYY-MM-DD>  (use 'all' for open bound)")
                    continue
                try:
                    for d in dates:
                        if d.lower() != "all":
                            pd.to_datetime(d, format="%Y-%m-%d")
                except (ValueError, TypeError):
                    output_func("Invalid date format, expected YYYY-MM-DD.")
                    continue
                self.start_date = None if dates[0].lower() == "all" else dates[0]
                self.end_date = None if dates[1].lower() == "all" else dates[1]
                self._apply_filters()
                self._print_table(output_func)
            elif cmd == "reset":
                self.reset_filters()
                self._apply_filters()
                self._print_table(output_func)
            else:
                output_func(f"Unknown command '{cmd}'. Type 'help' for commands.")

    def _print_table(self, output_func):
        table = self.build_table(self.current)
        output_func(
            f"Filters -> segment: {self.segment_filter or 'all'}, "
            f"start: {self.start_date or 'all'}, end: {self.end_date or 'all'}"
        )
        output_func(f"Rows: {len(table)}")
        output_func(table.to_string(index=False) if not table.empty else "No matching records.")

    def _print_stats(self, output_func):
        stats = self.segment_statistics(self.processed)
        if stats.empty:
            output_func("No segment statistics available.")
            return
        view = stats.copy()
        view["store_ratio"] = (view["store_ratio"] * 100).round(2).astype(str) + "%"
        view["amount_ratio"] = (view["amount_ratio"] * 100).round(2).astype(str) + "%"
        view["amount_total"] = view["amount_total"].round(2)
        output_func(view.to_string(index=False))
