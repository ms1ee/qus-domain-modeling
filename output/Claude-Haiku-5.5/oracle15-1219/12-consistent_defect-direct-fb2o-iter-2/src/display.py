"""Command-line tabular display and interactive filtering of processed results."""

import pandas as pd

from src.data_processor import SEGMENT_TYPES, compute_segment_statistics


class DataDisplay:
    """Holds processed data and renders filtered tables with detail links."""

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
    HEADERS = {
        "biz_id": "Business Group",
        "trans_date": "Transaction Date",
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

    def load_processed_data(self, df):
        data = df.copy()
        if "trans_date" in data.columns:
            data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
            data = data.sort_values(["biz_id", "trans_date"]).reset_index(drop=True)
        self.data = data

    def _require_data(self):
        if self.data is None:
            raise ValueError("No processed data loaded. Call load_processed_data() first.")
        return self.data

    def filter_by_segment(self, segment, df=None):
        data = self._require_data() if df is None else df
        if segment is None:
            return data
        normalized = {s.lower(): s for s in SEGMENT_TYPES}
        key = str(segment).strip().lower()
        if key not in normalized:
            raise ValueError(f"Unknown segment type: {segment}")
        return data[data["segment"] == normalized[key]]

    def filter_by_date_range(self, start=None, end=None, df=None):
        data = self._require_data() if df is None else df
        result = data
        if start is not None:
            result = result[result["trans_date"] >= pd.Timestamp(start)]
        if end is not None:
            result = result[result["trans_date"] <= pd.Timestamp(end)]
        return result

    def apply_filters(self, segment=None, start=None, end=None):
        view = self.filter_by_segment(segment)
        return self.filter_by_date_range(start, end, df=view)

    def build_table(self, df=None):
        data = self._require_data() if df is None else df
        table = data.reindex(columns=self.TABLE_COLUMNS).copy()
        if not table.empty:
            table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d")
        return table.rename(columns=self.HEADERS)

    def render_table(self, df=None):
        table = self.build_table(df)
        if table.empty:
            return "No records match the current filter."
        return table.to_string(index=False)

    def print_table(self, df=None):
        print(self.render_table(df))

    def render_segment_statistics(self, df=None):
        data = self._require_data() if df is None else df
        stats = compute_segment_statistics(data)
        if stats.empty:
            return "No segment statistics available."
        display = stats.copy()
        display["store_ratio"] = (display["store_ratio"] * 100).round(2).astype(str) + "%"
        display["amount_ratio"] = (display["amount_ratio"] * 100).round(2).astype(str) + "%"
        return display.to_string(index=False)

    def print_segment_statistics(self, df=None):
        print(self.render_segment_statistics(df))
