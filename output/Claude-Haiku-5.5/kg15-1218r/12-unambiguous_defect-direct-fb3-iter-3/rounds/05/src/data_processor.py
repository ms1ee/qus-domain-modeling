"""Data integration, cleansing, feature engineering and RFM segmentation."""

from datetime import datetime

import numpy as np
import pandas as pd

RELEVANT_PRIVATE_DOMAIN_TYPES = [
    "Private Domain Mini Program",
    "Enterprise WeChat Group",
    "Community Membership",
]
HIGH_VALUE_TYPE = "High Value"
DEFAULT_BRAND = "Unknown Brand"
DEDUP_KEYS = ["biz_id", "trans_date", "store_id"]

# Configurable industry-style thresholds.
# Recency: days since last transaction (lower is better).
# Frequency: average transactions per month (higher is better).
# Monetary: average monthly transaction amount (higher is better).
RFM_THRESHOLDS = {
    "recency": {"high": 30, "medium": 90},
    "frequency": {"high": 0.5, "medium": 0.25},
    "monetary": {"high": 2000.0, "medium": 1000.0},
}

STL_PERIOD = 12
TREND_TOLERANCE = 0.05
STL_ITERATIONS = 3

# Keys are (R is high, F is high, M is high) where high means score 3.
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
SEGMENT_TYPES = list(SEGMENT_MAP.values())

PROCESSED_COLUMNS = [
    "store_key",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "opening_date",
    "a_value_type",
    "trans_date",
    "biz_id",
    "amount",
    "git_repo",
    "recency",
    "frequency",
    "monetary",
    "segment",
    "value_tag",
    "detail_link",
]


