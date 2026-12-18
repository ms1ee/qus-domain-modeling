"""Command-line table display, filtering and segment statistics."""

from collections import OrderedDict

import pandas as pd


TABLE_COLUMNS = OrderedDict([
    ("biz_id", "Business Group"),
    ("trans_date", "Trans Date"),
    ("store_id", "Store ID"),
    ("brand_name", "Brand"),
    ("org_path", "Org Path"),
    ("private_domain_type", "Private Domain Type"),
    ("segment", "RFM Segment"),
    ("monetary", "Avg Monthly Amount"),
    ("value_tag", "Value Tag"),
    ("detail_link", "Data Detail Link"),
])


class DataDisplay:
    def __init__(self):
        self.data = pd.DataFrame()
        self.segment_filter = None
        self.date_start = None
        self.date_end = None

    def load_processed_data(self, df):
        self.data = df.copy() if df is not None else pd.DataFrame()
        self.reset_filters()

    def reset_filters(self):
        self.segment_filter = None
        self.date_start = None
        self.date_end = None

    def set_segment_filter(self, segment):
        self.segment_filter = segment.strip() if segment else None

    def set_date_filter(self, start, end):
        self.date_start = pd.to_datetime(start) if start else None
        self.date_end = pd.to_datetime(end) if end else None
        if self.date_start is not None and self.date_end is not None and self.date_start > self.date_end:
            raise ValueError("start date must not be later than end date")

    def segment_types(self):
        if self.data.empty or "segment" not in self.data.columns:
            return []
        return sorted(self.data["segment"].dropna().unique().tolist())

    def filtered_data(self):
        if self.data.empty:
            return self.data.copy()
        df = self.data
        if self.segment_filter:
            df = df[df["segment"].str.lower() == self.segment_filter.lower()]
        if self.date_start is not None:
            df = df[df["trans_date"] >= self.date_start]
        if self.date_end is not None:
            df = df[df["trans_date"] < self.date_end + pd.Timedelta(days=1)]
        return df

    def build_table(self, df=None):
        base = self.filtered_data() if df is None else df
        columns = list(TABLE_COLUMNS.values())
        if base is None or base.empty:
            return pd.DataFrame(columns=columns)
        t = base.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort").copy()
        t["trans_date"] = pd.to_datetime(t["trans_date"]).dt.strftime("%Y-%m-%d")
        t["monetary"] = t["monetary"].astype(float).round(2)
        t = t[list(TABLE_COLUMNS.keys())].rename(columns=TABLE_COLUMNS)
        return t.reset_index(drop=True)

    def render_table(self, df=None):
        table = self.build_table(df)
        if table.empty:
            return "No records match the current filters."
        return table.to_string(index=False)

    def segment_statistics(self):
        columns = ["segment", "store_count", "store_ratio", "amount_total", "amount_ratio"]
        if self.data.empty:
            return pd.DataFrame(columns=columns)
        d = self.data
        total_stores = d["store_id"].nunique()
        total_amount = float(d["amount"].sum())
        rows = []
        for seg, g in d.groupby("segment"):
            store_count = g["store_id"].nunique()
            amount_total = float(g["amount"].sum())
            rows.append({
                "segment": seg,
                "store_count": store_count,
                "store_ratio": round(store_count / total_stores, 4) if total_stores else 0.0,
                "amount_total": round(amount_total, 2),
                "amount_ratio": round(amount_total / total_amount, 4) if total_amount else 0.0,
            })
        return pd.DataFrame(rows, columns=columns).sort_values(
            "store_count", ascending=False
        ).reset_index(drop=True)

    def render_statistics(self):
        stats = self.segment_statistics()
        if stats.empty:
            return "No data loaded."
        return stats.to_string(index=False)
