"""Data integration, cleansing, feature engineering and RFM segmentation.

Pipeline:
    load_data -> data_integration -> calculate_rfm_metrics
              -> time_series_decomposition -> generate_value_tags
              -> rfm_segmentation -> process_all
"""

from datetime import datetime

import numpy as np
import pandas as pd

HIGH_VALUE_TYPE = "High Value"
DEFAULT_BRAND_NAME = "Unknown Brand"
DEDUP_KEYS = ["biz_id", "trans_date", "store_id"]

# Configurable industry thresholds
DEFAULT_RECENCY_THRESHOLDS = (90, 180)        # days since last transaction: <=90 -> 3, <=180 -> 2, else 1
DEFAULT_FREQUENCY_THRESHOLDS = (1.0, 0.5)     # avg monthly transactions: >=1.0 -> 3, >=0.5 -> 2, else 1
DEFAULT_MONETARY_THRESHOLDS = (3000.0, 1000.0)  # avg monthly amount: >=3000 -> 3, >=1000 -> 2, else 1

DEFAULT_GROWTH_RECENCY_DAYS = 90
DEFAULT_STL_PERIOD = 12

DETAIL_LINK_PREFIX = "https://ops.example.com/stores/"

SEGMENT_MAP = {
    # (R high, F high, M high) -> segment
    (True, True, True): "High-Value Customer",
    (False, True, True): "Important Retention Customer",
    (True, False, True): "Important Development Customer",
    (False, False, True): "Important Recovery Customer",
    (True, True, False): "General Value Customer",
    (False, True, False): "General Retained Customer",
    (True, False, False): "General New Customer",
    (False, False, False): "General Development Customer",
}
SEGMENT_NAMES = list(SEGMENT_MAP.values())

VALUE_TAG_GROWTH = "Growth High Value"
VALUE_TAG_STABLE = "Stable High Value"
VALUE_TAG_POTENTIAL = "Potential High Value"

OUTPUT_COLUMNS = [
    "store_key",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "a_value_type",
    "opening_date",
    "trans_date",
    "amount",
    "biz_id",
    "git_repo",
    "recency",
    "frequency",
    "monetary",
    "segment",
    "value_tag",
    "detail_link",
]


