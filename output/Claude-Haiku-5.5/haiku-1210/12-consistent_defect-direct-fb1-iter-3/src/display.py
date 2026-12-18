"""Command-line tabular display, drill-down links and interactive filtering."""

import pandas as pd

REQUIRED_COLUMNS = [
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
    "biz_id": "Biz ID",
    "trans_date": "Trans Date",
    "store_id": "Store ID",
    "brand_name": "Brand",
    "org_path": "Org Path",
    "private_domain_type": "Private Domain",
    "segment": "RFM Segment",
    "monetary": "Avg Monthly Amount",
    "value_tag": "Value Tag",
    "detail_link": "Data Detail Link",
}

STATS_COLUMNS = [
    "segment",
    "store_count",
    "store_ratio_pct",
    "transaction_amount",
    "amount_ratio_pct",
]


class DataDisplay:
    """Presents processed high-value store data as tables and supports filtering."""

    def __init__(self):
        self.processed_df = pd.DataFrame(columns=REQUIRED_COLUMNS + ["amount"])

    def load_processed_data(self, df):
        """Load the output of DataProcessor.process_all() and display the table."""
        data = df.copy() if df is not None else pd.DataFrame()
        if len(data) > 0:
            missing = [c for c in REQUIRED_COLUMNS if c not in data.columns]
            if missing:
                raise ValueError(f"Processed data is missing columns: {missing}")
            data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
            data = data.sort_values(
                ["biz_id", "trans_date", "store_id"], kind="mergesort"
            ).reset_index(drop=True)
        self.processed_df = data
        self.show()

    def _table_view(self, df):
        view = df[REQUIRED_COLUMNS].copy()
        view["trans_date"] = pd.to_datetime(view["trans_date"]).dt.strftime("%Y-%m-%d")
        view["monetary"] = pd.to_numeric(view["monetary"], errors="coerce").round(2)
        return view.rename(columns=TABLE_HEADERS)

    def render_table(self, df=None):
        """Return the formatted table as a string."""
        data = self.processed_df if df is None else df
        if data is None or len(data) == 0:
            return "No matching records."
        return self._table_view(data).to_string(index=False)

    def show(self, df=None):
        print(self.render_table(df))

    def filter_by_segment(self, segment):
        """Return rows whose RFM segment matches (case-insensitive)."""
        data = self.processed_df
        if not segment or len(data) == 0:
            return data.copy()
        target = str(segment).strip().lower()
        mask = data["segment"].astype(str).str.strip().str.lower() == target
        return data[mask].reset_index(drop=True)

    def filter_by_date_range(self, start=None, end=None):
        """Return rows with trans_date within [start, end] (either bound optional)."""
        data = self.processed_df
        if len(data) == 0:
            return data.copy()
        mask = pd.Series(True, index=data.index)
        if start is not None:
            mask &= data["trans_date"] >= pd.to_datetime(start)
        if end is not None:
            mask &= data["trans_date"] <= pd.to_datetime(end)
        return data[mask].reset_index(drop=True)

    def segment_statistics(self):
        """Store count proportion and transaction amount contribution per segment."""
        data = self.processed_df
        if len(data) == 0:
            return pd.DataFrame(columns=STATS_COLUMNS)

        if "amount" in data.columns:
            amount = pd.to_numeric(data["amount"], errors="coerce").fillna(0.0)
        else:
            amount = pd.Series(0.0, index=data.index)

        work = pd.DataFrame(
            {"segment": data["segment"], "store_id": data["store_id"], "_amount": amount}
        )
        total_stores = work["store_id"].nunique()
        total_amount = float(work["_amount"].sum())

        stats = (
            work.groupby("segment")
            .agg(store_count=("store_id", "nunique"), transaction_amount=("_amount", "sum"))
            .reset_index()
        )
        stats["store_ratio_pct"] = (
            stats["store_count"] / total_stores * 100.0 if total_stores else 0.0
        )
        stats["amount_ratio_pct"] = (
            stats["transaction_amount"] / total_amount * 100.0 if total_amount else 0.0
        )
        stats["store_ratio_pct"] = stats["store_ratio_pct"].round(2)
        stats["amount_ratio_pct"] = stats["amount_ratio_pct"].round(2)
        stats["transaction_amount"] = stats["transaction_amount"].round(2)
        stats = stats.sort_values("store_count", ascending=False).reset_index(drop=True)
        return stats[STATS_COLUMNS]
