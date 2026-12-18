"""Command-line tabular display, filtering and segment statistics."""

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


class DataDisplay:
    """Holds processed data and renders it as text tables."""

    def __init__(self):
        self.data = None

    def load_processed_data(self, df):
        data = df.copy()
        if "trans_date" in data.columns:
            data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
            sort_cols = [c for c in ["biz_id", "trans_date"] if c in data.columns]
            data = data.sort_values(sort_cols).reset_index(drop=True)
        self.data = data
        return self.data

    def _ensure_loaded(self):
        if self.data is None:
            raise RuntimeError("No processed data loaded. Call load_processed_data first.")

    def build_table(self, df=None):
        self._ensure_loaded()
        source = self.data if df is None else df
        cols = [c for c in DISPLAY_COLUMNS if c in source.columns]
        table = source[cols].copy()
        if "trans_date" in table.columns:
            table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d")
        if "monetary" in table.columns:
            table["monetary"] = table["monetary"].round(2)
        return table.rename(columns={c: HEADERS[c] for c in cols})

    def show_table(self, df=None):
        table = self.build_table(df)
        if table.empty:
            print("No records to display.")
            return
        print(table.to_string(index=False))

    def filter_by_segment(self, segment):
        self._ensure_loaded()
        if "segment" not in self.data.columns:
            return self.data.iloc[0:0].copy()
        mask = self.data["segment"].astype(str).str.strip().str.lower() == str(segment).strip().lower()
        return self.data[mask].copy()

    def filter_by_date_range(self, start=None, end=None):
        self._ensure_loaded()
        dates = pd.to_datetime(self.data["trans_date"], errors="coerce")
        mask = pd.Series(True, index=self.data.index)
        if start:
            mask &= dates >= pd.to_datetime(start)
        if end:
            mask &= dates <= pd.to_datetime(end)
        return self.data[mask].copy()

    def segment_statistics(self, df=None):
        self._ensure_loaded()
        source = self.data if df is None else df
        columns = ["segment", "store_count", "store_ratio", "amount_total", "amount_ratio"]
        if source.empty or "segment" not in source.columns:
            return pd.DataFrame(columns=columns)

        total_stores = source["store_id"].nunique()
        total_amount = float(source["amount"].sum())
        stats = source.groupby("segment").agg(
            store_count=("store_id", "nunique"),
            amount_total=("amount", "sum"),
        ).reset_index()
        stats["store_ratio"] = stats["store_count"] / total_stores if total_stores else 0.0
        stats["amount_ratio"] = stats["amount_total"] / total_amount if total_amount else 0.0
        stats["store_ratio"] = stats["store_ratio"].round(4)
        stats["amount_ratio"] = stats["amount_ratio"].round(4)
        stats["amount_total"] = stats["amount_total"].round(2)
        return stats[columns].sort_values("store_count", ascending=False).reset_index(drop=True)

    def show_segment_statistics(self, df=None):
        stats = self.segment_statistics(df)
        if stats.empty:
            print("No segment statistics available.")
            return
        print(stats.to_string(index=False))

    def list_segments(self):
        self._ensure_loaded()
        if "segment" not in self.data.columns:
            return []
        return sorted(self.data["segment"].dropna().unique().tolist())
