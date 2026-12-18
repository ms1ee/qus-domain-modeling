"""Data cleansing, feature engineering and RFM segmentation for high-value stores."""

from datetime import datetime
from urllib.parse import urlencode

import numpy as np
import pandas as pd


DEFAULT_BRAND = "Unknown Brand"
TARGET_VALUE_TYPE = "High Value"

# Industry-style default thresholds (all configurable through DataProcessor).
#   recency:   days since last transaction, smaller is better -> score 3 if <= high
#   frequency: average monthly transactions, larger is better -> score 3 if >= high
#   monetary:  average monthly transaction amount, larger is better -> score 3 if >= high
DEFAULT_RFM_THRESHOLDS = {
    "recency": {"high": 90, "mid": 365},
    "frequency": {"high": 2.0, "mid": 1.0},
    "monetary": {"high": 5000.0, "mid": 1000.0},
}

# Key: (R is high, F is high, M is high)
SEGMENT_BY_FLAGS = {
    (True, True, True): "High-Value Customer",
    (False, True, True): "Important Retention Customer",
    (True, False, True): "Important Development Customer",
    (False, False, True): "Important Recovery Customer",
    (True, True, False): "General Value Customer",
    (False, True, False): "General Retained Customer",
    (True, False, False): "General Development Customer",
    (False, False, False): "General New Customer",
}
SEGMENT_NAMES = [
    "High-Value Customer",
    "Important Retention Customer",
    "Important Development Customer",
    "Important Recovery Customer",
    "General Value Customer",
    "General Retained Customer",
    "General Development Customer",
    "General New Customer",
]

RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
DECOMP_COLUMNS = ["store_id", "trend", "seasonal", "residual"]
TAG_COLUMNS = ["store_id", "value_tag"]
SEGMENT_COLUMNS = ["R_score", "F_score", "M_score", "segment"]
OUTPUT_EXTRA_COLUMNS = ["recency", "frequency", "monetary"] + SEGMENT_COLUMNS + ["value_tag", "detail_link"]
DETAIL_LINK_BASE = "http://localhost/simulated/sales-detail"
_JOIN_KEY = "_join_key"


