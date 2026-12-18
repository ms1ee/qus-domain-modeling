"""Tabular display, filtering and segment statistics for processed store data."""

import pandas as pd


class DataDisplay:
    """Presents processed analytics results in a structured table."""

    COLUMNS = [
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
    ]

    def __init__(self):
        self._data = pd.DataFrame()

    def load_processed_data(self, df):
        data = df.copy()
        if "trans_date" in data.columns:
            data["trans_date"] = pd.to_datetime(data["trans_date"])
        self._data = data.reset_index(drop=True)

    def get_data(self):
        return self._data.copy()

    def available_segments(self):
        if self._data.empty or "segment" not in self._data.columns:
            return []
        return sorted(self._data["segment"].dropna().unique().tolist())

    def filter_by_segment(self, segment):
        """Rows whose RFM segment matches (case-insensitive, trimmed)."""
        if self._data.empty or "segment" not in self._data.columns:
            return self._data.copy()
        target = str(segment).strip().lower()
        mask = self._data["segment"].astype(str).str.strip().str.lower() == target
        return self._data[mask].copy()

    def filter_by_date_range(self, start=None, end=None):
        """Rows with trans_date within [start, end]; None means unbounded."""
        if self._data.empty:
            return self._data.copy()
        mask = pd.Series(True, index=self._data.index)
        dates = pd.to_datetime(self._data["trans_date"])
        if start is not None:
            mask &= dates >= pd.to_datetime(start)
        if end is not None:
            mask &= dates <= pd.to_datetime(end)
        return self._data[mask].copy()

    def segment_statistics(self):
        """Store count and transaction amount contribution per segment type."""
        cols = ["segment", "store_count", "store_ratio", "amount_sum", "amount_ratio"]
        if self._data.empty or "segment" not in self._data.columns:
            return pd.DataFrame(columns=cols)

        total_stores = self._data["store_id"].nunique()
        total_amount = self._data["amount"].sum()

        stats = self._data.groupby("segment").agg(
            store_count=("store_id", "nunique"),
            amount_sum=("amount", "sum"),
        ).reset_index()
        stats["store_ratio"] = stats["store_count"] / total_stores if total_stores else 0.0
        stats["amount_ratio"] = stats["amount_sum"] / total_amount if total_amount else 0.0
        stats["store_ratio"] = stats["store_ratio"].round(4)
        stats["amount_ratio"] = stats["amount_ratio"].round(4)
        stats["amount_sum"] = stats["amount_sum"].round(2)
        return stats[cols].sort_values("store_count", ascending=False).reset_index(drop=True)

    def format_table(self, df=None):
        data = self._data if df is None else df
        if data is None or data.empty:
            return "No matching records."

        view = data.sort_values(["biz_id", "trans_date"]).copy()
        view["trans_date"] = pd.to_datetime(view["trans_date"]).dt.strftime("%Y-%m-%d")
        if "monetary" in view.columns:
            view["monetary"] = view["monetary"].astype(float).round(2)

        cols = [c for c, _ in self.COLUMNS if c in view.columns]
        rename = {c: label for c, label in self.COLUMNS}
        view = view[cols].rename(columns=rename)
        return view.to_string(index=False)

    def show(self, df=None):
        data = self._data if df is None else df
        print(self.format_table(data))
        if data is not None and not data.empty:
            print(f"\nRows: {len(data)}")
