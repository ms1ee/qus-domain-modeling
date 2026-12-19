"""Command-line tabular display and interactive filtering of processed results."""

import pandas as pd

TABLE_SOURCE_COLUMNS = [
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
    "monetary": "avg_monthly_amount",
}


class DataDisplay:
    """Holds processed data and renders filtered tables for the command line."""

    def __init__(self):
        self._data = None
        self._segment = None
        self._start = None
        self._end = None

    def load_processed_data(self, df):
        if df is None or not isinstance(df, pd.DataFrame):
            raise ValueError("processed data must be a pandas DataFrame")
        data = df.copy()
        if "trans_date" in data.columns:
            data["trans_date"] = pd.to_datetime(data["trans_date"])
            data = data.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort")
        self._data = data.reset_index(drop=True)
        self.reset_filters()

    def available_segments(self):
        if self._data is None or self._data.empty or "segment" not in self._data.columns:
            return []
        return sorted(self._data["segment"].dropna().unique().tolist())

    def set_segment_filter(self, segment):
        self._segment = segment if segment else None

    def set_date_range(self, start=None, end=None):
        start_ts = pd.Timestamp(start).normalize() if start else None
        end_ts = pd.Timestamp(end).normalize() if end else None
        if start_ts is not None and end_ts is not None and start_ts > end_ts:
            raise ValueError("start date must not be later than end date")
        self._start = start_ts
        self._end = end_ts

    def reset_filters(self):
        self._segment = None
        self._start = None
        self._end = None

    def filter_by_segment(self, segment):
        """Filter by segment type and return the updated view."""
        self.set_segment_filter(segment)
        return self.current_view()

    def filter_by_date_range(self, start=None, end=None):
        """Filter by inclusive transaction date range and return the updated view."""
        self.set_date_range(start, end)
        return self.current_view()

    def current_view(self):
        if self._data is None:
            return pd.DataFrame()
        view = self._data
        if self._segment:
            view = view[view["segment"].astype(str).str.lower() == str(self._segment).lower()]
        if self._start is not None:
            view = view[view["trans_date"] >= self._start]
        if self._end is not None:
            view = view[view["trans_date"] <= self._end]
        return view

    def build_table(self, df=None):
        view = self.current_view() if df is None else df
        if view is None or view.empty:
            return pd.DataFrame(columns=[TABLE_HEADERS.get(c, c) for c in TABLE_SOURCE_COLUMNS])
        table = view[TABLE_SOURCE_COLUMNS].copy()
        table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d")
        table["monetary"] = table["monetary"].astype(float).round(2)
        return table.rename(columns=TABLE_HEADERS)

    def render(self, df=None):
        table = self.build_table(df)
        if table.empty:
            return "No records match the current filters."
        return table.to_string(index=False)

    def print_table(self, df=None):
        print(self.render(df))
