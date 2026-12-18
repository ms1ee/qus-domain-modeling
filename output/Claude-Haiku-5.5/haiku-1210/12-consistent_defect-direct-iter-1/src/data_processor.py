"""Data integration, cleansing, RFM/STL feature engineering and segmentation."""

import copy
from datetime import datetime

import numpy as np
import pandas as pd

HIGH_VALUE_TYPES = ("High", "High Value")
ALLOWED_PRIVATE_DOMAIN_TYPES = ("Headquarters Direct", "Regional Focus")
DEFAULT_BRAND_NAME = "Unknown Brand"
DEDUP_KEYS = ["biz_id", "trans_date", "store_id"]

REQUIRED_STORE_COLUMNS = [
    "store_key",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "a_value_type",
    "opening_date",
]
REQUIRED_SALES_COLUMNS = ["trans_date", "store_key", "amount", "biz_id"]
REQUIRED_WAREHOUSE_COLUMNS = ["biz_id", "git_repo"]

# Industry-style configurable thresholds.
# recency_weeks: lower is better (a store is "high" if recency is at or below the threshold).
# frequency / monetary: higher is better (average per month).
DEFAULT_RFM_THRESHOLDS = {
    "recency_weeks": {"high": 4.0, "medium": 12.0},
    "frequency": {"high": 1.0, "medium": 0.5},
    "monetary": {"high": 1000.0, "medium": 400.0},
}

# (R is high, F is high, M is high) -> segment name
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
SEGMENT_TYPES = list(SEGMENT_MAP.values())

PROCESSED_COLUMNS = [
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
    "recency",
    "frequency",
    "monetary",
    "segment",
    "value_tag",
    "detail_link",
]


def _check_columns(df, required, name):
    if df is None:
        raise ValueError(f"{name} must not be None")
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise ValueError(f"{name} is missing required columns: {missing}")


def segment_statistics(df):
    """Store count proportion and transaction amount contribution per segment type.

    df must contain columns: store_id, segment, amount.
    """
    cols = ["segment", "store_count", "store_ratio", "amount_total", "amount_ratio"]
    if df is None or df.empty:
        return pd.DataFrame(columns=cols)

    total_stores = df["store_id"].nunique()
    total_amount = float(df["amount"].sum())

    store_counts = df.groupby("segment")["store_id"].nunique()
    amount_totals = df.groupby("segment")["amount"].sum()

    stats = pd.DataFrame(
        {"store_count": store_counts, "amount_total": amount_totals}
    ).reset_index()
    stats["store_ratio"] = stats["store_count"] / total_stores if total_stores else 0.0
    if total_amount > 0:
        stats["amount_ratio"] = stats["amount_total"] / total_amount
    else:
        stats["amount_ratio"] = 0.0
    return stats[cols]


