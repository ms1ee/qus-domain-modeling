"""Command-line table display and interactive filtering of processed store data."""

import pandas as pd


class DataDisplay:
    """Holds processed data and renders filtered tables for the command line."""

    DISPLAY_COLUMNS = [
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
        "trans_date": "Transaction Date",
        "store_id": "Store ID",
        "brand_name": "Brand",
        "org_path": "Org Structure",
        "private_domain_type": "Private Domain Type",
        "segment": "RFM Segment",
        "monetary": "Avg Monthly Amount",
        "value_tag": "Value Tag",
        "detail_link": "Data Detail Link",
    }

    def __init__(self):
        self.processed_df = None
        self.segment_filter = None
        self.start_date = None
        self.end_date = None

    def load_processed_data(self, df):
        data = df.copy()
        if "trans_date" in data.columns:
            data["trans_date"] = pd.to_datetime(data["trans_date"])
            data = data.sort_values(["biz_id", "trans_date"], kind="mergesort")
        self.processed_df = data.reset_index(drop=True)
        self.reset_filters()

    def get_segment_types(self):
        if self.processed_df is None or self.processed_df.empty:
            return []
        return sorted(self.processed_df["segment"].dropna().unique().tolist())

    def filter_by_segment(self, segment):
        """Set segment filter (None clears it) and return the filtered view."""
        self.segment_filter = segment.strip() if segment else None
        return self.current_view()

    def filter_by_date_range(self, start=None, end=None):
        """Set inclusive date range filter (None clears a bound) and return the filtered view."""
        start_ts = pd.to_datetime(start) if start else None
        end_ts = pd.to_datetime(end) if end else None
        if start_ts is not None and end_ts is not None and end_ts < start_ts:
            raise ValueError("End date must not be earlier than start date.")
        self.start_date = start_ts
        self.end_date = end_ts
        return self.current_view()

    def reset_filters(self):
        self.segment_filter = None
        self.start_date = None
        self.end_date = None
        return self.current_view()

    def current_view(self):
        if self.processed_df is None:
            return pd.DataFrame()
        view = self.processed_df
        if self.segment_filter:
            view = view[view["segment"].str.lower() == self.segment_filter.lower()]
        if self.start_date is not None:
            view = view[view["trans_date"] >= self.start_date]
        if self.end_date is not None:
            view = view[view["trans_date"] <= self.end_date]
        return view

    def format_table(self, df=None):
        data = self.current_view() if df is None else df
        if data is None or data.empty:
            return "No records to display."
        view = data.sort_values(["biz_id", "trans_date"], kind="mergesort").copy()
        view["trans_date"] = pd.to_datetime(view["trans_date"]).dt.strftime("%Y-%m-%d")
        view["monetary"] = view["monetary"].astype(float).round(2)
        view = view[self.DISPLAY_COLUMNS].rename(columns=self.HEADERS)
        return view.to_string(index=False)

    def describe_filters(self):
        parts = []
        parts.append(f"segment={self.segment_filter or 'ALL'}")
        start = self.start_date.strftime("%Y-%m-%d") if self.start_date is not None else "-"
        end = self.end_date.strftime("%Y-%m-%d") if self.end_date is not None else "-"
        parts.append(f"dates={start}..{end}")
        return ", ".join(parts)

    def show(self, df=None):
        data = self.current_view() if df is None else df
        count = 0 if data is None else len(data)
        print(f"Filters: {self.describe_filters()} | Rows: {count}")
        print(self.format_table(data))

    def show_statistics(self, stats_df):
        view = stats_df.copy()
        view["store_ratio"] = (view["store_ratio"] * 100).round(2).astype(str) + "%"
        view["amount_ratio"] = (view["amount_ratio"] * 100).round(2).astype(str) + "%"
        view["amount_sum"] = view["amount_sum"].round(2)
        print(view.to_string(index=False))