class DataProcessor:
    """Runs the analytics pipeline on loaded store, sales and warehouse tables."""

    def __init__(self):
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None
        self.processed_df = None

    # ------------------------------------------------------------------
    # Loading and integration
    # ------------------------------------------------------------------
    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()

    def _check_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise ValueError("Data not loaded. Call load_data() first.")

    def data_integration(self):
        """Join store, sales and warehouse tables and filter high-value stores.

        The output keeps all columns of the three tables. When the sales table
        also carries store_id, the store dimension's store_id (the authoritative
        value for the store_key link) is used for the store_id column.
        """
        self._check_loaded()

        store = self.store_df.copy()
        store["opening_date"] = pd.to_datetime(store["opening_date"])
        store = store[
            (store["a_value_type"] == HIGH_VALUE_TYPE)
            & (store["private_domain_type"].isin(RELEVANT_PRIVATE_DOMAIN_TYPES))
        ]

        sales = self.sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"])

        # Link store dimension and sales detail via store_key.
        if "store_id" in sales.columns:
            dim = store.rename(columns={"store_id": "_dim_store_id"})
            merged = sales.merge(dim, on="store_key", how="inner")
            merged["store_id"] = merged["_dim_store_id"].fillna(merged["store_id"])
            merged = merged.drop(columns=["_dim_store_id"])
        else:
            merged = sales.merge(store, on="store_key", how="inner")

        # Link sales detail with warehouse information via biz_id.
        warehouse = self.warehouse_df.drop_duplicates(subset=["biz_id"])
        merged = merged.merge(warehouse, on="biz_id", how="inner")
        return merged.reset_index(drop=True)

    # ------------------------------------------------------------------
    # Cleansing
    # ------------------------------------------------------------------
    def _cleanse(self, df):
        if df.empty:
            return df.copy()
        df = df.copy()

        brand = df["brand_name"].astype("object")
        blank = brand.isna() | brand.astype(str).str.strip().eq("")
        df["brand_name"] = brand.where(~blank, DEFAULT_BRAND)

        df = df[df["amount"].notna()].copy()
        df["amount"] = df["amount"].astype(float)
        df = df[df["amount"] > 0]
        df = df[df["trans_date"] >= df["opening_date"]]

        # Deduplicate on composite key, keeping the latest transaction record.
        df = df.sort_values("trans_date", ascending=False, kind="mergesort")
        df = df.drop_duplicates(subset=DEDUP_KEYS, keep="first")
        df = df.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort")
        return df.reset_index(drop=True)

    # ------------------------------------------------------------------
    # Feature engineering
    # ------------------------------------------------------------------
    def calculate_rfm_metrics(self, df):
        """Return one row per store: store_id, recency, frequency, monetary."""
        columns = ["store_id", "recency", "frequency", "monetary"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        now = datetime.now()
        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = data["amount"].astype(float)

        grouped = (
            data.groupby("store_id")
            .agg(
                first_date=("trans_date", "min"),
                last_date=("trans_date", "max"),
                tx_count=("amount", "size"),
                total_amount=("amount", "sum"),
            )
            .reset_index()
        )
        grouped["months"] = (
            (grouped["last_date"] - grouped["first_date"]).dt.days / 30.0
        ).clip(lower=1.0)
        grouped["recency"] = (now - grouped["last_date"]).dt.days.clip(lower=0)
        grouped["frequency"] = grouped["tx_count"] / grouped["months"]
        grouped["monetary"] = grouped["total_amount"] / grouped["months"]
        return grouped[columns].reset_index(drop=True)

    def time_series_decomposition(self, df):
        """Return one row per store: store_id, trend, seasonal, residual.

        Each store's monthly total amount series is decomposed with an
        STL-style additive decomposition (moving-average trend and periodic
        seasonal component). The latest component values are returned.
        """
        columns = ["store_id", "trend", "seasonal", "residual"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = data["amount"].astype(float)
        data["month"] = data["trans_date"].dt.to_period("M")

        rows = []
        for store_id, group in data.groupby("store_id"):
            monthly = group.groupby("month")["amount"].sum()
            month_index = pd.period_range(
                start=monthly.index.min(), end=monthly.index.max(), freq="M"
            )
            series = monthly.reindex(month_index, fill_value=0.0).to_numpy(float)
            trend, seasonal, residual = self._stl_latest_components(series)
            rows.append(
                {
                    "store_id": store_id,
                    "trend": trend,
                    "seasonal": seasonal,
                    "residual": residual,
                }
            )
        return pd.DataFrame(rows, columns=columns)

    @staticmethod
    def _moving_average(values, period):
        return (
            pd.Series(values)
            .rolling(window=period, center=True, min_periods=1)
            .mean()
            .to_numpy(float)
        )

    @staticmethod
    def _seasonal_component(detrended, period):
        n = len(detrended)
        phase = np.arange(n) % period
        means = np.array(
            [detrended[phase == p].mean() if np.any(phase == p) else 0.0
             for p in range(period)]
        )
        means = means - means.mean()
        return means[phase]

    def _stl_latest_components(self, y):
        n = len(y)
        if n == 0:
            return 0.0, 0.0, 0.0
        if n < 4:
            level = float(np.mean(y))
            return level, 0.0, float(y[-1] - level)

        period = STL_PERIOD if n >= 2 * STL_PERIOD else max(2, n // 2)
        seasonal = np.zeros(n)
        trend = np.full(n, float(np.mean(y)))
        for _ in range(STL_ITERATIONS):
            deseasonalized = y - seasonal
            trend = self._moving_average(deseasonalized, period)
            detrended = y - trend
            seasonal = self._seasonal_component(detrended, period)
        residual = y - trend - seasonal
        return float(trend[-1]), float(seasonal[-1]), float(residual[-1])

    def generate_value_tags(self, rfm_df, decomp_df):
        """Return one row per store with value_tag derived from RFM and STL trend."""
        columns = ["store_id", "value_tag"]
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=columns)

        merged = rfm_df[["store_id", "monetary"]].merge(
            decomp_df[["store_id", "trend"]], on="store_id", how="left"
        )
        monetary = merged["monetary"].to_numpy(float)
        trend = merged["trend"].fillna(merged["monetary"]).to_numpy(float)

        safe_base = np.where(monetary > 0, monetary, np.nan)
        ratio = trend / safe_base
        ratio = np.where(np.isnan(ratio), 1.0, ratio)

        tags = np.select(
            [ratio >= 1 + TREND_TOLERANCE, ratio <= 1 - TREND_TOLERANCE],
            ["Growth High Value", "Potential High Value"],
            default="Stable High Value",
        )
        return pd.DataFrame(
            {"store_id": merged["store_id"].to_numpy(), "value_tag": tags},
            columns=columns,
        )

    # ------------------------------------------------------------------
    # RFM segmentation
    # ------------------------------------------------------------------
    def rfm_segmentation(self, rfm_df):
        """Add R_score, F_score, M_score (1-3) and segment columns."""
        df = rfm_df.copy()
        if df.empty:
            for col in ["R_score", "F_score", "M_score", "segment"]:
                df[col] = pd.Series(dtype="object" if col == "segment" else "int64")
            return df

        t = RFM_THRESHOLDS
        rec = df["recency"].to_numpy(float)
        freq = df["frequency"].to_numpy(float)
        mon = df["monetary"].to_numpy(float)

        r_score = np.where(rec <= t["recency"]["high"], 3,
                           np.where(rec <= t["recency"]["medium"], 2, 1))
        f_score = np.where(freq >= t["frequency"]["high"], 3,
                           np.where(freq >= t["frequency"]["medium"], 2, 1))
        m_score = np.where(mon >= t["monetary"]["high"], 3,
                           np.where(mon >= t["monetary"]["medium"], 2, 1))

        df["R_score"] = r_score.astype(int)
        df["F_score"] = f_score.astype(int)
        df["M_score"] = m_score.astype(int)
        df["segment"] = [
            SEGMENT_MAP[(bool(r == 3), bool(f == 3), bool(m == 3))]
            for r, f, m in zip(r_score, f_score, m_score)
        ]
        return df.reset_index(drop=True)

    def segment_statistics(self, df=None):
        """Store count and amount contribution proportions for each segment type."""
        columns = ["segment", "store_count", "store_ratio", "amount_total", "amount_ratio"]
        source = self.processed_df if df is None else df
        if source is None or source.empty:
            return pd.DataFrame(columns=columns)

        total_stores = source["store_id"].nunique()
        total_amount = float(source["amount"].sum())
        rows = []
        for segment in SEGMENT_TYPES:
            sub = source[source["segment"] == segment]
            if sub.empty:
                continue
            store_count = int(sub["store_id"].nunique())
            amount_total = float(sub["amount"].sum())
            rows.append(
                {
                    "segment": segment,
                    "store_count": store_count,
                    "store_ratio": round(store_count / total_stores, 4) if total_stores else 0.0,
                    "amount_total": round(amount_total, 2),
                    "amount_ratio": round(amount_total / total_amount, 4) if total_amount else 0.0,
                }
            )
        return pd.DataFrame(rows, columns=columns)

    # ------------------------------------------------------------------
    # Whole pipeline
    # ------------------------------------------------------------------
    def process_all(self):
        """Run the full pipeline and return one row per transaction."""
        integrated = self.data_integration()
        cleaned = self._cleanse(integrated)

        if cleaned.empty:
            self.processed_df = pd.DataFrame(columns=PROCESSED_COLUMNS)
            return self.processed_df.copy()

        metric_input = cleaned[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(metric_input)
        decomp = self.time_series_decomposition(metric_input)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        result = cleaned.merge(rfm, on="store_id", how="left")
        result = result.merge(seg[["store_id", "segment"]], on="store_id", how="left")
        result = result.merge(tags, on="store_id", how="left")
        result = result.sort_values(
            ["biz_id", "trans_date", "store_id"], kind="mergesort"
        ).reset_index(drop=True)

        # Repository URI referring to the warehouse, the store and the transaction date.
        dates = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = (
            "git://"
            + result["git_repo"].astype(str)
            + "/stores/"
            + result["store_id"].astype(str)
            + "/transactions/"
            + dates
        )

        result = result[PROCESSED_COLUMNS].reset_index(drop=True)
        self.processed_df = result
        return result.copy()
