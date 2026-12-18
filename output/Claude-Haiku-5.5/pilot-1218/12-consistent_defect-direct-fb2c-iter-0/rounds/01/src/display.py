"""Command-line display, filtering and segment statistics for processed store data."""

import pandas as pd


TABLE_COLUMNS = [
    "Business Group",
    "Trans Date",
    "Store ID",
    "Brand",
    "Org Path",
    "Private Domain Type",
    "RFM Segment",
    "Avg Monthly Amount",
    "Value Tag",
    "Data Detail Link",
]

STATS_COLUMNS = ["segment", "store_count", "store_ratio", "amount_total", "amount_ratio"]


class DataDisplay:
    """Holds processed data, applies interactive filters and renders tables."""

    def __init__(self):
        self._df = pd.DataFrame()
        self._segment = None
        self._start = None
        self._end = None

    # ------------------------------------------------------------------ #
    # Loading and filtering
    # ------------------------------------------------------------------ #
    def load_processed_data(self, df):
        self._df = df.copy() if df is not None else pd.DataFrame()
        if not self._df.empty and "trans_date" in self._df.columns:
            self._df["trans_date"] = pd.to_datetime(self._df["trans_date"])
        self.reset_filters()

    def filter_by_segment(self, segment):
        """Filter by RFM segment name (case-insensitive). None or '' clears the filter."""
        if segment is None or str(segment).strip() == "":
            self._segment = None
        else:
            self._segment = str(segment).strip()

    def filter_by_date_range(self, start=None, end=None):
        """Filter transactions by inclusive date range. None clears a bound."""
        start_ts = pd.to_datetime(start) if start not in (None, "") else None
        end_ts = pd.to_datetime(end) if end not in (None, "") else None
        if start_ts is not None and end_ts is not None and start_ts > end_ts:
            raise ValueError("Start date must not be later than end date.")
        self._start = start_ts
        self._end = end_ts

    def reset_filters(self):
        self._segment = None
        self._start = None
        self._end = None

    def get_filtered_data(self):
        data = self._df
        if data.empty:
            return data.copy()
        mask = pd.Series(True, index=data.index)
        if self._segment:
            mask &= data["segment"].astype(str).str.lower() == self._segment.lower()
        if self._start is not None:
            mask &= data["trans_date"].dt.normalize() >= self._start.normalize()
        if self._end is not None:
            mask &= data["trans_date"].dt.normalize() <= self._end.normalize()
        return data[mask].copy()

    def list_segments(self):
        if self._df.empty or "segment" not in self._df.columns:
            return []
        return sorted(self._df["segment"].dropna().unique().tolist())

    # ------------------------------------------------------------------ #
    # Tables
    # ------------------------------------------------------------------ #
    def build_table(self, df=None):
        data = self.get_filtered_data() if df is None else df
        if data.empty:
            return pd.DataFrame(columns=TABLE_COLUMNS)

        table = data.sort_values(["biz_id", "trans_date"], kind="stable")
        out = pd.DataFrame(
            {
                "Business Group": table["biz_id"].values,
                "Trans Date": pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d").values,
                "Store ID": table["store_id"].values,
                "Brand": table["brand_name"].values,
                "Org Path": table["org_path"].values,
                "Private Domain Type": table["private_domain_type"].values,
                "RFM Segment": table["segment"].values,
                "Avg Monthly Amount": pd.to_numeric(table["monetary"], errors="coerce").round(2).values,
                "Value Tag": table["value_tag"].values,
                "Data Detail Link": table["detail_link"].values,
            },
            columns=TABLE_COLUMNS,
        )
        return out.reset_index(drop=True)

    def render_table(self, df=None):
        table = self.build_table(df)
        if table.empty:
            return "No records match the current filters."
        with pd.option_context(
            "display.max_columns", None,
            "display.width", 400,
            "display.max_colwidth", None,
        ):
            return table.to_string(index=False)

    # ------------------------------------------------------------------ #
    # Segment statistics
    # ------------------------------------------------------------------ #
    def segment_statistics(self, df=None):
        """Store-count and transaction-amount proportions per segment (computed on all loaded data)."""
        data = self._df if df is None else df
        if data.empty:
            return pd.DataFrame(columns=STATS_COLUMNS)

        total_stores = data["store_id"].nunique()
        total_amount = float(pd.to_numeric(data["amount"], errors="coerce").sum())
        rows = []
        for segment, group in data.groupby("segment"):
            stores = group["store_id"].nunique()
            amount = float(pd.to_numeric(group["amount"], errors="coerce").sum())
            rows.append(
                {
                    "segment": segment,
                    "store_count": int(stores),
                    "store_ratio": stores / total_stores if total_stores else 0.0,
                    "amount_total": amount,
                    "amount_ratio": amount / total_amount if total_amount else 0.0,
                }
            )
        stats = pd.DataFrame(rows, columns=STATS_COLUMNS)
        return stats.sort_values("store_count", ascending=False, kind="stable").reset_index(drop=True)

    def render_segment_statistics(self):
        stats = self.segment_statistics()
        if stats.empty:
            return "No segment statistics available."
        view = pd.DataFrame(
            {
                "Segment": stats["segment"],
                "Store Count": stats["store_count"],
                "Store Ratio": stats["store_ratio"].map(lambda v: f"{v:.2%}"),
                "Amount Total": stats["amount_total"].round(2),
                "Amount Ratio": stats["amount_ratio"].map(lambda v: f"{v:.2%}"),
            }
        )
        with pd.option_context("display.width", 300, "display.max_colwidth", None):
            return view.to_string(index=False)
