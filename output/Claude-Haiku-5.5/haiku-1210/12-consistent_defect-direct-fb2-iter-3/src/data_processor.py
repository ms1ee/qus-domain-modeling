"""Data integration, cleansing, RFM analysis, STL decomposition and segmentation."""

import copy
from datetime import datetime

import numpy as np
import pandas as pd

HIGH_VALUE_TYPES = ("High", "High Value")
VALID_PRIVATE_DOMAIN_TYPES = ("Headquarters Direct", "Regional Focus")
DEFAULT_BRAND_NAME = "Unknown Brand"

# Configurable industry thresholds. Scores: 3 = best tier, 1 = lowest tier.
# Recency is compared in weeks (lower is better); frequency and monetary are
# monthly averages (higher is better).
DEFAULT_THRESHOLDS = {
    "recency_weeks": {"high": 4.0, "mid": 12.0},
    "frequency": {"high": 2.0, "mid": 1.0},
    "monetary": {"high": 5000.0, "mid": 1000.0},
}

TREND_CHANGE_THRESHOLD = 0.05
STL_PERIOD = 12

# Keys are (R is high, F is high, M is high)
SEGMENT_NAMES = {
    (1, 1, 1): "High-Value Customer",
    (0, 1, 1): "Important Retention Customer",
    (1, 0, 1): "Important Development Customer",
    (0, 0, 1): "Important Recovery Customer",
    (1, 1, 0): "General Value Customer",
    (0, 1, 0): "General Retained Customer",
    (1, 0, 0): "General Development Customer",
    (0, 0, 0): "General New Customer",
}

RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
DECOMP_COLUMNS = ["store_id", "trend", "seasonal", "residual"]
TAG_COLUMNS = ["store_id", "value_tag"]
SEGMENT_STAT_COLUMNS = [
    "segment",
    "store_count",
    "store_ratio",
    "transaction_amount",
    "amount_ratio",
]
RESULT_EXTRA_COLUMNS = [
    "recency",
    "frequency",
    "monetary",
    "segment",
    "value_tag",
    "detail_link",
]


def _join_key(series):
    """Normalize join key values so that equal IDs match regardless of dtype.

    Numeric-looking keys (int, float, numeric strings) are mapped to a
    canonical integer string; other keys are stripped strings.
    """
    numeric = pd.to_numeric(series, errors="coerce")
    if numeric.notna().all():
        return numeric.map(
            lambda v: str(int(v)) if float(v).is_integer() else str(float(v))
        )
    return series.astype(str).str.strip()


def _normalize_category(series):
    return series.astype(str).str.strip().str.lower()


def _loess_smooth(values, window):
    """Local weighted linear regression (LOESS) with tricube weights."""
    y = np.asarray(values, dtype=float)
    n = len(y)
    w = min(int(window), n)
    if n < 3 or w < 3:
        return y.copy()
    out = np.empty(n, dtype=float)
    half = w // 2
    for i in range(n):
        start = min(max(0, i - half), n - w)
        idx = np.arange(start, start + w)
        dist = np.abs(idx - i).astype(float)
        dmax = dist.max()
        if dmax == 0:
            wts = np.ones(w)
        else:
            wts = (1.0 - (dist / dmax) ** 3) ** 3
        sw = wts.sum()
        if sw <= 0:
            out[i] = y[idx].mean()
            continue
        xbar = (wts * idx).sum() / sw
        ybar = (wts * y[idx]).sum() / sw
        sxx = (wts * (idx - xbar) ** 2).sum()
        if sxx < 1e-12:
            out[i] = ybar
        else:
            slope = (wts * (idx - xbar) * (y[idx] - ybar)).sum() / sxx
            out[i] = ybar + slope * (i - xbar)
    return out


def _moving_average(values, period):
    return (
        pd.Series(values)
        .rolling(window=period, center=True, min_periods=1)
        .mean()
        .to_numpy(dtype=float)
    )


