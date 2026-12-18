"""Data integration, cleansing, RFM analytics, STL-style decomposition and segmentation."""

from datetime import datetime

import numpy as np
import pandas as pd

HIGH_VALUE_TYPE = "High Value"
DEFAULT_BRAND_NAME = "Unknown Brand"
GROWTH_TREND_THRESHOLD = 0.05
STL_PERIOD = 12
DETAIL_LINK_BASE = "https://retail-analytics.local/high-value-stores/detail"

# Configurable industry-style thresholds.
# recency: days since last transaction (smaller is better)
# frequency: average monthly transactions (larger is better)
# monetary: average monthly transaction amount (larger is better)
DEFAULT_RFM_THRESHOLDS = {
    "recency": {"high": 90, "medium": 180},
    "frequency": {"high": 1.0, "medium": 0.5},
    "monetary": {"high": 2000.0, "medium": 800.0},
}

# (R is high, F is high, M is high) -> segment type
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

STORE_REQUIRED = [
    "store_key", "store_id", "brand_name", "org_path",
    "private_domain_type", "a_value_type",
]
SALES_REQUIRED = ["trans_date", "store_key", "biz_id", "amount"]
WAREHOUSE_REQUIRED = ["biz_id", "git_repo"]
RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
DECOMP_COLUMNS = ["store_id", "trend", "seasonal", "residual"]
TAG_COLUMNS = ["store_id", "value_tag"]
PROCESSED_EXTRA_COLUMNS = [
    "recency", "frequency", "monetary", "segment", "value_tag", "detail_link",
]


def _loess_smooth(values, span):
    """Local linear LOESS smoothing with tricube weights (numpy only)."""
    values = np.asarray(values, dtype=float)
    n = len(values)
    if n == 0:
        return values.copy()
    if n == 1:
        return values.copy()
    span = int(min(max(span, 2), n))
    x = np.arange(n, dtype=float)
    smoothed = np.empty(n, dtype=float)
    for i in range(n):
        dist = np.abs(x - i)
        idx = np.argsort(dist, kind="stable")[:span]
        d = dist[idx]
        dmax = d.max()
        if dmax <= 0:
            w = np.ones(len(idx))
        else:
            u = d / (dmax * 1.000001)
            w = (1.0 - u ** 3) ** 3
        design = np.column_stack([np.ones(len(idx)), x[idx] - i])
        sw = np.sqrt(w)
        beta = np.linalg.lstsq(design * sw[:, None], values[idx] * sw, rcond=None)[0]
        smoothed[i] = beta[0]
    return smoothed


def _stl_decompose(y, period=STL_PERIOD, inner_iterations=2):
    """Simplified STL decomposition: LOESS trend + cycle-subseries seasonal."""
    y = np.asarray(y, dtype=float)
    n = len(y)
    if n == 0:
        empty = np.zeros(0)
        return empty, empty, empty
    if n == 1:
        return y.copy(), np.zeros(1), np.zeros(1)

    trend = np.zeros(n)
    seasonal = np.zeros(n)
    use_seasonal = period > 1 and n >= 2 * period
    span = min(n, max(3, period + 1))

    for _ in range(inner_iterations):
        if use_seasonal:
            detrended = y - trend
            pos_means = np.array(
                [detrended[k::period].mean() for k in range(period)], dtype=float
            )
            pos_means -= pos_means.mean()
            seasonal = pos_means[np.arange(n) % period]
        trend = _loess_smooth(y - seasonal, span)

    residual = y - trend - seasonal
    return trend, seasonal, residual


