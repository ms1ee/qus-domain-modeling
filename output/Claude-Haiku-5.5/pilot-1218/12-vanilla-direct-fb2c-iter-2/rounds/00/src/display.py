"""Command-line display and interactive querying of processed store analytics."""

import pandas as pd


class DataDisplay:
    """Presents processed analytics as tables and supports interactive filtering."""

    SEGMENT_TYPES = [
        "High-Value Customer",
        "Important Retention Customer",
        "Important Development Customer",
        "Important Recovery Customer",
        "General Value Customer",
        "General Retained Customer",
        "General Development Customer",
        "General New Customer",
    ]

    # Internal column -> display header, in display order
    DISPLAY_COLUMNS = [
        ("biz_id", "Biz ID"),
        ("trans_date", "Trans Date"),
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
        self._df = None
        self._segment_filter = None
        self._date_start = None
        self._date_end = None

    # ------------------------------------------------------------------
    # Loading and filtering
    # ------------------------------------------------------------------
    def load_processed_data(self, df):
        self._df = df.copy() if df is not None else pd.DataFrame()
        if not self._df.empty and "trans_date" in self._df.columns:
            self._df["trans_date"] = pd.to_datetime(self._df["trans_date"])
        self.reset_filters()

    def reset_filters(self):
        self._segment_filter = None
        self._date_start = None
        self._date_end = None

    def filter_by_segment(self, segment):
        """Set segment filter (case-insensitive). Pass None to clear."""
        if segment is None or str(segment).strip() == "":
            self._segment_filter = None
            return self.current_view()
        target = str(segment).strip().lower()
        matches = [s for s in self.SEGMENT_TYPES if s.lower() == target]
        if not matches:
            raise ValueError(f"Unknown segment type: {segment}")
        self._segment_filter = matches[0]
        return self.current_view()

    def filter_by_date_range(self, start=None, end=None):
        """Set date range filter (inclusive, YYYY-MM-DD). Pass None for open ends."""
        self._date_start = pd.to_datetime(start) if start else None
        self._date_end = pd.to_datetime(end) if end else None
        if self._date_start is not None and self._date_end is not None:
            if self._date_start > self._date_end:
                raise ValueError("Start date must not be later than end date")
        return self.current_view()

    def current_view(self):
        if self._df is None or self._df.empty:
            return pd.DataFrame()
        d = self._df
        if self._segment_filter is not None:
            d = d[d["segment"] == self._segment_filter]
        if self._date_start is not None:
            d = d[d["trans_date"] >= self._date_start]
        if self._date_end is not None:
            d = d[d["trans_date"] <= self._date_end]
        return d.reset_index(drop=True)

    # ------------------------------------------------------------------
    # Statistics
    # ------------------------------------------------------------------
    def segment_statistics(self):
        """Store count proportion and transaction amount contribution per segment."""
        cols = ["segment", "store_count", "store_ratio", "total_amount", "amount_ratio"]
        if self._df is None or self._df.empty:
            return pd.DataFrame(columns=cols)

        df = self._df
        stores = df.drop_duplicates("store_id")[["store_id", "segment"]]
        store_cnt = stores.groupby("segment")["store_id"].nunique()
        amount = df.groupby("segment")["amount"].sum()

        res = pd.concat(
            [store_cnt.rename("store_count"), amount.rename("total_amount")], axis=1
        ).reindex(self.SEGMENT_TYPES).fillna(0)

        total_stores = res["store_count"].sum()
        total_amount = res["total_amount"].sum()
        res["store_ratio"] = res["store_count"] / total_stores if total_stores else 0.0
        res["amount_ratio"] = res["total_amount"] / total_amount if total_amount else 0.0
        res["store_count"] = res["store_count"].astype(int)

        res.index.name = "segment"
        res = res.reset_index()
        res["store_ratio"] = res["store_ratio"].round(4)
        res["amount_ratio"] = res["amount_ratio"].round(4)
        return res[cols]

    # ------------------------------------------------------------------
    # Rendering
    # ------------------------------------------------------------------
    def build_table(self, df=None):
        if df is None:
            df = self.current_view()
        if df is None or df.empty:
            return "No records to display."

        view = pd.DataFrame(index=df.index)
        for col, header in self.DISPLAY_COLUMNS:
            if col not in df.columns:
                view[header] = ""
                continue
            series = df[col]
            if col == "trans_date":
                series = pd.to_datetime(series).dt.strftime("%Y-%m-%d")
            elif col == "monetary":
                series = series.astype(float).round(2)
            view[header] = series.astype(str) if col == "detail_link" else series
        return view.to_string(index=False)

    def display_table(self, df=None):
        text = self.build_table(df)
        print(text)
        return text

    def _print_stats(self, output_func):
        stats = self.segment_statistics()
        output_func(stats.to_string(index=False) if not stats.empty else "No records.")

    # ------------------------------------------------------------------
    # Interactive session
    # ------------------------------------------------------------------
    def run_interactive(self, input_func=input, output_func=print):
        menu = (
            "\n=== Store Operations Query ===\n"
            "1. Show all records\n"
            "2. Filter by RFM segment type\n"
            "3. Filter by date range (YYYY-MM-DD)\n"
            "4. Show segment statistics\n"
            "5. Reset filters\n"
            "0. Exit"
        )
        while True:
            output_func(menu)
            try:
                choice = str(input_func("Select an option: ")).strip()
            except (EOFError, KeyboardInterrupt):
                output_func("\nExiting.")
                break

            try:
                if choice == "0":
                    output_func("Exiting.")
                    break
                elif choice == "1":
                    self.reset_filters()
                    self._show(output_func)
                elif choice == "2":
                    output_func("Segment types:")
                    for i, s in enumerate(self.SEGMENT_TYPES, 1):
                        output_func(f"  {i}. {s}")
                    value = input_func("Enter segment name (blank to clear): ")
                    self.filter_by_segment(value)
                    self._show(output_func)
                elif choice == "3":
                    start = input_func("Start date (YYYY-MM-DD, blank for none): ").strip()
                    end = input_func("End date (YYYY-MM-DD, blank for none): ").strip()
                    self.filter_by_date_range(start or None, end or None)
                    self._show(output_func)
                elif choice == "4":
                    self._print_stats(output_func)
                elif choice == "5":
                    self.reset_filters()
                    self._show(output_func)
                else:
                    output_func("Invalid option, please try again.")
            except ValueError as exc:
                output_func(f"Error: {exc}")

    def _show(self, output_func):
        view = self.current_view()
        output_func(f"Records: {len(view)}")
        output_func(self.build_table(view))
