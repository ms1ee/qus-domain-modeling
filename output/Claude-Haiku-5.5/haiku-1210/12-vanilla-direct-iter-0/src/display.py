"""Command-line tabular display, filtering and segment statistics."""

import pandas as pd


class DataDisplay:
    """Holds processed transaction data and renders filtered tables."""

    TABLE_COLUMNS = [
        "biz_id", "trans_date", "store_id", "brand_name", "org_path",
        "private_domain_type", "segment", "monetary", "value_tag", "detail_link",
    ]

    COLUMN_LABELS = {
        "biz_id": "Business Group",
        "trans_date": "Trans Date",
        "store_id": "Store ID",
        "brand_name": "Brand",
        "org_path": "Org Structure",
        "private_domain_type": "Private Domain Type",
        "segment": "RFM Segment",
        "monetary": "Avg Monthly Amount",
        "value_tag": "Value Tag",
        "detail_link": "Data Detail Link",
    }

    def __init__(self):
        self.data = None
        self.segment_filter = None
        self.date_start = None
        self.date_end = None

    # ------------------------------------------------------------------ #
    # loading and filtering
    # ------------------------------------------------------------------ #
    def load_processed_data(self, df):
        data = df.copy()
        if "trans_date" in data.columns:
            data["trans_date"] = pd.to_datetime(data["trans_date"])
        self.data = data
        self.reset_filters()

    def _check_loaded(self):
        if self.data is None:
            raise ValueError("No data loaded. Call load_processed_data() first.")

    def filter_by_segment(self, segment):
        """Set segment filter (case-insensitive); None clears it."""
        self._check_loaded()
        self.segment_filter = None if not segment else str(segment).strip()
        return self.get_filtered_data()

    def filter_by_date_range(self, start=None, end=None):
        """Set inclusive date range filter; None/blank means open-ended."""
        self._check_loaded()
        self.date_start = pd.to_datetime(start) if start else None
        self.date_end = pd.to_datetime(end) if end else None
        return self.get_filtered_data()

    def reset_filters(self):
        self.segment_filter = None
        self.date_start = None
        self.date_end = None

    def get_filtered_data(self):
        self._check_loaded()
        df = self.data
        if self.segment_filter:
            df = df[df["segment"].astype(str).str.lower()
                    == self.segment_filter.lower()]
        if self.date_start is not None:
            df = df[df["trans_date"] >= self.date_start]
        if self.date_end is not None:
            df = df[df["trans_date"] < self.date_end + pd.Timedelta(days=1)]
        return df.copy()

    def list_segments(self):
        self._check_loaded()
        return sorted(self.data["segment"].dropna().astype(str).unique().tolist())

    # ------------------------------------------------------------------ #
    # rendering
    # ------------------------------------------------------------------ #
    def build_table(self, df=None):
        """Return the display table sorted by business group and date."""
        if df is None:
            df = self.get_filtered_data()
        if df.empty:
            return pd.DataFrame(columns=[self.COLUMN_LABELS[c] for c in self.TABLE_COLUMNS])

        table = df.sort_values(["biz_id", "trans_date"], kind="mergesort").copy()
        table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d")
        table["monetary"] = table["monetary"].round(2)
        for col in self.TABLE_COLUMNS:
            if col not in table.columns:
                table[col] = None
        table = table[self.TABLE_COLUMNS].rename(columns=self.COLUMN_LABELS)
        return table.reset_index(drop=True)

    def render_table(self, df=None):
        table = self.build_table(df)
        if table.empty:
            return "No records match the current filters."
        return table.to_string(index=False)

    def print_table(self, df=None):
        print(self.render_table(df))

    def segment_statistics(self, df=None):
        """Store-count and amount-contribution proportion per segment."""
        if df is None:
            df = self.get_filtered_data()
        columns = ["segment", "store_count", "store_ratio", "amount", "amount_ratio"]
        if df.empty:
            return pd.DataFrame(columns=columns)

        total_stores = df["store_id"].nunique()
        total_amount = float(df["amount"].sum())

        stats = df.groupby("segment").agg(
            store_count=("store_id", "nunique"),
            amount=("amount", "sum"),
        ).reset_index()
        stats["store_ratio"] = stats["store_count"] / total_stores if total_stores else 0.0
        stats["amount_ratio"] = stats["amount"] / total_amount if total_amount else 0.0
        stats["store_ratio"] = stats["store_ratio"].round(4)
        stats["amount_ratio"] = stats["amount_ratio"].round(4)
        stats["amount"] = stats["amount"].round(2)
        return stats[columns].sort_values("store_count", ascending=False).reset_index(drop=True)
