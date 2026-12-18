"""Command-line table rendering, filtering and segment statistics."""

import pandas as pd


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
    "git_repo",
    "detail_link",
    "amount",
]


class DataDisplay:
    """Presents processed high-value store data as tables and supports filtering."""

    def __init__(self):
        self.data = None

    def load_processed_data(self, df):
        """Store a copy of the processed data, normalised for display and filtering."""
        if df is None:
            df = pd.DataFrame(columns=REQUIRED_COLUMNS)
        data = df.copy()
        for col in REQUIRED_COLUMNS:
            if col not in data.columns:
                data[col] = None
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data = data.sort_values(["biz_id", "trans_date"], kind="mergesort").reset_index(drop=True)
        self.data = data

    def _get_data(self, df=None):
        if df is not None:
            return df.copy()
        if self.data is None:
            return pd.DataFrame(columns=REQUIRED_COLUMNS)
        return self.data.copy()

    # ------------------------------------------------------------------
    # Filtering
    # ------------------------------------------------------------------
    def filter_by_segment(self, segment, df=None):
        base = self._get_data(df)
        if base.empty or segment is None:
            return base
        target = str(segment).strip().lower()
        mask = base["segment"].astype(str).str.strip().str.lower() == target
        return base[mask].reset_index(drop=True)

    def filter_by_date_range(self, start=None, end=None, df=None):
        base = self._get_data(df)
        if base.empty:
            return base
        if start:
            start_ts = pd.to_datetime(start)
            base = base[base["trans_date"] >= start_ts]
        if end:
            end_ts = pd.to_datetime(end)
            base = base[base["trans_date"] <= end_ts]
        return base.reset_index(drop=True)

    # ------------------------------------------------------------------
    # Table rendering
    # ------------------------------------------------------------------
    def get_display_table(self, df=None):
        base = self._get_data(df)
        columns = [
            "biz_id",
            "trans_date",
            "store_id",
            "brand_name",
            "org_path",
            "private_domain_type",
            "segment",
            "avg_monthly_amount",
            "value_tag",
            "store_link",
            "Data Detail Link",
        ]
        if base.empty:
            return pd.DataFrame(columns=columns)

        dates = pd.to_datetime(base["trans_date"]).dt.strftime("%Y-%m-%d")
        store_links = [
            f"repo://{repo}/{sid}?date={d}"
            for repo, sid, d in zip(base["git_repo"], base["store_id"], dates)
        ]
        out = pd.DataFrame(
            {
                "biz_id": base["biz_id"].to_numpy(),
                "trans_date": dates.to_numpy(),
                "store_id": base["store_id"].to_numpy(),
                "brand_name": base["brand_name"].to_numpy(),
                "org_path": base["org_path"].to_numpy(),
                "private_domain_type": base["private_domain_type"].to_numpy(),
                "segment": base["segment"].to_numpy(),
                "avg_monthly_amount": pd.to_numeric(base["monetary"], errors="coerce")
                .round(2)
                .to_numpy(),
                "value_tag": base["value_tag"].to_numpy(),
                "store_link": store_links,
                "Data Detail Link": base["detail_link"].to_numpy(),
            }
        )
        return out[columns]

    def format_table(self, df=None):
        table = self.get_display_table(df)
        if table.empty:
            return "No records match the current filters."
        return table.to_string(index=False)

    # ------------------------------------------------------------------
    # Segment statistics
    # ------------------------------------------------------------------
    def segment_statistics(self, df=None):
        base = self._get_data(df)
        cols = ["segment", "store_count", "store_ratio", "amount_sum", "amount_ratio"]
        if base.empty:
            return pd.DataFrame(columns=cols)

        base["amount"] = pd.to_numeric(base["amount"], errors="coerce")
        total_stores = base["store_id"].nunique()
        total_amount = float(base["amount"].sum())

        grouped = (
            base.groupby("segment")
            .agg(store_count=("store_id", "nunique"), amount_sum=("amount", "sum"))
            .reset_index()
        )
        grouped["store_ratio"] = grouped["store_count"] / total_stores if total_stores else 0.0
        grouped["amount_ratio"] = grouped["amount_sum"] / total_amount if total_amount else 0.0
        grouped["store_ratio"] = (grouped["store_ratio"] * 100).round(2)
        grouped["amount_ratio"] = (grouped["amount_ratio"] * 100).round(2)
        grouped["amount_sum"] = grouped["amount_sum"].round(2)
        grouped = grouped.rename(
            columns={"store_ratio": "store_ratio_pct", "amount_ratio": "amount_ratio_pct"}
        )
        grouped = grouped.sort_values("store_count", ascending=False).reset_index(drop=True)
        return grouped[["segment", "store_count", "store_ratio_pct", "amount_sum", "amount_ratio_pct"]]

    def print_table(self, df=None):
        print(self.format_table(df))
