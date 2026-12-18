"""Command-line tabular display, segment statistics and interactive filtering helpers."""

import pandas as pd


class DataDisplay:
    """Presents processed transaction data as tables with filtering and statistics."""

    TABLE_COLUMNS = [
        ("biz_id", "Business Group"),
        ("trans_date", "Trans Date"),
        ("store_id", "Store ID"),
        ("brand_name", "Brand"),
        ("org_path", "Org Path"),
        ("private_domain_type", "Private Domain"),
        ("segment", "RFM Segment"),
        ("monetary", "Avg Monthly Amount"),
        ("value_tag", "Value Tag"),
        ("detail_link", "Data Detail Link"),
    ]

    def __init__(self):
        self.data = None

    # ------------------------------------------------------------- loading
    def load_processed_data(self, df):
        if df is None:
            raise ValueError("Processed data must not be None.")
        data = df.copy()
        if "trans_date" in data.columns:
            data["trans_date"] = pd.to_datetime(data["trans_date"])
        self.data = data.reset_index(drop=True)

    def _require_loaded(self):
        if self.data is None:
            raise ValueError("No processed data loaded. Call load_processed_data() first.")

    # ------------------------------------------------------------- filters
    def get_segment_types(self):
        self._require_loaded()
        if "segment" not in self.data.columns:
            return []
        return sorted(self.data["segment"].dropna().unique().tolist())

    def filter_by_segment(self, segment):
        self._require_loaded()
        return self.data[self.data["segment"] == segment].reset_index(drop=True)

    def filter_by_date_range(self, start=None, end=None, df=None):
        self._require_loaded()
        base = self.data if df is None else df
        mask = pd.Series(True, index=base.index)
        if start is not None:
            mask &= base["trans_date"] >= pd.to_datetime(start)
        if end is not None:
            mask &= base["trans_date"] <= pd.to_datetime(end)
        return base[mask].reset_index(drop=True)

    # --------------------------------------------------------------- tables
    def build_table(self, df=None):
        self._require_loaded()
        base = self.data if df is None else df
        if base.empty:
            return pd.DataFrame(columns=[label for _, label in self.TABLE_COLUMNS])

        table = base.sort_values(["biz_id", "trans_date"]).copy()
        table["trans_date"] = table["trans_date"].dt.strftime("%Y-%m-%d")
        table["monetary"] = table["monetary"].astype(float).round(2)
        table = table[[col for col, _ in self.TABLE_COLUMNS]]
        table.columns = [label for _, label in self.TABLE_COLUMNS]
        return table.reset_index(drop=True)

    def render(self, df=None):
        table = self.build_table(df)
        if table.empty:
            return "No records match the current filter."
        return table.to_string(index=False)

    def show(self, df=None):
        print(self.render(df))

    # ----------------------------------------------------------- statistics
    def segment_statistics(self, df=None):
        """Store-count proportion and transaction-amount contribution per segment."""
        self._require_loaded()
        base = self.data if df is None else df
        columns = ["segment", "store_count", "store_ratio", "amount", "amount_ratio"]
        if base.empty:
            return pd.DataFrame(columns=columns)

        store_level = base.drop_duplicates(subset=["store_id"])
        total_stores = len(store_level)
        store_counts = store_level.groupby("segment")["store_id"].size()

        amounts = base.groupby("segment")["amount"].sum()
        total_amount = float(base["amount"].sum())

        stats = pd.DataFrame(
            {
                "segment": store_counts.index,
                "store_count": store_counts.values,
            }
        )
        stats["store_ratio"] = (stats["store_count"] / total_stores * 100).round(2)
        stats["amount"] = stats["segment"].map(amounts).fillna(0.0).round(2)
        if total_amount > 0:
            stats["amount_ratio"] = (stats["amount"] / total_amount * 100).round(2)
        else:
            stats["amount_ratio"] = 0.0
        return stats.sort_values("store_count", ascending=False).reset_index(drop=True)

    def print_statistics(self, df=None):
        stats = self.segment_statistics(df)
        if stats.empty:
            print("No statistics available.")
            return
        stats = stats.rename(
            columns={
                "segment": "Segment",
                "store_count": "Stores",
                "store_ratio": "Store %",
                "amount": "Amount",
                "amount_ratio": "Amount %",
            }
        )
        print(stats.to_string(index=False))
