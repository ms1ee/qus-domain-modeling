"""Data integration, cleansing, feature engineering and RFM segmentation."""

from datetime import datetime
from urllib.parse import urlencode

import numpy as np
import pandas as pd

UNKNOWN_BRAND = "Unknown Brand"
TARGET_A_VALUE_TYPE = "High Value"

STORE_REQUIRED = [
    "store_key",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "a_value_type",
    "opening_date",
]
SALES_REQUIRED = ["trans_date", "store_key", "store_id", "amount", "biz_id"]
WAREHOUSE_REQUIRED = ["biz_id", "git_repo"]

PROCESSED_COLUMNS = [
    "trans_date",
    "store_key",
    "store_id",
    "amount",
    "biz_id",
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

# Configurable industry thresholds.
#   recency (days since last transaction): lower is better; <= high -> 3, <= mid -> 2, else 1
#   frequency (transactions per month): higher is better; >= high -> 3, >= mid -> 2, else 1
#   monetary (average monthly amount): higher is better; >= high -> 3, >= mid -> 2, else 1
DEFAULT_RFM_THRESHOLDS = {
    "recency": {"high": 30, "mid": 90},
    "frequency": {"high": 3.0, "mid": 1.5},
    "monetary": {"high": 2000.0, "mid": 500.0},
}

# Key: (R is high, F is high, M is high). Only score 3 counts as high.
SEGMENT_NAMES = {
    (True, True, True): "High-Value Customer",
    (False, True, True): "Important Retention Customer",
    (True, False, True): "Important Development Customer",
    (False, False, True): "Important Recovery Customer",
    (True, True, False): "General Value Customer",
    (False, True, False): "General Retained Customer",
    (True, False, False): "General New Customer",
    (False, False, False): "General Development Customer",
}

DETAIL_LINK_BASE = "https://retail-sim.example.com/details"


class DataProcessor:
    """Runs the cleansing, integration, feature engineering and segmentation pipeline."""

    def __init__(self, rfm_thresholds=None):
        self.rfm_thresholds = {k: dict(v) for k, v in DEFAULT_RFM_THRESHOLDS.items()}
        if rfm_thresholds:
            for key, values in rfm_thresholds.items():
                self.rfm_thresholds.setdefault(key, {}).update(values)
        self._store_df = None
        self._sales_df = None
        self._warehouse_df = None
        self._integrated_df = None

    # ------------------------------------------------------------ loading
    def load_data(self, store_df, sales_df, warehouse_df):
        """Load the three source tables."""
        self._check_columns(store_df, STORE_REQUIRED, "store")
        self._check_columns(sales_df, SALES_REQUIRED, "sales")
        self._check_columns(warehouse_df, WAREHOUSE_REQUIRED, "warehouse")
        self._store_df = store_df.copy()
        self._sales_df = sales_df.copy()
        self._warehouse_df = warehouse_df.copy()

    @staticmethod
    def _check_columns(df, required, name):
        missing = [c for c in required if c not in df.columns]
        if missing:
            raise ValueError(f"{name} table is missing columns: {missing}")

    def _ensure_loaded(self):
        if self._store_df is None or self._sales_df is None or self._warehouse_df is None:
            raise RuntimeError("No data loaded. Call load_data() first.")

    # ------------------------------------------------------- integration
    def data_integration(self):
        """Clean, join and filter the loaded tables (High Value stores only)."""
        self._ensure_loaded()

        # Store dimension: fill missing brand names, keep High Value stores.
        stores = self._store_df.copy()
        brand = stores["brand_name"].astype("object")
        brand = brand.where(brand.notna() & (brand.astype(str).str.strip() != ""), UNKNOWN_BRAND)
        stores["brand_name"] = brand
        stores["opening_date"] = pd.to_datetime(stores["opening_date"], errors="coerce")
        stores = stores[stores["a_value_type"] == TARGET_A_VALUE_TYPE]
        stores = stores.drop_duplicates(subset=["store_key"], keep="first")

        # Sales detail: type conversion and NULL amount removal.
        sales = self._sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales.dropna(subset=["amount", "trans_date"])

        # Join the store dimension via store_key. The sales transaction keeps its own store_id.
        stores_join = stores.drop(columns=["store_id"])
        sales = sales.merge(stores_join, on="store_key", how="inner")

        # Outlier filtering: non-positive amounts and transactions before opening.
        sales = sales[sales["amount"] > 0]
        sales = sales[sales["trans_date"] >= sales["opening_date"]]

        # Deduplication on composite key, keep first row after sorting by trans_date desc.
        sales = sales.sort_values("trans_date", ascending=False, kind="mergesort")
        sales = sales.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")

        # Join warehouse information via biz_id.
        warehouse = self._warehouse_df[WAREHOUSE_REQUIRED].drop_duplicates(subset=["biz_id"])
        sales = sales.merge(warehouse, on="biz_id", how="left")

        columns = [
            "trans_date",
            "store_key",
            "store_id",
            "amount",
            "biz_id",
            "brand_name",
            "org_path",
            "private_domain_type",
            "a_value_type",
            "opening_date",
            "git_repo",
        ]
        result = sales[columns].sort_values(
            ["trans_date", "store_id"], kind="mergesort"
        ).reset_index(drop=True)
        self._integrated_df = result
        return result.copy()

    # ----------------------------------------------------------- RFM
    def calculate_rfm_metrics(self, df):
        """One row per store: store_id, recency, frequency, monetary."""
        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        today = pd.Timestamp(datetime.now().date())

        rows = []
        for store_id, group in data.groupby("store_id"):
            first = group["trans_date"].min()
            last = group["trans_date"].max()
            months = max((last - first).days / 30.0, 1.0)
            recency = max(int((today - last.normalize()).days), 0)
            frequency = len(group) / months
            monetary = float(group["amount"].sum()) / months
            rows.append(
                {
                    "store_id": store_id,
                    "recency": recency,
                    "frequency": float(frequency),
                    "monetary": float(monetary),
                }
            )
        return pd.DataFrame(rows, columns=["store_id", "recency", "frequency", "monetary"])

    # ------------------------------------------------ time series decomposition
    def time_series_decomposition(self, df):
        """One row per store: store_id, trend, seasonal, residual (latest values)."""
        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")

        rows = []
        for store_id, group in data.groupby("store_id"):
            monthly = (
                group.set_index("trans_date")["amount"].resample("MS").sum().sort_index()
            )
            y = monthly.to_numpy(dtype=float)
            trend, seasonal, residual = self._stl_like_decompose(y)
            rows.append(
                {
                    "store_id": store_id,
                    "trend": float(trend[-1]),
                    "seasonal": float(seasonal[-1]),
                    "residual": float(residual[-1]),
                }
            )
        return pd.DataFrame(rows, columns=["store_id", "trend", "seasonal", "residual"])

    @staticmethod
    def _stl_like_decompose(y):
        """Additive STL-style decomposition using a centered moving-average trend
        and a periodic seasonal pattern (standard library and numpy only)."""
        n = len(y)
        if n == 0:
            empty = np.array([], dtype=float)
            return empty, empty, empty
        if n < 4:
            trend = np.full(n, float(np.mean(y)))
            seasonal = np.zeros(n)
            return trend, seasonal, y - trend - seasonal

        period = min(12, max(2, n // 2))
        trend = (
            pd.Series(y)
            .rolling(window=period, center=True, min_periods=1)
            .mean()
            .to_numpy(dtype=float)
        )
        detrended = y - trend
        positions = np.arange(n) % period
        pattern = np.zeros(period)
        for k in range(period):
            mask = positions == k
            if np.any(mask):
                pattern[k] = float(np.mean(detrended[mask]))
        pattern -= pattern.mean()
        seasonal = pattern[positions]
        residual = y - trend - seasonal
        return trend, seasonal, residual

    # ------------------------------------------------------ value tags
    def generate_value_tags(self, rfm_df, decomp_df):
        """One row per store: store_id, value_tag, avg_monthly_amount."""
        merged = rfm_df[["store_id", "monetary"]].merge(
            decomp_df[["store_id", "trend"]], on="store_id", how="left"
        )
        rows = []
        for _, row in merged.iterrows():
            monetary = float(row["monetary"])
            trend = row["trend"]
            if pd.isna(trend):
                tag = "Stable High Value"
            elif monetary <= 0:
                tag = "Potential High Value"
            else:
                ratio = float(trend) / monetary
                if ratio >= 1.05:
                    tag = "Growth High Value"
                elif ratio < 0.95:
                    tag = "Potential High Value"
                else:
                    tag = "Stable High Value"
            rows.append(
                {"store_id": row["store_id"], "value_tag": tag, "avg_monthly_amount": monetary}
            )
        return pd.DataFrame(rows, columns=["store_id", "value_tag", "avg_monthly_amount"])

    # ------------------------------------------------------- segmentation
    def rfm_segmentation(self, rfm_df):
        """Adds R_score, F_score, M_score (1-3) and segment columns."""
        out = rfm_df.copy()
        th = self.rfm_thresholds
        recency = pd.to_numeric(out["recency"], errors="coerce").to_numpy(dtype=float)
        frequency = pd.to_numeric(out["frequency"], errors="coerce").to_numpy(dtype=float)
        monetary = pd.to_numeric(out["monetary"], errors="coerce").to_numpy(dtype=float)

        r_score = np.select(
            [recency <= th["recency"]["high"], recency <= th["recency"]["mid"]],
            [3, 2],
            default=1,
        ).astype(int)
        f_score = np.select(
            [frequency >= th["frequency"]["high"], frequency >= th["frequency"]["mid"]],
            [3, 2],
            default=1,
        ).astype(int)
        m_score = np.select(
            [monetary >= th["monetary"]["high"], monetary >= th["monetary"]["mid"]],
            [3, 2],
            default=1,
        ).astype(int)

        out["R_score"] = r_score
        out["F_score"] = f_score
        out["M_score"] = m_score
        out["segment"] = [
            SEGMENT_NAMES[(bool(r == 3), bool(f == 3), bool(m == 3))]
            for r, f, m in zip(r_score, f_score, m_score)
        ]
        return out

    # ------------------------------------------------------- full pipeline
    @staticmethod
    def build_detail_link(store_key, store_id, biz_id, trans_date):
        """Detail page URL with the store, business group and date filled in as query parameters."""
        params = urlencode(
            {
                "store_key": store_key,
                "store_id": store_id,
                "biz_id": biz_id,
                "trans_date": pd.Timestamp(trans_date).strftime("%Y-%m-%d"),
            }
        )
        return f"{DETAIL_LINK_BASE}?{params}"

    def process_all(self):
        """Run the whole pipeline; one row per transaction."""
        integrated = self.data_integration()
        if integrated.empty:
            return pd.DataFrame(columns=PROCESSED_COLUMNS)

        base = integrated[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(base)
        decomp = self.time_series_decomposition(base)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        result = integrated.merge(
            seg[["store_id", "recency", "frequency", "monetary", "segment"]],
            on="store_id",
            how="left",
        )
        result = result.merge(tags[["store_id", "value_tag"]], on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        result["detail_link"] = [
            self.build_detail_link(sk, sid, biz, dt)
            for sk, sid, biz, dt in zip(
                result["store_key"],
                result["store_id"],
                result["biz_id"],
                result["trans_date"],
            )
        ]
        return result[PROCESSED_COLUMNS].reset_index(drop=True)
