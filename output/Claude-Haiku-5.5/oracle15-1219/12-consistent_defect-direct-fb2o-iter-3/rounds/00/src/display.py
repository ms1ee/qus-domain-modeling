"""Command-line tabular display, segment statistics and filtering."""

import pandas as pd

SEGMENT_ORDER = [
    "High-Value Customer",
    "Important Retention Customer",
    "Important Development Customer",
    "Important Recovery Customer",
    "General Value Customer",
    "General Retained Customer",
    "General New Customer",
    "General Development Customer",
]

TABLE_SOURCE_COLUMNS = [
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

TABLE_HEADERS = {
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


class DataDisplay:
    """Displays processed store analytics in tabular form with interactive filters."""

    def __init__(self):
        self.df = pd.DataFrame()
        self.segment_filter = None
        self.start_date = None
        self.end_date = None

    def load_processed_data(self, df):
        self.df = df.copy()
        if not self.df.empty and "trans_date" in self.df.columns:
            self.df["trans_date"] = pd.to_datetime(self.df["trans_date"])

    # ------------------------------------------------------------------ #
    # Filters
    # ------------------------------------------------------------------ #
    def set_segment_filter(self, segment):
        self.segment_filter = segment if segment else None

    def set_date_range(self, start=None, end=None):
        self.start_date = pd.Timestamp(start).normalize() if start is not None else None
        self.end_date = pd.Timestamp(end).normalize() if end is not None else None

    def clear_filters(self):
        self.segment_filter = None
        self.start_date = None
        self.end_date = None

    def filter_by_segment(self, df, segment):
        if df.empty or not segment:
            return df
        return df[df["segment"] == segment]

    def filter_by_date_range(self, df, start=None, end=None):
        if df.empty:
            return df
        out = df
        if start is not None:
            out = out[out["trans_date"] >= pd.Timestamp(start).normalize()]
        if end is not None:
            out = out[out["trans_date"] < pd.Timestamp(end).normalize() + pd.Timedelta(days=1)]
        return out

    def current_view(self):
        view = self.filter_by_segment(self.df, self.segment_filter)
        view = self.filter_by_date_range(view, self.start_date, self.end_date)
        return view

    # ------------------------------------------------------------------ #
    # Tables
    # ------------------------------------------------------------------ #
    def build_table(self, df=None):
        if df is None:
            df = self.current_view()
        if df.empty:
            return pd.DataFrame(columns=[TABLE_HEADERS[c] for c in TABLE_SOURCE_COLUMNS])
        table = df.sort_values(["biz_id", "trans_date"], kind="mergesort")[TABLE_SOURCE_COLUMNS].copy()
        table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d")
        table["monetary"] = table["monetary"].astype(float).round(2)
        table = table.rename(columns=TABLE_HEADERS)
        return table.reset_index(drop=True)

    def render(self, df=None):
        table = self.build_table(df)
        if table.empty:
            return "No records match the current filters."
        with pd.option_context("display.max_colwidth", None, "display.width", 300,
                               "display.max_columns", None):
            return table.to_string(index=False)

    def segment_statistics(self, df=None):
        if df is None:
            df = self.df
        columns = ["segment", "store_count", "store_ratio", "amount_total", "amount_ratio"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)
        total_stores = df["store_id"].nunique()
        total_amount = float(df["amount"].sum())
        stats = df.groupby("segment").agg(
            store_count=("store_id", "nunique"),
            amount_total=("amount", "sum"),
        ).reset_index()
        stats["store_ratio"] = stats["store_count"] / max(total_stores, 1)
        stats["amount_ratio"] = stats["amount_total"] / total_amount if total_amount else 0.0
        order = {s: i for i, s in enumerate(SEGMENT_ORDER)}
        stats["_o"] = stats["segment"].map(lambda s: order.get(s, len(order)))
        stats = stats.sort_values("_o").drop(columns="_o").reset_index(drop=True)
        stats["store_ratio"] = stats["store_ratio"].round(4)
        stats["amount_ratio"] = stats["amount_ratio"].round(4)
        stats["amount_total"] = stats["amount_total"].round(2)
        return stats[columns]

    def render_segment_statistics(self, df=None):
        stats = self.segment_statistics(df)
        if stats.empty:
            return "No segment statistics available."
        with pd.option_context("display.width", 200, "display.max_columns", None):
            return stats.to_string(index=False)
