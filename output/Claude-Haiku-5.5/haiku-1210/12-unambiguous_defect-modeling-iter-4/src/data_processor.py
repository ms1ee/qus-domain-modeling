"""Data cleansing, integration, feature engineering and RFM segmentation.

Pipeline:
    load_data -> data_integration -> calculate_rfm_metrics
              -> time_series_decomposition -> generate_value_tags
              -> rfm_segmentation -> process_all
"""

from datetime import datetime

import numpy as np
import pandas as pd


HIGH_VALUE_TYPE = "High Value"
DEFAULT_BRAND = "Unknown Brand"
RELEVANT_PRIVATE_DOMAIN_TYPES = ["Membership", "Mini Program", "Enterprise WeChat"]

# Configurable industry thresholds used for R / F / M tiers.
# Recency is in days (lower is better); frequency is average monthly transactions
# and monetary is average monthly transaction amount (higher is better).
RFM_THRESHOLDS = {
    "recency": {"high": 90, "medium": 180},
    "frequency": {"medium": 0.3, "high": 0.6},
    "monetary": {"medium": 300.0, "high": 1000.0},
}

# Value tag rules (trend is the relative monthly growth rate of the STL trend component).
GROWTH_TREND_THRESHOLD = 0.02
DECLINE_TREND_THRESHOLD = -0.02
ACTIVE_RECENCY_DAYS = 180

# (R high, F high, M high) -> segment type. A dimension counts as high only at score 3.
SEGMENT_MAP = {
    (True, True, True): "High-Value Customer",
    (False, True, True): "Important Retention Customer",
    (True, False, True): "Important Development Customer",
    (False, False, True): "Important Recovery Customer",
    (True, True, False): "General Value Customer",
    (False, True, False): "General Retained Customer",
    (True, False, False): "General New Customer",
    (False, False, False): "General Development Customer",
}

DETAIL_LINK_BASE = "git://"

PROCESSED_COLUMNS = [
    "store_key",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "opening_date",
    "a_value_type",
    "biz_id",
    "git_repo",
    "trans_date",
    "amount",
    "recency",
    "frequency",
    "monetary",
    "segment",
    "value_tag",
    "detail_link",
]


def _stl_loess(y, window):
    """Local linear LOESS smoother with tricube weights (pure numpy)."""
    n = len(y)
    y = np.asarray(y, dtype=float)
    if n < 3:
        return y.copy()
    window = min(max(3, int(window)), n)
    x = np.arange(n, dtype=float)
    out = np.empty(n, dtype=float)
    for i in range(n):
        dist = np.abs(x - x[i])
        h = np.partition(dist, window - 1)[window - 1]
        if h <= 0:
            h = 1.0
        u = dist / h
        w = np.where(u < 1.0, (1.0 - u ** 3) ** 3, 0.0)
        sw = w.sum()
        if sw <= 0:
            out[i] = y[i]
            continue
        mx = (w * x).sum() / sw
        my = (w * y).sum() / sw
        sxx = (w * (x - mx) ** 2).sum()
        if sxx <= 1e-12:
            out[i] = my
        else:
            b = (w * (x - mx) * (y - my)).sum() / sxx
            out[i] = my + b * (x[i] - mx)
    return out


