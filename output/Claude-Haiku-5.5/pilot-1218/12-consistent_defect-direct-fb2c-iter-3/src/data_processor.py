"""Data integration, cleansing, feature engineering, RFM segmentation and value tagging."""

import copy
from datetime import datetime

import numpy as np
import pandas as pd

HIGH_VALUE_TYPES = ("High Value", "High")
KEPT_DOMAIN_TYPES = ("Headquarters Direct", "Regional Focus")
DEFAULT_BRAND = "Unknown Brand"

# Configurable industry-style thresholds.
# recency_weeks: lower is better (score 3 when <= high).
# frequency: average monthly transactions (higher is better).
# monetary: average monthly transaction amount (higher is better).
DEFAULT_THRESHOLDS = {
    "recency_weeks": {"high": 4.0, "medium": 12.0},
    "frequency": {"high": 1.0, "medium": 0.5},
    "monetary": {"high": 1500.0, "medium": 500.0},
}

GROWTH_RATIO = 1.05
DECLINE_RATIO = 0.95

# (R is high, F is high, M is high) -> segment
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

PROCESSED_COLUMNS = [
    "biz_id",
    "trans_date",
    "store_key",
    "amount",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "a_value_type",
    "opening_date",
    "git_repo",
    "recency",
    "frequency",
    "monetary",
    "segment",
    "value_tag",
    "detail_link",
]


