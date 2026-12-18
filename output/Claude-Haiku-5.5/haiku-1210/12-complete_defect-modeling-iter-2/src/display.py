"""Command-line display, filtering and interactive query of processed results."""

import pandas as pd


class DataDisplay:
    """Presents processed high-value store records as tables and supports queries."""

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
    REQUIRED_COLUMNS = [
        "biz_id",
        "trans_date",
        "store_id",
        "brand_name",
        "org_path",
        "private_domain_type",
        "amount",
        "segment",
        "monetary",
        "value_tag",
        "detail_link",
    ]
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
    HEADERS = {
        "biz_id": "Business Group",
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
    MENU = (
        "\n=== High-Value Store Operations Console ===\n"
        "1. Show all records\n"
        "2. Filter by segment type\n"
        "3. Filter by transaction date range\n"
        "4. Show segment statistics\n"
        "5. Reset filters\n"
        "0. Exit"
    )

    def __init__(self):
        self.data = None
        self.view = None

    def load_processed_data(self, df):
        """Load the output of DataProcessor.process_all()."""
        if df is None:
            raise ValueError("No processed data provided")
        missing = [c for c in self.REQUIRED_COLUMNS if c not in df.columns]
        if missing:
            raise ValueError(f"Processed data is missing columns: {missing}")
        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data = data.sort_values(["biz_id", "trans_date"], kind="mergesort")
        self.data = data.reset_index(drop=True)
        self.view = self.data.copy()

    # ------------------------------------------------------------- filtering
    def reset_filter(self):
        self._ensure_loaded()
        self.view = self.data.copy()
        return self.view

    def filter_by_segment(self, segment):
        """Filter the current view by RFM segment name (case-insensitive)."""
        self._ensure_loaded()
        target = str(segment).strip().lower()
        matched = [s for s in self.SEGMENTS if s.lower() == target]
        if not matched:
            raise ValueError(f"Unknown segment type: {segment}")
        self.view = self.view[self.view["segment"] == matched[0]].copy()
        return self.view

    def filter_by_date_range(self, start=None, end=None):
        """Filter the current view by transaction date (inclusive, YYYY-MM-DD)."""
        self._ensure_loaded()
        result = self.view
        if start:
            start_ts = pd.to_datetime(start, format="%Y-%m-%d")
            result = result[result["trans_date"] >= start_ts]
        if end:
            end_ts = pd.to_datetime(end, format="%Y-%m-%d")
            result = result[result["trans_date"] <= end_ts]
        self.view = result.copy()
        return self.view

    # ----------------------------------------------------------- statistics
    def segment_statistics(self, df=None):
        """Store count and transaction amount proportions for each segment type."""
        self._ensure_loaded()
        data = self.data if df is None else df
        columns = ["segment", "store_count", "store_pct", "transaction_amount", "amount_pct"]
        if data is None or data.empty:
            return pd.DataFrame(columns=columns)

        stores = data.drop_duplicates("store_id")
        store_counts = stores.groupby("segment")["store_id"].size()
        amounts = data.groupby("segment")["amount"].sum()
        stats = pd.DataFrame(
            {"store_count": store_counts, "transaction_amount": amounts}
        ).reindex(self.SEGMENTS).fillna(0)
        stats["store_count"] = stats["store_count"].astype(int)

        total_stores = stats["store_count"].sum()
        total_amount = stats["transaction_amount"].sum()
        stats["store_pct"] = (
            stats["store_count"] / total_stores * 100 if total_stores else 0.0
        ).round(2)
        stats["amount_pct"] = (
            stats["transaction_amount"] / total_amount * 100 if total_amount else 0.0
        ).round(2)
        stats["transaction_amount"] = stats["transaction_amount"].round(2)
        stats = stats.reset_index().rename(columns={"index": "segment"})
        return stats[columns]

    # -------------------------------------------------------------- display
    def format_table(self, df=None):
        """Render records as a text table, ordered by business group and date."""
        self._ensure_loaded()
        data = self.view if df is None else df
        if data is None or data.empty:
            return "No records match the current filter."

        table = data[self.TABLE_COLUMNS].copy()
        table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d")
        table["monetary"] = table["monetary"].astype(float).round(2)
        table = table.rename(columns=self.HEADERS)
        return table.to_string(index=False)

    def show_table(self, df=None, output_func=print):
        output_func(self.format_table(df))

    def show_statistics(self, output_func=print):
        stats = self.segment_statistics()
        output_func(stats.to_string(index=False))

    # ----------------------------------------------------------- interaction
    def run_interactive(self, input_func=input, output_func=print):
        """Interactive console loop for filtering and viewing results."""
        self._ensure_loaded()
        self.reset_filter()
        output_func(self.MENU)
        self.show_table(output_func=output_func)

        while True:
            choice = str(input_func("\nSelect an option: ")).strip()
            try:
                if choice == "0":
                    output_func("Exiting.")
                    break
                elif choice == "1":
                    self.reset_filter()
                    self.show_table(output_func=output_func)
                elif choice == "2":
                    output_func("Segment types:")
                    for idx, name in enumerate(self.SEGMENTS, start=1):
                        output_func(f"  {idx}. {name}")
                    selection = str(
                        input_func("Enter segment number or name: ")
                    ).strip()
                    if selection.isdigit() and 1 <= int(selection) <= len(self.SEGMENTS):
                        selection = self.SEGMENTS[int(selection) - 1]
                    self.reset_filter()
                    self.filter_by_segment(selection)
                    self.show_table(output_func=output_func)
                elif choice == "3":
                    start = str(input_func("Start date (YYYY-MM-DD, blank = none): ")).strip()
                    end = str(input_func("End date (YYYY-MM-DD, blank = none): ")).strip()
                    self.reset_filter()
                    self.filter_by_date_range(start or None, end or None)
                    self.show_table(output_func=output_func)
                elif choice == "4":
                    self.show_statistics(output_func=output_func)
                elif choice == "5":
                    self.reset_filter()
                    output_func("Filters reset.")
                    self.show_table(output_func=output_func)
                else:
                    output_func("Invalid option. Please choose from the menu.")
            except (ValueError, KeyError) as exc:
                output_func(f"Error: {exc}")

    def _ensure_loaded(self):
        if self.data is None:
            raise RuntimeError("No processed data loaded. Call load_processed_data() first.")
