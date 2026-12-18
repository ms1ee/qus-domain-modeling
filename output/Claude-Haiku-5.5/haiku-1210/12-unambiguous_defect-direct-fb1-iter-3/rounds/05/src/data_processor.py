"""Data cleansing, feature engineering, RFM segmentation and STL-style decomposition."""

from datetime import datetime

import numpy as np
import pandas as pd


class DataProcessor:
    """Processes the simulated store, sales and warehouse tables."""

    RELEVANT_PRIVATE_DOMAIN_TYPES = [
        "Mini Program",
        "Official Account",
        "Enterprise WeChat",
        "App",
    ]
    HIGH_VALUE_TYPE = "High Value"
    DEFAULT_BRAND = "Unknown Brand"
    DEDUP_KEYS = ["biz_id", "trans_date", "store_id"]

    # Configurable industry thresholds used for RFM tiering (score 3 = best tier).
    RFM_THRESHOLDS = {
        "recency": {"high_max": 30, "medium_max": 90},          # days since last transaction
        "frequency": {"high_min": 8, "medium_min": 3},          # average monthly transactions
        "monetary": {"high_min": 5000, "medium_min": 1000},     # average monthly amount
    }

    # Growth-rate threshold for value tag generation.
    TREND_THRESHOLD = 0.05
    STL_PERIOD = 12

    DETAIL_LINK_TEMPLATE = "repo://{git_repo}/stores/{store_id}/{trans_date}"

    # Keys: (recency_high, frequency_high, monetary_high)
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

    BASE_COLUMNS = [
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
    ]
    EXTRA_COLUMNS = [
        "recency",
        "frequency",
        "monetary",
        "segment",
        "value_tag",
        "detail_link",
    ]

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
        if "opening_date" in self.store_df.columns:
            self.store_df["opening_date"] = pd.to_datetime(self.store_df["opening_date"], errors="coerce")
        if "trans_date" in self.sales_df.columns:
            self.sales_df["trans_date"] = pd.to_datetime(self.sales_df["trans_date"], errors="coerce")
        if "amount" in self.sales_df.columns:
            self.sales_df["amount"] = pd.to_numeric(self.sales_df["amount"], errors="coerce")

    def _ensure_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise RuntimeError("No data loaded. Call load_data() first.")

    @staticmethod
    def _fill_brand(value):
        if pd.isna(value) or str(value).strip() == "":
            return DataProcessor.DEFAULT_BRAND
        return value

    # ------------------------------------------------------------------
    # Integration, cleansing and deduplication
    # ------------------------------------------------------------------
    def data_integration(self):
        self._ensure_loaded()

        # Missing value handling on the store dimension table
        stores = self.store_df.copy()
        if "brand_name" not in stores.columns:
            stores["brand_name"] = self.DEFAULT_BRAND
        stores["brand_name"] = stores["brand_name"].apply(self._fill_brand)
        if "opening_date" in stores.columns:
            stores["opening_date"] = pd.to_datetime(stores["opening_date"], errors="coerce")

        # Conditional filtering: high-value stores with relevant private domain types
        stores = stores[
            (stores["a_value_type"] == self.HIGH_VALUE_TYPE)
            & (stores["private_domain_type"].isin(self.RELEVANT_PRIVATE_DOMAIN_TYPES))
        ]

        # Missing value handling on the sales table
        sales = self.sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales.dropna(subset=["amount"])

        # Multi-table join: store <-> sales via store_key, sales <-> warehouse via biz_id
        warehouse = self.warehouse_df.drop_duplicates(subset=["biz_id"])
        merged = sales.merge(stores, on="store_key", how="inner")
        merged = merged.merge(warehouse, on="biz_id", how="inner")

        # Outlier filtering: non-positive amounts and transactions before opening date
        mask = merged["amount"] > 0
        if "opening_date" in merged.columns:
            mask = mask & (merged["trans_date"] >= merged["opening_date"])
        merged = merged[mask]

        # Deduplication on composite key, keeping the latest transaction record
        merged = merged.sort_values("trans_date", ascending=False, kind="mergesort")
        merged = merged.drop_duplicates(subset=self.DEDUP_KEYS, keep="first")

        return merged.reset_index(drop=True)

    # ------------------------------------------------------------------
    # RFM metrics
    # ------------------------------------------------------------------
    def calculate_rfm_metrics(self, df):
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
            txn_count=("amount", "size"),
            total_amount=("amount", "sum"),
        ).reset_index()

        span_months = (agg["last_date"] - agg["first_date"]).dt.days / 30.0
        months = span_months.clip(lower=1.0)

        # Recency in whole days since the last transaction (up to now).
        agg["recency"] = (now - agg["last_date"]).dt.days.astype(int)
        agg["frequency"] = (agg["txn_count"] / months).astype(float)
        agg["monetary"] = (agg["total_amount"] / months).astype(float)

        return agg[columns].reset_index(drop=True)

    # ------------------------------------------------------------------
    # Time series decomposition
    # ------------------------------------------------------------------
    @staticmethod
    def _stl_decompose(values, period):
        """
        STL-style decomposition implemented with numpy/pandas
        (moving-average trend, seasonal sub-series means, residual).
        Returns (trend, seasonal, residual) numpy arrays.
        """
        y = np.asarray(values, dtype=float)
        n = len(y)
        if n < 4:
            trend = y.copy()
            seasonal = np.zeros(n)
            return trend, seasonal, y - trend - seasonal

        period = max(1, min(int(period), n // 2))
        window = period if period % 2 == 1 else period + 1
        window = max(3, min(window, n))

        seasonal = np.zeros(n)
        trend = y.copy()
        use_season = period >= 2
        positions = np.arange(n) % period if use_season else None

        for _ in range(2):
            deseasoned = y - seasonal
            trend = (
                pd.Series(deseasoned)
                .rolling(window=window, center=True, min_periods=1)
                .mean()
                .to_numpy()
            )
            if use_season:
                detrended = y - trend
                profile = np.array(
                    [detrended[positions == k].mean() for k in range(period)]
                )
                profile = profile - profile.mean()
                seasonal = profile[positions]

        residual = y - trend - seasonal
        return trend, seasonal, residual

    def time_series_decomposition(self, df):
        columns = ["store_id", "trend", "seasonal", "residual"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["amount"])
        if data.empty:
            return pd.DataFrame(columns=columns)

        data["month"] = data["trans_date"].dt.to_period("M").dt.to_timestamp()
        monthly = data.groupby(["store_id", "month"])["amount"].mean().reset_index()

        records = []
        for store_id, group in monthly.groupby("store_id"):
            series = group.sort_values("month").set_index("month")["amount"]
            full_index = pd.date_range(series.index.min(), series.index.max(), freq="MS")
            filled = (
                series.reindex(full_index)
                .interpolate(limit_direction="both")
                .to_numpy(dtype=float)
            )
            trend, seasonal, residual = self._stl_decompose(filled, self.STL_PERIOD)

            base = abs(float(np.mean(trend)))
            if base < 1e-9:
                base = 1.0
            trend_growth = float((trend[-1] - trend[0]) / base) if len(trend) > 1 else 0.0
            seasonal_amplitude = float(seasonal.max() - seasonal.min())
            residual_std = float(np.std(residual))

            records.append(
                {
                    "store_id": store_id,
                    "trend": trend_growth,
                    "seasonal": seasonal_amplitude,
                    "residual": residual_std,
                }
            )

        return pd.DataFrame(records, columns=columns)

    # ------------------------------------------------------------------
    # Value tags
    # ------------------------------------------------------------------
    def generate_value_tags(self, rfm_df, decomp_df):
        columns = ["store_id", "value_tag"]
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=columns)

        merged = rfm_df[["store_id", "frequency"]].merge(
            decomp_df[["store_id", "trend"]], on="store_id", how="left"
        )
        merged["trend"] = merged["trend"].fillna(0.0)

        trend = merged["trend"].to_numpy(dtype=float)
        freq = merged["frequency"].to_numpy(dtype=float)
        freq_median = np.nanmedian(freq)

        growth = trend > self.TREND_THRESHOLD
        stable = (np.abs(trend) <= self.TREND_THRESHOLD) & (freq >= freq_median)

        merged["value_tag"] = np.select(
            [growth, stable],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return merged[columns].reset_index(drop=True)

    # ------------------------------------------------------------------
    # RFM segmentation
    # ------------------------------------------------------------------
    def rfm_segmentation(self, rfm_df):
        result = rfm_df.copy()
        if result.empty:
            for col in ["R_score", "F_score", "M_score"]:
                result[col] = pd.Series(dtype=int)
            result["segment"] = pd.Series(dtype=object)
            return result

        t = self.RFM_THRESHOLDS
        recency = result["recency"].to_numpy(dtype=float)
        frequency = result["frequency"].to_numpy(dtype=float)
        monetary = result["monetary"].to_numpy(dtype=float)

        # Recency: fewer days since last transaction is better.
        r_score = np.select(
            [recency <= t["recency"]["high_max"], recency <= t["recency"]["medium_max"]],
            [3, 2],
            default=1,
        )
        f_score = np.select(
            [frequency >= t["frequency"]["high_min"], frequency >= t["frequency"]["medium_min"]],
            [3, 2],
            default=1,
        )
        m_score = np.select(
            [monetary >= t["monetary"]["high_min"], monetary >= t["monetary"]["medium_min"]],
            [3, 2],
            default=1,
        )

        result["R_score"] = r_score.astype(int)
        result["F_score"] = f_score.astype(int)
        result["M_score"] = m_score.astype(int)

        keys = zip(
            (r_score == 3).tolist(),
            (f_score == 3).tolist(),
            (m_score == 3).tolist(),
        )
        result["segment"] = [self.SEGMENT_MAP[k] for k in keys]
        return result.reset_index(drop=True)

    # ------------------------------------------------------------------
    # Whole pipeline
    # ------------------------------------------------------------------
    def process_all(self):
        integrated = self.data_integration()
        output_columns = self.BASE_COLUMNS + self.EXTRA_COLUMNS
        if integrated.empty:
            return pd.DataFrame(columns=output_columns)

        source = integrated[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(source)
        decomp = self.time_series_decomposition(source)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        store_level = seg.merge(tags, on="store_id", how="left")
        store_level = store_level[
            ["store_id", "recency", "frequency", "monetary", "segment", "value_tag"]
        ]

        result = integrated.merge(store_level, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        result["detail_link"] = [
            self.DETAIL_LINK_TEMPLATE.format(
                git_repo=git_repo,
                store_id=store_id,
                trans_date=trans_date.strftime("%Y-%m-%d"),
            )
            for git_repo, store_id, trans_date in zip(
                result["git_repo"], result["store_id"], result["trans_date"]
            )
        ]

        result = result.sort_values(["biz_id", "trans_date"], kind="mergesort")
        return result.reset_index(drop=True)
