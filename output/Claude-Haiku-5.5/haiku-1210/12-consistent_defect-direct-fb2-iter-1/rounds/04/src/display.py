"""Command-line tabular display and interactive filtering of processed results."""

import pandas as pd

DISPLAY_COLUMN_MAP = [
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


class DataDisplay:
    """Holds processed data and renders filtered tables."""

    def __init__(self):
        self.df = None

    def load_processed_data(self, df):
        data = df.copy()
        if "trans_date" in data.columns:
            data["trans_date"] = pd.to_datetime(data["trans_date"])
        self.df = data.sort_values(["biz_id", "trans_date"]).reset_index(drop=True) \
            if {"biz_id", "trans_date"}.issubset(data.columns) else data

    def _require(self):
        if self.df is None:
            raise ValueError("No processed data loaded. Call load_processed_data() first.")

    def available_segments(self):
        self._require()
        if "segment" not in self.df.columns:
            return []
        return sorted(self.df["segment"].dropna().unique().tolist())

    def apply_filters(self, segment=None, start_date=None, end_date=None):
        """Return rows matching the optional segment and inclusive date range."""
        self._require()
        view = self.df
        if segment:
            mask = view["segment"].astype(str).str.lower() == str(segment).strip().lower()
            view = view[mask]
        if start_date is not None:
            start = pd.to_datetime(start_date)
            view = view[view["trans_date"] >= start]
        if end_date is not None:
            end = pd.to_datetime(end_date)
            view = view[view["trans_date"] <= end]
        return view.reset_index(drop=True)

    def filter_by_segment(self, segment):
        return self.apply_filters(segment=segment)

    def filter_by_date_range(self, start_date, end_date):
        return self.apply_filters(start_date=start_date, end_date=end_date)

    def segment_statistics(self, df=None):
        """Store count and transaction amount proportions per segment."""
        self._require()
        data = self.df if df is None else df
        if data.empty:
            return pd.DataFrame(
                columns=["segment", "store_count", "store_ratio_pct",
                         "amount_total", "amount_ratio_pct"]
            )

        total_stores = data["store_id"].nunique()
        total_amount = data["amount"].sum()
        stats = data.groupby("segment").agg(
            store_count=("store_id", "nunique"),
            amount_total=("amount", "sum"),
        ).reset_index()
        stats["store_ratio_pct"] = (stats["store_count"] / total_stores * 100).round(2)
        stats["amount_ratio_pct"] = (
            stats["amount_total"] / total_amount * 100 if total_amount else 0.0
        )
        stats["amount_ratio_pct"] = stats["amount_ratio_pct"].round(2)
        stats["amount_total"] = stats["amount_total"].round(2)
        return stats[["segment", "store_count", "store_ratio_pct",
                      "amount_total", "amount_ratio_pct"]]

    def build_table(self, df=None):
        """Build the display table with the detail link as the last column."""
        self._require()
        data = self.df if df is None else df
        table = pd.DataFrame(index=data.index)
        for src, label in DISPLAY_COLUMN_MAP:
            if src == "trans_date":
                table[label] = pd.to_datetime(data[src]).dt.strftime("%Y-%m-%d")
            elif src == "monetary":
                table[label] = data[src].round(2)
            else:
                table[label] = data[src]
        return table

    def render(self, df=None):
        """Return the formatted table as a string."""
        self._require()
        data = self.df if df is None else df
        if data.empty:
            return "No records match the current filter."
        table = self.build_table(data)
        return table.to_string(index=False)
