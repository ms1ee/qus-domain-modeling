"""Command-line tabular display and interactive filtering of processed results."""

from datetime import date, datetime

import pandas as pd

from data_processor import SEGMENT_ORDER


class DataDisplay:
    """Renders processed analytics data as text tables and supports filtering."""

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

    def __init__(self):
        self.processed_data = None

    def load_processed_data(self, df):
        data = df.copy()
        if "trans_date" in data.columns:
            data["trans_date"] = pd.to_datetime(data["trans_date"])
        sort_cols = [c for c in ["biz_id", "trans_date", "store_id"] if c in data.columns]
        if sort_cols:
            data = data.sort_values(sort_cols)
        self.processed_data = data.reset_index(drop=True)

    def _ensure_loaded(self):
        if self.processed_data is None:
            raise RuntimeError("No processed data loaded.")
        return self.processed_data

    @staticmethod
    def segment_types():
        return list(SEGMENT_ORDER)

    @staticmethod
    def _parse_date(value):
        if isinstance(value, (pd.Timestamp, datetime, date)):
            return pd.Timestamp(value)
        try:
            return pd.Timestamp(str(value).strip())
        except (ValueError, TypeError) as exc:
            raise ValueError(f"Invalid date: {value!r} (use YYYY-MM-DD)") from exc

    def filter_by_segment(self, segment, df=None):
        data = self._ensure_loaded() if df is None else df
        return data[data["segment"] == str(segment).strip()]

    def filter_by_date_range(self, start=None, end=None, df=None):
        data = self._ensure_loaded() if df is None else df
        mask = pd.Series(True, index=data.index)
        if start:
            start_ts = self._parse_date(start)
            mask &= data["trans_date"] >= start_ts
        if end:
            end_ts = self._parse_date(end)
            mask &= data["trans_date"] < end_ts + pd.Timedelta(days=1)
        return data[mask]

    def apply_filters(self, segment=None, start=None, end=None):
        data = self._ensure_loaded()
        if segment:
            data = self.filter_by_segment(segment, data)
        if start or end:
            data = self.filter_by_date_range(start, end, data)
        return data

    def segment_statistics(self, df=None):
        """Store count proportion and amount contribution proportion per segment."""
        data = self._ensure_loaded() if df is None else df
        total_stores = data["store_id"].nunique() if not data.empty else 0
        total_amount = float(data["amount"].sum()) if not data.empty else 0.0

        rows = []
        for seg in SEGMENT_ORDER:
            sub = data[data["segment"] == seg]
            store_count = int(sub["store_id"].nunique()) if not sub.empty else 0
            seg_amount = float(sub["amount"].sum()) if not sub.empty else 0.0
            rows.append(
                {
                    "segment": seg,
                    "store_count": store_count,
                    "store_count_proportion": store_count / total_stores if total_stores else 0.0,
                    "amount_contribution_proportion": seg_amount / total_amount if total_amount else 0.0,
                }
            )
        return pd.DataFrame(
            rows,
            columns=[
                "segment",
                "store_count",
                "store_count_proportion",
                "amount_contribution_proportion",
            ],
        )

    def format_statistics(self, stats_df):
        view = stats_df.copy()
        view["store_count_proportion"] = (view["store_count_proportion"] * 100).round(2).astype(str) + "%"
        view["amount_contribution_proportion"] = (
            (view["amount_contribution_proportion"] * 100).round(2).astype(str) + "%"
        )
        return view.to_string(index=False)

    def format_table(self, df=None):
        data = self._ensure_loaded() if df is None else df
        if data.empty:
            return "No records match the current filters."
        view = data[self.TABLE_COLUMNS].copy()
        view["trans_date"] = pd.to_datetime(view["trans_date"]).dt.strftime("%Y-%m-%d")
        view["monetary"] = view["monetary"].astype(float).round(2)
        return view.to_string(index=False)

    def show_table(self, df=None):
        print(self.format_table(df))