class DataProcessor:
    """Runs the cleansing, feature engineering and segmentation pipeline."""

    def __init__(self, rfm_thresholds=None, trend_threshold=0.02, seasonal_period=12):
        self.rfm_thresholds = copy.deepcopy(DEFAULT_RFM_THRESHOLDS)
        if rfm_thresholds:
            for dim, values in rfm_thresholds.items():
                self.rfm_thresholds.setdefault(dim, {}).update(values)
        self.trend_threshold = float(trend_threshold)
        self.seasonal_period = int(seasonal_period)
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None

    # ---------------------------------------------------------------- loading
    def load_data(self, store_df, sales_df, warehouse_df):
        _check_columns(store_df, REQUIRED_STORE_COLUMNS, "store_df")
        _check_columns(sales_df, REQUIRED_SALES_COLUMNS, "sales_df")
        _check_columns(warehouse_df, REQUIRED_WAREHOUSE_COLUMNS, "warehouse_df")
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()

    def _ensure_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise RuntimeError("No data loaded; call load_data() first")

    # ------------------------------------------------- integration & cleansing
    def data_integration(self):
        """Join, filter, cleanse and deduplicate the loaded tables.

        Returns a DataFrame of joined and filtered rows with all their columns.
        """
        self._ensure_loaded()

        # Store dimension: fill missing brand names and keep high-value stores only.
        store = self.store_df.copy()
        store["brand_name"] = store["brand_name"].apply(
            lambda v: DEFAULT_BRAND_NAME
            if v is None or (not isinstance(v, str) and pd.isna(v)) or str(v).strip() == ""
            else v
        )
        store["opening_date"] = pd.to_datetime(store["opening_date"], errors="coerce")
        value_type = store["a_value_type"].astype(str).str.strip()
        domain_type = store["private_domain_type"].astype(str).str.strip()
        store = store[value_type.isin(HIGH_VALUE_TYPES) & domain_type.isin(ALLOWED_PRIVATE_DOMAIN_TYPES)]

        # Store id lookup (used only if the sales table lacks store_id).
        full_store_map = self.store_df.drop_duplicates("store_key").set_index("store_key")["store_id"]

        # Sales detail: missing values, outliers.
        sales = self.sales_df.copy()
        if "store_id" not in sales.columns:
            sales["store_id"] = sales["store_key"].map(full_store_map)
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales.dropna(subset=["trans_date", "amount", "store_key", "biz_id", "store_id"])
        sales = sales[sales["amount"] > 0]

        # Join sales with the filtered store dimension (store_id is taken from sales).
        store_side = store.drop(columns=["store_id"])
        joined = sales.merge(store_side, on="store_key", how="inner")
        joined = joined[joined["trans_date"] >= joined["opening_date"]]

        # Deduplicate on (biz_id, trans_date, store_id), keeping the latest record.
        joined = self._deduplicate(joined)

        # Join with the warehouse information table.
        warehouse = self.warehouse_df[REQUIRED_WAREHOUSE_COLUMNS].drop_duplicates("biz_id")
        joined = joined.merge(warehouse, on="biz_id", how="inner")
        joined = joined.reset_index(drop=True)
        return joined

    @staticmethod
    def _deduplicate(df):
        if df.empty:
            return df
        sorted_df = df.sort_values("trans_date", ascending=False, kind="mergesort")
        deduped = sorted_df.drop_duplicates(subset=DEDUP_KEYS, keep="first")
        return deduped.sort_index()

    # --------------------------------------------------------------- RFM
    def calculate_rfm_metrics(self, df):
        """One row per store: store_id, recency (days), frequency (avg monthly transactions),
        monetary (avg monthly transaction amount)."""
        cols = ["store_id", "recency", "frequency", "monetary"]
        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna()
        if data.empty:
            return pd.DataFrame(columns=cols)

        grouped = (
            data.groupby("store_id")
            .agg(
                first_date=("trans_date", "min"),
                last_date=("trans_date", "max"),
                tx_count=("amount", "size"),
                total_amount=("amount", "sum"),
            )
            .reset_index()
        )

        now = datetime.now()
        grouped["recency"] = (now - grouped["last_date"]).dt.days.clip(lower=0)
        months = ((grouped["last_date"] - grouped["first_date"]).dt.days / 30.0).clip(lower=1.0)
        grouped["frequency"] = grouped["tx_count"] / months
        grouped["monetary"] = grouped["total_amount"] / months
        return grouped[cols].reset_index(drop=True)

    # ------------------------------------------------- time-series decomposition
    def time_series_decomposition(self, df):
        """One row per store: store_id, trend, seasonal, residual.

        For each store the monthly transaction amount series is decomposed with an
        STL-style procedure. `trend` is the relative monthly growth rate of the trend
        component (slope divided by mean trend level); `seasonal` and `residual` are the
        seasonal and residual components at the latest month.
        """
        cols = ["store_id", "trend", "seasonal", "residual"]
        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna()
        if data.empty:
            return pd.DataFrame(columns=cols)

        rows = []
        for store_id, group in data.groupby("store_id"):
            monthly = group.set_index("trans_date")["amount"].resample("MS").sum()
            values = monthly.to_numpy(dtype=float)
            trend, seasonal, residual = self._stl_decompose(values, self.seasonal_period)

            n = len(values)
            slope = 0.0
            if n >= 2:
                slope = float(np.polyfit(np.arange(n), trend, 1)[0])
            level = float(np.mean(np.abs(trend))) if n else 0.0
            relative_trend = slope / level if level > 1e-12 else 0.0

            rows.append(
                {
                    "store_id": store_id,
                    "trend": float(relative_trend),
                    "seasonal": float(seasonal[-1]) if n else 0.0,
                    "residual": float(residual[-1]) if n else 0.0,
                }
            )
        return pd.DataFrame(rows, columns=cols)

    @staticmethod
    def _stl_decompose(values, period, inner_iter=2):
        """Simplified STL: iterative moving-average (LOESS-like) trend and period-mean seasonality.

        Returns (trend, seasonal, residual) arrays of the same length as values.
        """
        y = np.asarray(values, dtype=float)
        n = len(y)
        if n == 0:
            return np.zeros(0), np.zeros(0), np.zeros(0)
        if n < 2:
            return y.copy(), np.zeros(n), np.zeros(n)

        window = period if n >= period else max(2, n // 2)
        seasonal = np.zeros(n)
        trend = y.copy()
        use_seasonal = period > 1 and n >= 2 * period

        for _ in range(inner_iter):
            deseasonalized = y - seasonal
            trend = (
                pd.Series(deseasonalized)
                .rolling(window=window, center=True, min_periods=1)
                .mean()
                .to_numpy()
            )
            if use_seasonal:
                detrended = y - trend
                positions = np.arange(n) % period
                means = np.array(
                    [detrended[positions == p].mean() for p in range(period)], dtype=float
                )
                means -= means.mean()
                seasonal = means[positions]
            else:
                seasonal = np.zeros(n)

        residual = y - trend - seasonal
        return trend, seasonal, residual

    # --------------------------------------------------------- value tags
    def generate_value_tags(self, rfm_df, decomp_df):
        """One row per store with value_tag, combining RFM metrics and STL trend."""
        cols = ["store_id", "value_tag"]
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=cols)

        base = rfm_df[["store_id", "frequency"]].drop_duplicates("store_id")
        if decomp_df is not None and not decomp_df.empty:
            trend_df = decomp_df[["store_id", "trend"]].drop_duplicates("store_id")
            merged = base.merge(trend_df, on="store_id", how="left")
        else:
            merged = base.assign(trend=0.0)
        trend = merged["trend"].fillna(0.0).to_numpy(dtype=float)
        frequency = merged["frequency"].to_numpy(dtype=float)

        thr = self.trend_threshold
        freq_medium = self.rfm_thresholds["frequency"]["medium"]
        declining = trend < -thr
        sparse = frequency < freq_medium
        potential = declining | sparse
        growth = (trend > thr) & ~potential

        tags = np.select(
            [potential, growth],
            ["Potential High Value", "Growth High Value"],
            default="Stable High Value",
        )
        return pd.DataFrame({"store_id": merged["store_id"].to_numpy(), "value_tag": tags}, columns=cols)

    # ---------------------------------------------------------- RFM segmentation
    def rfm_segmentation(self, rfm_df):
        """Adds R_score, F_score, M_score (1-3, 3 = best) and segment."""
        out = rfm_df.copy()
        if out.empty:
            for col in ["R_score", "F_score", "M_score"]:
                out[col] = pd.Series(dtype=int)
            out["segment"] = pd.Series(dtype=object)
            return out

        t = self.rfm_thresholds
        recency_weeks = out["recency"].astype(float) / 7.0
        frequency = out["frequency"].astype(float)
        monetary = out["monetary"].astype(float)

        r_score = np.select(
            [recency_weeks <= t["recency_weeks"]["high"], recency_weeks <= t["recency_weeks"]["medium"]],
            [3, 2],
            default=1,
        )
        f_score = np.select(
            [frequency >= t["frequency"]["high"], frequency >= t["frequency"]["medium"]],
            [3, 2],
            default=1,
        )
        m_score = np.select(
            [monetary >= t["monetary"]["high"], monetary >= t["monetary"]["medium"]],
            [3, 2],
            default=1,
        )
        out["R_score"] = r_score.astype(int)
        out["F_score"] = f_score.astype(int)
        out["M_score"] = m_score.astype(int)

        r_high = out["R_score"].to_numpy() == 3
        f_high = out["F_score"].to_numpy() == 3
        m_high = out["M_score"].to_numpy() == 3
        out["segment"] = [
            SEGMENT_MAP[(bool(r), bool(f), bool(m))] for r, f, m in zip(r_high, f_high, m_high)
        ]
        return out

    # ------------------------------------------------------------ pipeline
    def process_all(self):
        """Run the whole pipeline; returns one row per transaction."""
        data = self.data_integration()
        if data.empty:
            return pd.DataFrame(columns=PROCESSED_COLUMNS)

        base = data[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(base)
        decomp = self.time_series_decomposition(base)
        tags = self.generate_value_tags(rfm, decomp)
        segmented = self.rfm_segmentation(rfm)

        rfm_full = segmented[["store_id", "recency", "frequency", "monetary", "segment"]]
        result = data.merge(rfm_full, on="store_id", how="left")
        result = result.merge(tags, on="store_id", how="left")

        result["trans_date"] = pd.to_datetime(result["trans_date"])
        date_str = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = (
            "repo://"
            + result["git_repo"].astype(str)
            + "/detail?store_id="
            + result["store_id"].astype(str)
            + "&date="
            + date_str
        )

        result = result.sort_values(["biz_id", "trans_date"], kind="mergesort").reset_index(drop=True)
        ordered = [c for c in PROCESSED_COLUMNS if c in result.columns]
        extra = [c for c in result.columns if c not in ordered]
        return result[ordered + extra]
