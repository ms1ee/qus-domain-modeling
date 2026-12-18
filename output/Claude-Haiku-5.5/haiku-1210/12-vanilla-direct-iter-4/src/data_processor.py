"""Data cleansing, feature engineering, RFM segmentation and pipeline orchestration."""

from datetime import datetime

import numpy as np
import pandas as pd


class DataProcessor:
    """Loads simulated tables and produces the processed high-value store analytics."""

    TARGET_VALUE_TYPE = "High Value"
    VALID_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus"]
    UNKNOWN_BRAND = "Unknown Brand"

    DEFAULT_RFM_THRESHOLDS = {
        "recency_high": 30,       # days; recency <= this -> score 3
        "recency_mid": 90,        # days; recency <= this -> score 2
        "frequency_high": 2.0,    # avg transactions per month; >= this -> score 3
        "frequency_mid": 1.0,     # avg transactions per month; >= this -> score 2
        "monetary_high": 2000.0,  # avg monthly amount; >= this -> score 3
        "monetary_mid": 800.0,    # avg monthly amount; >= this -> score 2
    }

    # key: (R is high, F is high, M is high)
    SEGMENT_MAP = {
        (1, 1, 1): "High-Value Customer",
        (0, 1, 1): "Important Retention Customer",
        (1, 0, 1): "Important Development Customer",
        (0, 0, 1): "Important Recovery Customer",
        (1, 1, 0): "General Value Customer",
        (0, 1, 0): "General Retained Customer",
        (1, 0, 0): "General Development Customer",
        (0, 0, 0): "General New Customer",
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

    REQUIRED_STORE_COLUMNS = [
        "store_key", "store_id", "brand_name", "org_path",
        "private_domain_type", "a_value_type", "opening_date",
    ]
    REQUIRED_SALES_COLUMNS = ["trans_date", "store_key", "amount", "biz_id"]
    REQUIRED_WAREHOUSE_COLUMNS = ["biz_id", "git_repo"]

    def __init__(self, rfm_thresholds=None):
        self._thresholds = dict(self.DEFAULT_RFM_THRESHOLDS)
        if rfm_thresholds:
            self._thresholds.update(rfm_thresholds)
        self._store_df = None
        self._sales_df = None
        self._warehouse_df = None

    # ------------------------------------------------------------------ #
    # Loading
    # ------------------------------------------------------------------ #
    def load_data(self, store_df, sales_df, warehouse_df):
        self._check_columns(store_df, self.REQUIRED_STORE_COLUMNS, "store")
        self._check_columns(sales_df, self.REQUIRED_SALES_COLUMNS, "sales")
        self._check_columns(warehouse_df, self.REQUIRED_WAREHOUSE_COLUMNS, "warehouse")

        stores = store_df.copy()
        stores["opening_date"] = pd.to_datetime(stores["opening_date"], errors="coerce")

        sales = sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")

        self._store_df = stores
        self._sales_df = sales
        self._warehouse_df = warehouse_df.copy()

    @staticmethod
    def _check_columns(df, required, name):
        if df is None:
            raise ValueError(f"{name} table is None")
        missing = [c for c in required if c not in df.columns]
        if missing:
            raise ValueError(f"{name} table is missing columns: {missing}")

    def _check_loaded(self):
        if self._store_df is None or self._sales_df is None or self._warehouse_df is None:
            raise RuntimeError("No data loaded. Call load_data() first.")

    # ------------------------------------------------------------------ #
    # Integration and cleansing
    # ------------------------------------------------------------------ #
    def data_integration(self):
        """Join, cleanse, filter and deduplicate the loaded tables."""
        self._check_loaded()

        # Store dimension: fill missing brand names and filter high-value stores.
        stores = self._store_df.copy()
        brand = stores["brand_name"]
        blank = brand.isna() | brand.astype(str).str.strip().eq("")
        stores.loc[blank, "brand_name"] = self.UNKNOWN_BRAND
        stores = stores[
            (stores["a_value_type"].astype(str).str.strip() == self.TARGET_VALUE_TYPE)
            & (stores["private_domain_type"].isin(self.VALID_DOMAIN_TYPES))
        ]

        # Sales detail: remove NULL amounts.
        sales = self._sales_df.copy()
        sales = sales[sales["amount"].notna() & sales["trans_date"].notna()]

        warehouse = self._warehouse_df.drop_duplicates(subset=["biz_id"])

        # Multi-table join.
        df = sales.merge(stores, on="store_key", how="inner")
        df = df.merge(warehouse, on="biz_id", how="inner")

        # Outlier filtering: non-positive amounts and transactions before opening.
        df = df[(df["amount"] > 0) & (df["trans_date"] >= df["opening_date"])]

        # Deduplication on biz_id + trans_date + store_id, keeping latest record
        # (first row after sorting trans_date descending).
        df = df.sort_values("trans_date", ascending=False, kind="mergesort")
        df = df.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")

        df = df.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort")
        return df.reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # Feature engineering
    # ------------------------------------------------------------------ #
    def calculate_rfm_metrics(self, df):
        columns = ["store_id", "recency", "frequency", "monetary"]
        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["store_id", "trans_date", "amount"])
        if data.empty:
            return pd.DataFrame(columns=columns)

        now = datetime.now()
        grouped = (
            data.groupby("store_id")
            .agg(
                first_date=("trans_date", "min"),
                last_date=("trans_date", "max"),
                txn_count=("amount", "size"),
                total_amount=("amount", "sum"),
            )
            .reset_index()
        )

        span_days = (grouped["last_date"] - grouped["first_date"]).dt.days.to_numpy(float)
        months = np.maximum(span_days / 30.0, 1.0)
        recency = np.maximum((now - grouped["last_date"]).dt.days.to_numpy(), 0)

        result = pd.DataFrame(
            {
                "store_id": grouped["store_id"].values,
                "recency": recency.astype(int),
                "frequency": grouped["txn_count"].to_numpy(float) / months,
                "monetary": grouped["total_amount"].to_numpy(float) / months,
            }
        )
        return result[columns]

    def time_series_decomposition(self, df):
        """STL-style additive decomposition of each store's monthly average amount.

        Implemented with numpy/pandas only: centered moving average trend,
        period-averaged seasonal component and remainder. Returns the latest
        month's trend, seasonal and residual values per store.
        """
        columns = ["store_id", "trend", "seasonal", "residual"]
        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["store_id", "trans_date", "amount"])

        results = []
        for store_id, group in data.groupby("store_id"):
            series = group.set_index("trans_date")["amount"].astype(float).sort_index()
            monthly = series.resample("MS").mean()
            monthly = monthly.interpolate(limit_direction="both")
            if monthly.isna().all():
                continue
            trend, seasonal, residual = self._stl_like(monthly.to_numpy(float))
            results.append((store_id, trend, seasonal, residual))

        return pd.DataFrame(results, columns=columns)

    @staticmethod
    def _stl_like(values):
        y = np.asarray(values, dtype=float)
        n = len(y)
        if n == 0:
            return 0.0, 0.0, 0.0
        if n < 3:
            trend_value = float(y.mean())
            return trend_value, 0.0, float(y[-1] - trend_value)

        if n >= 24:
            period = 12
        elif n >= 6:
            period = max(2, n // 3)
        else:
            period = 0

        if period == 0:
            trend = pd.Series(y).rolling(window=min(3, n), center=True, min_periods=1).mean().to_numpy()
            seasonal = np.zeros(n)
        else:
            trend = pd.Series(y).rolling(window=period, center=True, min_periods=1).mean().to_numpy()
            detrended = y - trend
            idx = np.arange(n) % period
            pattern = np.array([detrended[idx == k].mean() for k in range(period)])
            pattern = pattern - pattern.mean()
            seasonal = pattern[idx]

        residual = y - trend - seasonal
        return float(trend[-1]), float(seasonal[-1]), float(residual[-1])

    def generate_value_tags(self, rfm_df, decomp_df):
        """Label each store with a value_tag from RFM monetary value and STL trend."""
        base = rfm_df[["store_id", "monetary"]].copy()
        trend_df = decomp_df[["store_id", "trend"]] if len(decomp_df) else pd.DataFrame(columns=["store_id", "trend"])
        merged = base.merge(trend_df, on="store_id", how="left")
        merged["trend"] = merged["trend"].fillna(merged["monetary"])

        monetary = merged["monetary"].to_numpy(float)
        trend = merged["trend"].to_numpy(float)
        with np.errstate(divide="ignore", invalid="ignore"):
            ratio = np.where(monetary > 0, trend / monetary, 0.0)

        tags = np.select(
            [monetary <= 0, ratio >= 1.1, ratio >= 0.9],
            ["Potential High Value", "Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        merged["value_tag"] = tags.astype(object)
        return merged[["store_id", "value_tag"]].reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # RFM segmentation
    # ------------------------------------------------------------------ #
    def rfm_segmentation(self, rfm_df):
        t = self._thresholds
        out = rfm_df.copy()
        recency = out["recency"].to_numpy(float)
        frequency = out["frequency"].to_numpy(float)
        monetary = out["monetary"].to_numpy(float)

        out["R_score"] = np.select(
            [recency <= t["recency_high"], recency <= t["recency_mid"]], [3, 2], default=1
        ).astype(int)
        out["F_score"] = np.select(
            [frequency >= t["frequency_high"], frequency >= t["frequency_mid"]], [3, 2], default=1
        ).astype(int)
        out["M_score"] = np.select(
            [monetary >= t["monetary_high"], monetary >= t["monetary_mid"]], [3, 2], default=1
        ).astype(int)

        segments = []
        for r, f, m in zip(out["R_score"], out["F_score"], out["M_score"]):
            key = (int(r == 3), int(f == 3), int(m == 3))
            segments.append(self.SEGMENT_MAP[key])
        out["segment"] = pd.Series(segments, index=out.index, dtype=object)
        return out

    def segment_statistics(self, processed_df):
        """Store count and transaction amount proportions per segment type."""
        columns = ["segment", "store_count", "store_ratio", "amount_total", "amount_ratio"]
        if processed_df is None or processed_df.empty:
            return pd.DataFrame(columns=columns)

        stores = processed_df.drop_duplicates(subset=["store_id"])[["store_id", "segment"]]
        store_counts = stores.groupby("segment").size()
        amount_totals = processed_df.groupby("segment")["amount"].sum()

        stat = pd.DataFrame({"store_count": store_counts, "amount_total": amount_totals}).fillna(0)
        total_stores = stat["store_count"].sum()
        total_amount = stat["amount_total"].sum()
        stat["store_ratio"] = stat["store_count"] / total_stores if total_stores else 0.0
        stat["amount_ratio"] = stat["amount_total"] / total_amount if total_amount else 0.0

        stat = stat.reindex([s for s in self.SEGMENT_ORDER if s in stat.index]).reset_index()
        stat = stat.rename(columns={"index": "segment"})
        return stat[columns]

    # ------------------------------------------------------------------ #
    # Pipeline
    # ------------------------------------------------------------------ #
    def process_all(self):
        """Run the full pipeline; returns one row per transaction."""
        df = self.data_integration()
        metric_input = df[["store_id", "trans_date", "amount"]]

        rfm = self.calculate_rfm_metrics(metric_input)
        decomp = self.time_series_decomposition(metric_input)
        seg = self.rfm_segmentation(rfm)
        tags = self.generate_value_tags(rfm, decomp)

        seg_cols = ["store_id", "recency", "frequency", "monetary",
                    "R_score", "F_score", "M_score", "segment"]
        result = df.merge(seg[seg_cols], on="store_id", how="left")
        result = result.merge(tags, on="store_id", how="left")

        result["trans_date"] = pd.to_datetime(result["trans_date"])
        dates = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = [
            f"repo://{repo}/detail?store_id={sid}&date={d}"
            for repo, sid, d in zip(result["git_repo"], result["store_id"], dates)
        ]
        return result.reset_index(drop=True)
