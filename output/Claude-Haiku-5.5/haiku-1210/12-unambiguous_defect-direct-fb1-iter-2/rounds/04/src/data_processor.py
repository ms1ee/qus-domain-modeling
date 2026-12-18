"""Data integration, cleansing, feature engineering, RFM segmentation and STL-style decomposition."""

from datetime import datetime

import numpy as np
import pandas as pd


class DataProcessor:
    """Processes the simulated high-value store tables end to end."""

    TARGET_A_VALUE_TYPE = "High Value"
    RELEVANT_PRIVATE_DOMAIN_TYPES = ["Membership Program", "Community Group", "Mini Program"]
    DEFAULT_BRAND = "Unknown Brand"

    # Configurable RFM tier thresholds (quantile based "industry" tiers).
    RFM_LOWER_QUANTILE = 0.33
    RFM_UPPER_QUANTILE = 0.66

    # Value tag thresholds, comparing STL trend with average monthly amount.
    GROWTH_RATIO = 1.05
    STABLE_LOWER_RATIO = 0.95

    STL_MAX_PERIOD = 12

    # Key: (R is high, F is high, M is high), where "high" means score 3.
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
    SEGMENT_ORDER = [
        "High-Value Customer",
        "Important Retention Customer",
        "Important Development Customer",
        "Important Recovery Customer",
        "General Value Customer",
        "General Retained Customer",
        "General Development Customer",
        "General New Customer",
    ]

    STORE_REQUIRED = [
        "store_key",
        "store_id",
        "brand_name",
        "org_path",
        "private_domain_type",
        "a_value_type",
    ]
    SALES_REQUIRED = ["trans_date", "store_key", "amount", "biz_id"]
    WAREHOUSE_REQUIRED = ["biz_id", "git_repo"]

    RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
    OUTPUT_EXTRA_COLUMNS = [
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
        self.processed_df = None

    # ------------------------------------------------------------------ #
    # Loading
    # ------------------------------------------------------------------ #
    def load_data(self, store_df, sales_df, warehouse_df):
        """Load the three source tables."""
        self._validate_columns(store_df, self.STORE_REQUIRED, "store_df")
        self._validate_columns(sales_df, self.SALES_REQUIRED, "sales_df")
        self._validate_columns(warehouse_df, self.WAREHOUSE_REQUIRED, "warehouse_df")
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()
        self.processed_df = None

    @staticmethod
    def _validate_columns(df, required, name):
        if df is None:
            raise ValueError(f"{name} must not be None")
        missing = [c for c in required if c not in df.columns]
        if missing:
            raise ValueError(f"{name} is missing required columns: {missing}")

    def _check_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise ValueError("No data loaded. Call load_data() first.")

    # ------------------------------------------------------------------ #
    # Integration and cleansing
    # ------------------------------------------------------------------ #
    def data_integration(self):
        """Join, filter, cleanse and deduplicate the loaded tables."""
        self._check_loaded()

        # Store dimension: fill brand, keep high-value stores of relevant types.
        stores = self.store_df.copy()
        brand = stores["brand_name"].astype(object)
        empty_brand = brand.isna() | brand.astype(str).str.strip().eq("")
        stores["brand_name"] = brand.where(~empty_brand, self.DEFAULT_BRAND)

        stores = stores[
            (stores["a_value_type"] == self.TARGET_A_VALUE_TYPE)
            & (stores["private_domain_type"].isin(self.RELEVANT_PRIVATE_DOMAIN_TYPES))
        ].copy()
        has_opening = "opening_date" in stores.columns
        if has_opening:
            stores["opening_date"] = pd.to_datetime(stores["opening_date"], errors="coerce")

        # Sales detail: type conversion and NULL removal.
        sales = self.sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales.dropna(subset=["amount", "trans_date"])

        # Join store dimension and sales detail via store_key.
        joined = sales.merge(stores, on="store_key", how="inner")

        # Outlier filtering: non-positive amounts and transactions before opening.
        mask = joined["amount"] > 0
        if has_opening:
            before_open = joined["opening_date"].notna() & (
                joined["trans_date"] < joined["opening_date"]
            )
            mask &= ~before_open
        joined = joined[mask]

        # Join sales detail with warehouse information via biz_id.
        warehouse = self.warehouse_df.drop_duplicates(subset=["biz_id"])
        joined = joined.merge(warehouse, on="biz_id", how="left")

        # Deduplication on biz_id + trans_date + store_id, keeping latest-sorted first row.
        joined = joined.sort_values("trans_date", ascending=False, kind="mergesort")
        joined = joined.drop_duplicates(
            subset=["biz_id", "trans_date", "store_id"], keep="first"
        )
        joined = joined.sort_values(["biz_id", "trans_date"], kind="mergesort")
        return joined.reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # Feature engineering
    # ------------------------------------------------------------------ #
    @staticmethod
    def _prepare_metric_frame(df):
        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        return data.dropna(subset=["store_id", "trans_date", "amount"])

    def calculate_rfm_metrics(self, df):
        """Per-store recency (days to now), monthly frequency and monthly monetary value."""
        data = self._prepare_metric_frame(df)
        if data.empty:
            return pd.DataFrame(columns=self.RFM_COLUMNS)

        agg = (
            data.groupby("store_id")
            .agg(
                first_date=("trans_date", "min"),
                last_date=("trans_date", "max"),
                txn_count=("trans_date", "size"),
                total_amount=("amount", "sum"),
            )
            .reset_index()
        )
        months = ((agg["last_date"] - agg["first_date"]).dt.days / 30.0).clip(lower=1.0)
        now = pd.Timestamp(datetime.now())

        result = pd.DataFrame(
            {
                "store_id": agg["store_id"],
                "recency": (now - agg["last_date"]).dt.days.astype(float),
                "frequency": agg["txn_count"].astype(float) / months,
                "monetary": agg["total_amount"].astype(float) / months,
            }
        )
        return result.reset_index(drop=True)

    @staticmethod
    def _loess(y, k):
        """Local linear LOESS smoothing with tricube weights over index positions."""
        n = len(y)
        x = np.arange(n, dtype=float)
        k = min(max(k, 3), n)
        smoothed = np.empty(n, dtype=float)
        for i in range(n):
            dist = np.abs(x - x[i])
            idx = np.argsort(dist, kind="mergesort")[:k]
            h = dist[idx].max()
            if h <= 0:
                h = 1.0
            w = np.clip(1.0 - (dist[idx] / h) ** 3, 0.0, None) ** 3
            if w.sum() <= 0:
                w = np.ones(k)
            sw = np.sqrt(w)
            design = np.column_stack([np.ones(k), x[idx] - x[i]]) * sw[:, None]
            target = y[idx] * sw
            beta = np.linalg.lstsq(design, target, rcond=None)[0]
            smoothed[i] = beta[0]
        return smoothed

    @classmethod
    def _stl_decompose(cls, values):
        """Simplified STL: LOESS trend plus cycle-subseries seasonal estimate.

        Returns the latest (trend, seasonal, residual) values.
        """
        y = np.asarray(values, dtype=float)
        n = len(y)
        if n == 0:
            return 0.0, 0.0, 0.0
        if n < 4:
            trend = float(y.mean())
            return trend, 0.0, float(y[-1] - trend)

        period = min(cls.STL_MAX_PERIOD, n // 2)
        span = max(3, min(n, 2 * period + 1))
        seasonal = np.zeros(n, dtype=float)
        trend = np.zeros(n, dtype=float)

        for _ in range(2):  # inner iterations
            trend = cls._loess(y - seasonal, span)
            detrended = y - trend
            cycle = np.array(
                [detrended[p::period].mean() for p in range(period)], dtype=float
            )
            cycle -= cycle.mean()
            seasonal = cycle[np.arange(n) % period]

        residual = y - trend - seasonal
        return float(trend[-1]), float(seasonal[-1]), float(residual[-1])

    def time_series_decomposition(self, df):
        """Decompose each store's monthly transaction amount (monthly total, same scale as monetary)."""
        columns = ["store_id", "trend", "seasonal", "residual"]
        data = self._prepare_metric_frame(df)
        if data.empty:
            return pd.DataFrame(columns=columns)

        data["month"] = data["trans_date"].dt.to_period("M").dt.to_timestamp()
        monthly = data.groupby(["store_id", "month"])["amount"].sum()

        records = []
        for store_id, series in monthly.groupby(level=0):
            s = series.droplevel(0)
            idx = pd.date_range(s.index.min(), s.index.max(), freq="MS")
            s = s.reindex(idx).interpolate(method="linear", limit_direction="both")
            s = s.fillna(0.0)
            trend, seasonal, residual = self._stl_decompose(s.to_numpy(dtype=float))
            records.append(
                {
                    "store_id": store_id,
                    "trend": trend,
                    "seasonal": seasonal,
                    "residual": residual,
                }
            )
        return pd.DataFrame(records, columns=columns)

    def generate_value_tags(self, rfm_df, decomp_df):
        """Create value_tag per store from RFM monetary level and STL trend."""
        merged = rfm_df[["store_id", "monetary"]].merge(
            decomp_df[["store_id", "trend"]], on="store_id", how="left"
        )
        monetary = merged["monetary"].astype(float)
        baseline = monetary.where(monetary > 0, np.nan)
        ratio = merged["trend"].astype(float) / baseline

        conditions = [ratio > self.GROWTH_RATIO, ratio >= self.STABLE_LOWER_RATIO]
        choices = ["Growth High Value", "Stable High Value"]
        merged["value_tag"] = np.select(conditions, choices, default="Potential High Value")
        return merged[["store_id", "value_tag"]].reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # RFM segmentation
    # ------------------------------------------------------------------ #
    def rfm_segmentation(self, rfm_df):
        """Score R/F/M into tiers 1-3 (3 = best) and assign the 8 segment types."""
        data = rfm_df.copy()
        if data.empty:
            for col in ["R_score", "F_score", "M_score", "segment"]:
                data[col] = pd.Series(dtype=object)
            return data

        recency = data["recency"].astype(float).to_numpy()
        frequency = data["frequency"].astype(float).to_numpy()
        monetary = data["monetary"].astype(float).to_numpy()

        r_low = np.quantile(recency, self.RFM_LOWER_QUANTILE)
        r_high = np.quantile(recency, self.RFM_UPPER_QUANTILE)
        f_low = np.quantile(frequency, self.RFM_LOWER_QUANTILE)
        f_high = np.quantile(frequency, self.RFM_UPPER_QUANTILE)
        m_low = np.quantile(monetary, self.RFM_LOWER_QUANTILE)
        m_high = np.quantile(monetary, self.RFM_UPPER_QUANTILE)

        # Recency: smaller is better.
        r_score = np.select([recency <= r_low, recency <= r_high], [3, 2], default=1)
        # Frequency and monetary: larger is better.
        f_score = np.select([frequency >= f_high, frequency >= f_low], [3, 2], default=1)
        m_score = np.select([monetary >= m_high, monetary >= m_low], [3, 2], default=1)

        data["R_score"] = r_score.astype(int)
        data["F_score"] = f_score.astype(int)
        data["M_score"] = m_score.astype(int)
        data["segment"] = [
            self.SEGMENT_MAP[(bool(r == 3), bool(f == 3), bool(m == 3))]
            for r, f, m in zip(r_score, f_score, m_score)
        ]
        return data.reset_index(drop=True)

    def segment_statistics(self, df):
        """Store count and transaction amount proportions per segment type."""
        columns = [
            "segment",
            "store_count",
            "store_ratio",
            "transaction_count",
            "transaction_amount",
            "amount_ratio",
        ]
        if df is None or df.empty or "segment" not in df.columns:
            return pd.DataFrame(columns=columns)

        total_stores = df["store_id"].nunique()
        total_amount = float(df["amount"].sum())
        grouped = df.groupby("segment").agg(
            store_count=("store_id", "nunique"),
            transaction_count=("amount", "size"),
            transaction_amount=("amount", "sum"),
        )
        grouped = grouped.reindex(self.SEGMENT_ORDER, fill_value=0).reset_index()
        grouped = grouped.rename(columns={"index": "segment"})
        grouped["store_ratio"] = grouped["store_count"] / max(total_stores, 1)
        grouped["amount_ratio"] = (
            grouped["transaction_amount"] / total_amount if total_amount else 0.0
        )
        return grouped[columns]

    # ------------------------------------------------------------------ #
    # Whole pipeline
    # ------------------------------------------------------------------ #
    @staticmethod
    def _build_detail_link(git_repo, store_id, trans_date):
        return f"git://{git_repo}/stores/{store_id}?trans_date={trans_date}"

    def process_all(self):
        """Run the whole pipeline; returns one row per transaction."""
        df = self.data_integration()
        output_columns = list(df.columns) + [
            c for c in self.OUTPUT_EXTRA_COLUMNS if c not in df.columns
        ]
        if df.empty:
            self.processed_df = pd.DataFrame(columns=output_columns)
            return self.processed_df

        metric_src = df[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(metric_src)
        decomp = self.time_series_decomposition(metric_src)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        result = df.merge(
            seg[["store_id", "recency", "frequency", "monetary", "segment"]],
            on="store_id",
            how="left",
        )
        result = result.merge(tags, on="store_id", how="left")

        result["trans_date"] = pd.to_datetime(result["trans_date"])
        repos = result["git_repo"].fillna("UNKNOWN").astype(str)
        stores = result["store_id"].astype(str)
        dates = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = [
            self._build_detail_link(r, s, d) for r, s, d in zip(repos, stores, dates)
        ]

        result = result[output_columns].sort_values(
            ["biz_id", "trans_date"], kind="mergesort"
        ).reset_index(drop=True)
        self.processed_df = result
        return result