class DataProcessor:
    """Loads simulated tables and runs cleansing, RFM analytics and segmentation."""

    def __init__(self, rfm_thresholds=None):
        self.rfm_thresholds = {k: dict(v) for k, v in DEFAULT_RFM_THRESHOLDS.items()}
        if rfm_thresholds:
            for dim, values in rfm_thresholds.items():
                if dim in self.rfm_thresholds:
                    self.rfm_thresholds[dim].update(values)
        self._store_df = None
        self._sales_df = None
        self._warehouse_df = None
        self._processed_df = None

    # ------------------------------------------------------------------ loading
    def load_data(self, store_df, sales_df, warehouse_df):
        for name, df, required in (
            ("store_df", store_df, STORE_REQUIRED),
            ("sales_df", sales_df, SALES_REQUIRED),
            ("warehouse_df", warehouse_df, WAREHOUSE_REQUIRED),
        ):
            missing = [c for c in required if c not in df.columns]
            if missing:
                raise ValueError(f"{name} is missing columns: {missing}")

        stores = store_df.copy()
        stores["store_key"] = stores["store_key"].astype(str)
        stores["store_id"] = stores["store_id"].astype(str)
        stores["a_value_type"] = stores["a_value_type"].astype(str)
        if "opening_date" in stores.columns:
            stores["opening_date"] = pd.to_datetime(stores["opening_date"], errors="coerce")

        sales = sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales["store_key"] = sales["store_key"].astype(str)
        sales["biz_id"] = sales["biz_id"].astype(str)

        warehouse = warehouse_df.copy()
        warehouse["biz_id"] = warehouse["biz_id"].astype(str)

        self._store_df = stores
        self._sales_df = sales
        self._warehouse_df = warehouse
        self._processed_df = None

    # -------------------------------------------------------- integration/clean
    def data_integration(self):
        """Join the loaded tables and keep only High Value stores.

        Returns joined rows with all columns of the store, sales and warehouse tables.
        """
        if self._store_df is None or self._sales_df is None or self._warehouse_df is None:
            raise RuntimeError("No data loaded. Call load_data first.")

        stores = self._store_df.copy()
        brand = stores["brand_name"]
        blank = brand.isna() | brand.astype(str).str.strip().eq("")
        stores["brand_name"] = brand.astype(object)
        stores.loc[blank, "brand_name"] = DEFAULT_BRAND_NAME
        stores = stores[stores["a_value_type"].str.strip() == HIGH_VALUE_TYPE]
        stores = stores.drop_duplicates(subset=["store_key"], keep="first")

        warehouse = self._warehouse_df.drop_duplicates(subset=["biz_id"], keep="first")

        merged = self._sales_df.merge(stores, on="store_key", how="inner")
        merged = merged.merge(warehouse, on="biz_id", how="inner")
        merged = merged.sort_values(["store_id", "trans_date"], kind="mergesort")
        return merged.reset_index(drop=True)

    def _cleanse(self, integrated):
        """Missing-value handling, outlier filtering and composite-key deduplication."""
        df = integrated.dropna(subset=["amount", "trans_date"])
        df = df[df["amount"] > 0]
        if "opening_date" in df.columns:
            df = df[df["trans_date"] >= df["opening_date"]]
        df = df.sort_values("trans_date", ascending=False, kind="mergesort")
        df = df.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")
        df = df.sort_values(["store_id", "trans_date"], kind="mergesort")
        return df.reset_index(drop=True)

    # ----------------------------------------------------------------- features
    def calculate_rfm_metrics(self, df):
        """Per-store recency (days), monthly frequency and monthly monetary value."""
        if df is None or df.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")

        agg = data.groupby("store_id").agg(
            first_date=("trans_date", "min"),
            last_date=("trans_date", "max"),
            tx_count=("amount", "size"),
            total_amount=("amount", "sum"),
        ).reset_index()

        now = pd.Timestamp(datetime.now())
        agg["recency"] = (now - agg["last_date"]).dt.days.clip(lower=0).astype(int)
        months = ((agg["last_date"] - agg["first_date"]).dt.days / 30.0).clip(lower=1.0)
        agg["frequency"] = agg["tx_count"] / months
        agg["monetary"] = agg["total_amount"] / months
        return agg[RFM_COLUMNS].reset_index(drop=True)

    def time_series_decomposition(self, df):
        """STL-style decomposition of each store's monthly transaction amount.

        Output per store:
          trend    - relative change of the trend component over the series
          seasonal - amplitude (max - min) of the seasonal component
          residual - standard deviation of the residual component
        """
        if df is None or df.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")

        rows = []
        for store_id, group in data.groupby("store_id", sort=True):
            series = group.set_index("trans_date")["amount"].sort_index()
            monthly = series.resample("MS").sum().astype(float)
            trend, seasonal, residual = _stl_decompose(monthly.to_numpy(), STL_PERIOD)
            rows.append({
                "store_id": store_id,
                "trend": self._relative_change(trend),
                "seasonal": float(seasonal.max() - seasonal.min()) if len(seasonal) else 0.0,
                "residual": float(np.std(residual)) if len(residual) else 0.0,
            })
        return pd.DataFrame(rows, columns=DECOMP_COLUMNS)

    @staticmethod
    def _relative_change(trend):
        if len(trend) < 2:
            return 0.0
        base = abs(float(np.mean(trend)))
        if base < 1e-9:
            return 0.0
        return float((trend[-1] - trend[0]) / base)

    def generate_value_tags(self, rfm_df, decomp_df):
        """Combine RFM frequency and STL trend into value_tag labels."""
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=TAG_COLUMNS)

        base = rfm_df[["store_id", "frequency"]].copy()
        base["frequency"] = pd.to_numeric(base["frequency"], errors="coerce").fillna(0.0)
        if decomp_df is not None and not decomp_df.empty:
            trend_df = decomp_df[["store_id", "trend"]]
        else:
            trend_df = pd.DataFrame(columns=["store_id", "trend"])
        merged = base.merge(trend_df, on="store_id", how="left")
        merged["trend"] = pd.to_numeric(merged["trend"], errors="coerce").fillna(0.0)

        freq_median = float(merged["frequency"].median())
        growth = (merged["trend"] > GROWTH_TREND_THRESHOLD).to_numpy()
        stable = (
            (merged["trend"].abs() <= GROWTH_TREND_THRESHOLD)
            & (merged["frequency"] >= freq_median)
        ).to_numpy()
        merged["value_tag"] = np.select(
            [growth, stable],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return merged[TAG_COLUMNS].reset_index(drop=True)

    # ------------------------------------------------------------- segmentation
    def rfm_segmentation(self, rfm_df):
        """Add R_score, F_score, M_score (1-3) and the 8-type segment column."""
        result = rfm_df.copy()
        if result.empty:
            for col in ["R_score", "F_score", "M_score"]:
                result[col] = pd.Series(dtype=int)
            result["segment"] = pd.Series(dtype=object)
            return result

        rt = self.rfm_thresholds
        recency = pd.to_numeric(result["recency"], errors="coerce").to_numpy(dtype=float)
        frequency = pd.to_numeric(result["frequency"], errors="coerce").to_numpy(dtype=float)
        monetary = pd.to_numeric(result["monetary"], errors="coerce").to_numpy(dtype=float)

        r_score = np.select(
            [recency <= rt["recency"]["high"], recency <= rt["recency"]["medium"]],
            [3, 2],
            default=1,
        ).astype(int)
        f_score = np.select(
            [frequency >= rt["frequency"]["high"], frequency >= rt["frequency"]["medium"]],
            [3, 2],
            default=1,
        ).astype(int)
        m_score = np.select(
            [monetary >= rt["monetary"]["high"], monetary >= rt["monetary"]["medium"]],
            [3, 2],
            default=1,
        ).astype(int)

        result["R_score"] = r_score
        result["F_score"] = f_score
        result["M_score"] = m_score
        result["segment"] = [
            SEGMENT_MAP[(bool(r == 3), bool(f == 3), bool(m == 3))]
            for r, f, m in zip(r_score, f_score, m_score)
        ]
        return result.reset_index(drop=True)

    def segment_statistics(self, df):
        """Store count and amount contribution proportions per segment type."""
        columns = [
            "segment", "store_count", "store_count_proportion",
            "amount", "amount_contribution_proportion",
        ]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        total_stores = df["store_id"].nunique()
        total_amount = float(pd.to_numeric(df["amount"], errors="coerce").sum())
        stats = df.groupby("segment").agg(
            store_count=("store_id", "nunique"),
            amount=("amount", "sum"),
        ).reset_index()
        stats["store_count_proportion"] = stats["store_count"] / max(total_stores, 1)
        if total_amount > 0:
            stats["amount_contribution_proportion"] = stats["amount"] / total_amount
        else:
            stats["amount_contribution_proportion"] = 0.0
        stats = stats.sort_values("store_count", ascending=False, kind="mergesort")
        return stats[columns].reset_index(drop=True)

    # ------------------------------------------------------------------ pipeline
    def process_all(self):
        """Run the whole pipeline; returns one row per cleansed transaction."""
        integrated = self._cleanse(self.data_integration())
        final_columns = list(integrated.columns) + PROCESSED_EXTRA_COLUMNS
        if integrated.empty:
            self._processed_df = pd.DataFrame(columns=final_columns)
            return self._processed_df.copy()

        metric_input = integrated[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(metric_input)
        decomp = self.time_series_decomposition(metric_input)
        tags = self.generate_value_tags(rfm, decomp)
        scored = self.rfm_segmentation(rfm)

        result = integrated.merge(
            scored[["store_id", "recency", "frequency", "monetary", "segment"]],
            on="store_id",
            how="left",
        )
        result = result.merge(tags, on="store_id", how="left")

        result["trans_date"] = pd.to_datetime(result["trans_date"])
        dates = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = (
            DETAIL_LINK_BASE
            + "?store_key=" + result["store_key"].astype(str)
            + "&store_id=" + result["store_id"].astype(str)
            + "&biz_id=" + result["biz_id"].astype(str)
            + "&trans_date=" + dates
        )
        result = result[final_columns].reset_index(drop=True)
        self._processed_df = result
        return result.copy()
