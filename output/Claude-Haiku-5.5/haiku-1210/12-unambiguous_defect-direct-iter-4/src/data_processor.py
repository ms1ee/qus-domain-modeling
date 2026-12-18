"""Data integration, cleansing, RFM metrics, STL-style decomposition and value tagging."""

from datetime import datetime

import numpy as np
import pandas as pd

HIGH_VALUE_LABEL = "High Value"
DEFAULT_BRAND_NAME = "Unknown Brand"
DEFAULT_RELEVANT_PRIVATE_DOMAIN_TYPES = ["Membership", "Mini Program", "Enterprise WeChat"]
DEFAULT_SEGMENT_THRESHOLDS = {"low": 1.0 / 3.0, "high": 2.0 / 3.0}
STL_SEASONAL_PERIOD = 12
GROWTH_RATIO = 1.05
STABLE_RATIO = 0.95
DAYS_PER_MONTH = 30

SEGMENT_TYPES = [
    "High-Value Customer",
    "Important Retention Customer",
    "Important Development Customer",
    "Important Recovery Customer",
    "General Value Customer",
    "General Retained Customer",
    "General Development Customer",
    "General New Customer",
]

# key: (R high, F high, M high)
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

STORE_REQUIRED = ["store_key", "store_id", "brand_name", "org_path", "private_domain_type", "opening_date"]
SALES_REQUIRED = ["store_key", "biz_id", "trans_date", "amount"]
WAREHOUSE_REQUIRED = ["biz_id", "git_repo"]
RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
DECOMP_COLUMNS = ["store_id", "trend", "seasonal", "residual"]
TAG_COLUMNS = ["store_id", "value_tag"]
PROCESSED_COLUMNS = [
    "store_key", "biz_id", "trans_date", "amount", "store_id", "brand_name",
    "org_path", "private_domain_type", "a_value_type", "opening_date", "git_repo",
    "recency", "frequency", "monetary", "segment", "value_tag", "detail_link",
]


