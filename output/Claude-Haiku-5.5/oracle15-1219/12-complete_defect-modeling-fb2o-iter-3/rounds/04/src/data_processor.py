"""Data cleansing, feature engineering, RFM segmentation and pipeline logic."""

from datetime import datetime
from urllib.parse import urlencode

import numpy as np
import pandas as pd

HIGH_VALUE_TYPE = "high value"

DETAIL_BASE_URL = "https://retail-analytics.example.com/data-detail"

DEFAULT_RFM_THRESHOLDS = {
    # Recency in days since last transaction: lower is better
    "recency_high_days": 30,
    "recency_medium_days": 90,
    # Frequency in average monthly transactions: higher is better
    "frequency_high": 1.0,
    "frequency_medium": 0.5,
    # Monetary in average monthly transaction amount: higher is better
    "monetary_high": 1000.0,
    "monetary_medium": 300.0,
}

# key: (R is high, F is high, M is high) -> segment name
SEGMENT_MAP = {
    (True, True, True): "High-Value Customer",
    (False, True, True): "Important Retention Customer",
    (True, False, True): "Important Development Customer",
    (False, False, True): "Important Recovery Customer",
    (True, True, False): "General Value Customer",
    (False, True, False): "General Retained Customer",
    (True, False, False): "General Development Customer",
    (False, False, False): "General New Customer",
}

RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
DECOMP_COLUMNS = ["store_id", "trend", "seasonal", "residual"]
TAG_COLUMNS = ["store_id", "value_tag"]
PROCESSED_COLUMNS = [
    "store_key",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "a_value_type",
    "opening_date",
    "biz_id",
    "trans_date",
    "amount",
    "git_repo",
    "recency",
    "frequency",
    "monetary",
    "segment",
    "value_tag",
    "detail_link",
]


