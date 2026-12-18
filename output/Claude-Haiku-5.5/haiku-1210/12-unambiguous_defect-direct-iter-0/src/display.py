"""Command-line tabular display, filtering and statistics for processed data."""

import pandas as pd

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


class DataDisplay:
    """Holds processed data and renders filtered tables."""

    def __init__(self):
        self.data = pd.DataFrame()
        self.filtered = pd.DataFrame()
        self.segment_filter = None
        self.start_date = None
        self.end_date = None

    def load_processed_data(self, df: pd.DataFrame):
        if df is None:
            raise ValueError("No processed data provided.")
        data = df.copy()
        if "trans_date" in data.columns:
            data["trans_date"] = pd.to_datetime(data["trans_date"])
            sort_cols = [c for c in ["biz_id", "trans_date"] if c in data.columns]
            data = data.sort_values(sort_cols, kind="mergesort")
        self.data = data.reset_index(drop=True)
        self.clear_filters()

    # ------------------------------------------------------------------
    # Filters
    # ------------------------------------------------------------------
    def get_segment_types(self):
        if self.data.empty or "segment" not in self.data.columns:
            return []
        return sorted(self.data["segment"].dropna().unique().tolist())

    def set_segment_filter(self, segment):
        if segment is None or str(segment).strip() == "":
            self.segment_filter = None
        else:
            wanted = str(segment).strip().lower()
            matches = [s for s in self.get_segment_types() if s.lower() == wanted]
            if not matches:
                raise ValueError(f"Unknown segment type: {segment}")
            self.segment_filter = matches[0]
        return self.apply_filters()

    def set_date_range(self, start, end):
        start_ts = self._parse_date(start) if start else None
        end_ts = self._parse_date(end) if end else None
        if start_ts is not None and end_ts is not None and start_ts > end_ts:
            raise ValueError("Start date must not be later than end date.")
        self.start_date = start_ts
        self.end_date = end_ts
        return self.apply_filters()

    def clear_filters(self):
        self.segment_filter = None
        self.start_date = None
        self.end_date = None
        return self.apply_filters()

    def apply_filters(self) -> pd.DataFrame:
        df = self.data
        if df.empty:
            self.filtered = df.copy()
            return self.filtered
        mask = pd.Series(True, index=df.index)
        if self.segment_filter is not None:
            mask &= df["segment"] == self.segment_filter
        if self.start_date is not None:
            mask &= df["trans_date"] >= self.start_date
        if self.end_date is not None:
            mask &= df["trans_date"] <= self.end_date
        self.filtered = df.loc[mask].reset_index(drop=True)
        return self.filtered

    def filter_by_segment(self, segment) -> pd.DataFrame:
        self.set_segment_filter(segment)
        return self.filtered

    def filter_by_date_range(self, start, end) -> pd.DataFrame:
        self.set_date_range(start, end)
        return self.filtered

    @staticmethod
    def _parse_date(value):
        try:
            return pd.to_datetime(value)
        except (ValueError, TypeError) as exc:
            raise ValueError(f"Invalid date: {value}") from exc

    # ------------------------------------------------------------------
    # Statistics
    # ------------------------------------------------------------------
    def segment_statistics(self) -> pd.DataFrame:
        columns = ["segment", "store_count", "store_ratio", "total_amount", "amount_ratio"]
        df = self.data
        if df.empty or "segment" not in df.columns or "amount" not in df.columns:
            return pd.DataFrame(columns=columns)

        total_stores = df["store_id"].nunique()
        total_amount = df["amount"].sum()
        rows = []
        for seg, g in df.groupby("segment"):
            store_count = g["store_id"].nunique()
            seg_amount = g["amount"].sum()
            rows.append(
                {
                    "segment": seg,
                    "store_count": int(store_count),
                    "store_ratio": round(store_count / total_stores, 4) if total_stores else 0.0,
                    "total_amount": round(float(seg_amount), 2),
                    "amount_ratio": round(seg_amount / total_amount, 4) if total_amount else 0.0,
                }
            )
        return pd.DataFrame(rows, columns=columns).sort_values("store_count", ascending=False).reset_index(drop=True)

    # ------------------------------------------------------------------
    # Rendering
    # ------------------------------------------------------------------
    def build_table(self, df=None) -> pd.DataFrame:
        source = self.filtered if df is None else df
        cols = [c for c in DISPLAY_COLUMNS if c in source.columns]
        table = source[cols].copy()
        if "trans_date" in table.columns:
            table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d")
        if "monetary" in table.columns:
            table["monetary"] = table["monetary"].astype(float).round(2)
        return table.rename(columns=COLUMN_LABELS).reset_index(drop=True)

    def render_table(self, df=None) -> str:
        table = self.build_table(df)
        if table.empty:
            return "No records match the current filters."
        return table.to_string(index=False)

    def render_statistics(self) -> str:
        stats = self.segment_statistics()
        if stats.empty:
            return "No segment statistics available."
        return stats.to_string(index=False)

    def show(self):
        print(self.render_table())