class DataProcessor:
    """Loads simulated tables, cleanses them and computes RFM, STL and segment features."""

    def __init__(self, rfm_thresholds=None, stl_period=12):
        self.rfm_thresholds = self._merge_thresholds(rfm_thresholds)
        self.stl_period = int(stl_period)
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None

    @staticmethod
    def _merge_thresholds(custom):
        merged = {k: dict(v) for k, v in DEFAULT_RFM_THRESHOLDS.items()}
        if custom:
            for key, value in custom.items():
                if key in merged and isinstance(value, dict):
                    merged[key].update(value)
        return merged

    # ------------------------------------------------------------------ #
    # Loading
    # ------------------------------------------------------------------ #
    def load_data(self, store_df, sales_df, warehouse_df):
        if store_df is None or sales_df is None or warehouse_df is None:
            raise ValueError("store_df, sales_df and warehouse_df must all be provided")
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()

    def _require_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise RuntimeError("No data loaded. Call load_data() first.")

    # ------------------------------------------------------------------ #
    # Key normalization
    # ------------------------------------------------------------------ #
    @staticmethod
    def _normalize_key(series):
        """Canonical string form of a join key (handles int/float/str mismatches)."""
        text = series.astype(str).str.strip()
        return text.str.replace(r"\.0+$", "", regex=True)

    # ------------------------------------------------------------------ #
    # Join (multi-table) stage
    # ------------------------------------------------------------------ #
    def _clean_store_table(self):
        """Store dimension: fill missing brand, keep only High Value stores."""
        stores = self.store_df.copy()
        if "brand_name" in stores.columns:
            stores["brand_name"] = stores["brand_name"].apply(
                lambda v: DEFAULT_BRAND if pd.isna(v) or str(v).strip() == "" else v
            )
        stores = stores[stores["a_value_type"] == TARGET_VALUE_TYPE].copy()
        stores["opening_date"] = pd.to_datetime(stores["opening_date"], errors="coerce")
        stores[_JOIN_KEY] = self._normalize_key(stores["store_key"])
        return stores

    def _prepare_sales_table(self):
        """Sales detail: type conversion and join key normalization only (no row removal)."""
        sales = self.sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        # store_id is taken from the store dimension table
        if "store_id" in sales.columns:
            sales = sales.drop(columns=["store_id"])
        sales[_JOIN_KEY] = self._normalize_key(sales["store_key"])
        sales["biz_id"] = sales["biz_id"].astype(str).str.strip()
        return sales

    def data_integration(self):
        """Join the loaded tables and keep High Value stores.

        Links the store dimension and the sales detail via store_key, then links
        the sales detail with the warehouse information via biz_id. Returns the
        joined rows with all columns of the three tables.
        """
        self._require_loaded()
        stores = self._clean_store_table()
        sales = self._prepare_sales_table()

        warehouses = self.warehouse_df.copy()
        warehouses["biz_id"] = warehouses["biz_id"].astype(str).str.strip()
        warehouses = warehouses.drop_duplicates(subset=["biz_id"])

        # store_key join (sales side keeps the store_key column)
        joined = sales.merge(stores.drop(columns=["store_key"]), on=_JOIN_KEY, how="inner")
        joined = joined.drop(columns=[_JOIN_KEY])

        # biz_id join with warehouse information
        joined = joined.merge(warehouses, on="biz_id", how="inner")
        joined = joined.sort_values(["biz_id", "trans_date"], kind="mergesort").reset_index(drop=True)
        return joined

    # ------------------------------------------------------------------ #
    # Cleansing and deduplication stage
    # ------------------------------------------------------------------ #
    def cleanse_transactions(self, df):
        """Remove NULL/non-positive amounts and pre-opening transactions; deduplicate."""
        if df is None or df.empty:
            return df.copy() if df is not None else pd.DataFrame()
        out = df.copy()
        out["trans_date"] = pd.to_datetime(out["trans_date"], errors="coerce")
        out["amount"] = pd.to_numeric(out["amount"], errors="coerce")
        out["opening_date"] = pd.to_datetime(out["opening_date"], errors="coerce")

        # Missing values: NULL amounts (and unparsable dates)
        out = out.dropna(subset=["trans_date", "amount"])
        # Outliers: non-positive amounts
        out = out[out["amount"] > 0]
        # Outliers: transactions earlier than store opening date
        out = out[out["trans_date"] >= out["opening_date"]]

        # Deduplication on biz_id + trans_date + store_id, keep latest (sorted desc, first)
        out = out.sort_values("trans_date", ascending=False, kind="mergesort")
        out = out.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")
        out = out.sort_values(["biz_id", "trans_date"], kind="mergesort").reset_index(drop=True)
        return out

    # ------------------------------------------------------------------ #
    # RFM metrics
    # ------------------------------------------------------------------ #
    def calculate_rfm_metrics(self, df):
        """Per-store recency (days), frequency (avg monthly transactions) and monetary (avg monthly amount)."""
        if df is None or df.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")

        grouped = data.groupby("store_id").agg(
            first_date=("trans_date", "min"),
            last_date=("trans_date", "max"),
            tx_count=("amount", "count"),
            total_amount=("amount", "sum"),
        ).reset_index()

        months = ((grouped["last_date"] - grouped["first_date"]).dt.days / 30.0).clip(lower=1.0)
        now = pd.Timestamp(datetime.now())
        recency = (now - grouped["last_date"]).dt.days.astype(int)

        result = pd.DataFrame(
            {
                "store_id": grouped["store_id"],
                "recency": recency,
                "frequency": grouped["tx_count"] / months,
                "monetary": grouped["total_amount"] / months,
            }
        )
        return result.reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # STL-style time series decomposition
    # ------------------------------------------------------------------ #
    def time_series_decomposition(self, df):
        """Decompose each store's monthly transaction amount into trend, seasonal and residual.

        The latest component values of each store are returned.
        """
        if df is None or df.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data["month"] = data["trans_date"].dt.to_period("M")

        rows = []
        for store_id, group in data.groupby("store_id"):
            monthly = group.groupby("month")["amount"].sum().sort_index()
            full_index = pd.period_range(monthly.index.min(), monthly.index.max(), freq="M")
            series = monthly.reindex(full_index, fill_value=0.0).to_numpy(dtype=float)
            trend, seasonal, residual = self._stl_decompose(series)
            rows.append(
                {
                    "store_id": store_id,
                    "trend": float(trend[-1]),
                    "seasonal": float(seasonal[-1]),
                    "residual": float(residual[-1]),
                }
            )
        return pd.DataFrame(rows, columns=DECOMP_COLUMNS)

    def _stl_decompose(self, y):
        """Simplified STL: iterative centred moving-average trend and periodic seasonal means.

        Only pandas and numpy are used. Seasonality is extracted only when at least two
        full periods are available; otherwise the seasonal component is zero.
        """
        y = np.asarray(y, dtype=float)
        n = len(y)
        if n < 2:
            return y.copy(), np.zeros(n), np.zeros(n)

        period = max(self.stl_period, 1)
        has_season = period > 1 and n >= 2 * period
        window = period if has_season else max(2, min(3, n))
        idx = np.arange(n) % period
        seasonal = np.zeros(n)
        trend = y.copy()

        for _ in range(2):
            deseasonalized = y - seasonal
            trend = (
                pd.Series(deseasonalized)
                .rolling(window, center=True, min_periods=1)
                .mean()
                .to_numpy()
            )
            if has_season:
                detrended = y - trend
                pattern = np.array([detrended[idx == k].mean() for k in range(period)])
                pattern = pattern - pattern.mean()
                seasonal = pattern[idx]

        residual = y - trend - seasonal
        return trend, seasonal, residual

    # ------------------------------------------------------------------ #
    # Value tags
    # ------------------------------------------------------------------ #
    def generate_value_tags(self, rfm_df, decomp_df):
        """Combine RFM monetary level and STL trend level into value_tag per store."""
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=TAG_COLUMNS)

        base = rfm_df[["store_id", "monetary"]].copy()
        if decomp_df is not None and not decomp_df.empty:
            base = base.merge(decomp_df[["store_id", "trend"]], on="store_id", how="left")
        else:
            base["trend"] = np.nan
        base["trend"] = base["trend"].fillna(base["monetary"])

        safe_monetary = base["monetary"].where(base["monetary"] > 0)
        ratio = (base["trend"] / safe_monetary).fillna(1.0).to_numpy()

        tags = np.select(
            [ratio >= 1.05, ratio >= 0.95],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return pd.DataFrame({"store_id": base["store_id"].to_numpy(), "value_tag": tags})

    # ------------------------------------------------------------------ #
    # RFM segmentation
    # ------------------------------------------------------------------ #
    def rfm_segmentation(self, rfm_df):
        """Score R, F, M into tiers 1-3 (3 = best) and assign one of 8 segments."""
        out = rfm_df.copy()
        th = self.rfm_thresholds

        rec = out["recency"].to_numpy(dtype=float)
        freq = out["frequency"].to_numpy(dtype=float)
        mon = out["monetary"].to_numpy(dtype=float)

        r_score = np.where(rec <= th["recency"]["high"], 3,
                           np.where(rec <= th["recency"]["mid"], 2, 1)).astype(int)
        f_score = np.where(freq >= th["frequency"]["high"], 3,
                           np.where(freq >= th["frequency"]["mid"], 2, 1)).astype(int)
        m_score = np.where(mon >= th["monetary"]["high"], 3,
                           np.where(mon >= th["monetary"]["mid"], 2, 1)).astype(int)

        out["R_score"] = r_score
        out["F_score"] = f_score
        out["M_score"] = m_score
        out["segment"] = [
            SEGMENT_BY_FLAGS[(bool(r == 3), bool(f == 3), bool(m == 3))]
            for r, f, m in zip(r_score, f_score, m_score)
        ]
        return out

    # ------------------------------------------------------------------ #
    # Detail links
    # ------------------------------------------------------------------ #
    @staticmethod
    def _build_detail_link(store_id, biz_id, trans_date):
        query = urlencode(
            {
                "store_id": store_id,
                "biz_id": biz_id,
                "trans_date": trans_date,
            }
        )
        return f"{DETAIL_LINK_BASE}?{query}"

    # ------------------------------------------------------------------ #
    # Whole pipeline
    # ------------------------------------------------------------------ #
    def process_all(self):
        """Run the complete pipeline; returns one row per transaction."""
        self._require_loaded()
        joined = self.data_integration()
        df = self.cleanse_transactions(joined)
        base_columns = list(df.columns)
        output_columns = base_columns + [c for c in OUTPUT_EXTRA_COLUMNS if c not in base_columns]

        if df.empty:
            return pd.DataFrame(columns=output_columns)

        rfm_input = df[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(rfm_input)
        decomp = self.time_series_decomposition(rfm_input)
        tags = self.generate_value_tags(rfm, decomp)
        segmented = self.rfm_segmentation(rfm)

        seg_cols = segmented[["store_id", "recency", "frequency", "monetary"] + SEGMENT_COLUMNS]
        result = df.merge(seg_cols, on="store_id", how="left")
        result = result.merge(tags, on="store_id", how="left")

        dates = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = [
            self._build_detail_link(s, b, d)
            for s, b, d in zip(result["store_id"], result["biz_id"], dates)
        ]
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        result = result.sort_values(["biz_id", "trans_date"], kind="mergesort").reset_index(drop=True)
        return result