def _stl_decompose(y):
    """STL-style decomposition (trend, seasonal, residual) using numpy/pandas.

    The trend is a centered moving average, the seasonal component is the
    average detrended value at each position within the period (centered to
    zero mean), and the residual is what remains. The period is the yearly
    cycle (12 months) when enough history exists, otherwise a shorter one.
    """
    y = np.asarray(y, dtype=float)
    n = len(y)
    if n == 0:
        return np.array([]), np.array([]), np.array([])

    period = min(12, n // 2) if n >= 4 else 1

    if period >= 2:
        window = period if period % 2 == 1 else period + 1
    else:
        window = 3 if n >= 3 else 1

    trend = pd.Series(y).rolling(window, center=True, min_periods=1).mean().to_numpy()
    detrended = y - trend

    if period >= 2:
        pattern = np.array([detrended[k::period].mean() for k in range(period)])
        pattern = pattern - pattern.mean()
        seasonal = pattern[np.arange(n) % period]
    else:
        seasonal = np.zeros(n)

    residual = y - trend - seasonal
    return trend, seasonal, residual


def _norm_key(series):
    """Normalize join keys to trimmed strings so that type/whitespace
    differences do not silently break joins."""
    return series.astype(str).str.strip()


class DataProcessor:
    """Loads simulated tables and runs cleansing, metrics and segmentation."""

    def __init__(self, rfm_thresholds=None):
        self.rfm_thresholds = dict(DEFAULT_RFM_THRESHOLDS)
        if rfm_thresholds:
            self.rfm_thresholds.update(rfm_thresholds)
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None
        self.processed_df = None

    # ------------------------------------------------------------------
    # Loading
    # ------------------------------------------------------------------
    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy() if store_df is not None else None
        self.sales_df = sales_df.copy() if sales_df is not None else None
        self.warehouse_df = warehouse_df.copy() if warehouse_df is not None else None

    # ------------------------------------------------------------------
    # Multi-table join and high-value filtering
    # ------------------------------------------------------------------
    def data_integration(self):
        """Join store dimension, sales detail and warehouse tables and keep
        only high-value stores. Returns all columns of the joined rows."""
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise ValueError("Data must be loaded with load_data() before processing.")

        # Store dimension: keep only high-value stores, one row per store_key
        # so that the join cannot fan out sales rows.
        stores = self.store_df.copy()
        stores["store_key"] = _norm_key(stores["store_key"])
        stores["store_id"] = _norm_key(stores["store_id"])
        type_norm = stores["a_value_type"].astype(str).str.strip().str.lower()
        stores = stores[type_norm == HIGH_VALUE_TYPE].copy()
        stores = stores.drop_duplicates(subset=["store_key"], keep="first")
        stores["opening_date"] = pd.to_datetime(stores["opening_date"], errors="coerce")

        # Sales detail: normalize join keys
        sales = self.sales_df.copy()
        sales["store_key"] = _norm_key(sales["store_key"])
        sales["biz_id"] = _norm_key(sales["biz_id"])

        # Join sales -> stores via store_key
        merged = sales.merge(stores, on="store_key", how="inner")

        # Join sales -> warehouse via biz_id
        warehouse = self.warehouse_df[["biz_id", "git_repo"]].copy()
        warehouse["biz_id"] = _norm_key(warehouse["biz_id"])
        warehouse = warehouse.drop_duplicates("biz_id")
        merged = merged.merge(warehouse, on="biz_id", how="left")

        return merged.reset_index(drop=True)

    # ------------------------------------------------------------------
    # Cleansing and deduplication
    # ------------------------------------------------------------------
    def _cleanse(self, df):
        if df is None or df.empty:
            return df.copy() if df is not None else pd.DataFrame()

        data = df.copy()

        # Missing values
        data["brand_name"] = data["brand_name"].replace("", np.nan).fillna("Unknown Brand")
        data["git_repo"] = data["git_repo"].fillna("Unknown Repo")
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["opening_date"] = pd.to_datetime(data["opening_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["amount", "trans_date"])

        # Outliers: non-positive amounts and transactions before opening
        data = data[data["amount"] > 0]
        data = data[data["trans_date"] >= data["opening_date"]]

        # Deduplicate on biz_id + trans_date + store_id, keep latest
        data = data.sort_values("trans_date", ascending=False, kind="mergesort")
        data = data.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")

        return data.sort_values(["biz_id", "trans_date"]).reset_index(drop=True)

    # ------------------------------------------------------------------
    # RFM metrics
    # ------------------------------------------------------------------
    def calculate_rfm_metrics(self, df):
        if df is None or df.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"], errors="coerce")
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")
        d = d.dropna(subset=["trans_date", "amount"])
        if d.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        now = pd.Timestamp(datetime.now())
        agg = (
            d.groupby("store_id")
            .agg(
                first_date=("trans_date", "min"),
                last_date=("trans_date", "max"),
                tx_count=("amount", "size"),
                total_amount=("amount", "sum"),
            )
            .reset_index()
        )

        agg["recency"] = (now - agg["last_date"]).dt.days.clip(lower=0).astype(int)
        agg["months"] = ((agg["last_date"] - agg["first_date"]).dt.days / 30.0).clip(lower=1.0)
        agg["frequency"] = (agg["tx_count"] / agg["months"]).round(4)
        agg["monetary"] = (agg["total_amount"] / agg["months"]).round(2)

        return agg[RFM_COLUMNS].reset_index(drop=True)

    # ------------------------------------------------------------------
    # Time series decomposition
    # ------------------------------------------------------------------
    def time_series_decomposition(self, df):
        """Decompose each store's monthly transaction amount.

        Output per store:
          trend    - slope of the trend component (change per month)
          seasonal - seasonal component at the latest month
          residual - residual component at the latest month
        """
        if df is None or df.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)

        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"], errors="coerce")
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")
        d = d.dropna(subset=["trans_date", "amount"])
        if d.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)

        d["month"] = d["trans_date"].dt.to_period("M")

        rows = []
        for store_id, grp in d.groupby("store_id"):
            monthly = grp.groupby("month")["amount"].sum()
            full_index = pd.period_range(monthly.index.min(), monthly.index.max(), freq="M")
            series = monthly.reindex(full_index, fill_value=0.0).to_numpy(dtype=float)

            trend, seasonal, residual = _stl_decompose(series)
            if len(trend) >= 2:
                slope = float(np.polyfit(np.arange(len(trend)), trend, 1)[0])
            else:
                slope = 0.0

            rows.append(
                {
                    "store_id": store_id,
                    "trend": round(slope, 4),
                    "seasonal": round(float(seasonal[-1]), 4),
                    "residual": round(float(residual[-1]), 4),
                }
            )

        return pd.DataFrame(rows, columns=DECOMP_COLUMNS)

    # ------------------------------------------------------------------
    # High-value attribute labels
    # ------------------------------------------------------------------
    def generate_value_tags(self, rfm_df, decomp_df):
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=TAG_COLUMNS)

        base = rfm_df[["store_id", "monetary"]].copy()
        if decomp_df is not None and not decomp_df.empty:
            trend_df = decomp_df[["store_id", "trend"]].copy()
        else:
            trend_df = pd.DataFrame({"store_id": pd.Series(dtype=object), "trend": pd.Series(dtype=float)})

        merged = base.merge(trend_df, on="store_id", how="left")
        merged["trend"] = merged["trend"].fillna(0.0).astype(float)

        # Trend slope relative to the store's average monthly amount
        denom = np.maximum(merged["monetary"].astype(float).to_numpy(), 1.0)
        relative_trend = merged["trend"].to_numpy() / denom

        conditions = [relative_trend > 0.05, relative_trend < -0.05]
        choices = ["Growth High Value", "Potential High Value"]
        merged["value_tag"] = np.select(conditions, choices, default="Stable High Value")

        return merged[TAG_COLUMNS].reset_index(drop=True)

    # ------------------------------------------------------------------
    # RFM segmentation
    # ------------------------------------------------------------------
    def rfm_segmentation(self, rfm_df):
        df = rfm_df.copy()
        t = self.rfm_thresholds

        rec = pd.to_numeric(df["recency"], errors="coerce").astype(float).to_numpy()
        freq = pd.to_numeric(df["frequency"], errors="coerce").astype(float).to_numpy()
        mon = pd.to_numeric(df["monetary"], errors="coerce").astype(float).to_numpy()

        r = np.where(rec <= t["recency_high_days"], 3,
                     np.where(rec <= t["recency_medium_days"], 2, 1))
        f = np.where(freq >= t["frequency_high"], 3,
                     np.where(freq >= t["frequency_medium"], 2, 1))
        m = np.where(mon >= t["monetary_high"], 3,
                     np.where(mon >= t["monetary_medium"], 2, 1))

        df["R_score"] = r.astype(int)
        df["F_score"] = f.astype(int)
        df["M_score"] = m.astype(int)

        segments = [
            SEGMENT_MAP[(int(a) == 3, int(b) == 3, int(c) == 3)]
            for a, b, c in zip(r, f, m)
        ]
        df["segment"] = pd.Series(segments, index=df.index, dtype=object)
        return df.reset_index(drop=True)

    # ------------------------------------------------------------------
    # Whole pipeline
    # ------------------------------------------------------------------
    def process_all(self):
        integrated = self._cleanse(self.data_integration())
        if integrated.empty:
            self.processed_df = pd.DataFrame(columns=PROCESSED_COLUMNS)
            return self.processed_df

        base = integrated[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(base)
        decomp = self.time_series_decomposition(base)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        result = integrated.merge(
            seg[["store_id", "recency", "frequency", "monetary", "segment"]],
            on="store_id",
            how="left",
        )
        result = result.merge(tags, on="store_id", how="left")

        result["trans_date"] = pd.to_datetime(result["trans_date"])
        date_strs = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = [
            DETAIL_BASE_URL + "?" + urlencode(
                [
                    ("store_key", str(sk)),
                    ("store_id", str(s)),
                    ("biz_id", str(b)),
                    ("trans_date", d),
                ]
            )
            for sk, s, b, d in zip(
                result["store_key"], result["store_id"], result["biz_id"], date_strs
            )
        ]

        self.processed_df = result.reset_index(drop=True)
        return self.processed_df
