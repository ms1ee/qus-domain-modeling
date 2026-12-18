"""Tabular display, segment statistics and filtering for processed store data."""

import pandas as pd

REQUIRED_COLUMNS = [
    "biz_id", "trans_date", "store_id", "brand_name", "org_path", "private_domain_type",
    "segment", "monetary", "value_tag", "detail_link", "amount",
]

TABLE_COLUMNS = [
    "biz_id", "trans_date", "store_id", "brand_name", "org_path", "private_domain_type",
    "segment", "monetary", "value_tag", "detail_link",
]

TABLE_HEADERS = {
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


class DataDisplay:
    """Holds processed data and renders filtered tables and statistics."""

    def __init__(self):
        self.data = None

    def load_processed_data(self, df):
        missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
        if missing:
            raise ValueError(f"Processed data is missing columns: {missing}")
        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        self.data = data

    def _check_loaded(self):
        if self.data is None:
            raise RuntimeError("No processed data loaded; call load_processed_data first")

    def get_segment_types(self):
        self._check_loaded()
        return sorted(self.data["segment"].dropna().unique().tolist())

    def filter_data(self, segment=None, start_date=None, end_date=None):
        self._check_loaded()
        d = self.data
        if segment:
            d = d[d["segment"].astype(str).str.strip().str.lower() == str(segment).strip().lower()]
        if start_date:
            d = d[d["trans_date"] >= pd.to_datetime(start_date)]
        if end_date:
            d = d[d["trans_date"] <= pd.to_datetime(end_date)]
        return d

    def filter_by_segment(self, segment):
        return self.filter_data(segment=segment)

    def filter_by_date_range(self, start_date, end_date):
        return self.filter_data(start_date=start_date, end_date=end_date)

    def build_table(self, segment=None, start_date=None, end_date=None):
        d = self.filter_data(segment=segment, start_date=start_date, end_date=end_date)
        d = d.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort")
        table = d[TABLE_COLUMNS].copy()
        table["trans_date"] = table["trans_date"].dt.strftime("%Y-%m-%d")
        table["monetary"] = table["monetary"].astype(float).round(2)
        return table.reset_index(drop=True)

    def format_table(self, table):
        return table.rename(columns=TABLE_HEADERS).to_string(index=False)

    def show(self, segment=None, start_date=None, end_date=None):
        table = self.build_table(segment=segment, start_date=start_date, end_date=end_date)
        if table.empty:
            print("No matching records.")
        else:
            print(self.format_table(table))
        return table

    def segment_statistics(self):
        """Store count proportion and transaction amount contribution per segment."""
        self._check_loaded()
        d = self.data
        total_stores = d["store_id"].nunique()
        total_amount = float(d["amount"].sum())
        g = (
            d.groupby("segment")
            .agg(
                store_count=("store_id", "nunique"),
                transactions=("amount", "size"),
                amount=("amount", "sum"),
            )
            .reset_index()
        )
        g["store_ratio_pct"] = (g["store_count"] / total_stores * 100.0).round(2) if total_stores else 0.0
        if total_amount:
            g["amount_contribution_pct"] = (g["amount"] / total_amount * 100.0).round(2)
        else:
            g["amount_contribution_pct"] = 0.0
        g["amount"] = g["amount"].round(2)
        return g.sort_values("store_count", ascending=False).reset_index(drop=True)

    def format_segment_statistics(self):
        stats = self.segment_statistics()
        return stats.to_string(index=False)
