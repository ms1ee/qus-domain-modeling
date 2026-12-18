"""Data integration, cleansing, feature engineering and RFM segmentation.

Notes on the time-series step: the STL decomposition is implemented with
numpy/pandas only (the allowed dependencies). It follows the STL structure:
a centred moving-average (LOESS-style) trend, a seasonal component estimated
as the mean of the detrended values per calendar month (period 12), and the
residual as what remains.
"""

from datetime import datetime

import numpy as np
import pandas as pd

HIGH_VALUE_TYPE = "High Value"
DEFAULT_BRAND = "Unknown Brand"
DETAIL_URL_PREFIX = "https://retail-ops.example.com/detail?"
SEASONAL_PERIOD = 12

DEFAULT_THRESHOLDS = {
    # score 3 if recency <= first value, 2 if <= second value, else 1
    "recency_days": (30, 90),
    # score 3 if frequency >= first value, 2 if >= second value, else 1
    "frequency": (4.0, 2.0),
    # quantiles used for monetary scoring when "monetary_values" is None
    "monetary_quantiles": (0.67, 0.33),
    # optional absolute (high, mid) thresholds for monetary scoring
    "monetary_values": None,
}

# key: (R is high, F is high, M is high)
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
    "store_key", "store_id", "brand_name", "org_path", "private_domain_type",
    "a_value_type", "opening_date", "trans_date", "amount", "biz_id", "git_repo",
    "recency", "frequency", "monetary", "segment", "value_tag", "detail_link",
]


