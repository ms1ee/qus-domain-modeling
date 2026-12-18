"""Command-line tabular display, filtering and segment statistics."""
from __future__ import annotations

from typing import List, Optional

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

STATS_COLUMNS = ["segment", "store_count", "store_ratio", "amount_total", "amount_ratio"]


class DataDisplay:
    """Presents processed high-value store data in tabular form."""

    def __init__(self) -> None:
        self.data: Optional[pd.DataFrame] = None

    def load_processed_data(self, df: pd.DataFrame) -> None:
        required = set(DISPLAY_COLUMNS) | {"store_id", "amount"}
        missing = required - set(df.columns)
        if missing:
            raise ValueError(f"Processed data is missing columns: {sorted(missing)}")
        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        self.data = data.sort_values(["biz_id", "trans_date"], kind="mergesort").reset_index(drop=True)

    def _source(self, df: Optional[pd.DataFrame]) -> pd.DataFrame:
        if df is not None:
            return df
        if self.data is None:
            raise RuntimeError("No processed data loaded. Call load_processed_data() first.")
        return self.data

    def get_segment_types(self) -> List[str]:
        data = self._source(None)
        if data.empty:
            return []
        return sorted(data["segment"].dropna().unique().tolist())

    # ------------------------------------------------------------------
    # Filtering
    # ------------------------------------------------------------------
    def filter_by_segment(self, segment: Optional[str], df: Optional[pd.DataFrame] = None) -> pd.DataFrame:
        data = self._source(df)
        if segment is None or str(segment).strip() == "":
            return data
        target = str(segment).strip().lower()
        return data[data["segment"].astype(str).str.lower() == target]

    def filter_by_date_range(
        self,
        start: Optional[str] = None,
        end: Optional[str] = None,
        df: Optional[pd.DataFrame] = None,
    ) -> pd.DataFrame:
        data = self._source(df)
        if not start and not end:
            return data
        dates = pd.to_datetime(data["trans_date"])
        mask = pd.Series(True, index=data.index)
        if start:
            mask &= dates >= pd.Timestamp(start)
        if end:
            mask &= dates <= pd.Timestamp(end)
        return data[mask]

    def query(
        self,
        segment: Optional[str] = None,
        start: Optional[str] = None,
        end: Optional[str] = None,
    ) -> pd.DataFrame:
        result = self.filter_by_segment(segment)
        result = self.filter_by_date_range(start, end, df=result)
        return result

    # ------------------------------------------------------------------
    # Table rendering
    # ------------------------------------------------------------------
    def build_table(self, df: Optional[pd.DataFrame] = None) -> pd.DataFrame:
        data = self._source(df)
        labels = [COLUMN_LABELS[c] for c in DISPLAY_COLUMNS]
        if data.empty:
            return pd.DataFrame(columns=labels)

        table = data.copy()
        table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d")
        table["monetary"] = pd.to_numeric(table["monetary"], errors="coerce").round(2)
        table = table[DISPLAY_COLUMNS].rename(columns=COLUMN_LABELS)
        return table.reset_index(drop=True)

    def format_table(self, df: Optional[pd.DataFrame] = None) -> str:
        table = self.build_table(df)
        if table.empty:
            return "(no rows match the current filters)"
        return table.to_string(index=False)

    # ------------------------------------------------------------------
    # Segment statistics
    # ------------------------------------------------------------------
    def segment_statistics(self, df: Optional[pd.DataFrame] = None) -> pd.DataFrame:
        data = self._source(df)
        if data.empty:
            return pd.DataFrame(columns=STATS_COLUMNS)

        total_stores = data["store_id"].nunique()
        total_amount = float(pd.to_numeric(data["amount"], errors="coerce").sum())

        grouped = (
            data.assign(amount=pd.to_numeric(data["amount"], errors="coerce"))
            .groupby("segment")
            .agg(
                store_count=("store_id", "nunique"),
                amount_total=("amount", "sum"),
            )
            .reset_index()
        )
        grouped["store_ratio"] = grouped["store_count"] / total_stores if total_stores else 0.0
        grouped["amount_ratio"] = (
            grouped["amount_total"] / total_amount if total_amount else 0.0
        )
        grouped = grouped.sort_values("store_count", ascending=False, kind="mergesort")
        return grouped[STATS_COLUMNS].reset_index(drop=True)

    def format_segment_statistics(self, df: Optional[pd.DataFrame] = None) -> str:
        stats = self.segment_statistics(df)
        if stats.empty:
            return "(no segment statistics available)"
        view = stats.copy()
        view["store_ratio"] = (view["store_ratio"] * 100).round(2).astype(str) + "%"
        view["amount_ratio"] = (view["amount_ratio"] * 100).round(2).astype(str) + "%"
        view["amount_total"] = view["amount_total"].round(2)
        view = view.rename(
            columns={
                "segment": "RFM Segment",
                "store_count": "Store Count",
                "store_ratio": "Store Proportion",
                "amount_total": "Amount Total",
                "amount_ratio": "Amount Contribution",
            }
        )
        return view.to_string(index=False)
