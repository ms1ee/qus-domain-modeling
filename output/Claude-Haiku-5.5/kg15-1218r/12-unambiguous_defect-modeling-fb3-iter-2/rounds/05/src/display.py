"""Tabular display, detail links and interactive query support."""

import pandas as pd

from data_processor import DataProcessor


TABLE_COLUMNS = [
    "biz_id",
    "trans_date",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "rfm_segment",
    "avg_monthly_amount",
    "value_tag",
    "detail_link",
]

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


class DataDisplay:
    """Holds processed data and renders filtered tables for the command line."""

    def __init__(self):
        self._data = None

    def load_processed_data(self, df):
        if df is None:
            raise ValueError("processed data must not be None")
        missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
        if missing:
            raise ValueError(f"processed data is missing columns: {missing}")

        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        self._data = data.sort_values(
            ["biz_id", "trans_date", "store_id"], kind="mergesort"
        ).reset_index(drop=True)

    def _check_loaded(self):
        if self._data is None:
            raise RuntimeError("No processed data loaded.")

    def query(self, segment=None, start=None, end=None):
        """Return the display table filtered by segment type and/or inclusive date range."""
        self._check_loaded()
        data = self._data

        if segment:
            seg_lower = str(segment).strip().lower()
            data = data[data["segment"].astype(str).str.lower() == seg_lower]

        if start is not None:
            start_ts = pd.to_datetime(start)
            data = data[data["trans_date"] >= start_ts]

        if end is not None:
            end_ts = pd.to_datetime(end) + pd.Timedelta(days=1)
            data = data[data["trans_date"] < end_ts]

        return self._to_table(data)

    def _to_table(self, data):
        if data.empty:
            return pd.DataFrame(columns=TABLE_COLUMNS)
        table = data[
            [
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
        ].copy()
        table["trans_date"] = table["trans_date"].dt.strftime("%Y-%m-%d")
        table["monetary"] = table["monetary"].round(2)
        table = table.rename(columns={"segment": "rfm_segment", "monetary": "avg_monthly_amount"})
        return table[TABLE_COLUMNS].reset_index(drop=True)

    def render_table(self, table):
        if table is None or len(table) == 0:
            return "(no matching records)"
        return table.to_string(index=False)

    def segment_statistics(self):
        self._check_loaded()
        return DataProcessor().calculate_segment_statistics(self._data)

    def render_segment_statistics(self):
        stats = self.segment_statistics()
        if stats.empty:
            return "(no segment statistics available)"
        return stats.to_string(
            index=False,
            float_format=lambda v: f"{v:.4f}",
        )

    def store_count(self, segment=None, start=None, end=None):
        """Number of distinct stores in the filtered view (uses raw processed data)."""
        self._check_loaded()
        data = self._data
        if segment:
            seg_lower = str(segment).strip().lower()
            data = data[data["segment"].astype(str).str.lower() == seg_lower]
        if start is not None:
            data = data[data["trans_date"] >= pd.to_datetime(start)]
        if end is not None:
            data = data[data["trans_date"] < pd.to_datetime(end) + pd.Timedelta(days=1)]
        return int(data["store_id"].nunique())
