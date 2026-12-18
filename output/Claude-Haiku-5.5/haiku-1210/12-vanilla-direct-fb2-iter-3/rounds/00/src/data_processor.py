"""Data integration, cleansing, feature engineering and RFM segmentation."""

from datetime import datetime

import numpy as np
import pandas as pd


class DataProcessor:
    """Runs the full analytics pipeline on the loaded simulated tables."""

    DEFAULT_BRAND = "Unknown Brand"
    TARGET_VALUE_TYPE = "High Value"
    TARGET_DOMAIN_TYPES = ("Headquarters Direct", "Regional Focus")

    # Configurable industry thresholds.
    # Recency (days): score 3 if <= first value, score 2 if <= second value, else 1.
    RECENCY_THRESHOLDS = (30, 90)
    # Frequency (avg monthly transactions): score 3 if >= first, 2 if >= second, else 1.
    FREQUENCY_THRESHOLDS = (2.0, 1.0)
    # Monetary (avg monthly amount): score 3 if >= first, 2 if >= second, else 1.
    MONETARY_THRESHOLDS = (1500.0, 600.0)

    # Keys are (R is high, F is high, M is high); a dimension is high only at score 3.
    SEGMENT_NAMES = {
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
    SEGMENT_COLUMNS = RFM_COLUMNS + ["R_score", "F_score", "M_score", "segment"]
    TAG_COLUMNS = ["store_id", "value_tag"]
    DECOMP_COLUMNS = ["store_id", "trend", "seasonal", "residual"]

    def __init__(self):
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None
        self._integrated = None

    # ------------------------------------------------------------------ #
    # Loading and integration
    # ------------------------------------------------------------------ #
    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()
        self._integrated = None

    def data_integration(self):
        """Join, cleanse, filter and deduplicate the loaded tables."""
        if self._integrated is not None:
            return self._integrated.copy()
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise ValueError("No data loaded. Call load_data() first.")

        # --- Store dimension: fill missing brand names and filter ---
        store = self.store_df.copy()
        store["brand_name"] = store["brand_name"].apply(
            lambda v: self.DEFAULT_BRAND
            if (pd.isna(v) or str(v).strip() == "")
            else v
        )
        store["opening_date"] = pd.to_datetime(store["opening_date"], errors="coerce")
        store = store[
            (store["a_value_type"] == self.TARGET_VALUE_TYPE)
            & (store["private_domain_type"].isin(self.TARGET_DOMAIN_TYPES))
        ]

        # --- Sales detail: clean numeric/date fields ---
        sales = self.sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales.dropna(subset=["amount", "trans_date"])

        # --- Join store dimension with sales via store_key ---
        store_part = store.copy()
        if "store_id" in sales.columns:
            store_part = store_part.drop(columns=["store_id"])
        joined = sales.merge(store_part, on="store_key", how="inner")

        # --- Outlier filtering ---
        joined = joined[(joined["amount"] > 0) & (joined["trans_date"] >= joined["opening_date"])]

        # --- Deduplication on biz_id + trans_date + store_id, keep latest ---
        joined = joined.sort_values("trans_date", ascending=False)
        joined = joined.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")

        # --- Join sales with warehouse information via biz_id ---
        warehouse = self.warehouse_df[["biz_id", "git_repo"]].drop_duplicates("biz_id")
        joined = joined.merge(warehouse, on="biz_id", how="inner")

        columns = [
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
        joined = joined[columns].sort_values(["biz_id", "trans_date"]).reset_index(drop=True)
        self._integrated = joined
        return joined.copy()

    # ------------------------------------------------------------------ #
    # Feature engineering
    # ------------------------------------------------------------------ #
    def calculate_rfm_metrics(self, df):
        """Compute recency (days), frequency (avg monthly count), monetary (avg monthly amount)."""
        if df is None or df.empty:
            return pd.DataFrame(columns=self.RFM_COLUMNS)

        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"])
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")
        d = d.dropna(subset=["trans_date", "amount"])
        if d.empty:
            return pd.DataFrame(columns=self.RFM_COLUMNS)

        grouped = d.groupby("store_id").agg(
            first_date=("trans_date", "min"),
            last_date=("trans_date", "max"),
            txn_count=("amount", "size"),
            total_amount=("amount", "sum"),
        ).reset_index()

        span_days = (grouped["last_date"] - grouped["first_date"]).dt.days
        months = (span_days / 30.0).clip(lower=1.0)

        now = pd.Timestamp(datetime.now())
        recency = (now - grouped["last_date"]).dt.days.clip(lower=0)

        result = pd.DataFrame(
            {
                "store_id": grouped["store_id"],
                "recency": recency.astype(float),
                "frequency": grouped["txn_count"].astype(float) / months,
                "monetary": grouped["total_amount"].astype(float) / months,
            }
        )
        return result.reset_index(drop=True)

    def time_series_decomposition(self, df):
        """STL-style decomposition of each store's monthly transaction amount.

        Implements a trend (centered moving average), seasonal (per-position mean of
        detrended values, centered) and residual decomposition using pandas/numpy only.
        Returns the latest trend, seasonal and residual values per store.
        """
        if df is None or df.empty:
            return pd.DataFrame(columns=self.DECOMP_COLUMNS)

        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"])
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")
        d = d.dropna(subset=["trans_date", "amount"])
        d["month"] = d["trans_date"].dt.to_period("M")

        rows = []
        for store_id, group in d.groupby("store_id"):
            monthly = group.groupby("month")["amount"].sum()
            full_range = pd.period_range(monthly.index.min(), monthly.index.max(), freq="M")
            series = monthly.reindex(full_range, fill_value=0.0).astype(float).to_numpy()
            trend, seasonal, residual = self._stl_like(series)
            rows.append(
                {"store_id": store_id, "trend": trend, "seasonal": seasonal, "residual": residual}
            )
        return pd.DataFrame(rows, columns=self.DECOMP_COLUMNS)

    @staticmethod
    def _stl_like(y):
        """Return (trend, seasonal, residual) latest values for a monthly series."""
        n = len(y)
        if n == 0:
            return 0.0, 0.0, 0.0
        if n < 4:
            trend_value = float(np.mean(y))
            return trend_value, 0.0, float(y[-1] - trend_value)

        period = min(12, n // 2)
        trend = (
            pd.Series(y)
            .rolling(window=period, center=True, min_periods=1)
            .mean()
            .to_numpy()
        )
        detrended = y - trend
        positions = np.arange(n) % period
        seasonal_by_pos = np.array(
            [detrended[positions == p].mean() for p in range(period)]
        )
        seasonal_by_pos = seasonal_by_pos - seasonal_by_pos.mean()
        seasonal = seasonal_by_pos[positions]
        residual = y - trend - seasonal

        return float(trend[-1]), float(seasonal[-1]), float(residual[-1])

    def generate_value_tags(self, rfm_df, decomp_df):
        """Generate value_tag per store from RFM metrics and STL trend."""
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=self.TAG_COLUMNS)

        decomp_part = decomp_df[["store_id", "trend"]] if decomp_df is not None and not decomp_df.empty \
            else pd.DataFrame(columns=["store_id", "trend"])
        merged = rfm_df[["store_id", "recency", "monetary"]].merge(
            decomp_part, on="store_id", how="left"
        )
        merged["trend"] = merged["trend"].fillna(0.0).astype(float)
        monetary = merged["monetary"].astype(float)
        ratio = np.where(monetary > 0, merged["trend"] / monetary.where(monetary > 0, 1.0), 0.0)

        growth = (ratio >= 1.05) & (merged["recency"] <= 90)
        stable = ratio >= 0.9
        tags = np.select(
            [growth, stable],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return pd.DataFrame({"store_id": merged["store_id"], "value_tag": tags})

    # ------------------------------------------------------------------ #
    # RFM segmentation
    # ------------------------------------------------------------------ #
    def rfm_segmentation(self, rfm_df):
        """Score R/F/M in tiers 1-3 and assign one of 8 segment types."""
        out = rfm_df.copy() if rfm_df is not None else pd.DataFrame(columns=self.RFM_COLUMNS)
        if out.empty:
            for col in ["R_score", "F_score", "M_score", "segment"]:
                out[col] = pd.Series(dtype=object)
            return out

        r_hi, r_mid = self.RECENCY_THRESHOLDS
        f_hi, f_mid = self.FREQUENCY_THRESHOLDS
        m_hi, m_mid = self.MONETARY_THRESHOLDS

        recency = out["recency"].astype(float).to_numpy()
        frequency = out["frequency"].astype(float).to_numpy()
        monetary = out["monetary"].astype(float).to_numpy()

        out["R_score"] = np.where(recency <= r_hi, 3, np.where(recency <= r_mid, 2, 1)).astype(int)
        out["F_score"] = np.where(frequency >= f_hi, 3, np.where(frequency >= f_mid, 2, 1)).astype(int)
        out["M_score"] = np.where(monetary >= m_hi, 3, np.where(monetary >= m_mid, 2, 1)).astype(int)

        keys = [
            (bool(r == 3), bool(f == 3), bool(m == 3))
            for r, f, m in zip(out["R_score"], out["F_score"], out["M_score"])
        ]
        out["segment"] = [self.SEGMENT_NAMES[k] for k in keys]
        return out.reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # Full pipeline
    # ------------------------------------------------------------------ #
    def process_all(self):
        """Run the whole pipeline; returns one row per transaction."""
        integrated = self.data_integration()
        result_columns = integrated.columns.tolist() + [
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
        if integrated.empty:
            return pd.DataFrame(columns=result_columns)

        base = integrated[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(base)
        decomp = self.time_series_decomposition(base)
        tags = self.generate_value_tags(rfm, decomp)
        segments = self.rfm_segmentation(rfm)

        seg_part = segments[self.SEGMENT_COLUMNS]
        result = integrated.merge(seg_part, on="store_id", how="left")
        result = result.merge(tags, on="store_id", how="left")

        result["trans_date"] = pd.to_datetime(result["trans_date"])
        result["detail_link"] = (
            "repo://"
            + result["git_repo"].astype(str)
            + "/detail?store_id="
            + result["store_id"].astype(str)
            + "&date="
            + result["trans_date"].dt.strftime("%Y-%m-%d")
        )
        return result.reset_index(drop=True)