def _stl_decompose(y, inner_iter=2):
    """Simplified STL decomposition: returns (trend, seasonal, residual) arrays.

    Seasonal component is estimated from cycle-subseries means and trend from a
    LOESS smoother, iterated in an inner loop as in classic STL.
    """
    y = np.asarray(y, dtype=float)
    n = len(y)
    if n < 4:
        x = np.arange(n, dtype=float)
        if n >= 2:
            coef = np.polyfit(x, y, 1)
            trend = np.polyval(coef, x)
        else:
            trend = y.copy()
        seasonal = np.zeros(n)
        residual = y - trend - seasonal
        return trend, seasonal, residual

    period = min(12, n // 2)
    trend_window = max(3, period + 1)
    trend = _stl_loess(y, trend_window)
    seasonal = np.zeros(n)
    for _ in range(inner_iter):
        detrended = y - trend
        cycle = np.array([detrended[k::period].mean() for k in range(period)])
        cycle = cycle - cycle.mean()
        seasonal = cycle[np.arange(n) % period]
        deseasonal = y - seasonal
        trend = _stl_loess(deseasonal, trend_window)
    residual = y - trend - seasonal
    return trend, seasonal, residual


def _relative_trend_rate(trend):
    """Relative per-month slope of the trend component (dimensionless)."""
    n = len(trend)
    if n < 2:
        return 0.0
    slope = np.polyfit(np.arange(n, dtype=float), trend, 1)[0]
    level = abs(float(np.mean(trend)))
    if level <= 1e-9:
        return 0.0
    return float(slope / level)


class DataProcessor:
    REQUIRED_STORE_COLUMNS = [
        "store_key",
        "store_id",
        "brand_name",
        "org_path",
        "private_domain_type",
        "opening_date",
        "a_value_type",
    ]
    REQUIRED_SALES_COLUMNS = ["trans_date", "store_key", "amount", "biz_id"]
    REQUIRED_WAREHOUSE_COLUMNS = ["biz_id", "git_repo"]

    def __init__(self):
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None
        self.integrated_df = None
        self.rfm_thresholds = {k: dict(v) for k, v in RFM_THRESHOLDS.items()}

    # ------------------------------------------------------------------
    # Loading and integration
    # ------------------------------------------------------------------
    def load_data(self, store_df, sales_df, warehouse_df):
        self._validate(store_df, self.REQUIRED_STORE_COLUMNS, "store_df")
        self._validate(sales_df, self.REQUIRED_SALES_COLUMNS, "sales_df")
        self._validate(warehouse_df, self.REQUIRED_WAREHOUSE_COLUMNS, "warehouse_df")
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()
        self.integrated_df = None

    @staticmethod
    def _validate(df, required, name):
        if df is None:
            raise ValueError(f"{name} is None")
        missing = [c for c in required if c not in df.columns]
        if missing:
            raise ValueError(f"{name} is missing columns: {missing}")

    def _check_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise RuntimeError("No data loaded. Call load_data() first.")

    def data_integration(self):
        """Cleanse, filter, join and deduplicate the loaded tables."""
        self._check_loaded()

        # Store dimension: fill missing brand names, keep high-value relevant stores.
        stores = self.store_df.copy()
        stores["brand_name"] = stores["brand_name"].fillna(DEFAULT_BRAND).astype(str).str.strip()
        stores["brand_name"] = stores["brand_name"].replace("", DEFAULT_BRAND)
        stores["opening_date"] = pd.to_datetime(stores["opening_date"])
        stores = stores[
            (stores["a_value_type"] == HIGH_VALUE_TYPE)
            & (stores["private_domain_type"].isin(RELEVANT_PRIVATE_DOMAIN_TYPES))
        ]

        # Sales detail: remove NULL amounts and non-positive amounts.
        sales = self.sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"])
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales.dropna(subset=["amount"])
        sales = sales[sales["amount"] > 0]

        # Join sales with stores on store_key.
        merged = sales.merge(stores, on="store_key", how="inner")

        # Remove transactions earlier than the store opening date.
        merged = merged[merged["trans_date"] >= merged["opening_date"]]

        # Join with warehouse information on biz_id.
        warehouse = self.warehouse_df.drop_duplicates(subset=["biz_id"])
        merged = merged.merge(warehouse, on="biz_id", how="inner")

        # Deduplicate on (biz_id, trans_date, store_id), keeping the latest record.
        merged = merged.sort_values("trans_date", ascending=False, kind="mergesort")
        merged = merged.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")
        merged = merged.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort")
        merged = merged.reset_index(drop=True)

        self.integrated_df = merged
        return merged.copy()

    # ------------------------------------------------------------------
    # Feature engineering
    # ------------------------------------------------------------------
    def calculate_rfm_metrics(self, df):
        """One row per store: store_id, recency (days), frequency, monetary."""
        columns = ["store_id", "recency", "frequency", "monetary"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["amount"])
        if data.empty:
            return pd.DataFrame(columns=columns)

        now = pd.Timestamp(datetime.now())
        agg = data.groupby("store_id").agg(
            first_date=("trans_date", "min"),
            last_date=("trans_date", "max"),
            tx_count=("amount", "size"),
            total_amount=("amount", "sum"),
        ).reset_index()

        agg["months"] = ((agg["last_date"] - agg["first_date"]).dt.days / 30.0).clip(lower=1.0)
        agg["recency"] = (now - agg["last_date"]).dt.days.clip(lower=0).astype(int)
        agg["frequency"] = agg["tx_count"] / agg["months"]
        agg["monetary"] = agg["total_amount"] / agg["months"]
        return agg[columns].reset_index(drop=True)

    def time_series_decomposition(self, df):
        """One row per store: store_id, trend, seasonal, residual.

        The store's monthly transaction amount series is decomposed with a
        simplified STL procedure. 'trend' is the relative per-month growth rate
        of the trend component; 'seasonal' and 'residual' are the values of the
        latest month.
        """
        columns = ["store_id", "trend", "seasonal", "residual"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["amount"])
        if data.empty:
            return pd.DataFrame(columns=columns)

        data["month"] = data["trans_date"].dt.to_period("M")
        monthly = data.groupby(["store_id", "month"])["amount"].sum().reset_index()

        records = []
        for store_id, group in monthly.groupby("store_id"):
            series = group.set_index("month")["amount"].sort_index()
            idx = pd.period_range(series.index.min(), series.index.max(), freq="M")
            series = series.reindex(idx).astype(float).interpolate(limit_direction="both")
            y = series.to_numpy(dtype=float)
            trend, seasonal, residual = _stl_decompose(y)
            records.append(
                {
                    "store_id": store_id,
                    "trend": _relative_trend_rate(trend),
                    "seasonal": float(seasonal[-1]),
                    "residual": float(residual[-1]),
                }
            )
        return pd.DataFrame(records, columns=columns)

    def generate_value_tags(self, rfm_df, decomp_df):
        """One row per store: store_id, value_tag."""
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=["store_id", "value_tag"])

        base = rfm_df[["store_id", "recency"]].copy()
        if decomp_df is not None and not decomp_df.empty:
            base = base.merge(decomp_df[["store_id", "trend"]], on="store_id", how="left")
        else:
            base["trend"] = 0.0
        base["trend"] = base["trend"].fillna(0.0).astype(float)

        conditions = [
            base["trend"] >= GROWTH_TREND_THRESHOLD,
            (base["trend"] > DECLINE_TREND_THRESHOLD) & (base["recency"] <= ACTIVE_RECENCY_DAYS),
        ]
        choices = ["Growth High Value", "Stable High Value"]
        base["value_tag"] = np.select(conditions, choices, default="Potential High Value")
        return base[["store_id", "value_tag"]].reset_index(drop=True)

    def rfm_segmentation(self, rfm_df):
        """Adds R_score, F_score, M_score (1-3) and segment to the RFM table."""
        out = rfm_df.copy() if rfm_df is not None else pd.DataFrame(
            columns=["store_id", "recency", "frequency", "monetary"]
        )
        if out.empty:
            for col in ["R_score", "F_score", "M_score"]:
                out[col] = pd.Series(dtype=int)
            out["segment"] = pd.Series(dtype=object)
            return out

        th = self.rfm_thresholds
        r = out["recency"].astype(float)
        f = out["frequency"].astype(float)
        m = out["monetary"].astype(float)

        out["R_score"] = np.where(
            r <= th["recency"]["high"], 3, np.where(r <= th["recency"]["medium"], 2, 1)
        ).astype(int)
        out["F_score"] = np.where(
            f >= th["frequency"]["high"], 3, np.where(f >= th["frequency"]["medium"], 2, 1)
        ).astype(int)
        out["M_score"] = np.where(
            m >= th["monetary"]["high"], 3, np.where(m >= th["monetary"]["medium"], 2, 1)
        ).astype(int)

        segments = []
        for rs, fs, ms in zip(out["R_score"], out["F_score"], out["M_score"]):
            key = (bool(rs == 3), bool(fs == 3), bool(ms == 3))
            segments.append(SEGMENT_MAP[key])
        out["segment"] = segments
        return out.reset_index(drop=True)

    # ------------------------------------------------------------------
    # Whole pipeline
    # ------------------------------------------------------------------
    def process_all(self):
        """Run the whole pipeline; returns one row per transaction."""
        df = self.data_integration()
        if df.empty:
            return pd.DataFrame(columns=PROCESSED_COLUMNS)

        base = df[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(base)
        decomp = self.time_series_decomposition(base)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        store_info = seg[["store_id", "recency", "frequency", "monetary", "segment"]]
        result = df.merge(store_info, on="store_id", how="left")
        result = result.merge(tags, on="store_id", how="left")

        result["trans_date"] = pd.to_datetime(result["trans_date"])
        result["detail_link"] = (
            DETAIL_LINK_BASE
            + result["git_repo"].astype(str)
            + "/stores/"
            + result["store_id"].astype(str)
            + "/"
            + result["trans_date"].dt.strftime("%Y-%m-%d")
        )

        result = result.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort")
        result = result.reset_index(drop=True)
        return result[PROCESSED_COLUMNS]

    @staticmethod
    def segment_statistics(df):
        """Store count and transaction amount proportions per RFM segment type."""
        columns = [
            "segment",
            "store_count",
            "store_count_proportion",
            "transaction_amount",
            "amount_contribution_proportion",
        ]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        total_stores = df["store_id"].nunique()
        total_amount = float(pd.to_numeric(df["amount"], errors="coerce").sum())
        grouped = df.groupby("segment").agg(
            store_count=("store_id", "nunique"),
            transaction_amount=("amount", "sum"),
        ).reset_index()
        grouped["store_count_proportion"] = grouped["store_count"] / total_stores
        if total_amount > 0:
            grouped["amount_contribution_proportion"] = grouped["transaction_amount"] / total_amount
        else:
            grouped["amount_contribution_proportion"] = 0.0
        return grouped[columns].sort_values("store_count", ascending=False).reset_index(drop=True)
