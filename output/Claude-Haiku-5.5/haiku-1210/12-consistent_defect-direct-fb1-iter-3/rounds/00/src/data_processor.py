"""Data extraction/integration, cleansing, RFM analytics, STL-style decomposition,
value tagging and RFM segmentation for high-value store operations."""

from datetime import datetime

import numpy as np
import pandas as pd

HIGH_VALUE_TYPES = ("High", "High Value")
ALLOWED_PRIVATE_DOMAIN_TYPES = ("Headquarters Direct", "Regional Focus")
DEFAULT_BRAND_NAME = "Unknown Brand"
DEFAULT_GIT_REPO = "UNKNOWN_REPO"
DEDUP_KEY = ["biz_id", "trans_date", "store_id"]
RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
PROCESSED_EXTRA_COLUMNS = ["recency", "frequency", "monetary", "segment", "value_tag", "detail_link"]

# (R_high, F_high, M_high) -> segment label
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


class DataProcessor:
    """Runs the full cleansing, feature engineering and segmentation pipeline."""

    # Configurable industry thresholds
    # Recency (weeks): score 3 if weeks <= first value, 2 if <= second, else 1
    RECENCY_WEEK_THRESHOLDS = (2, 8)
    # Frequency (average monthly transactions): score 3 if >= first, 2 if >= second, else 1
    FREQUENCY_THRESHOLDS = (4, 2)
    # Monetary: explicit (high, mid) thresholds, or None to use tertile quantiles
    MONETARY_THRESHOLDS = None
    MONETARY_QUANTILES = (2.0 / 3.0, 1.0 / 3.0)

    SEASONAL_PERIOD = 12
    GROWTH_RATIO = 1.1
    STABLE_RATIO = 0.9
    GROWTH_MAX_RECENCY_DAYS = 30
    STABLE_MAX_RECENCY_DAYS = 90

    def __init__(self):
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None

    # ------------------------------------------------------------------ #
    # Loading
    # ------------------------------------------------------------------ #
    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy() if store_df is not None else pd.DataFrame()
        self.sales_df = sales_df.copy() if sales_df is not None else pd.DataFrame()
        self.warehouse_df = warehouse_df.copy() if warehouse_df is not None else pd.DataFrame()

    # ------------------------------------------------------------------ #
    # Integration, cleansing and deduplication
    # ------------------------------------------------------------------ #
    def data_integration(self):
        """Join, filter, cleanse and deduplicate the loaded tables."""
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise ValueError("Data must be loaded with load_data() before processing.")

        # Store dimension: fill missing brand names, filter high-value stores
        stores = self.store_df.copy()
        if "brand_name" not in stores.columns:
            stores["brand_name"] = None
        brand = stores["brand_name"].astype(object)
        blank_brand = brand.isna() | (brand.astype(str).str.strip() == "")
        stores["brand_name"] = brand.where(~blank_brand, DEFAULT_BRAND_NAME)
        stores["opening_date"] = pd.to_datetime(stores["opening_date"], errors="coerce")

        type_ok = stores["a_value_type"].astype(str).str.strip().isin(HIGH_VALUE_TYPES)
        domain_ok = stores["private_domain_type"].astype(str).str.strip().isin(
            ALLOWED_PRIVATE_DOMAIN_TYPES
        )
        stores = stores[type_ok & domain_ok].drop_duplicates(subset=["store_key"])

        # Sales detail: drop NULL amounts / dates
        sales = self.sales_df.copy()
        if "store_id" in sales.columns:
            sales = sales.drop(columns=["store_id"])
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales[sales["amount"].notna() & sales["trans_date"].notna()]

        # Warehouse information
        wh = self.warehouse_df[["biz_id", "git_repo"]].drop_duplicates(subset=["biz_id"])

        # Multi-table join
        merged = sales.merge(stores, on="store_key", how="inner")
        merged = merged.merge(wh, on="biz_id", how="left")
        merged["git_repo"] = merged["git_repo"].fillna(DEFAULT_GIT_REPO)

        # Outlier filtering: non-positive amounts and pre-opening transactions
        valid_amount = merged["amount"] > 0
        not_before_opening = merged["opening_date"].isna() | (
            merged["trans_date"] >= merged["opening_date"]
        )
        merged = merged[valid_amount & not_before_opening]

        # Deduplication on composite key, keeping latest trans_date
        merged = merged.sort_values("trans_date", ascending=False, kind="mergesort")
        merged = merged.drop_duplicates(subset=DEDUP_KEY, keep="first")
        merged = merged.sort_values(
            ["biz_id", "trans_date", "store_id"], kind="mergesort"
        ).reset_index(drop=True)
        return merged

    # ------------------------------------------------------------------ #
    # RFM metrics
    # ------------------------------------------------------------------ #
    def calculate_rfm_metrics(self, df):
        """One row per store: store_id, recency (days), frequency (avg monthly
        transactions), monetary (avg monthly transaction amount)."""
        if df is None or len(df) == 0:
            return pd.DataFrame(columns=RFM_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["trans_date", "amount"])
        if len(data) == 0:
            return pd.DataFrame(columns=RFM_COLUMNS)

        now = pd.Timestamp(datetime.now())
        agg = (
            data.groupby("store_id")
            .agg(
                first_date=("trans_date", "min"),
                last_date=("trans_date", "max"),
                txn_count=("amount", "size"),
                total_amount=("amount", "sum"),
            )
            .reset_index()
        )
        agg["recency"] = (now - agg["last_date"]).dt.days.clip(lower=0)
        span_days = (agg["last_date"] - agg["first_date"]).dt.days
        months = np.maximum(span_days / 30.0, 1.0)
        agg["frequency"] = agg["txn_count"] / months
        agg["monetary"] = agg["total_amount"] / months
        return agg[RFM_COLUMNS].reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # Time series decomposition
    # ------------------------------------------------------------------ #
    def time_series_decomposition(self, df):
        """One row per store: store_id, trend, seasonal, residual (latest values)
        decomposed from the store's monthly average transaction amount."""
        cols = ["store_id", "trend", "seasonal", "residual"]
        if df is None or len(df) == 0:
            return pd.DataFrame(columns=cols)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["trans_date", "amount"])
        if len(data) == 0:
            return pd.DataFrame(columns=cols)

        data["month"] = data["trans_date"].dt.to_period("M")
        monthly = (
            data.groupby(["store_id", "month"])["amount"].mean().reset_index()
            .sort_values(["store_id", "month"])
        )

        records = []
        for store_id, grp in monthly.groupby("store_id"):
            y = grp["amount"].to_numpy(dtype=float)
            cal_months = [int(p.month) for p in grp["month"]]
            trend, seasonal, residual = self._stl_decompose(
                y, cal_months, self.SEASONAL_PERIOD
            )
            records.append(
                {"store_id": store_id, "trend": trend,
                 "seasonal": seasonal, "residual": residual}
            )
        return pd.DataFrame(records, columns=cols)

    @staticmethod
    def _stl_decompose(y, cal_months, period=12):
        """Simplified STL-style decomposition (moving-average trend plus
        calendar-month seasonal means). Returns the latest trend, seasonal and
        residual values."""
        n = len(y)
        if n == 0:
            return 0.0, 0.0, 0.0

        if n < 3:
            trend = np.full(n, float(np.mean(y)))
            seasonal = np.zeros(n)
        else:
            window = min(period, n)
            if window % 2 == 0:
                window -= 1
            window = max(window, 3)
            trend = (
                pd.Series(y)
                .rolling(window=window, center=True, min_periods=1)
                .mean()
                .to_numpy(dtype=float)
            )
            detrended = y - trend
            sums = {}
            for m, d in zip(cal_months, detrended):
                sums.setdefault(m, []).append(float(d))
            month_effect = {m: float(np.mean(v)) for m, v in sums.items()}
            center = float(np.mean(list(month_effect.values())))
            seasonal = np.array([month_effect[m] - center for m in cal_months])

        residual = y - trend - seasonal
        return float(trend[-1]), float(seasonal[-1]), float(residual[-1])

    # ------------------------------------------------------------------ #
    # Value tags
    # ------------------------------------------------------------------ #
    def generate_value_tags(self, rfm_df, decomp_df):
        """One row per store with value_tag combining the STL trend (relative to
        the cross-store median level) and recency."""
        if rfm_df is None or len(rfm_df) == 0:
            return pd.DataFrame(columns=["store_id", "value_tag"])

        base = rfm_df[["store_id", "recency"]].copy().reset_index(drop=True)
        if decomp_df is not None and len(decomp_df) > 0:
            trend_df = decomp_df[["store_id", "trend"]]
        else:
            trend_df = pd.DataFrame(columns=["store_id", "trend"])
        merged = base.merge(trend_df, on="store_id", how="left")

        trend = merged["trend"].fillna(0.0).astype(float)
        abs_median = float(np.median(np.abs(trend))) if len(trend) else 0.0
        scale = abs_median if abs_median > 1e-9 else 1.0
        rel = trend / scale
        recency_days = merged["recency"].astype(float)

        growth = (rel >= self.GROWTH_RATIO) & (recency_days <= self.GROWTH_MAX_RECENCY_DAYS)
        stable = (rel >= self.STABLE_RATIO) & (recency_days <= self.STABLE_MAX_RECENCY_DAYS)
        merged["value_tag"] = np.select(
            [growth, stable],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return merged[["store_id", "value_tag"]].reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # RFM segmentation
    # ------------------------------------------------------------------ #
    def rfm_segmentation(self, rfm_df):
        """Adds R_score, F_score, M_score (1-3) and segment label."""
        cols = RFM_COLUMNS + ["R_score", "F_score", "M_score", "segment"]
        if rfm_df is None or len(rfm_df) == 0:
            return pd.DataFrame(columns=cols)

        df = rfm_df[RFM_COLUMNS].copy().reset_index(drop=True)

        weeks = df["recency"].astype(float) / 7.0
        r_high, r_mid = self.RECENCY_WEEK_THRESHOLDS
        df["R_score"] = np.select([weeks <= r_high, weeks <= r_mid], [3, 2], default=1)

        freq = df["frequency"].astype(float)
        f_high, f_mid = self.FREQUENCY_THRESHOLDS
        df["F_score"] = np.select([freq >= f_high, freq >= f_mid], [3, 2], default=1)

        mon = df["monetary"].astype(float)
        if self.MONETARY_THRESHOLDS is not None:
            m_high, m_mid = self.MONETARY_THRESHOLDS
        else:
            q_high, q_mid = self.MONETARY_QUANTILES
            m_high = float(mon.quantile(q_high))
            m_mid = float(mon.quantile(q_mid))
        df["M_score"] = np.select([mon >= m_high, mon >= m_mid], [3, 2], default=1)

        r_flags = (df["R_score"] == 3).tolist()
        f_flags = (df["F_score"] == 3).tolist()
        m_flags = (df["M_score"] == 3).tolist()
        df["segment"] = [
            SEGMENT_MAP[(bool(r), bool(f), bool(m))]
            for r, f, m in zip(r_flags, f_flags, m_flags)
        ]
        return df[cols].reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # Whole pipeline
    # ------------------------------------------------------------------ #
    def process_all(self):
        """Run the complete pipeline; one row per transaction."""
        integrated = self.data_integration()

        if len(integrated) == 0:
            result = integrated.copy()
            for col in PROCESSED_EXTRA_COLUMNS:
                result[col] = pd.Series(dtype=object)
            return result.reset_index(drop=True)

        base = integrated[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(base)
        decomp = self.time_series_decomposition(base)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        store_metrics = seg[["store_id", "recency", "frequency", "monetary", "segment"]].merge(
            tags, on="store_id", how="left"
        )
        result = integrated.merge(store_metrics, on="store_id", how="left")

        result["trans_date"] = pd.to_datetime(result["trans_date"])
        date_str = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = (
            "repo://" + result["git_repo"].astype(str)
            + "/detail?store_id=" + result["store_id"].astype(str)
            + "&date=" + date_str
        )
        return result.reset_index(drop=True)