class DataProcessor:
    def __init__(self, thresholds=None):
        self.thresholds = {**DEFAULT_THRESHOLDS, **(thresholds or {})}
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None
        self.processed_df = None

    # ------------------------------------------------------------------ #
    # Loading and integration
    # ------------------------------------------------------------------ #
    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()

    @staticmethod
    def _norm_key(series):
        """Normalized join key used only for matching (type/whitespace tolerant)."""
        return series.astype(str).str.strip()

    def _prepare_stores(self):
        stores = self.store_df.copy()
        stores["brand_name"] = (stores["brand_name"]
                                .replace("", np.nan)
                                .fillna(DEFAULT_BRAND))
        stores["opening_date"] = pd.to_datetime(stores["opening_date"])
        stores = stores[stores["a_value_type"] == HIGH_VALUE_TYPE]
        return stores

    def data_integration(self):
        """Join the loaded tables and keep only High Value stores.

        Returns the joined rows with all of their columns (no cleansing).
        """
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise RuntimeError("No data loaded. Call load_data() first.")

        stores = self._prepare_stores()

        sales = self.sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"])
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")

        # link store dimension and sales detail via store_key
        # (matching uses normalized temporary keys; original columns are kept)
        sales["_store_key_norm"] = self._norm_key(sales["store_key"])
        stores_for_join = stores.drop(columns=["store_key"]).copy()
        stores_for_join["_store_key_norm"] = self._norm_key(stores["store_key"])
        merged = sales.merge(stores_for_join, on="_store_key_norm", how="inner")
        merged = merged.drop(columns=["_store_key_norm"])

        # link sales detail with warehouse information via biz_id
        warehouse = self.warehouse_df.drop_duplicates(subset=["biz_id"]).copy()
        warehouse["_biz_norm"] = self._norm_key(warehouse["biz_id"])
        warehouse = warehouse.drop(columns=["biz_id"])
        merged["_biz_norm"] = self._norm_key(merged["biz_id"])
        merged = merged.merge(warehouse, on="_biz_norm", how="left")
        merged = merged.drop(columns=["_biz_norm"])

        return merged.reset_index(drop=True)

    def cleanse_data(self, df):
        """Missing-value handling, outlier filtering and deduplication."""
        if df is None or df.empty:
            return df

        data = df.copy()
        # missing values: drop NULL amounts
        data = data[data["amount"].notna()]
        # outliers: non-positive amounts and transactions before opening date
        data = data[data["amount"] > 0]
        data = data[data["trans_date"] >= data["opening_date"]]
        # deduplication on biz_id + trans_date + store_id, keeping the latest
        data = data.sort_values("trans_date", ascending=False, kind="mergesort")
        data = data.drop_duplicates(subset=["biz_id", "trans_date", "store_id"],
                                    keep="first")
        return data.sort_index().reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # RFM metrics
    # ------------------------------------------------------------------ #
    def calculate_rfm_metrics(self, df):
        columns = ["store_id", "recency", "frequency", "monetary"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")

        agg = data.groupby("store_id").agg(
            first_date=("trans_date", "min"),
            last_date=("trans_date", "max"),
            total_amount=("amount", "sum"),
            tx_count=("amount", "size"),
        ).reset_index()

        now = datetime.now()
        agg["recency"] = (now - agg["last_date"]).dt.days.clip(lower=0)
        months = ((agg["last_date"] - agg["first_date"]).dt.days / 30.0).clip(lower=1.0)
        agg["frequency"] = agg["tx_count"] / months
        agg["monetary"] = agg["total_amount"] / months
        return agg[columns].reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # STL-style time series decomposition
    # ------------------------------------------------------------------ #
    @staticmethod
    def _stl_decompose(y, period=SEASONAL_PERIOD):
        y = np.asarray(y, dtype=float)
        n = len(y)
        if n == 0:
            return np.zeros(0), np.zeros(0), np.zeros(0)

        window = period if n >= period else max(1, n)
        trend = (pd.Series(y)
                 .rolling(window=window, center=True, min_periods=1)
                 .mean()
                 .to_numpy())

        seasonal = np.zeros(n)
        if n >= 2 * period:
            detrended = y - trend
            idx = np.arange(n) % period
            pattern = np.array([detrended[idx == k].mean() for k in range(period)])
            pattern = pattern - pattern.mean()
            seasonal = pattern[idx]

        residual = y - trend - seasonal
        return trend, seasonal, residual

    def time_series_decomposition(self, df):
        columns = ["store_id", "trend", "seasonal", "residual"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data["month"] = data["trans_date"].dt.to_period("M")

        rows = []
        for store_id, group in data.groupby("store_id"):
            monthly = group.groupby("month")["amount"].sum().sort_index()
            full_range = pd.period_range(monthly.index.min(), monthly.index.max(), freq="M")
            series = monthly.reindex(full_range, fill_value=0.0).to_numpy(dtype=float)
            trend, seasonal, residual = self._stl_decompose(series, SEASONAL_PERIOD)
            rows.append({
                "store_id": store_id,
                "trend": float(trend[-1]),
                "seasonal": float(seasonal[-1]),
                "residual": float(residual[-1]),
            })
        return pd.DataFrame(rows, columns=columns)

    # ------------------------------------------------------------------ #
    # Value tags
    # ------------------------------------------------------------------ #
    def generate_value_tags(self, rfm_df, decomp_df):
        columns = ["store_id", "value_tag"]
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=columns)

        decomp_cols = ["store_id", "trend", "seasonal", "residual"]
        if decomp_df is None or decomp_df.empty:
            decomp = pd.DataFrame(columns=decomp_cols)
        else:
            decomp = decomp_df[decomp_cols]

        merged = rfm_df[["store_id", "recency", "frequency", "monetary"]].merge(
            decomp, on="store_id", how="left")
        for col in ["trend", "seasonal", "residual"]:
            merged[col] = pd.to_numeric(merged[col], errors="coerce").fillna(0.0)

        trend = merged["trend"].to_numpy(dtype=float)
        monetary = merged["monetary"].to_numpy(dtype=float)
        growth = (trend > monetary) & (trend > 0)
        stable = (trend >= 0.8 * monetary) & (trend > 0)
        merged["value_tag"] = np.select(
            [growth, stable],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return merged[columns].reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # RFM segmentation
    # ------------------------------------------------------------------ #
    def _monetary_cutoffs(self, monetary):
        absolute = self.thresholds.get("monetary_values")
        if absolute:
            return float(absolute[0]), float(absolute[1])
        q_high, q_mid = self.thresholds["monetary_quantiles"]
        return float(monetary.quantile(q_high)), float(monetary.quantile(q_mid))

    def rfm_segmentation(self, rfm_df):
        result = rfm_df.copy()
        for col in ["R_score", "F_score", "M_score", "segment"]:
            if col not in result.columns:
                result[col] = pd.Series(dtype=object)
        if result.empty:
            result["R_score"] = result["R_score"].astype(int)
            result["F_score"] = result["F_score"].astype(int)
            result["M_score"] = result["M_score"].astype(int)
            return result

        recency = pd.to_numeric(result["recency"], errors="coerce").to_numpy(dtype=float)
        frequency = pd.to_numeric(result["frequency"], errors="coerce").to_numpy(dtype=float)
        monetary_series = pd.to_numeric(result["monetary"], errors="coerce")
        monetary = monetary_series.to_numpy(dtype=float)

        r_high, r_mid = self.thresholds["recency_days"]
        f_high, f_mid = self.thresholds["frequency"]
        m_high, m_mid = self._monetary_cutoffs(monetary_series)

        result["R_score"] = np.select(
            [recency <= r_high, recency <= r_mid], [3, 2], default=1).astype(int)
        result["F_score"] = np.select(
            [frequency >= f_high, frequency >= f_mid], [3, 2], default=1).astype(int)
        result["M_score"] = np.select(
            [monetary >= m_high, monetary >= m_mid], [3, 2], default=1).astype(int)

        flags = zip(result["R_score"] == 3, result["F_score"] == 3, result["M_score"] == 3)
        result["segment"] = [SEGMENT_MAP[(bool(r), bool(f), bool(m))] for r, f, m in flags]
        return result.reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # Whole pipeline
    # ------------------------------------------------------------------ #
    @staticmethod
    def _build_detail_links(result):
        date_str = pd.to_datetime(result["trans_date"]).dt.strftime("%Y-%m-%d")
        return (
            DETAIL_URL_PREFIX
            + "store_id=" + result["store_id"].astype(str)
            + "&trans_date=" + date_str
        )

    def process_all(self):
        joined = self.data_integration()
        df = self.cleanse_data(joined)
        if df is None or df.empty:
            self.processed_df = pd.DataFrame(columns=PROCESSED_COLUMNS)
            return self.processed_df

        metric_input = df[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(metric_input)
        decomp = self.time_series_decomposition(metric_input)
        seg = self.rfm_segmentation(rfm)
        tags = self.generate_value_tags(rfm, decomp)

        result = df.merge(seg[["store_id", "recency", "frequency", "monetary", "segment"]],
                          on="store_id", how="left")
        result = result.merge(tags, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        result["detail_link"] = self._build_detail_links(result)
        self.processed_df = result.reset_index(drop=True)
        return self.processed_df
