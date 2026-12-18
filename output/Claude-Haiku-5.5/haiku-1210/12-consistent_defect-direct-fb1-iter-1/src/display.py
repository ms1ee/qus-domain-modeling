"""Command-line tabular display and filtering of processed store analytics."""

from typing import Optional

import pandas as pd


TABLE_COLUMNS = [
    "biz_id", "trans_date", "store_id", "brand_name", "org_path",
    "private_domain_type", "segment", "monetary", "value_tag", "detail_link",
]

COLUMN_TITLES = {
    "biz_id": "Biz ID",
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
    """Holds processed data and renders filtered tables."""

    def __init__(self):
        self._base: Optional[pd.DataFrame] = None
        self._segment: Optional[str] = None
        self._start: Optional[pd.Timestamp] = None
        self._end: Optional[pd.Timestamp] = None
        self.filtered_df: Optional[pd.DataFrame] = None

    def load_processed_data(self, df):
        if df is None:
            raise ValueError("Processed data is None.")
        base = df.copy()
        if "trans_date" in base.columns:
            base["trans_date"] = pd.to_datetime(base["trans_date"], errors="coerce")
        sort_cols = [c for c in ["biz_id", "trans_date"] if c in base.columns]
        if sort_cols:
            base = base.sort_values(sort_cols).reset_index(drop=True)
        self._base = base
        self.clear_filters()

    def filter_by_segment(self, segment: Optional[str]) -> pd.DataFrame:
        self._segment = segment if segment else None
        return self._apply()

    def filter_by_date_range(self, start=None, end=None) -> pd.DataFrame:
        self._start = pd.to_datetime(start) if start else None
        self._end = pd.to_datetime(end) if end else None
        return self._apply()

    def clear_filters(self) -> pd.DataFrame:
        self._segment = None
        self._start = None
        self._end = None
        return self._apply()

    def get_active_filters(self) -> str:
        parts = []
        if self._segment:
            parts.append(f"segment={self._segment}")
        if self._start is not None:
            parts.append(f"from={self._start.strftime('%Y-%m-%d')}")
        if self._end is not None:
            parts.append(f"to={self._end.strftime('%Y-%m-%d')}")
        return ", ".join(parts) if parts else "none"

    def _apply(self) -> pd.DataFrame:
        if self._base is None:
            self.filtered_df = pd.DataFrame()
            return self.filtered_df
        df = self._base
        mask = pd.Series(True, index=df.index)
        if self._segment and "segment" in df.columns:
            mask &= df["segment"].astype(str).str.lower() == self._segment.lower()
        if self._start is not None and "trans_date" in df.columns:
            mask &= df["trans_date"] >= self._start
        if self._end is not None and "trans_date" in df.columns:
            mask &= df["trans_date"] <= self._end
        self.filtered_df = df[mask].reset_index(drop=True)
        return self.filtered_df

    def build_table(self, df: pd.DataFrame = None) -> pd.DataFrame:
        src = self.filtered_df if df is None else df
        if src is None:
            return pd.DataFrame()
        cols = [c for c in TABLE_COLUMNS if c in src.columns]
        table = src[cols].copy()
        if "trans_date" in table.columns:
            table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d")
        if "monetary" in table.columns:
            table["monetary"] = table["monetary"].astype(float).round(2)
        return table.rename(columns=COLUMN_TITLES)

    def render_table(self, df: pd.DataFrame = None) -> str:
        table = self.build_table(df)
        if table.empty:
            return "No records match the current filters."
        return table.to_string(index=False)

    def show_table(self, df: pd.DataFrame = None):
        print(self.render_table(df))
