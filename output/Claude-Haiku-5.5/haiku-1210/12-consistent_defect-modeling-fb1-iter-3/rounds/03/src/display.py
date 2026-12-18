"""Command-line tabular display and filtering of processed store data."""

import pandas as pd


class DataDisplay:
    """Formats and filters the processed transaction-level data for the console."""

    # (source column, display header)
    DISPLAY_COLUMNS = [
        ("biz_id", "Biz ID"),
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
        self.processed_df = None

    def load_processed_data(self, df):
        """Load processed data and display it as a table."""
        if df is None:
            raise ValueError("processed data must not be None")
        data = df.copy()
        if "trans_date" in data.columns:
            data["trans_date"] = pd.to_datetime(data["trans_date"])
        self.processed_df = data
        self.show_table()

    def _source(self, df=None):
        if df is not None:
            return df
        if self.processed_df is None:
            raise RuntimeError("no processed data loaded")
        return self.processed_df

    def available_segments(self):
        source = self._source()
        if source.empty or "segment" not in source.columns:
            return []
        return sorted(source["segment"].dropna().unique().tolist())

    def filter_by_segment(self, segment, df=None):
        source = self._source(df)
        if not segment:
            return source
        target = str(segment).strip().lower()
        mask = source["segment"].astype(str).str.strip().str.lower() == target
        return source.loc[mask].copy()

    def filter_by_date_range(self, start=None, end=None, df=None):
        source = self._source(df)
        if start is None and end is None:
            return source
        dates = pd.to_datetime(source["trans_date"])
        mask = pd.Series(True, index=source.index)
        if start is not None:
            mask &= dates >= pd.to_datetime(start)
        if end is not None:
            mask &= dates <= pd.to_datetime(end)
        return source.loc[mask].copy()

    def build_table(self, df=None):
        source = self._source(df)
        cols = [c for c, _ in self.DISPLAY_COLUMNS]
        if source.empty:
            return pd.DataFrame(columns=[h for _, h in self.DISPLAY_COLUMNS])

        table = source[cols].copy()
        table["trans_date"] = pd.to_datetime(table["trans_date"])
        table = table.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort")
        table["trans_date"] = table["trans_date"].dt.strftime("%Y-%m-%d")
        table["monetary"] = table["monetary"].astype(float).round(2)
        table = table.rename(columns=dict(self.DISPLAY_COLUMNS))
        return table.reset_index(drop=True)

    def render_table(self, df=None):
        table = self.build_table(df)
        if table.empty:
            return "No matching records."

        biz_header = "Biz ID"
        blocks = []
        for biz, group in table.groupby(biz_header, sort=True):
            blocks.append(f"=== Business Group {biz} ===")
            blocks.append(group.drop(columns=[biz_header]).to_string(index=False))
            blocks.append("")
        return "\n".join(blocks).rstrip()

    def show_table(self, df=None):
        print(self.render_table(df))
