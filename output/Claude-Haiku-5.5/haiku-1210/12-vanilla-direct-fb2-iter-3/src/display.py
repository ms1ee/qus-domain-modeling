"""Command-line tabular display, filtering and summary statistics."""

import pandas as pd


class DataDisplay:
    """Displays processed store-transaction data and supports interactive filtering."""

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

    RENAME_MAP = {
        "biz_id": "Biz ID",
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

    def __init__(self):
        self.data = None
        self.current = None

    def load_processed_data(self, df):
        self.data = df.copy() if df is not None else pd.DataFrame()
        self.current = self.data.copy()

    def available_segments(self):
        if self.data is None or self.data.empty or "segment" not in self.data:
            return []
        return sorted(self.data["segment"].dropna().unique().tolist())

    def filter_by_segment(self, segment):
        """Filter the loaded data to a segment type (case-insensitive match)."""
        self._ensure_loaded()
        target = str(segment).strip().lower()
        mask = self.data["segment"].astype(str).str.strip().str.lower() == target
        self.current = self.data[mask].copy()
        return self.current.copy()

    def filter_by_date_range(self, start=None, end=None):
        """Filter the loaded data by an inclusive transaction date range."""
        self._ensure_loaded()
        try:
            start_ts = pd.to_datetime(start) if start else None
            end_ts = pd.to_datetime(end) if end else None
        except (ValueError, TypeError) as exc:
            raise ValueError(f"Invalid date: {exc}") from exc

        dates = pd.to_datetime(self.data["trans_date"])
        mask = pd.Series(True, index=self.data.index)
        if start_ts is not None:
            mask &= dates >= start_ts.normalize()
        if end_ts is not None:
            mask &= dates <= end_ts.normalize() + pd.Timedelta(days=1) - pd.Timedelta(microseconds=1)
        self.current = self.data[mask].copy()
        return self.current.copy()

    def reset_filters(self):
        self._ensure_loaded()
        self.current = self.data.copy()
        return self.current.copy()

    def segment_summary(self):
        """Store count proportion and transaction amount contribution per segment."""
        self._ensure_loaded()
        if self.data.empty:
            return pd.DataFrame(
                columns=["segment", "store_count", "store_ratio", "amount", "amount_ratio"]
            )
        total_stores = self.data["store_id"].nunique()
        total_amount = float(self.data["amount"].sum())
        summary = (
            self.data.groupby("segment")
            .agg(store_count=("store_id", "nunique"), amount=("amount", "sum"))
            .reset_index()
        )
        summary["store_ratio"] = summary["store_count"] / total_stores if total_stores else 0.0
        summary["amount_ratio"] = (
            summary["amount"] / total_amount if total_amount else 0.0
        )
        summary["amount"] = summary["amount"].round(2)
        summary["store_ratio"] = summary["store_ratio"].round(4)
        summary["amount_ratio"] = summary["amount_ratio"].round(4)
        return summary[["segment", "store_count", "store_ratio", "amount", "amount_ratio"]]

    def format_table(self, df=None):
        """Render rows organized by biz_id and trans_date as a text table."""
        source = self.current if df is None else df
        if source is None or source.empty:
            return "No records to display."

        view = source.copy()
        view["trans_date"] = pd.to_datetime(view["trans_date"])
        view = view.sort_values(["biz_id", "trans_date"]).reset_index(drop=True)
        view["trans_date"] = view["trans_date"].dt.strftime("%Y-%m-%d")
        if "monetary" in view:
            view["monetary"] = view["monetary"].astype(float).round(2)

        columns = [c for c in self.DISPLAY_COLUMNS if c in view.columns]
        return view[columns].rename(columns=self.RENAME_MAP).to_string(index=False)

    def display(self, df=None):
        """Print the table for the current (or given) data."""
        print(self.format_table(df))

    def display_summary(self):
        summary = self.segment_summary()
        if summary.empty:
            print("No segment statistics available.")
            return
        print(summary.to_string(index=False))

    def _ensure_loaded(self):
        if self.data is None:
            raise ValueError("No processed data loaded. Call load_processed_data() first.")
