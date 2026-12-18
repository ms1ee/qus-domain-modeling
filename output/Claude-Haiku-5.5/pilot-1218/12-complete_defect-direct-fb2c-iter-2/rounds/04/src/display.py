"""Command-line display and interactive querying of processed store analytics."""

import pandas as pd


class DataDisplay:
    """Presents processed analytics in tabular form with interactive filtering."""

    SEGMENTS = [
        "High-Value Customer",
        "Important Retention Customer",
        "Important Development Customer",
        "Important Recovery Customer",
        "General Value Customer",
        "General Retained Customer",
        "General Development Customer",
        "General New Customer",
    ]

    # Internal column name -> displayed header; detail link is always the last column
    DISPLAY_COLUMNS = [
        ("biz_id", "biz_id"),
        ("trans_date", "trans_date"),
        ("store_id", "store_id"),
        ("brand_name", "brand_name"),
        ("org_path", "org_path"),
        ("private_domain_type", "private_domain_type"),
        ("segment", "rfm_segment"),
        ("avg_monthly_amount", "avg_monthly_amount"),
        ("value_tag", "value_tag"),
        ("detail_link", "Data Detail Link"),
    ]

    def __init__(self):
        self.data = self._empty_table()
        self.segment_filter = None
        self.date_range = None

    # ------------------------------------------------------------------ #
    # Loading
    # ------------------------------------------------------------------ #
    def _empty_table(self):
        cols = [src for src, _ in self.DISPLAY_COLUMNS] + ["amount"]
        return pd.DataFrame(columns=cols)

    def _build_table(self, df):
        if df is None or len(df) == 0:
            return self._empty_table()
        d = df.copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"], errors="coerce")
        if "monetary" in d.columns:
            d["avg_monthly_amount"] = d["monetary"]
        if "amount" not in d.columns:
            d["amount"] = float("nan")
        if "biz_id" in d.columns and "trans_date" in d.columns:
            d = d.sort_values(["biz_id", "trans_date"], kind="mergesort")
        table = pd.DataFrame(index=d.index)
        for src, _ in self.DISPLAY_COLUMNS:
            table[src] = d[src] if src in d.columns else ""
        table["amount"] = d["amount"]
        return table.reset_index(drop=True)

    def load_processed_data(self, df):
        """Load the processed DataFrame and print the full table."""
        self.data = self._build_table(df)
        self.segment_filter = None
        self.date_range = None
        self.print_table(self.data)

    # ------------------------------------------------------------------ #
    # Filtering
    # ------------------------------------------------------------------ #
    def filter_by_segment(self, segment, df=None):
        d = self.data if df is None else df
        target = str(segment).strip().lower()
        mask = d["segment"].astype(str).str.strip().str.lower().eq(target)
        return d[mask].copy()

    def filter_by_date_range(self, start, end, df=None):
        d = self.data if df is None else df
        start_ts = pd.to_datetime(start)
        end_ts = pd.to_datetime(end)
        dates = pd.to_datetime(d["trans_date"], errors="coerce").dt.normalize()
        mask = (dates >= start_ts.normalize()) & (dates <= end_ts.normalize())
        return d[mask].copy()

    def current_view(self):
        d = self.data
        if self.segment_filter:
            d = self.filter_by_segment(self.segment_filter, d)
        if self.date_range:
            d = self.filter_by_date_range(self.date_range[0], self.date_range[1], d)
        return d

    # ------------------------------------------------------------------ #
    # Statistics
    # ------------------------------------------------------------------ #
    def segment_statistics(self, df=None):
        """Store-count and transaction-amount proportions per segment type."""
        d = self.data if df is None else df
        cols = ["segment", "store_count", "store_ratio", "amount_total", "amount_ratio"]
        if d is None or len(d) == 0:
            return pd.DataFrame(columns=cols)

        total_stores = d["store_id"].nunique()
        amounts = pd.to_numeric(d["amount"], errors="coerce")
        total_amount = float(amounts.sum())
        rows = []
        for seg, g in d.groupby("segment"):
            store_count = int(g["store_id"].nunique())
            amount_total = float(pd.to_numeric(g["amount"], errors="coerce").sum())
            rows.append(
                {
                    "segment": seg,
                    "store_count": store_count,
                    "store_ratio": store_count / total_stores if total_stores else 0.0,
                    "amount_total": amount_total,
                    "amount_ratio": amount_total / total_amount if total_amount else 0.0,
                }
            )
        result = pd.DataFrame(rows, columns=cols)
        return result.sort_values("store_count", ascending=False).reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # Rendering
    # ------------------------------------------------------------------ #
    def render_table(self, df=None):
        d = self.current_view() if df is None else df
        if d is None or len(d) == 0:
            return "No records match the current filters."
        out = d[[src for src, _ in self.DISPLAY_COLUMNS]].copy()
        out["trans_date"] = pd.to_datetime(out["trans_date"], errors="coerce").dt.strftime("%Y-%m-%d")

        def fmt_amount(v):
            try:
                return f"{float(v):,.2f}"
            except (TypeError, ValueError):
                return ""

        out["avg_monthly_amount"] = out["avg_monthly_amount"].map(fmt_amount)
        out = out.rename(columns={src: label for src, label in self.DISPLAY_COLUMNS})
        return out.to_string(index=False)

    def print_table(self, df=None):
        print(self.render_table(df))

    def print_statistics(self, df=None):
        stats = self.segment_statistics(df)
        if stats.empty:
            print("No segment statistics available.")
            return
        show = stats.copy()
        show["store_ratio"] = show["store_ratio"].map(lambda v: f"{v:.2%}")
        show["amount_total"] = show["amount_total"].map(lambda v: f"{v:,.2f}")
        show["amount_ratio"] = show["amount_ratio"].map(lambda v: f"{v:.2%}")
        print(show.to_string(index=False))

    # ------------------------------------------------------------------ #
    # Interaction
    # ------------------------------------------------------------------ #
    def _print_menu(self):
        print("\nCommands:")
        print("  1 - show table (with active filters)")
        print("  2 - filter by segment type")
        print("  3 - filter by date range (YYYY-MM-DD YYYY-MM-DD)")
        print("  4 - segment statistics")
        print("  5 - clear filters")
        print("  0 - quit")
        print("Segment types:")
        for i, seg in enumerate(self.SEGMENTS, start=1):
            print(f"  {i}. {seg}")

    def _ask_segment(self, input_func):
        raw = input_func("Enter segment number or name (blank to cancel): ").strip()
        if not raw:
            return None
        if raw.isdigit() and 1 <= int(raw) <= len(self.SEGMENTS):
            return self.SEGMENTS[int(raw) - 1]
        for seg in self.SEGMENTS:
            if seg.lower() == raw.lower():
                return seg
        print("Unknown segment type.")
        return None

    def _ask_date_range(self, input_func):
        raw = input_func("Enter start and end date (YYYY-MM-DD YYYY-MM-DD), blank to cancel: ").strip()
        if not raw:
            return None
        parts = raw.replace(",", " ").split()
        if len(parts) != 2:
            print("Please provide exactly two dates.")
            return None
        try:
            start = pd.to_datetime(parts[0], format="%Y-%m-%d")
            end = pd.to_datetime(parts[1], format="%Y-%m-%d")
        except (ValueError, TypeError):
            print("Invalid date format. Use YYYY-MM-DD.")
            return None
        if start > end:
            print("Start date must not be later than end date.")
            return None
        return (start, end)

    def run_interactive(self, input_func=input):
        """Interactive loop for filtering the table by segment type or date range."""
        self._print_menu()
        while True:
            try:
                choice = input_func("\nSelect command: ").strip()
            except EOFError:
                break
            if choice == "0":
                break
            elif choice == "1":
                self.print_table(self.current_view())
            elif choice == "2":
                seg = self._ask_segment(input_func)
                if seg:
                    self.segment_filter = seg
                    self.print_table(self.current_view())
            elif choice == "3":
                rng = self._ask_date_range(input_func)
                if rng:
                    self.date_range = rng
                    self.print_table(self.current_view())
            elif choice == "4":
                self.print_statistics(self.current_view())
            elif choice == "5":
                self.segment_filter = None
                self.date_range = None
                self.print_table(self.data)
            else:
                print("Unknown command.")
                self._print_menu()
        print("Exiting.")