class DataProcessor:
    """Runs the full analytics pipeline on loaded store, sales and warehouse tables."""

    def __init__(self, thresholds=None):
        self.thresholds = copy.deepcopy(DEFAULT_THRESHOLDS)
        if thresholds:
            for key, value in thresholds.items():
                if key in self.thresholds and isinstance(value, dict):
                    self.thresholds[key].update(value)
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None

    # ------------------------------------------------------------------
    # Loading and integration
    # ------------------------------------------------------------------
    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy() if store_df is not None else pd.DataFrame()
        self.sales_df = sales_df.copy() if sales_df is not None else pd.DataFrame()
        self.warehouse_df = warehouse_df.copy() if warehouse_df is not None else pd.DataFrame()

    def _require_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise ValueError("No data loaded. Call load_data() first.")

    def data_integration(self):
        """Join, filter and cleanse the loaded tables.

        Returns the joined rows (all columns from the three tables) that
        belong to high-value stores with permitted private domain types,
        with missing values handled, outliers removed and duplicates removed.
        """
        self._require_loaded()

        # Store dimension: fill missing brand names and filter high-value stores
        stores = self.store_df.copy()
        if "brand_name" not in stores.columns:
            stores["brand_name"] = DEFAULT_BRAND
        brand_ok = stores["brand_name"].notna() & (stores["brand_name"].astype(str).str.strip() != "")
        stores["brand_name"] = stores["brand_name"].where(brand_ok, DEFAULT_BRAND)
        stores["opening_date"] = pd.to_datetime(stores["opening_date"], errors="coerce")
        stores = stores[stores["a_value_type"].isin(HIGH_VALUE_TYPES)]
        stores = stores[stores["private_domain_type"].isin(KEPT_DOMAIN_TYPES)]

        # Sales detail: type normalization and NULL amount removal
        sales = self.sales_df.copy()
        if "store_id" in sales.columns:
            sales = sales.drop(columns=["store_id"])
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales.dropna(subset=["amount", "trans_date"])

        # Warehouse information: one row per business group
        warehouse = self.warehouse_df[["biz_id", "git_repo"]].drop_duplicates(subset=["biz_id"])

        # Multi-table joins
        joined = sales.merge(stores, on="store_key", how="inner")
        joined = joined.merge(warehouse, on="biz_id", how="inner")

        # Outlier filtering: non-positive amounts and transactions before opening
        joined = joined[(joined["amount"] > 0) & (joined["trans_date"] >= joined["opening_date"])]

        # Deduplication on biz_id + trans_date + store_id, keeping latest by trans_date desc
        joined = joined.sort_values("trans_date", ascending=False, kind="mergesort")
        joined = joined.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")

        joined = joined.sort_values(["biz_id", "trans_date"], kind="mergesort")
        return joined.reset_index(drop=True)

    # ------------------------------------------------------------------
    # Feature engineering
    # ------------------------------------------------------------------
    @staticmethod
    def _prepare_sales(df):
        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        return data.dropna(subset=["trans_date", "amount"])

    def calculate_rfm_metrics(self, df):
        """Per-store recency (days), frequency (avg monthly transactions) and monetary (avg monthly amount)."""
        data = self._prepare_sales(df)
        now = datetime.now()
        rows = []
        for store_id, group in data.groupby("store_id"):
            last_date = group["trans_date"].max()
            first_date = group["trans_date"].min()
            recency = max((now - last_date).days, 0)
            months = max((last_date - first_date).days / 30.0, 1.0)
            frequency = len(group) / months
            monetary = group["amount"].sum() / months
            rows.append(
                {
                    "store_id": store_id,
                    "recency": int(recency),
                    "frequency": float(frequency),
                    "monetary": float(monetary),
                }
            )
        return pd.DataFrame(rows, columns=["store_id", "recency", "frequency", "monetary"])

    @staticmethod
    def _decompose_values(values, period=12):
        """STL-like additive decomposition (centered moving-average trend,
        periodic seasonal means, remainder). Returns the most recent
        (trend, seasonal, residual) values."""
        y = np.asarray(values, dtype=float)
        n = len(y)
        if n == 0:
            return 0.0, 0.0, 0.0
        if n < 4:
            mean_level = float(np.mean(y))
            return mean_level, 0.0, float(y[-1] - mean_level)

        p = max(2, min(period, n // 2))
        window = p if p % 2 == 1 else p + 1
        trend = pd.Series(y).rolling(window, center=True, min_periods=1).mean().to_numpy()
        detrended = y - trend
        idx = np.arange(n) % p
        seasonal_means = np.array([detrended[idx == k].mean() for k in range(p)])
        seasonal_means = seasonal_means - seasonal_means.mean()
        seasonal = seasonal_means[idx]
        residual = y - trend - seasonal
        return float(trend[-1]), float(seasonal[-1]), float(residual[-1])

    def time_series_decomposition(self, df):
        """Decompose each store's monthly average transaction amount."""
        data = self._prepare_sales(df)
        rows = []
        for store_id, group in data.groupby("store_id"):
            monthly = (
                group.sort_values("trans_date")
                .set_index("trans_date")["amount"]
                .resample("MS")
                .mean()
                .interpolate(limit_direction="both")
            )
            trend, seasonal, residual = self._decompose_values(monthly.to_numpy())
            rows.append(
                {
                    "store_id": store_id,
                    "trend": trend,
                    "seasonal": seasonal,
                    "residual": residual,
                }
            )
        return pd.DataFrame(rows, columns=["store_id", "trend", "seasonal", "residual"])

    def generate_value_tags(self, rfm_df, decomp_df):
        """Label each store with Growth / Stable / Potential High Value."""
        base = rfm_df[["store_id", "monetary", "frequency"]].copy()
        dec = decomp_df[["store_id", "trend"]].copy() if not decomp_df.empty else pd.DataFrame(
            {"store_id": pd.Series(dtype=object), "trend": pd.Series(dtype=float)}
        )
        merged = base.merge(dec, on="store_id", how="left")
        monetary = merged["monetary"].astype(float).to_numpy()
        trend = merged["trend"].fillna(merged["monetary"]).astype(float).to_numpy()
        frequency = merged["frequency"].astype(float).to_numpy()

        safe_monetary = np.where(monetary > 0, monetary, 1.0)
        ratio = np.where(monetary > 0, trend / safe_monetary, 1.0)

        freq_high = self.thresholds["frequency"]["high"]
        growth = ratio >= GROWTH_RATIO
        potential = (ratio < DECLINE_RATIO) | (frequency < freq_high)
        tags = np.select(
            [growth, potential],
            ["Growth High Value", "Potential High Value"],
            default="Stable High Value",
        )
        return pd.DataFrame({"store_id": merged["store_id"].values, "value_tag": tags})

    # ------------------------------------------------------------------
    # RFM segmentation
    # ------------------------------------------------------------------
    @staticmethod
    def _score(values, cfg, lower_is_better=False):
        high = cfg["high"]
        medium = cfg["medium"]
        values = np.asarray(values, dtype=float)
        if lower_is_better:
            return np.where(values <= high, 3, np.where(values <= medium, 2, 1))
        return np.where(values >= high, 3, np.where(values >= medium, 2, 1))

    def rfm_segmentation(self, rfm_df):
        """Add R_score, F_score, M_score (1-3) and segment label."""
        df = rfm_df.copy()
        recency_weeks = df["recency"].astype(float).to_numpy() / 7.0
        r_score = self._score(recency_weeks, self.thresholds["recency_weeks"], lower_is_better=True)
        f_score = self._score(df["frequency"].astype(float), self.thresholds["frequency"])
        m_score = self._score(df["monetary"].astype(float), self.thresholds["monetary"])

        df["R_score"] = r_score.astype(int)
        df["F_score"] = f_score.astype(int)
        df["M_score"] = m_score.astype(int)
        segments = [
            SEGMENT_MAP[(int(r) == 3, int(f) == 3, int(m) == 3)]
            for r, f, m in zip(df["R_score"], df["F_score"], df["M_score"])
        ]
        df["segment"] = pd.Series(segments, index=df.index, dtype=object)
        return df

    # ------------------------------------------------------------------
    # Whole pipeline
    # ------------------------------------------------------------------
    def process_all(self):
        """Run the whole pipeline; return one row per transaction."""
        joined = self.data_integration()
        if joined.empty:
            return pd.DataFrame(columns=PROCESSED_COLUMNS)

        sales_part = joined[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(sales_part)
        decomp = self.time_series_decomposition(sales_part)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)[["store_id", "recency", "frequency", "monetary", "segment"]]
        store_info = seg.merge(tags, on="store_id", how="left")

        result = joined.merge(store_info, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        date_text = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = [
            f"repo://{repo}/detail?store_id={sid}&date={dt}"
            for repo, sid, dt in zip(result["git_repo"], result["store_id"], date_text)
        ]
        result = result.sort_values(["biz_id", "trans_date"], kind="mergesort").reset_index(drop=True)
        return result
