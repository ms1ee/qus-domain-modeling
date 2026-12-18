"""Data integration, cleansing, feature engineering and RFM segmentation."""

from datetime import datetime

import numpy as np
import pandas as pd


class DataProcessor:
    """End-to-end processing pipeline for high-value store analytics."""

    HIGH_VALUE_TYPE = "High Value"
    VALID_DOMAIN_TYPES = ("Headquarters Direct", "Regional Focus")
    DEFAULT_BRAND = "Unknown Brand"

    # Configurable RFM thresholds. recency: lower is better (days).
    # frequency: average monthly transactions. monetary: average monthly amount.
    DEFAULT_RFM_THRESHOLDS = {
        "recency": {"high": 30, "medium": 90},
        "frequency": {"high": 4, "medium": 2},
        "monetary": {"high": 5000.0, "medium": 1500.0},
    }

    # Key: (R is high, F is high, M is high)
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

    SEASONAL_PERIOD = 12
    GROWTH_RATIO = 1.05
    STABLE_RATIO = 0.90
    DORMANT_DAYS = 180

    PROCESSED_COLUMNS = [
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
        "recency",
        "frequency",
        "monetary",
        "segment",
        "trend",
        "seasonal",
        "residual",
        "value_tag",
        "detail_link",
    ]

    def __init__(self, rfm_thresholds=None):
        self.thresholds = {k: dict(v) for k, v in self.DEFAULT_RFM_THRESHOLDS.items()}
        if rfm_thresholds:
            for key, value in rfm_thresholds.items():
                if key in self.thresholds:
                    self.thresholds[key].update(value)
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None

    # ------------------------------------------------------------------ #
    # Loading and integration
    # ------------------------------------------------------------------ #
    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()

    def _check_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise RuntimeError("No data loaded. Call load_data() first.")

    def _is_missing_text(self, value):
        return pd.isna(value) or str(value).strip() == ""

    def data_integration(self):
        """Join, cleanse, filter and deduplicate the loaded tables."""
        self._check_loaded()

        store = self.store_df.copy()
        sales = self.sales_df.copy()
        warehouse = self.warehouse_df.copy()

        # Missing value handling: store dimension
        store["brand_name"] = store["brand_name"].apply(
            lambda v: self.DEFAULT_BRAND if self._is_missing_text(v) else v
        )
        store["opening_date"] = pd.to_datetime(store["opening_date"])

        # Missing value handling: sales detail (remove NULL amount)
        sales["trans_date"] = pd.to_datetime(sales["trans_date"])
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales.dropna(subset=["amount"])

        # Conditional filtering: high-value stores with selected domain types
        store = store[
            (store["a_value_type"] == self.HIGH_VALUE_TYPE)
            & (store["private_domain_type"].isin(self.VALID_DOMAIN_TYPES))
        ]

        # Multi-table join
        df = store.merge(sales, on="store_key", how="inner")
        df = df.merge(warehouse, on="biz_id", how="inner")

        # Outlier filtering: non-positive amounts and transactions before opening
        df = df[(df["amount"] > 0) & (df["trans_date"] >= df["opening_date"])]

        # Deduplication on composite key, keeping latest transaction (desc sort, first row)
        df = df.sort_values("trans_date", ascending=False, kind="mergesort")
        df = df.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")

        df = df.sort_values(["biz_id", "trans_date"], kind="mergesort").reset_index(drop=True)
        return df

    # ------------------------------------------------------------------ #
    # Feature engineering
    # ------------------------------------------------------------------ #
    def calculate_rfm_metrics(self, df):
        """Return one row per store: store_id, recency, frequency, monetary."""
        columns = ["store_id", "recency", "frequency", "monetary"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["trans_date", "amount"])
        if data.empty:
            return pd.DataFrame(columns=columns)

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

        now_ts = pd.Timestamp(datetime.now())
        span_days = (grouped["last_date"] - grouped["first_date"]).dt.days
        months = np.maximum(span_days / 30.0, 1.0)
        recency = (now_ts - grouped["last_date"]).dt.days

        result = pd.DataFrame(
            {
                "store_id": grouped["store_id"].values,
                "recency": recency.astype(int).values,
                "frequency": (grouped["txn_count"] / months).values,
                "monetary": (grouped["total_amount"] / months).values,
            }
        )
        return result[columns]

    @staticmethod
    def _additive_decompose(values, period):
        """STL-style additive decomposition (moving-average trend, seasonal means, residual)."""
        n = len(values)
        trend = (
            pd.Series(values)
            .rolling(window=period, center=True, min_periods=1)
            .mean()
            .to_numpy(dtype=float)
        )
        detrended = values - trend
        positions = np.arange(n) % period
        pattern = np.array([detrended[positions == k].mean() for k in range(period)])
        pattern = pattern - pattern.mean()
        seasonal = pattern[positions]
        residual = values - trend - seasonal
        return trend, seasonal, residual

    def time_series_decomposition(self, df):
        """Decompose each store's monthly transaction amount.

        Returns one row per store: store_id, trend, seasonal, residual (latest values).
        """
        columns = ["store_id", "trend", "seasonal", "residual"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["trans_date", "amount"])

        rows = []
        for store_id, grp in data.groupby("store_id"):
            monthly = (
                grp.groupby(grp["trans_date"].dt.to_period("M"))["amount"].sum().sort_index()
            )
            full_idx = pd.period_range(monthly.index.min(), monthly.index.max(), freq="M")
            series = monthly.reindex(full_idx, fill_value=0.0).to_numpy(dtype=float)
            n = len(series)
            period = min(self.SEASONAL_PERIOD, max(1, n // 2))
            trend, seasonal, residual = self._additive_decompose(series, period)
            rows.append(
                {
                    "store_id": store_id,
                    "trend": float(trend[-1]),
                    "seasonal": float(seasonal[-1]),
                    "residual": float(residual[-1]),
                }
            )
        if not rows:
            return pd.DataFrame(columns=columns)
        return pd.DataFrame(rows, columns=columns)

    def generate_value_tags(self, rfm_df, decomp_df):
        """Return one row per store: store_id, value_tag."""
        columns = ["store_id", "value_tag"]
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=columns)

        base = rfm_df[["store_id", "recency", "monetary"]].copy()
        if decomp_df is not None and not decomp_df.empty:
            base = base.merge(decomp_df[["store_id", "trend"]], on="store_id", how="left")
        else:
            base["trend"] = 0.0
        base["trend"] = base["trend"].fillna(0.0)

        monetary = base["monetary"].astype(float).values
        trend = base["trend"].astype(float).values
        recency = base["recency"].astype(float).values
        ratio = np.where(monetary > 0, trend / np.where(monetary > 0, monetary, 1.0), 0.0)

        tags = np.select(
            [
                recency > self.DORMANT_DAYS,
                ratio >= self.GROWTH_RATIO,
                ratio >= self.STABLE_RATIO,
            ],
            [
                "Potential High Value",
                "Growth High Value",
                "Stable High Value",
            ],
            default="Potential High Value",
        )
        return pd.DataFrame({"store_id": base["store_id"].values, "value_tag": tags}, columns=columns)

    # ------------------------------------------------------------------ #
    # RFM segmentation
    # ------------------------------------------------------------------ #
    def rfm_segmentation(self, rfm_df):
        """Add R_score, F_score, M_score (1-3) and segment to the RFM table."""
        df = rfm_df.copy()
        if df.empty:
            for col in ["R_score", "F_score", "M_score"]:
                df[col] = pd.Series(dtype=int)
            df["segment"] = pd.Series(dtype=object)
            return df

        t_r = self.thresholds["recency"]
        t_f = self.thresholds["frequency"]
        t_m = self.thresholds["monetary"]

        recency = df["recency"].astype(float).values
        frequency = df["frequency"].astype(float).values
        monetary = df["monetary"].astype(float).values

        r_score = np.select([recency <= t_r["high"], recency <= t_r["medium"]], [3, 2], default=1)
        f_score = np.select([frequency >= t_f["high"], frequency >= t_f["medium"]], [3, 2], default=1)
        m_score = np.select([monetary >= t_m["high"], monetary >= t_m["medium"]], [3, 2], default=1)

        df["R_score"] = r_score.astype(int)
        df["F_score"] = f_score.astype(int)
        df["M_score"] = m_score.astype(int)

        segments = [
            self.SEGMENT_MAP[(bool(r == 3), bool(f == 3), bool(m == 3))]
            for r, f, m in zip(r_score, f_score, m_score)
        ]
        df["segment"] = pd.Series(segments, index=df.index, dtype=object)
        return df

    # ------------------------------------------------------------------ #
    # Full pipeline
    # ------------------------------------------------------------------ #
    def process_all(self):
        """Run the whole pipeline; returns one row per transaction."""
        cleaned = self.data_integration()
        if cleaned.empty:
            return pd.DataFrame(columns=self.PROCESSED_COLUMNS)

        source = cleaned[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(source)
        seg = self.rfm_segmentation(rfm)
        decomp = self.time_series_decomposition(source)
        tags = self.generate_value_tags(rfm, decomp)

        result = cleaned.merge(
            seg[["store_id", "recency", "frequency", "monetary", "segment"]],
            on="store_id",
            how="left",
        )
        result = result.merge(decomp, on="store_id", how="left")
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
