"""Command-line tabular display and filtering of processed analytics data."""

import pandas as pd

TABLE_COLUMNS = [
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


class DataDisplay:
    """Holds processed data and renders filtered tables and statistics."""

    def __init__(self):
        self._df = pd.DataFrame()

    def load_processed_data(self, df):
        self._df = df.copy() if df is not None else pd.DataFrame()

    def get_segment_types(self):
        if self._df.empty or "segment" not in self._df.columns:
            return []
        return sorted(self._df["segment"].dropna().unique().tolist())

    def filter_data(self, segment=None, start_date=None, end_date=None):
        """Return rows matching the segment (case-insensitive) and inclusive date range."""
        data = self._df
        if data.empty:
            return data.copy()

        mask = pd.Series(True, index=data.index)
        if segment:
            mask &= data["segment"].astype(str).str.lower() == str(segment).strip().lower()
        dates = pd.to_datetime(data["trans_date"])
        if start_date:
            mask &= dates >= pd.to_datetime(start_date)
        if end_date:
            mask &= dates <= pd.to_datetime(end_date)
        return data[mask].copy()

    def build_table(self, segment=None, start_date=None, end_date=None):
        """Return the display table sorted by business group and transaction date."""
        data = self.filter_data(segment, start_date, end_date)
        if data.empty:
            return pd.DataFrame(columns=[TABLE_HEADERS[c] for c in TABLE_COLUMNS])
        table = data[TABLE_COLUMNS].sort_values(["biz_id", "trans_date"], kind="mergesort")
        table = table.copy()
        table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d")
        table["monetary"] = table["monetary"].astype(float).round(2)
        return table.rename(columns=TABLE_HEADERS).reset_index(drop=True)

    def segment_statistics(self):
        """Store count and transaction amount contribution proportions per segment."""
        columns = ["segment", "store_count", "store_ratio", "amount_total", "amount_ratio"]
        data = self._df
        if data.empty:
            return pd.DataFrame(columns=columns)

        total_stores = data["store_id"].nunique()
        total_amount = float(pd.to_numeric(data["amount"], errors="coerce").sum())

        rows = []
        for seg, group in data.groupby("segment", sort=True):
            store_count = group["store_id"].nunique()
            amount_total = float(pd.to_numeric(group["amount"], errors="coerce").sum())
            rows.append({
                "segment": seg,
                "store_count": int(store_count),
                "store_ratio": store_count / total_stores if total_stores else 0.0,
                "amount_total": round(amount_total, 2),
                "amount_ratio": amount_total / total_amount if total_amount else 0.0,
            })
        stats = pd.DataFrame(rows, columns=columns)
        stats["store_ratio"] = (stats["store_ratio"] * 100).round(2).astype(str) + "%"
        stats["amount_ratio"] = (stats["amount_ratio"] * 100).round(2).astype(str) + "%"
        return stats

    def render(self, table):
        if table.empty:
            return "(no matching records)"
        with pd.option_context("display.max_columns", None,
                               "display.width", 300,
                               "display.max_colwidth", None):
            return table.to_string(index=False)

    def show_table(self, segment=None, start_date=None, end_date=None):
        table = self.build_table(segment, start_date, end_date)
        print(self.render(table))
        print(f"Rows: {len(table)}")
        return table

    def show_statistics(self):
        stats = self.segment_statistics()
        print(self.render(stats))
        return stats
