"""Data integration, cleansing, feature engineering and RFM segmentation."""

from datetime import datetime

import numpy as np
import pandas as pd


# (R high, F high, M high) -> segment, in the standard RFM order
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

SEGMENT_NAMES = list(SEGMENT_MAP.values())

RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]


class DataProcessor:
    """Runs the end-to-end analytics pipeline on loaded simulated tables."""

    RELEVANT_PRIVATE_DOMAIN_TYPES = ("Enterprise WeChat", "Mini Program", "App")
    HIGH_VALUE_TYPE = "High Value"
    DEFAULT_BRAND = "Unknown Brand"
    DEFAULT_REPO = "unknown-repo"
    DEDUP_KEYS = ["biz_id", "trans_date", "store_id"]

    # Recency thresholds (days): <= HIGH -> score 3, <= MID -> score 2, else 1
    RECENCY_HIGH_DAYS = 30
    RECENCY_MID_DAYS = 90
    # Frequency / monetary thresholds as (mid, high) tuples.
    # None means derived from the data (tertile quantiles).
    FREQUENCY_THRESHOLDS = None
    MONETARY_THRESHOLDS = None

    # Relative trend ratio (trend slope / monthly monetary) for value tags
    TREND_RATIO = 0.05
    STL_MAX_PERIOD = 12

    def __init__(self):
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None

    # ------------------------------------------------------------------
    # Loading
    # ------------------------------------------------------------------
    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()

    def _check_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise RuntimeError("No data loaded. Call load_data() first.")

    # ------------------------------------------------------------------
    # Integration, cleansing and filtering
    # ------------------------------------------------------------------
    def data_integration(self):
        self._check_loaded()

        # Store dimension: fill missing brand names
        store = self.store_df.copy()
        brand = store["brand_name"].astype("object")
        blank = brand.isna() | brand.astype(str).str.strip().eq("")
        store["brand_name"] = brand.mask(blank, self.DEFAULT_BRAND)
        store["opening_date"] = pd.to_datetime(store["opening_date"])

        # Sales detail: remove NULL amounts, normalise types
        sales = self.sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales.dropna(subset=["amount", "trans_date"])

        # Warehouse information: one repository per business group
        warehouse = self.warehouse_df.drop_duplicates(subset=["biz_id"])

        # Multi-table join
        df = sales.merge(store, on="store_key", how="inner")
        df = df.merge(warehouse, on="biz_id", how="left")
        df["git_repo"] = df["git_repo"].fillna(self.DEFAULT_REPO)

        # Outlier filtering: non-positive amounts or transactions before opening
        df = df[(df["amount"] > 0) & (df["trans_date"] >= df["opening_date"])]

        # Conditional filtering: high-value stores of relevant private domain types
        df = df[
            (df["a_value_type"] == self.HIGH_VALUE_TYPE)
            & (df["private_domain_type"].isin(self.RELEVANT_PRIVATE_DOMAIN_TYPES))
        ]

        # Deduplication: keep the latest record per composite key
        df = df.sort_values("trans_date", ascending=False, kind="mergesort")
        df = df.drop_duplicates(subset=self.DEDUP_KEYS, keep="first")
        df = df.sort_values(["biz_id", "trans_date"], kind="mergesort").reset_index(drop=True)
        return df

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

        grouped = (
            d.groupby("store_id")
            .agg(
                first_date=("trans_date", "min"),
                last_date=("trans_date", "max"),
                txn_count=("amount", "size"),
                total_amount=("amount", "sum"),
            )
            .reset_index()
        )

        now = pd.Timestamp(datetime.now())
        grouped["recency"] = (now - grouped["last_date"]).dt.days.clip(lower=0)

        span_months = ((grouped["last_date"] - grouped["first_date"]).dt.days / 30.0).clip(lower=1.0)
        grouped["frequency"] = grouped["txn_count"] / span_months
        grouped["monetary"] = grouped["total_amount"] / span_months

        return grouped[RFM_COLUMNS].reset_index(drop=True)

    # ------------------------------------------------------------------
    # Time series decomposition
    # ------------------------------------------------------------------
    def time_series_decomposition(self, df):
        cols = ["store_id", "trend", "seasonal", "residual"]
        if df is None or df.empty:
            return pd.DataFrame(columns=cols)

        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"], errors="coerce")
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")
        d = d.dropna(subset=["trans_date", "amount"])
        if d.empty:
            return pd.DataFrame(columns=cols)

        d["month"] = d["trans_date"].dt.to_period("M")
        monthly = d.groupby(["store_id", "month"])["amount"].sum()

        rows = []
        for store_id, series in monthly.groupby(level=0):
            s = series.droplevel(0)
            months = pd.period_range(s.index.min(), s.index.max(), freq="M")
            y = s.reindex(months, fill_value=0.0).to_numpy(dtype=float)

            trend, seasonal, _residual = self._stl_decompose(y)
            if len(trend) >= 2:
                slope = float(np.polyfit(np.arange(len(trend)), trend, 1)[0])
            else:
                slope = 0.0

            rows.append(
                {
                    "store_id": store_id,
                    "trend": slope,
                    "seasonal": float(seasonal[-1]),
                    "residual": float(_residual[-1]),
                }
            )

        return pd.DataFrame(rows, columns=cols)

    def _stl_decompose(self, y):
        """Lightweight STL-style decomposition (moving-average trend, periodic seasonal).

        Returns (trend, seasonal, residual) numpy arrays of the same length as y.
        """
        n = len(y)
        if n < 4:
            trend = np.full(n, float(np.mean(y)))
            seasonal = np.zeros(n)
            residual = y - trend
            return trend, seasonal, residual

        period = min(self.STL_MAX_PERIOD, n // 2)
        trend = (
            pd.Series(y)
            .rolling(window=period, center=True, min_periods=1)
            .mean()
            .to_numpy(dtype=float)
        )
        detrended = y - trend
        pos = np.arange(n) % period
        pattern = np.array([detrended[pos == k].mean() for k in range(period)])
        pattern = pattern - pattern.mean()
        seasonal = pattern[pos]
        residual = y - trend - seasonal
        return trend, seasonal, residual

    # ------------------------------------------------------------------
    # Value tags
    # ------------------------------------------------------------------
    def generate_value_tags(self, rfm_df, decomp_df):
        cols = ["store_id", "value_tag"]
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=cols)

        base = rfm_df[["store_id", "monetary"]].merge(
            decomp_df[["store_id", "trend"]] if decomp_df is not None and not decomp_df.empty
            else pd.DataFrame({"store_id": [], "trend": []}),
            on="store_id",
            how="left",
        )
        base["trend"] = base["trend"].fillna(0.0)
        denom = base["monetary"].abs().clip(lower=1.0)
        rel = base["trend"] / denom

        tags = np.select(
            [rel > self.TREND_RATIO, rel >= -self.TREND_RATIO],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return pd.DataFrame({"store_id": base["store_id"].values, "value_tag": tags})

    # ------------------------------------------------------------------
    # RFM segmentation
    # ------------------------------------------------------------------
    @staticmethod
    def _quantile_thresholds(series, configured):
        if configured is not None:
            return float(configured[0]), float(configured[1])
        return float(series.quantile(1 / 3)), float(series.quantile(2 / 3))

    @staticmethod
    def _score_higher_better(series, mid, high):
        return np.where(series >= high, 3, np.where(series >= mid, 2, 1))

    def rfm_segmentation(self, rfm_df):
        out_cols = list(RFM_COLUMNS) + ["R_score", "F_score", "M_score", "segment"]
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=out_cols)

        out = rfm_df[RFM_COLUMNS].copy().reset_index(drop=True)

        out["R_score"] = np.where(
            out["recency"] <= self.RECENCY_HIGH_DAYS,
            3,
            np.where(out["recency"] <= self.RECENCY_MID_DAYS, 2, 1),
        )

        f_mid, f_high = self._quantile_thresholds(out["frequency"], self.FREQUENCY_THRESHOLDS)
        out["F_score"] = self._score_higher_better(out["frequency"], f_mid, f_high)

        m_mid, m_high = self._quantile_thresholds(out["monetary"], self.MONETARY_THRESHOLDS)
        out["M_score"] = self._score_higher_better(out["monetary"], m_mid, m_high)

        high_r = out["R_score"].to_numpy() == 3
        high_f = out["F_score"].to_numpy() == 3
        high_m = out["M_score"].to_numpy() == 3
        out["segment"] = [
            SEGMENT_MAP[(bool(r), bool(f), bool(m))]
            for r, f, m in zip(high_r, high_f, high_m)
        ]
        return out[out_cols]

    def segment_statistics(self, df):
        """Store-count and transaction-amount proportions per segment."""
        cols = ["segment", "store_count", "store_ratio", "transaction_amount", "amount_ratio"]
        if df is None or df.empty or "segment" not in df.columns:
            return pd.DataFrame(columns=cols)

        stores = df.drop_duplicates(subset=["store_id"])
        store_count = stores.groupby("segment")["store_id"].nunique()
        amount_sum = df.groupby("segment")["amount"].sum()

        stats = pd.DataFrame(
            {"store_count": store_count, "transaction_amount": amount_sum}
        ).fillna(0).reset_index()

        total_stores = stats["store_count"].sum()
        total_amount = stats["transaction_amount"].sum()
        stats["store_ratio"] = stats["store_count"] / total_stores if total_stores else 0.0
        stats["amount_ratio"] = (
            stats["transaction_amount"] / total_amount if total_amount else 0.0
        )
        stats["segment"] = pd.Categorical(
            stats["segment"], categories=SEGMENT_NAMES, ordered=True
        )
        stats = stats.sort_values("segment").reset_index(drop=True)
        stats["segment"] = stats["segment"].astype(str)
        return stats[cols]

    # ------------------------------------------------------------------
    # Whole pipeline
    # ------------------------------------------------------------------
    def process_all(self):
        df = self.data_integration()

        out_cols = list(df.columns) + [
            "recency",
            "frequency",
            "monetary",
            "segment",
            "value_tag",
            "detail_link",
        ]
        if df.empty:
            return pd.DataFrame(columns=out_cols)

        base = df[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(base)
        decomp = self.time_series_decomposition(base)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        metrics = seg[["store_id", "recency", "frequency", "monetary", "segment"]].merge(
            tags, on="store_id", how="left"
        )
        result = df.merge(metrics, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])

        date_str = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = (
            "git://"
            + result["git_repo"].astype(str)
            + "/stores/"
            + result["store_id"].astype(str)
            + "/transactions/"
            + date_str
        )
        return result.reset_index(drop=True)