def stl_decompose(series, period=STL_PERIOD, inner_iterations=2):
    """Simplified STL (Seasonal-Trend decomposition using LOESS).

    Returns (trend, seasonal, residual) as numpy arrays of the same length
    as the input series. Robustness iterations are not applied.
    """
    y = np.asarray(series, dtype=float)
    n = len(y)
    if n == 0:
        empty = np.zeros(0)
        return empty, empty.copy(), empty.copy()
    if n < 4:
        trend = np.full(n, y.mean())
        seasonal = np.zeros(n)
        return trend, seasonal, y - trend - seasonal

    p = period if n >= 2 * period else max(2, n // 2)
    trend = np.zeros(n)
    seasonal = np.zeros(n)
    for _ in range(inner_iterations):
        detrended = y - trend
        cycle = np.zeros(n)
        for k in range(p):
            idx = np.arange(k, n, p)
            cycle[idx] = _loess_smooth(detrended[idx], window=7)
        low = _moving_average(cycle, p)
        low = _moving_average(low, p)
        low = _moving_average(low, 3)
        seasonal = cycle - low
        deseasonal = y - seasonal
        trend = _loess_smooth(deseasonal, window=min(n, 2 * p + 1))
    residual = y - trend - seasonal
    return trend, seasonal, residual


class DataProcessor:
    """Runs the full cleansing, feature engineering and segmentation pipeline."""

    def __init__(self, thresholds=None):
        self.thresholds = copy.deepcopy(DEFAULT_THRESHOLDS)
        if thresholds:
            for key, value in thresholds.items():
                if key in self.thresholds:
                    self.thresholds[key].update(value)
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

    def _check_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise RuntimeError("Data not loaded; call load_data() first.")

    def data_integration(self):
        """Join the loaded tables and apply the conditional store filter.

        Links the store dimension and sales detail tables via store_key, then
        links the sales detail table with warehouse information via biz_id.
        The store dimension's store_id is authoritative. All columns of the
        joined tables are kept.
        """
        self._check_loaded()

        # Store dimension: fill missing brand names and keep high-value stores
        stores = self.store_df.copy()
        brand = stores["brand_name"].astype("object")
        brand_empty = brand.isna() | brand.astype(str).str.strip().eq("")
        stores["brand_name"] = brand.where(~brand_empty, DEFAULT_BRAND_NAME)

        allowed_types = {t.lower() for t in HIGH_VALUE_TYPES}
        allowed_domains = {d.lower() for d in VALID_PRIVATE_DOMAIN_TYPES}
        store_mask = _normalize_category(stores["a_value_type"]).isin(allowed_types) & (
            _normalize_category(stores["private_domain_type"]).isin(allowed_domains)
        )
        stores = stores.loc[store_mask].copy()
        stores = stores.drop_duplicates(subset=["store_key"])

        sales = self.sales_df.copy()
        sales = sales.drop(columns=["store_id"], errors="ignore")
        sales = sales[sales["store_key"].notna()].copy()

        # Link sales detail with store dimension via store_key (normalized key)
        stores_for_join = stores.drop(columns=["store_key"]).copy()
        stores_for_join["_store_join"] = _join_key(stores["store_key"]).to_numpy()
        sales["_store_join"] = _join_key(sales["store_key"]).to_numpy()
        merged = sales.merge(stores_for_join, on="_store_join", how="inner")
        merged = merged.drop(columns=["_store_join"])

        # Link sales detail with warehouse information via biz_id (normalized key)
        warehouse = self.warehouse_df.drop_duplicates(subset=["biz_id"]).copy()
        warehouse_join = warehouse.drop(columns=["biz_id"]).copy()
        warehouse_join["_biz_join"] = _join_key(warehouse["biz_id"]).to_numpy()
        merged["_biz_join"] = _join_key(merged["biz_id"]).to_numpy()
        merged = merged.merge(warehouse_join, on="_biz_join", how="left")
        merged = merged.drop(columns=["_biz_join"])
        return merged.reset_index(drop=True)

    def _cleanse(self, df):
        """Missing-value handling, outlier filtering and deduplication."""
        if df is None or df.empty:
            return df

        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data["opening_date"] = pd.to_datetime(data["opening_date"], errors="coerce")

        # Remove NULL amounts and missing dates
        data = data.dropna(subset=["trans_date", "amount"])
        # Outliers: non-positive amounts and transactions before opening
        data = data[data["amount"] > 0]
        data = data[data["trans_date"] >= data["opening_date"]]

        # Deduplicate on biz_id + trans_date + store_id, keeping the latest record
        data = data.sort_values("trans_date", ascending=False, kind="mergesort")
        data = data.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")
        data = data.sort_values(
            ["biz_id", "trans_date", "store_id"], kind="mergesort"
        ).reset_index(drop=True)
        return data

    # ------------------------------------------------------------------ #
    # Feature engineering
    # ------------------------------------------------------------------ #
    def calculate_rfm_metrics(self, df):
        """One row per store: store_id, recency (days), frequency, monetary."""
        if df is None or df.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"])

        grouped = (
            data.groupby("store_id")
            .agg(
                first_date=("trans_date", "min"),
                last_date=("trans_date", "max"),
                tx_count=("amount", "count"),
                total_amount=("amount", "sum"),
            )
            .reset_index()
        )

        now = pd.Timestamp(datetime.now())
        recency = (now - grouped["last_date"]).dt.days.clip(lower=0)
        span_months = ((grouped["last_date"] - grouped["first_date"]).dt.days / 30.0).clip(
            lower=1.0
        )
        frequency = grouped["tx_count"] / span_months
        monetary = grouped["total_amount"] / span_months

        return pd.DataFrame(
            {
                "store_id": grouped["store_id"],
                "recency": recency.astype(int),
                "frequency": frequency.astype(float),
                "monetary": monetary.astype(float),
            },
            columns=RFM_COLUMNS,
        )

    @staticmethod
    def _relative_trend_change(trend):
        n = len(trend)
        if n < 2:
            return 0.0
        k = min(3, n)
        start = float(np.mean(trend[:k]))
        end = float(np.mean(trend[-k:]))
        denom = max(abs(start), 1.0)
        return float((end - start) / denom)

    def time_series_decomposition(self, df):
        """One row per store with STL-based numeric summaries.

        trend: relative change of the STL trend component (start to end)
        seasonal: standard deviation of the seasonal component
        residual: standard deviation of the residual component
        """
        if df is None or df.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"])
        data["month"] = data["trans_date"].dt.to_period("M").dt.to_timestamp()

        rows = []
        for store_id, group in data.groupby("store_id"):
            monthly = group.groupby("month")["amount"].sum().sort_index()
            full_index = pd.date_range(monthly.index.min(), monthly.index.max(), freq="MS")
            series = monthly.reindex(full_index, fill_value=0.0).to_numpy(dtype=float)
            trend, seasonal, residual = stl_decompose(series, STL_PERIOD)
            rows.append(
                {
                    "store_id": store_id,
                    "trend": self._relative_trend_change(trend),
                    "seasonal": float(np.std(seasonal)),
                    "residual": float(np.std(residual)),
                }
            )
        return pd.DataFrame(rows, columns=DECOMP_COLUMNS)

    def _score_high_is_good(self, values, cfg):
        values = np.asarray(values, dtype=float)
        return np.where(
            values >= cfg["high"], 3, np.where(values >= cfg["mid"], 2, 1)
        ).astype(int)

    def rfm_segmentation(self, rfm_df):
        """Adds R_score, F_score, M_score (1-3) and segment to RFM rows."""
        df = rfm_df.copy().reset_index(drop=True)
        if df.empty:
            for col in ("R_score", "F_score", "M_score"):
                df[col] = pd.Series(dtype="int64")
            df["segment"] = pd.Series(dtype="object")
            return df

        th = self.thresholds
        weeks = df["recency"].astype(float) / 7.0
        r_cfg = th["recency_weeks"]
        df["R_score"] = np.where(
            weeks <= r_cfg["high"], 3, np.where(weeks <= r_cfg["mid"], 2, 1)
        ).astype(int)
        df["F_score"] = self._score_high_is_good(df["frequency"], th["frequency"])
        df["M_score"] = self._score_high_is_good(df["monetary"], th["monetary"])

        df["segment"] = [
            SEGMENT_NAMES[(int(r == 3), int(f == 3), int(m == 3))]
            for r, f, m in zip(df["R_score"], df["F_score"], df["M_score"])
        ]
        return df

    def generate_value_tags(self, rfm_df, decomp_df):
        """One row per store with value_tag from RFM scores and STL trend."""
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=TAG_COLUMNS)

        if {"R_score", "F_score", "M_score"}.issubset(rfm_df.columns):
            base = rfm_df
        else:
            base = self.rfm_segmentation(rfm_df)

        if decomp_df is not None and not decomp_df.empty:
            trend_df = decomp_df[["store_id", "trend"]]
        else:
            trend_df = pd.DataFrame(
                {"store_id": pd.Series(dtype=object), "trend": pd.Series(dtype=float)}
            )

        merged = base[["store_id", "R_score", "F_score", "M_score"]].merge(
            trend_df, on="store_id", how="left"
        )
        trend = merged["trend"].fillna(0.0).to_numpy(dtype=float)
        r_score = merged["R_score"].to_numpy(dtype=int)
        f_score = merged["F_score"].to_numpy(dtype=int)
        m_score = merged["M_score"].to_numpy(dtype=int)

        growth = trend >= TREND_CHANGE_THRESHOLD
        stable = (
            (~growth)
            & (r_score >= 2)
            & (f_score >= 2)
            & (m_score >= 2)
            & (trend > -TREND_CHANGE_THRESHOLD)
        )
        tags = np.select(
            [growth, stable],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return pd.DataFrame(
            {"store_id": merged["store_id"].to_numpy(), "value_tag": tags},
            columns=TAG_COLUMNS,
        )

    # ------------------------------------------------------------------ #
    # Pipeline and statistics
    # ------------------------------------------------------------------ #
    def process_all(self):
        """Run the whole pipeline; returns one row per transaction."""
        integrated = self._cleanse(self.data_integration())
        if integrated.empty:
            self.processed_df = pd.DataFrame(
                columns=list(integrated.columns) + RESULT_EXTRA_COLUMNS
            )
            return self.processed_df.copy()

        base = integrated[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(base)
        decomp = self.time_series_decomposition(base)
        seg = self.rfm_segmentation(rfm)
        tags = self.generate_value_tags(seg, decomp)

        metrics = seg[["store_id", "recency", "frequency", "monetary", "segment"]].merge(
            tags, on="store_id", how="left"
        )
        result = integrated.merge(metrics, on="store_id", how="left")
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
        self.processed_df = result.reset_index(drop=True)
        return self.processed_df.copy()

    def segment_statistics(self, processed_df):
        """Store count and transaction amount proportions per segment."""
        if processed_df is None or processed_df.empty:
            return pd.DataFrame(columns=SEGMENT_STAT_COLUMNS)

        total_stores = processed_df["store_id"].nunique()
        total_amount = float(pd.to_numeric(processed_df["amount"]).sum())
        grouped = (
            processed_df.groupby("segment")
            .agg(
                store_count=("store_id", "nunique"),
                transaction_amount=("amount", "sum"),
            )
            .reset_index()
        )
        grouped["store_ratio"] = grouped["store_count"] / total_stores
        if total_amount > 0:
            grouped["amount_ratio"] = grouped["transaction_amount"] / total_amount
        else:
            grouped["amount_ratio"] = 0.0
        grouped = grouped.sort_values("store_count", ascending=False)
        return grouped[SEGMENT_STAT_COLUMNS].reset_index(drop=True)
