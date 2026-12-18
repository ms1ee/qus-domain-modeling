"""Command-line display and interactive query for processed store analytics data."""

import pandas as pd


class DataDisplay:
    """Renders processed data as tables and supports interactive filtering."""

    COLUMN_LABELS = {
        "biz_id": "Business Group",
        "trans_date": "Transaction Date",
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
        self.data = pd.DataFrame()
        self.segment_filter = None
        self.start_date = None
        self.end_date = None

    # ------------------------------------------------------------------
    # Loading and immediate display
    # ------------------------------------------------------------------
    def load_processed_data(self, df, output_func=print):
        if df is None:
            raise ValueError("df must not be None")
        data = df.copy()
        if "trans_date" in data.columns:
            data["trans_date"] = pd.to_datetime(data["trans_date"])
        sort_cols = [c for c in ["biz_id", "trans_date"] if c in data.columns]
        if sort_cols:
            data = data.sort_values(sort_cols, kind="mergesort")
        self.data = data.reset_index(drop=True)

        output_func("High-Value Store Operations Report")
        output_func(self.render_table(self.data))
        return self.data

    # ------------------------------------------------------------------
    # Filtering
    # ------------------------------------------------------------------
    def get_segment_types(self):
        if self.data.empty or "segment" not in self.data.columns:
            return []
        return sorted(self.data["segment"].dropna().unique().tolist())

    def filter_by_segment(self, segment, df=None):
        base = self.data if df is None else df
        if not segment:
            return base
        return base[base["segment"].str.strip().str.lower() == segment.strip().lower()]

    def filter_by_date_range(self, start=None, end=None, df=None):
        base = self.data if df is None else df
        if start is not None and str(start).strip() != "":
            base = base[base["trans_date"] >= pd.to_datetime(start)]
        if end is not None and str(end).strip() != "":
            end_exclusive = pd.to_datetime(end) + pd.Timedelta(days=1)
            base = base[base["trans_date"] < end_exclusive]
        return base

    def apply_filters(self):
        result = self.data
        if self.segment_filter:
            result = self.filter_by_segment(self.segment_filter, df=result)
        if self.start_date or self.end_date:
            result = self.filter_by_date_range(self.start_date, self.end_date, df=result)
        return result

    # ------------------------------------------------------------------
    # Table rendering
    # ------------------------------------------------------------------
    def build_table(self, df=None):
        base = self.apply_filters() if df is None else df
        columns = [c for c in self.COLUMN_LABELS if c in base.columns]
        table = base[columns].copy()
        if "trans_date" in table.columns:
            table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d")
        if "monetary" in table.columns:
            table["monetary"] = table["monetary"].astype(float).round(2)
        table = table.rename(columns=self.COLUMN_LABELS)
        return table.reset_index(drop=True)

    def render_table(self, df=None):
        table = self.build_table(df)
        if table.empty:
            return "No records match the current criteria."
        return table.to_string(index=False, max_colwidth=None)

    def segment_statistics(self):
        columns = ["segment", "store_count", "store_ratio", "total_amount", "amount_ratio"]
        if self.data.empty or "segment" not in self.data.columns:
            return pd.DataFrame(columns=columns)

        total_stores = self.data["store_id"].nunique()
        total_amount = float(self.data["amount"].sum())
        stats = self.data.groupby("segment").agg(
            store_count=("store_id", "nunique"),
            total_amount=("amount", "sum"),
        ).reset_index()
        stats["store_ratio"] = stats["store_count"] / total_stores if total_stores else 0.0
        stats["amount_ratio"] = (
            stats["total_amount"] / total_amount if total_amount else 0.0
        )
        stats["store_ratio"] = stats["store_ratio"].round(4)
        stats["amount_ratio"] = stats["amount_ratio"].round(4)
        stats["total_amount"] = stats["total_amount"].round(2)
        return stats[columns].sort_values("store_count", ascending=False).reset_index(drop=True)

    def render_segment_statistics(self):
        stats = self.segment_statistics()
        if stats.empty:
            return "No segment statistics available."
        display = stats.copy()
        display["store_ratio"] = (display["store_ratio"] * 100).map(lambda v: f"{v:.2f}%")
        display["amount_ratio"] = (display["amount_ratio"] * 100).map(lambda v: f"{v:.2f}%")
        return display.to_string(index=False)

    # ------------------------------------------------------------------
    # Interactive query
    # ------------------------------------------------------------------
    def _print_status(self, output_func):
        result = self.apply_filters()
        output_func("")
        output_func(
            f"Filters -> segment: {self.segment_filter or 'ALL'} | "
            f"start: {self.start_date or '-'} | end: {self.end_date or '-'} | "
            f"rows: {len(result)}"
        )
        output_func(self.render_table(result))

    def run_interactive(self, input_func=input, output_func=print):
        if self.data.empty:
            output_func("No data loaded.")
            return

        menu = (
            "\nOptions:\n"
            "  1) Filter by segment type\n"
            "  2) Filter by date range (YYYY-MM-DD)\n"
            "  3) Clear all filters\n"
            "  4) Show segment statistics\n"
            "  0) Quit"
        )
        try:
            while True:
                self._print_status(output_func)
                output_func(menu)
                choice = input_func("Select option: ").strip()

                if choice == "0":
                    break
                elif choice == "1":
                    segments = self.get_segment_types()
                    output_func("Available segment types:")
                    for idx, seg in enumerate(segments, start=1):
                        output_func(f"  {idx}) {seg}")
                    output_func("  0) ALL (clear segment filter)")
                    entry = input_func("Enter number or segment name: ").strip()
                    if entry == "0" or entry.upper() == "ALL":
                        self.segment_filter = None
                    elif entry.isdigit() and 1 <= int(entry) <= len(segments):
                        self.segment_filter = segments[int(entry) - 1]
                    elif entry:
                        matches = [s for s in segments if s.lower() == entry.lower()]
                        if matches:
                            self.segment_filter = matches[0]
                        else:
                            output_func("Unknown segment type; filter unchanged.")
                elif choice == "2":
                    start = input_func("Start date (YYYY-MM-DD, blank for none): ").strip()
                    end = input_func("End date (YYYY-MM-DD, blank for none): ").strip()
                    try:
                        if start:
                            pd.to_datetime(start)
                        if end:
                            pd.to_datetime(end)
                        self.start_date = start or None
                        self.end_date = end or None
                    except (ValueError, TypeError):
                        output_func("Invalid date format; filter unchanged.")
                elif choice == "3":
                    self.segment_filter = None
                    self.start_date = None
                    self.end_date = None
                elif choice == "4":
                    output_func(self.render_segment_statistics())
                else:
                    output_func("Unknown option.")
        except (EOFError, KeyboardInterrupt):
            output_func("\nExiting.")
