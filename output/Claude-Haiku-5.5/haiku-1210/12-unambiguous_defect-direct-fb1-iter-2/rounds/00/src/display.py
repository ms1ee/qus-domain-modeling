"""Command-line tabular display, drill-down links and interactive filtering helpers."""

import pandas as pd


class DataDisplay:
    """Presents processed store analytics as tables with filtering support."""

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
    COLUMN_LABELS = {
        "biz_id": "Business Group",
        "trans_date": "Transaction Date",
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

    def load_processed_data(self, df):
        """Load the output of DataProcessor.process_all()."""
        if df is None:
            raise ValueError("Processed data must not be None")
        data = df.copy()
        if "trans_date" in data.columns:
            data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
            data = data.sort_values(["biz_id", "trans_date"], kind="mergesort")
        self.data = data.reset_index(drop=True)

    def _ensure_loaded(self):
        if self.data is None:
            raise ValueError("No processed data loaded. Call load_processed_data() first.")

    def available_segments(self):
        """Segment types present in the loaded data."""
        self._ensure_loaded()
        if "segment" not in self.data.columns:
            return []
        return sorted(self.data["segment"].dropna().unique().tolist())

    def filter_by_segment(self, segment, df=None):
        """Keep rows of the given segment type."""
        base = self._base(df)
        if segment is None:
            return base
        return base[base["segment"] == segment].reset_index(drop=True)

    def filter_by_date_range(self, start_date=None, end_date=None, df=None):
        """Keep rows whose transaction date lies in [start_date, end_date]."""
        base = self._base(df)
        dates = pd.to_datetime(base["trans_date"])
        mask = pd.Series(True, index=base.index)
        if start_date is not None:
            mask &= dates >= pd.to_datetime(start_date)
        if end_date is not None:
            mask &= dates <= pd.to_datetime(end_date) + pd.Timedelta(days=1) - pd.Timedelta(microseconds=1)
        return base[mask].reset_index(drop=True)

    def filter_data(self, segment=None, start_date=None, end_date=None):
        """Apply segment and date filters together."""
        filtered = self.filter_by_segment(segment)
        if start_date is not None or end_date is not None:
            filtered = self.filter_by_date_range(start_date, end_date, df=filtered)
        return filtered

    def _base(self, df):
        self._ensure_loaded()
        return self.data if df is None else df

    def build_table(self, df=None):
        """Return the display table with human-readable column labels."""
        base = self._base(df)
        table = pd.DataFrame(index=base.index)
        for col in self.DISPLAY_COLUMNS:
            if col == "trans_date":
                values = pd.to_datetime(base[col], errors="coerce").dt.strftime("%Y-%m-%d")
            elif col == "monetary":
                values = base[col].round(2) if col in base.columns else ""
            elif col in base.columns:
                values = base[col]
            else:
                values = ""
            table[self.COLUMN_LABELS[col]] = values
        return table.reset_index(drop=True)

    def render(self, df=None):
        """Return the table as a printable string."""
        table = self.build_table(df)
        if table.empty:
            return "No records match the current filters."
        return table.to_string(index=False, max_colwidth=60)

    def show(self, df=None):
        """Print the table to the console."""
        print(self.render(df))
