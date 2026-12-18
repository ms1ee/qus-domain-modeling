"""Command-line tabular display and interactive query for processed store data."""

import pandas as pd


class DataDisplay:
    """Shows processed results as tables and supports interactive filtering."""

    TABLE_COLUMNS = [
        ("biz_id", "Business Group"),
        ("trans_date", "Trans Date"),
        ("store_id", "Store ID"),
        ("brand_name", "Brand"),
        ("org_path", "Org Structure"),
        ("private_domain_type", "Private Domain Type"),
        ("segment", "RFM Segment"),
        ("monetary", "Avg Monthly Amount"),
        ("value_tag", "Value Tag"),
        ("detail_link", "Data Detail Link"),
    ]

    MENU = (
        "\n=== High-Value Store Operations Analytics ===\n"
        "1. Show all records\n"
        "2. Filter by RFM segment\n"
        "3. Filter by transaction date range\n"
        "4. Show segment statistics\n"
        "5. Clear all filters\n"
        "0. Exit\n"
    )

    def __init__(self):
        self.data = pd.DataFrame()
        self.filtered = pd.DataFrame()
        self.segment_filter = None
        self.start_date = None
        self.end_date = None

    def load_processed_data(self, df):
        self.data = df.copy() if df is not None else pd.DataFrame()
        if not self.data.empty and "trans_date" in self.data.columns:
            self.data["trans_date"] = pd.to_datetime(self.data["trans_date"])
        self.reset_filters()

    def reset_filters(self):
        self.segment_filter = None
        self.start_date = None
        self.end_date = None
        self._apply_filters()
        return self.filtered

    def filter_by_segment(self, segment):
        self.segment_filter = segment.strip() if segment and segment.strip() else None
        self._apply_filters()
        return self.filtered

    def filter_by_date_range(self, start=None, end=None):
        self.start_date = self._parse_date(start)
        self.end_date = self._parse_date(end)
        self._apply_filters()
        return self.filtered

    @staticmethod
    def _parse_date(value):
        if value is None or str(value).strip() == "":
            return None
        return pd.to_datetime(str(value).strip())

    def _apply_filters(self):
        df = self.data
        if df.empty:
            self.filtered = df.copy()
            return
        mask = pd.Series(True, index=df.index)
        if self.segment_filter:
            mask &= df["segment"].astype(str).str.lower() == self.segment_filter.lower()
        if self.start_date is not None:
            mask &= df["trans_date"] >= self.start_date
        if self.end_date is not None:
            end_inclusive = self.end_date + pd.Timedelta(days=1) - pd.Timedelta(microseconds=1)
            mask &= df["trans_date"] <= end_inclusive
        self.filtered = (
            df[mask]
            .sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort")
            .reset_index(drop=True)
        )

    def format_table(self, df=None):
        """Return the given (or currently filtered) records as a text table."""
        if df is None:
            df = self.filtered
        if df is None or df.empty:
            return "No records match the current filters."
        out = pd.DataFrame(index=df.index)
        for col, label in self.TABLE_COLUMNS:
            if col not in df.columns:
                continue
            if col == "trans_date":
                out[label] = pd.to_datetime(df[col]).dt.strftime("%Y-%m-%d")
            elif col == "monetary":
                out[label] = pd.to_numeric(df[col], errors="coerce").round(2)
            else:
                out[label] = df[col]
        return out.to_string(index=False)

    def segment_statistics(self, df=None):
        """Store count proportion and amount contribution proportion per segment."""
        if df is None:
            df = self.filtered
        columns = ["store_count", "store_count_proportion", "amount", "amount_contribution_proportion"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        stores = df.drop_duplicates(subset=["store_id"])[["store_id", "segment"]]
        store_counts = stores.groupby("segment").size()
        amounts = df.groupby("segment")["amount"].sum()

        stats = pd.DataFrame({"store_count": store_counts, "amount": amounts}).fillna(0)
        total_stores = stats["store_count"].sum()
        total_amount = stats["amount"].sum()
        stats["store_count_proportion"] = (
            stats["store_count"] / total_stores if total_stores else 0.0
        )
        stats["amount_contribution_proportion"] = (
            stats["amount"] / total_amount if total_amount else 0.0
        )
        stats["store_count_proportion"] = stats["store_count_proportion"].round(4)
        stats["amount_contribution_proportion"] = stats["amount_contribution_proportion"].round(4)
        stats = stats.sort_values("store_count", ascending=False)
        return stats[columns].reset_index().rename(columns={"segment": "segment"})

    def format_statistics(self, df=None):
        stats = self.segment_statistics(df)
        if stats.empty:
            return "No segment statistics available."
        return stats.to_string(index=False)

    def run_interactive(self, input_func=input, output_func=print):
        """Interactive loop; filtered results are re-rendered after every query."""
        output_func(self.format_table())
        while True:
            output_func(self.MENU)
            try:
                choice = str(input_func("Select an option: ")).strip()
            except EOFError:
                break
            if choice == "0":
                break
            elif choice == "1":
                self.reset_filters()
                output_func(self.format_table())
            elif choice == "2":
                try:
                    segment = str(input_func("Segment name (e.g. High-Value Customer): "))
                except EOFError:
                    break
                self.filter_by_segment(segment)
                output_func(self.format_table())
            elif choice == "3":
                try:
                    start = str(input_func("Start date (YYYY-MM-DD, blank for none): "))
                    end = str(input_func("End date (YYYY-MM-DD, blank for none): "))
                    self.filter_by_date_range(start, end)
                except EOFError:
                    break
                except (ValueError, TypeError):
                    output_func("Invalid date format. Use YYYY-MM-DD.")
                    continue
                output_func(self.format_table())
            elif choice == "4":
                output_func(self.format_statistics())
            elif choice == "5":
                self.reset_filters()
                output_func(self.format_table())
            else:
                output_func("Unknown option, please try again.")
        output_func("Exiting.")