class DataProcessor:
    """Cleans the loaded tables and computes RFM, decomposition and tags."""

    def __init__(self,
                 recency_thresholds=DEFAULT_RECENCY_THRESHOLDS,
                 frequency_thresholds=DEFAULT_FREQUENCY_THRESHOLDS,
                 monetary_thresholds=DEFAULT_MONETARY_THRESHOLDS,
                 growth_recency_days=DEFAULT_GROWTH_RECENCY_DAYS,
                 stl_period=DEFAULT_STL_PERIOD):
        self.recency_thresholds = tuple(recency_thresholds)
        self.frequency_thresholds = tuple(frequency_thresholds)
        self.monetary_thresholds = tuple(monetary_thresholds)
        self.growth_recency_days = growth_recency_days
        self.stl_period = stl_period
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None

    # ------------------------------------------------------------------
    # Loading
    # ------------------------------------------------------------------
    def load_data(self, store_df, sales_df, warehouse_df):
        """Store copies of the three source tables."""
        self.store_df = store_df.copy() if store_df is not None else pd.DataFrame()
        self.sales_df = sales_df.copy() if sales_df is not None else pd.DataFrame()
        self.warehouse_df = (
            warehouse_df.copy() if warehouse_df is not None else pd.DataFrame()
        )

    def _check_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise ValueError("No data loaded. Call load_data() first.")

    # ------------------------------------------------------------------
    # Integration and cleansing
    # ------------------------------------------------------------------
    def data_integration(self):
        """Join, cleanse, filter and deduplicate the loaded tables.

        Steps:
            1. Keep only stores with a_value_type == 'High Value'.
            2. Fill empty brand_name with 'Unknown Brand'.
            3. Remove sales rows with NULL amount (and unparseable dates).
            4. Join sales with stores on store_key.
            5. Remove amount <= 0 and trans_date earlier than opening_date.
            6. Join with warehouse on biz_id.
            7. Deduplicate on (biz_id, trans_date, store_id), keeping the
               latest transaction (first row after sorting trans_date desc).

        Returns:
            DataFrame with all columns of the joined tables.
        """
        self._check_loaded()

        # 1-2. Store dimension cleansing and filtering
        stores = self.store_df.copy()
        stores = stores[
            stores["a_value_type"].astype(str).str.strip() == HIGH_VALUE_TYPE
        ].copy()
        if "brand_name" not in stores.columns:
            stores["brand_name"] = DEFAULT_BRAND_NAME
        brand = stores["brand_name"]
        blank = brand.isna() | (brand.astype(str).str.strip() == "")
        stores.loc[blank, "brand_name"] = DEFAULT_BRAND_NAME
        stores["opening_date"] = pd.to_datetime(stores["opening_date"], errors="coerce")

        # 3. Sales detail cleansing (missing values)
        sales = self.sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales.dropna(subset=["trans_date", "amount", "store_key", "biz_id"])

        # 4. Sales <-> stores via store_key
        merged = sales.merge(stores, on="store_key", how="inner")

        # 5. Outlier filtering
        merged = merged[
            (merged["amount"] > 0) & (merged["trans_date"] >= merged["opening_date"])
        ]

        # 6. Sales <-> warehouse via biz_id
        warehouse = self.warehouse_df[["biz_id", "git_repo"]].drop_duplicates(
            subset=["biz_id"]
        )
        merged = merged.merge(warehouse, on="biz_id", how="inner")

        # 7. Deduplication: keep latest transaction per composite key
        merged = merged.sort_values("trans_date", ascending=False, kind="mergesort")
        merged = merged.drop_duplicates(subset=DEDUP_KEYS, keep="first")

        merged = merged.sort_values(["biz_id", "trans_date"]).reset_index(drop=True)
        return merged

    # ------------------------------------------------------------------
    # Feature engineering
    # ------------------------------------------------------------------
    def calculate_rfm_metrics(self, df):
        """Compute per-store RFM metrics.

        Args:
            df: DataFrame with columns store_id, trans_date, amount.

        Returns:
            DataFrame with columns store_id, recency, frequency, monetary.
            - recency: days from the last transaction to datetime.now()
            - frequency: transactions per month
            - monetary: total amount per month
            Month count = max((last - first).days / 30, 1).
        """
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
        grouped = data.groupby("store_id").agg(
            last_date=("trans_date", "max"),
            first_date=("trans_date", "min"),
            txn_count=("amount", "size"),
            total_amount=("amount", "sum"),
        ).reset_index()

        grouped["recency"] = (now - grouped["last_date"]).dt.days.clip(lower=0)
        span_days = (grouped["last_date"] - grouped["first_date"]).dt.days
        months = (span_days / 30.0).clip(lower=1.0)
        grouped["frequency"] = grouped["txn_count"] / months
        grouped["monetary"] = grouped["total_amount"] / months
        return grouped[columns].reset_index(drop=True)

    def time_series_decomposition(self, df):
        """STL-style decomposition of each store's monthly average amount.

        The monthly series (mean transaction amount per calendar month, with
        gaps interpolated) is decomposed into trend, seasonal and residual
        components. A centered moving average gives the trend, the seasonal
        component is the mean detrended value per phase of the cycle, and the
        residual is what remains. The latest value of each component is
        returned per store.

        Args:
            df: DataFrame with columns store_id, trans_date, amount.

        Returns:
            DataFrame with columns store_id, trend, seasonal, residual.
        """
        columns = ["store_id", "trend", "seasonal", "residual"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["amount"])

        rows = []
        for store_id, grp in data.groupby("store_id"):
            series = grp.set_index("trans_date")["amount"].sort_index()
            monthly = series.resample("MS").mean()
            monthly = monthly.interpolate(limit_direction="both")
            values = monthly.to_numpy(dtype=float)
            components = self._stl_like_components(values)
            rows.append({"store_id": store_id, **components})
        return pd.DataFrame(rows, columns=columns)

    def _stl_like_components(self, y):
        """Return the latest trend, seasonal and residual values of series y."""
        n = y.size
        if n == 0:
            return {"trend": 0.0, "seasonal": 0.0, "residual": 0.0}
        if n == 1:
            return {"trend": float(y[0]), "seasonal": 0.0, "residual": 0.0}

        window = min(self.stl_period, n)
        if window % 2 == 0:
            window = max(window - 1, 1)
        trend = (
            pd.Series(y)
            .rolling(window=window, center=True, min_periods=1)
            .mean()
            .to_numpy(dtype=float)
        )
        detrended = y - trend

        period = self.stl_period
        if n >= 2 * period:
            phase_means = np.array(
                [detrended[k::period].mean() for k in range(period)], dtype=float
            )
            phase_means = phase_means - phase_means.mean()
            seasonal = phase_means[np.arange(n) % period]
        else:
            seasonal = np.zeros(n, dtype=float)

        residual = y - trend - seasonal
        return {
            "trend": float(trend[-1]),
            "seasonal": float(seasonal[-1]),
            "residual": float(residual[-1]),
        }

    def generate_value_tags(self, rfm_df, decomp_df):
        """Generate value_tag per store from RFM metrics and STL components.

        Rules:
            - active: recency <= growth_recency_days
            - momentum = seasonal + residual (latest deviation from trend)
            - active and momentum > 0  -> 'Growth High Value'
            - active otherwise         -> 'Stable High Value'
            - not active               -> 'Potential High Value'

        Args:
            rfm_df: output of calculate_rfm_metrics.
            decomp_df: output of time_series_decomposition.

        Returns:
            DataFrame with columns store_id, value_tag.
        """
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=["store_id", "value_tag"])

        base = rfm_df[["store_id", "recency"]].copy()
        if decomp_df is not None and not decomp_df.empty:
            base = base.merge(
                decomp_df[["store_id", "trend", "seasonal", "residual"]],
                on="store_id",
                how="left",
            )
        for col in ["trend", "seasonal", "residual"]:
            if col not in base.columns:
                base[col] = 0.0
            base[col] = base[col].fillna(0.0)

        momentum = base["seasonal"] + base["residual"]
        active = base["recency"] <= self.growth_recency_days
        tags = np.where(
            active & (momentum > 0),
            VALUE_TAG_GROWTH,
            np.where(active, VALUE_TAG_STABLE, VALUE_TAG_POTENTIAL),
        )
        return pd.DataFrame({"store_id": base["store_id"].values, "value_tag": tags})

    # ------------------------------------------------------------------
    # RFM segmentation
    # ------------------------------------------------------------------
    def rfm_segmentation(self, rfm_df):
        """Score R, F, M into tiers 1-3 and assign one of 8 segments.

        A dimension counts as high only at score 3.

        Returns:
            DataFrame with store_id, recency, frequency, monetary,
            R_score, F_score, M_score, segment.
        """
        columns = ["store_id", "recency", "frequency", "monetary",
                   "R_score", "F_score", "M_score", "segment"]
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=columns)

        result = rfm_df[["store_id", "recency", "frequency", "monetary"]].copy()
        r1, r2 = self.recency_thresholds
        f1, f2 = self.frequency_thresholds
        m1, m2 = self.monetary_thresholds

        # Lower recency (days) is better.
        result["R_score"] = np.select(
            [result["recency"] <= r1, result["recency"] <= r2], [3, 2], default=1
        ).astype(int)
        result["F_score"] = np.select(
            [result["frequency"] >= f1, result["frequency"] >= f2], [3, 2], default=1
        ).astype(int)
        result["M_score"] = np.select(
            [result["monetary"] >= m1, result["monetary"] >= m2], [3, 2], default=1
        ).astype(int)

        keys = zip(
            (result["R_score"] == 3).tolist(),
            (result["F_score"] == 3).tolist(),
            (result["M_score"] == 3).tolist(),
        )
        result["segment"] = [SEGMENT_MAP[(bool(r), bool(f), bool(m))] for r, f, m in keys]
        return result[columns].reset_index(drop=True)

    def segment_statistics(self, processed_df):
        """Store count and transaction amount proportions per segment.

        Args:
            processed_df: output of process_all.

        Returns:
            DataFrame with segment, store_count, store_ratio, amount_total,
            amount_ratio (all 8 segments are included).
        """
        columns = ["segment", "store_count", "store_ratio", "amount_total", "amount_ratio"]
        if processed_df is None or processed_df.empty:
            return pd.DataFrame(columns=columns)

        grouped = processed_df.groupby("segment").agg(
            store_count=("store_id", "nunique"),
            amount_total=("amount", "sum"),
        )
        grouped = grouped.reindex(SEGMENT_NAMES, fill_value=0)
        grouped.index.name = "segment"

        total_stores = processed_df["store_id"].nunique()
        total_amount = float(processed_df["amount"].sum())
        grouped["store_ratio"] = (
            grouped["store_count"] / total_stores if total_stores else 0.0
        )
        grouped["amount_ratio"] = (
            grouped["amount_total"] / total_amount if total_amount else 0.0
        )
        return grouped.reset_index()[columns]

    # ------------------------------------------------------------------
    # Whole pipeline
    # ------------------------------------------------------------------
    def process_all(self):
        """Run the whole pipeline on the loaded data.

        Returns:
            DataFrame with one row per transaction and columns listed in
            OUTPUT_COLUMNS (trans_date as datetime64, detail_link as text).
        """
        integrated = self.data_integration()
        if integrated.empty:
            return pd.DataFrame(columns=OUTPUT_COLUMNS)

        base = integrated.copy()
        base["trans_date"] = pd.to_datetime(base["trans_date"])

        metric_input = base[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(metric_input)
        decomp = self.time_series_decomposition(metric_input)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        result = base.merge(
            seg[["store_id", "recency", "frequency", "monetary", "segment"]],
            on="store_id",
            how="left",
        ).merge(
            tags[["store_id", "value_tag"]],
            on="store_id",
            how="left",
        )

        date_str = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = (
            DETAIL_LINK_PREFIX
            + result["store_id"].astype(str)
            + "/transactions?biz_id="
            + result["biz_id"].astype(str)
            + "&trans_date="
            + date_str
        )

        result = result.sort_values(["biz_id", "trans_date"]).reset_index(drop=True)
        return result[OUTPUT_COLUMNS]
