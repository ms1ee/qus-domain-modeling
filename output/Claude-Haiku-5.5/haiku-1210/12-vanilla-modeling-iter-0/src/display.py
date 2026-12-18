"""Command-line table display, drill-down links, filtering and segment statistics."""

from datetime import date, datetime

import pandas as pd

import config
from data_processor import SEGMENT_MAP

REQUIRED_PROCESSED_COLS = [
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
    "amount",
]

DISPLAY_COLUMNS = [
    "biz_id",
    "trans_date",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "segment_type",
    "avg_monthly_amount",
    "value_tag",
    "Data Detail Link",
]


def _to_timestamp(value):
    if isinstance(value, pd.Timestamp):
        return value.normalize()
    if isinstance(value, (datetime, date)):
        return pd.Timestamp(value).normalize()
    try:
        return pd.to_datetime(str(value).strip(), format="%Y-%m-%d")
    except (ValueError, TypeError) as exc:
        raise ValueError(f"Invalid date '{value}', expected YYYY-MM-DD") from exc


class DataDisplay:
    def __init__(self):
        self.processed_df = None

    def load_processed_data(self, df):
        if df is None:
            raise ValueError("processed data is None")
        missing = [c for c in REQUIRED_PROCESSED_COLS if c not in df.columns]
        if missing:
            raise ValueError(f"processed data is missing columns: {missing}")
        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        self.processed_df = data

    def _source(self, df=None):
        if df is not None:
            return df
        if self.processed_df is None:
            raise RuntimeError("No processed data loaded. Call load_processed_data() first.")
        return self.processed_df

    @staticmethod
    def available_segments():
        return list(SEGMENT_MAP.values())

    def filter_data(self, segment=None, start_date=None, end_date=None, df=None):
        src = self._source(df)
        mask = pd.Series(True, index=src.index)
        if segment:
            target = str(segment).strip().lower()
            mask &= src["segment"].astype(str).str.strip().str.lower() == target
        if start_date:
            start = _to_timestamp(start_date)
            mask &= pd.to_datetime(src["trans_date"]) >= start
        if end_date:
            end = _to_timestamp(end_date)
            mask &= pd.to_datetime(src["trans_date"]) <= end
        return src.loc[mask]

    def build_display_table(self, df=None):
        src = self._source(df)
        if src.empty:
            return pd.DataFrame(columns=DISPLAY_COLUMNS)
        ordered = src.assign(trans_date=pd.to_datetime(src["trans_date"])).sort_values(
            ["biz_id", "trans_date"], kind="mergesort"
        )
        table = pd.DataFrame(
            {
                "biz_id": ordered["biz_id"].to_numpy(),
                "trans_date": ordered["trans_date"].dt.strftime("%Y-%m-%d").to_numpy(),
                "store_id": ordered["store_id"].to_numpy(),
                "brand_name": ordered["brand_name"].to_numpy(),
                "org_path": ordered["org_path"].to_numpy(),
                "private_domain_type": ordered["private_domain_type"].to_numpy(),
                "segment_type": ordered["segment"].to_numpy(),
                "avg_monthly_amount": ordered["monetary"].astype(float).round(2).to_numpy(),
                "value_tag": ordered["value_tag"].to_numpy(),
                "Data Detail Link": ordered["detail_link"].to_numpy(),
            }
        )
        return table.reset_index(drop=True)

    def render_table(self, table):
        if table is None or table.empty:
            return "(no rows match the current filters)"
        with pd.option_context(
            "display.max_columns", None, "display.width", 300, "display.max_colwidth", None
        ):
            return table.to_string(index=False)

    def segment_statistics(self, df=None):
        columns = [
            "segment",
            "store_count",
            "store_count_proportion",
            "amount",
            "amount_contribution_proportion",
        ]
        src = self._source(df)
        if src.empty:
            return pd.DataFrame(columns=columns)

        total_stores = src["store_id"].nunique()
        total_amount = float(src["amount"].sum())
        rows = []
        for seg, g in src.groupby("segment"):
            store_count = g["store_id"].nunique()
            amount = float(g["amount"].sum())
            rows.append(
                {
                    "segment": seg,
                    "store_count": int(store_count),
                    "store_count_proportion": round(store_count / total_stores, 4)
                    if total_stores
                    else 0.0,
                    "amount": round(amount, 2),
                    "amount_contribution_proportion": round(amount / total_amount, 4)
                    if total_amount
                    else 0.0,
                }
            )
        out = pd.DataFrame(rows, columns=columns)
        return out.sort_values("store_count", ascending=False).reset_index(drop=True)

    def render_segment_statistics(self, df=None):
        return self.render_table(self.segment_statistics(df))