class DataProcessor:
    """Runs the cleansing, feature engineering and segmentation pipeline."""

    def __init__(self):
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None
        self.relevant_private_domain_types = list(DEFAULT_RELEVANT_PRIVATE_DOMAIN_TYPES)
        self.segment_thresholds = dict(DEFAULT_SEGMENT_THRESHOLDS)
        self.high_value_label = HIGH_VALUE_LABEL

    # ------------------------------------------------------------------
    # Loading and integration
    # ------------------------------------------------------------------
    def load_data(self, store_df, sales_df, warehouse_df):
        """Validate and store copies of the three source tables."""
        checks = [
            ("store_df", store_df, STORE_REQUIRED),
            ("sales_df", sales_df, SALES_REQUIRED),
            ("warehouse_df", warehouse_df, WAREHOUSE_REQUIRED),
        ]
        for name, df, required in checks:
            if not isinstance(df, pd.DataFrame):
                raise TypeError(f"{name} must be a pandas DataFrame")
            missing = [c for c in required if c not in df.columns]
            if missing:
                raise ValueError(f"{name} is missing required columns: {missing}")
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()

    def data_integration(self):
        """Join, filter, cleanse and deduplicate the loaded tables."""
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise ValueError("No data loaded. Call load_data first.")

        # --- store dimension: brand fill, high-value and private-domain filter ---
        store = self.store_df.copy()
        brand = store["brand_name"].astype("object")
        blank = brand.isna() | brand.astype(str).str.strip().eq("")
        store["brand_name"] = brand.where(~blank, DEFAULT_BRAND_NAME)
        store["opening_date"] = pd.to_datetime(store["opening_date"], errors="coerce")
        if "a_value_type" in store.columns:
            store = store[store["a_value_type"].astype(str).str.strip() == self.high_value_label]
        store = store[store["private_domain_type"].isin(self.relevant_private_domain_types)]
        store = store.drop_duplicates(subset=["store_key"], keep="first")

        # --- sales detail: null removal, outlier filtering ---
        sales = self.sales_df.copy()
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales = sales[sales["amount"].notna() & sales["trans_date"].notna()]
        sales = sales[sales["amount"] > 0]

        # --- join sales with store dimension via store_key ---
        merged = sales.merge(store, on="store_key", how="inner")

        # remove transactions before the store opening date
        merged = merged[merged["trans_date"] >= merged["opening_date"]]

        # --- join with warehouse information via biz_id ---
        warehouse = self.warehouse_df[["biz_id", "git_repo"]].drop_duplicates(subset=["biz_id"])
        merged = merged.merge(warehouse, on="biz_id", how="inner")

        # --- deduplication on biz_id + trans_date + store_id, keep latest ---
        merged = merged.sort_values("trans_date", ascending=False, kind="mergesort")
        merged = merged.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")
        merged = merged.sort_values(["biz_id", "trans_date"], kind="mergesort").reset_index(drop=True)
        return merged

    # ------------------------------------------------------------------
    # RFM metrics
    # ------------------------------------------------------------------
    def calculate_rfm_metrics(self, df):
        """One row per store: store_id, recency (days), frequency and monetary (per month)."""
        if df is None or df.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["trans_date", "amount"])
        if data.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        now = pd.Timestamp(datetime.now())
        stats = data.groupby("store_id").agg(
            first_date=("trans_date", "min"),
            last_date=("trans_date", "max"),
            txn_count=("amount", "count"),
            total_amount=("amount", "sum"),
        ).reset_index()

        months = ((stats["last_date"] - stats["first_date"]).dt.days / DAYS_PER_MONTH).clip(lower=1.0)
        recency = (now - stats["last_date"]).dt.days.astype(float)
        frequency = stats["txn_count"].astype(float) / months
        monetary = stats["total_amount"].astype(float) / months

        return pd.DataFrame({
            "store_id": stats["store_id"],
            "recency": recency,
            "frequency": frequency,
            "monetary": monetary,
        }).reset_index(drop=True)

    # ------------------------------------------------------------------
    # Time-series decomposition
    # ------------------------------------------------------------------
    def time_series_decomposition(self, df):
        """One row per store with trend, seasonal and residual components of monthly amounts."""
        if df is None or df.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["trans_date", "amount"])

        rows = []
        for store_id, group in data.groupby("store_id"):
            monthly = group.groupby(group["trans_date"].dt.to_period("M"))["amount"].sum()
            full_index = pd.period_range(monthly.index.min(), monthly.index.max(), freq="M")
            series = monthly.reindex(full_index, fill_value=0.0).to_numpy(dtype=float)
            trend, seasonal, residual = self._stl_components(series)
            rows.append({
                "store_id": store_id,
                "trend": trend,
                "seasonal": seasonal,
                "residual": residual,
            })
        return pd.DataFrame(rows, columns=DECOMP_COLUMNS)

    @staticmethod
    def _stl_components(y):
        """Simplified STL: moving-average trend, periodic seasonal means, remainder residual.

        Returns the latest (last-period) trend, seasonal and residual values.
        """
        n = len(y)
        if n == 0:
            return 0.0, 0.0, 0.0
        if n < 4:
            trend_value = float(np.mean(y))
            return trend_value, 0.0, float(y[-1] - trend_value)

        period = STL_SEASONAL_PERIOD if n >= 2 * STL_SEASONAL_PERIOD else max(2, n // 2)
        window = period if period % 2 == 1 else period + 1

        trend_series = pd.Series(y).rolling(window=window, center=True, min_periods=1).mean().to_numpy()
        detrended = y - trend_series
        positions = np.arange(n) % period
        seasonal_by_pos = (
            pd.Series(detrended).groupby(positions).mean().reindex(range(period)).to_numpy(dtype=float)
        )
        seasonal_by_pos = np.nan_to_num(seasonal_by_pos, nan=0.0)
        seasonal_by_pos = seasonal_by_pos - seasonal_by_pos.mean()
        seasonal = seasonal_by_pos[positions]
        residual = y - trend_series - seasonal

        return float(trend_series[-1]), float(seasonal[-1]), float(residual[-1])

    # ------------------------------------------------------------------
    # Value tags
    # ------------------------------------------------------------------
    def generate_value_tags(self, rfm_df, decomp_df):
        """One row per store with value_tag derived from trend vs. monetary value."""
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=TAG_COLUMNS)

        trend_map = decomp_df.set_index("store_id")["trend"] if not decomp_df.empty else pd.Series(dtype=float)
        merged = rfm_df[["store_id", "monetary"]].copy().reset_index(drop=True)
        merged["trend"] = merged["store_id"].map(trend_map).astype(float)
        monetary = merged["monetary"].astype(float).replace(0.0, np.nan)
        ratio = merged["trend"] / monetary

        tags = np.select(
            [ratio >= GROWTH_RATIO, ratio >= STABLE_RATIO],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return pd.DataFrame({"store_id": merged["store_id"], "value_tag": tags})

    # ------------------------------------------------------------------
    # RFM segmentation
    # ------------------------------------------------------------------
    def _score(self, values):
        """Score 1-3 by percentile rank of values (higher value -> higher score)."""
        series = pd.Series(values, dtype=float)
        pct = series.rank(method="average", pct=True)
        low = self.segment_thresholds["low"]
        high = self.segment_thresholds["high"]
        scores = np.where(pct > high, 3, np.where(pct > low, 2, 1))
        return pd.Series(scores, index=series.index, dtype=int)

    def rfm_segmentation(self, rfm_df):
        """Add R_score, F_score, M_score (1-3) and the 8-way segment label."""
        df = rfm_df.copy().reset_index(drop=True)
        # lower recency is better, so score the negated recency
        df["R_score"] = self._score(-df["recency"].astype(float)).to_numpy()
        df["F_score"] = self._score(df["frequency"]).to_numpy()
        df["M_score"] = self._score(df["monetary"]).to_numpy()

        r_high = (df["R_score"] == 3).tolist()
        f_high = (df["F_score"] == 3).tolist()
        m_high = (df["M_score"] == 3).tolist()
        df["segment"] = [SEGMENT_MAP[(r, f, m)] for r, f, m in zip(r_high, f_high, m_high)]
        return df

    # ------------------------------------------------------------------
    # Whole pipeline
    # ------------------------------------------------------------------
    def process_all(self):
        """Run the full pipeline; returns one row per transaction."""
        integrated = self.data_integration()
        if integrated.empty:
            return pd.DataFrame(columns=PROCESSED_COLUMNS)

        metrics_input = integrated[["store_id", "trans_date", "amount"]]
        rfm_df = self.calculate_rfm_metrics(metrics_input)
        seg_df = self.rfm_segmentation(rfm_df)
        decomp_df = self.time_series_decomposition(metrics_input)
        tag_df = self.generate_value_tags(seg_df, decomp_df)

        store_level = seg_df.merge(tag_df, on="store_id", how="left")[
            ["store_id", "recency", "frequency", "monetary", "segment", "value_tag"]
        ]
        result = integrated.merge(store_level, on="store_id", how="left")

        trans_str = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = (
            "repo://" + result["git_repo"].astype(str)
            + "/stores/" + result["store_id"].astype(str)
            + "/transactions/" + trans_str
        )
        result = result.sort_values(["biz_id", "trans_date"], kind="mergesort").reset_index(drop=True)
        return result
