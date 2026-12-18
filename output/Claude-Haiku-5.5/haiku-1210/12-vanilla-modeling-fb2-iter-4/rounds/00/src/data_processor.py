"""Data processing pipeline: integration, cleansing, RFM metrics, decomposition and segmentation."""

from datetime import datetime

import numpy as np
import pandas as pd

TARGET_VALUE_TYPE = "High Value"
ALLOWED_PRIVATE_DOMAIN_TYPES = ("Headquarters Direct", "Regional Focus")
DEFAULT_BRAND = "Unknown Brand"

# Keys are (R is high, F is high, M is high); a dimension is "high" only at score 3.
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

INTEGRATED_COLUMNS = [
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
]

RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
DECOMP_COLUMNS = ["store_id", "trend", "seasonal", "residual"]
SEGMENT_STAT_COLUMNS = [
    "segment",
    "store_count",
    "store_count_proportion",
    "amount_contribution_proportion",
]
PROCESSED_EXTRA_COLUMNS = [
    "recency",
    "frequency",
    "monetary",
    "R_score",
    "F_score",
    "M_score",
    "segment",
    "value_tag",
    "detail_link",
]


class DataProcessor:
    """Runs cleansing, integration, feature engineering and segmentation on loaded tables."""

    # Recency is scored lower-is-better; frequency and monetary higher-is-better.
    LOW_QUANTILE = 0.33
    HIGH_QUANTILE = 0.67
    STL_PERIOD = 12
    # Relative trend (trend slope / average monthly amount) tolerance for stable tags.
    TREND_TOLERANCE = 0.02

    def __init__(self):
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None

    # ------------------------------------------------------------------ loading
    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy() if store_df is not None else pd.DataFrame()
        self.sales_df = sales_df.copy() if sales_df is not None else pd.DataFrame()
        self.warehouse_df = warehouse_df.copy() if warehouse_df is not None else pd.DataFrame()

    # -------------------------------------------------- integration & cleansing
    def data_integration(self):
        """Cleanse, join and deduplicate the loaded tables; returns joined, filtered rows."""
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise ValueError("No data loaded. Call load_data() first.")

        # Store dimension: missing value handling and conditional filtering.
        stores = self.store_df.copy()
        if stores.empty:
            return pd.DataFrame(columns=INTEGRATED_COLUMNS)
        brand = stores["brand_name"].astype("object")
        missing = brand.isna() | (brand.astype(str).str.strip() == "")
        stores["brand_name"] = brand.where(~missing, DEFAULT_BRAND)
        stores["opening_date"] = pd.to_datetime(stores["opening_date"])
        stores = stores[
            (stores["a_value_type"] == TARGET_VALUE_TYPE)
            & (stores["private_domain_type"].isin(ALLOWED_PRIVATE_DOMAIN_TYPES))
        ]

        # Sales detail: missing values and outlier filtering.
        sales = self.sales_df.copy()
        if sales.empty:
            return pd.DataFrame(columns=INTEGRATED_COLUMNS)
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales.dropna(subset=["amount", "trans_date", "store_key", "biz_id"])
        sales = sales[sales["amount"] > 0]

        # Join store dimension via store_key.
        joined = sales.merge(stores, on="store_key", how="inner")
        # Outlier: transactions before the store opening date.
        joined = joined[joined["trans_date"] >= joined["opening_date"]]

        # Join warehouse information via biz_id.
        warehouse = self.warehouse_df[["biz_id", "git_repo"]].drop_duplicates("biz_id")
        joined = joined.merge(warehouse, on="biz_id", how="inner")

        # Deduplication on biz_id + trans_date + store_id, keeping the latest record.
        joined = joined.sort_values("trans_date", ascending=False, kind="mergesort")
        joined = joined.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")

        joined = joined.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort")
        joined = joined.reset_index(drop=True)
        return joined[INTEGRATED_COLUMNS]

    # ------------------------------------------------------------ RFM metrics
    def calculate_rfm_metrics(self, df):
        """Per store: recency (days to now), frequency and monetary (average monthly)."""
        if df is None or df.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"])
        now = pd.Timestamp(datetime.now())

        rows = []
        for store_id, group in data.groupby("store_id"):
            first = group["trans_date"].min()
            last = group["trans_date"].max()
            recency = max(int((now - last).days), 0)
            months = max((last - first).days / 30.0, 1.0)
            frequency = len(group) / months
            monetary = float(group["amount"].sum()) / months
            rows.append(
                {
                    "store_id": store_id,
                    "recency": recency,
                    "frequency": float(frequency),
                    "monetary": monetary,
                }
            )
        return pd.DataFrame(rows, columns=RFM_COLUMNS)

    # ------------------------------------------------- time series decomposition
    def time_series_decomposition(self, df):
        """
        STL-style decomposition (numpy/pandas only) of each store's monthly transaction amount.
        Output per store: trend = slope of the trend component per month,
        seasonal = last seasonal value, residual = last residual value.
        """
        if df is None or df.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"])

        rows = []
        for store_id, group in data.groupby("store_id"):
            monthly = (
                group.set_index("trans_date")["amount"].sort_index().resample("MS").sum()
            )
            y = monthly.values.astype(float)
            trend, seasonal, residual = self._stl_like(y)
            if len(trend) >= 2:
                slope = float(np.polyfit(np.arange(len(trend)), trend, 1)[0])
            else:
                slope = 0.0
            rows.append(
                {
                    "store_id": store_id,
                    "trend": slope,
                    "seasonal": float(seasonal[-1]),
                    "residual": float(residual[-1]),
                }
            )
        return pd.DataFrame(rows, columns=DECOMP_COLUMNS)

    def _stl_like(self, y):
        """Iterative additive decomposition approximating STL with moving-average smoothing."""
        n = len(y)
        if n == 0:
            return np.array([]), np.array([]), np.array([])
        if n < 2:
            return y.copy(), np.zeros(n), np.zeros(n)

        period = self.STL_PERIOD
        window = period + 1 if n >= 2 * period else max(3, (n // 2) | 1)
        trend = pd.Series(y).rolling(window=window, center=True, min_periods=1).mean().values
        seasonal = np.zeros(n)
        use_seasonal = n >= 2 * period

        for _ in range(2):
            if use_seasonal:
                detrended = y - trend
                positions = np.arange(n) % period
                means = np.array([detrended[positions == k].mean() for k in range(period)])
                means = means - means.mean()
                seasonal = means[positions]
            deseasonalized = y - seasonal
            trend = (
                pd.Series(deseasonalized)
                .rolling(window=window, center=True, min_periods=1)
                .mean()
                .values
            )

        residual = y - trend - seasonal
        return trend, seasonal, residual

    # ------------------------------------------------------------- value tags
    def generate_value_tags(self, rfm_df, decomp_df):
        """
        Growth High Value: relative trend above +TREND_TOLERANCE.
        Stable High Value: relative trend within +/-TREND_TOLERANCE.
        Potential High Value: relative trend below -TREND_TOLERANCE.
        """
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=["store_id", "value_tag"])

        merged = rfm_df[["store_id", "monetary"]].merge(
            decomp_df[["store_id", "trend"]] if decomp_df is not None and not decomp_df.empty
            else pd.DataFrame({"store_id": [], "trend": []}),
            on="store_id",
            how="left",
        )
        merged["trend"] = merged["trend"].fillna(0.0)
        base = np.maximum(np.abs(merged["monetary"].astype(float).values), 1e-9)
        rel = merged["trend"].astype(float).values / base

        tags = np.where(
            rel > self.TREND_TOLERANCE,
            "Growth High Value",
            np.where(rel < -self.TREND_TOLERANCE, "Potential High Value", "Stable High Value"),
        )
        return pd.DataFrame({"store_id": merged["store_id"].values, "value_tag": tags})

    # ------------------------------------------------------------ segmentation
    def rfm_segmentation(self, rfm_df):
        """Score R/F/M into tiers 1-3 (3 = best) and assign one of 8 segment types."""
        out_cols = list(rfm_df.columns) + ["R_score", "F_score", "M_score", "segment"] \
            if rfm_df is not None else RFM_COLUMNS + ["R_score", "F_score", "M_score", "segment"]
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=out_cols)

        out = rfm_df.copy()
        recency = out["recency"].astype(float).values
        frequency = out["frequency"].astype(float).values
        monetary = out["monetary"].astype(float).values

        r_low = np.quantile(recency, self.LOW_QUANTILE)
        r_high = np.quantile(recency, self.HIGH_QUANTILE)
        f_low = np.quantile(frequency, self.LOW_QUANTILE)
        f_high = np.quantile(frequency, self.HIGH_QUANTILE)
        m_low = np.quantile(monetary, self.LOW_QUANTILE)
        m_high = np.quantile(monetary, self.HIGH_QUANTILE)

        # Recency: fewer days since last transaction is better.
        r_score = np.where(recency <= r_low, 3, np.where(recency <= r_high, 2, 1))
        f_score = np.where(frequency >= f_high, 3, np.where(frequency >= f_low, 2, 1))
        m_score = np.where(monetary >= m_high, 3, np.where(monetary >= m_low, 2, 1))

        segments = [
            SEGMENT_MAP[(bool(r == 3), bool(f == 3), bool(m == 3))]
            for r, f, m in zip(r_score, f_score, m_score)
        ]
        out["R_score"] = r_score.astype(int)
        out["F_score"] = f_score.astype(int)
        out["M_score"] = m_score.astype(int)
        out["segment"] = segments
        return out

    # ------------------------------------------------------------- pipeline
    def process_all(self):
        """Run the whole pipeline; returns one row per transaction."""
        df = self.data_integration()
        result_cols = INTEGRATED_COLUMNS + PROCESSED_EXTRA_COLUMNS
        if df.empty:
            return pd.DataFrame(columns=result_cols)

        rfm_input = df[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(rfm_input)
        decomp = self.time_series_decomposition(rfm_input)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        seg_cols = seg[
            ["store_id", "recency", "frequency", "monetary",
             "R_score", "F_score", "M_score", "segment"]
        ]
        result = df.merge(seg_cols, on="store_id", how="left")
        result = result.merge(tags, on="store_id", how="left")

        trans_dates = pd.to_datetime(result["trans_date"]).dt.strftime("%Y-%m-%d")
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        result["detail_link"] = [
            f"repo://{repo}/detail?store_id={sid}&date={d}"
            for repo, sid, d in zip(result["git_repo"], result["store_id"], trans_dates)
        ]
        return result.reset_index(drop=True)[result_cols]

    # ------------------------------------------------------------- statistics
    @staticmethod
    def segment_statistics(df):
        """Store count proportion and transaction amount contribution per segment."""
        if df is None or df.empty:
            return pd.DataFrame(columns=SEGMENT_STAT_COLUMNS)

        total_stores = df["store_id"].nunique()
        total_amount = float(df["amount"].sum())
        rows = []
        for segment, group in df.groupby("segment"):
            store_count = group["store_id"].nunique()
            amount = float(group["amount"].sum())
            rows.append(
                {
                    "segment": segment,
                    "store_count": int(store_count),
                    "store_count_proportion": store_count / total_stores if total_stores else 0.0,
                    "amount_contribution_proportion": amount / total_amount if total_amount else 0.0,
                }
            )
        return (
            pd.DataFrame(rows, columns=SEGMENT_STAT_COLUMNS)
            .sort_values("store_count", ascending=False)
            .reset_index(drop=True)
        )
