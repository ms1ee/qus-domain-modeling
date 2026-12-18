"""Command-line tabular display and filtering of processed analytics data."""

import pandas as pd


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

DISPLAY_HEADERS = {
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


class DataDisplay:
    """Holds processed data and renders it as text tables with filtering."""

    def __init__(self):
        self.data = pd.DataFrame(columns=DISPLAY_COLUMNS)

    def load_processed_data(self, df):
        if df is None:
            self.data = pd.DataFrame(columns=DISPLAY_COLUMNS)
            return
        data = df.copy()
        if not data.empty:
            data["trans_date"] = pd.to_datetime(data["trans_date"])
            data = data.sort_values(["biz_id", "trans_date"], kind="mergesort")
        self.data = data.reset_index(drop=True)

    def filter_by_segment(self, segment, df=None):
        """Return rows whose RFM segment matches (case-insensitive)."""
        source = self.data if df is None else df
        if source.empty:
            return source.copy()
        target = str(segment).strip().lower()
        mask = source["segment"].astype(str).str.strip().str.lower() == target
        return source[mask].reset_index(drop=True)

    def filter_by_date_range(self, start=None, end=None, df=None):
        """Return rows with trans_date within [start, end] (inclusive of end day).
        start / end may be strings in YYYY-MM-DD form or None."""
        source = self.data if df is None else df
        if source.empty:
            return source.copy()
        dates = pd.to_datetime(source["trans_date"])
        mask = pd.Series(True, index=source.index)
        if start:
            mask &= dates >= pd.Timestamp(start)
        if end:
            mask &= dates < pd.Timestamp(end) + pd.Timedelta(days=1)
        return source[mask].reset_index(drop=True)

    def format_table(self, df=None):
        """Render rows as a text table with the data detail link as the last column."""
        source = self.data if df is None else df
        if source is None or source.empty:
            return "No records to display."
        view = source.copy()
        view["trans_date"] = pd.to_datetime(view["trans_date"]).dt.strftime("%Y-%m-%d")
        view["monetary"] = pd.to_numeric(view["monetary"], errors="coerce").astype(float).round(2)
        view = view[DISPLAY_COLUMNS].rename(columns=DISPLAY_HEADERS)
        return view.to_string(index=False)

    def display_table(self, df=None):
        """Print the table to stdout."""
        print(self.format_table(df))
