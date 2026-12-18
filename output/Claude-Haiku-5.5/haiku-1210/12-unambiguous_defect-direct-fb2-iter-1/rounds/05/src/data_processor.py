"""Data integration, cleansing, feature engineering, RFM segmentation and STL analysis."""

from datetime import datetime

import numpy as np
import pandas as pd

HIGH_VALUE_TYPE = "High Value"

# Relevant private domain types. None means every non-null private domain type is retained.
RELEVANT_DOMAIN_TYPES = None
DEFAULT_BRAND = "Unknown Brand"
DEFAULT_WAREHOUSE = "unknown-warehouse"

# Configurable tier cut points (quantiles of each RFM dimension).
# Stores ranking above the upper cut are "high" (score 3); between the cuts "medium" (2);
# below the lower cut "low" (1). Recency is ranked inversely (fewer days is better).
RFM_TIER_QUANTILES = (1.0 / 3.0, 2.0 / 3.0)

# Trend ratio = STL trend level / average monthly amount.
TREND_UP_RATIO = 1.05
TREND_DOWN_RATIO = 0.95

STL_PERIOD = 12

# Repository URI referring to the warehouse repo, the store, and the transaction date.
# Parameters: repo (warehouse code), store_id, store_key, date (YYYY-MM-DD).
REPO_URI_TEMPLATE = "git://{repo}/stores/{store_id}?store_key={store_key}&trans_date={date}"

SEGMENT_MAP = {
    # (R high, F high, M high) -> segment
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
DECOMP_COLUMNS = ["store_id", "trend", "seasonal", "residual"]
TAG_COLUMNS = ["store_id", "value_tag"]
SEGMENT_COLUMNS = RFM_COLUMNS + ["R_score", "F_score", "M_score", "segment"]


# ----------------------------------------------------------------------
# STL helpers (implemented with numpy only)
# ----------------------------------------------------------------------
def _odd(k) -> int:
    k = int(k)
    return k if k % 2 == 1 else k + 1


def _loess_1d(y, span, weights=None) -> np.ndarray:
    """Local linear LOESS smoother over an equally spaced index with tricube weights."""
    y = np.asarray(y, dtype=float)
    n = len(y)
    if n < 3:
        return y.copy()
    k = int(min(n, max(3, span)))
    x = np.arange(n, dtype=float)
    w_all = np.ones(n) if weights is None else np.asarray(weights, dtype=float)
    out = np.empty(n)
    for i in range(n):
        dist = np.abs(x - i)
        idx = np.argsort(dist, kind="stable")[:k]
        h = dist[idx].max()
        if h <= 0:
            h = 1.0
        u = dist[idx] / (h * 1.0001)
        tw = np.clip((1.0 - u ** 3) ** 3, 0.0, None) * w_all[idx]
        sw = np.sqrt(tw)
        if sw.sum() <= 0:
            out[i] = y[i]
            continue
        design = np.column_stack([np.ones(k), x[idx] - i])
        beta, *_ = np.linalg.lstsq(design * sw[:, None], y[idx] * sw, rcond=None)
        out[i] = beta[0]
    return out


def _moving_average(x, window) -> np.ndarray:
    x = np.asarray(x, dtype=float)
    if window <= 1 or len(x) == 0:
        return x.copy()
    left = window // 2
    right = window - 1 - left
    padded = np.pad(x, (left, right), mode="edge")
    return np.convolve(padded, np.ones(window) / window, mode="valid")


def _bisquare_weights(residual) -> np.ndarray:
    residual = np.asarray(residual, dtype=float)
    s = 6.0 * np.median(np.abs(residual))
    if s <= 0:
        return np.ones_like(residual)
    u = residual / s
    return np.where(np.abs(u) < 1, (1 - u ** 2) ** 2, 0.0)


def _stl_decompose(values, period=STL_PERIOD, inner_iter=2, seasonal_span=7):
    """Seasonal-Trend decomposition using LOESS (simplified STL).

    Returns (trend, seasonal, residual) numpy arrays of the same length as values.
    Series shorter than two full periods fall back to a non-seasonal LOESS trend.
    """
    y = np.asarray(values, dtype=float)
    n = len(y)
    if n == 0:
        empty = np.zeros(0)
        return empty, empty.copy(), empty.copy()
    if n < 3:
        return y.copy(), np.zeros(n), np.zeros(n)

    if period < 2 or n < 2 * period:
        trend_span = _odd(max(3, n // 2))
        trend = _loess_1d(y, trend_span)
        seasonal = np.zeros(n)
        residual = y - trend
        return trend, seasonal, residual

    trend_span = _odd(int(1.5 * period) + 1)
    trend = np.zeros(n)
    seasonal = np.zeros(n)
    weights = np.ones(n)
    for _ in range(inner_iter):
        deseasoned = y - seasonal
        trend = _loess_1d(deseasoned, trend_span, weights)
        detrended = y - trend
        cycle = np.empty(n)
        for p in range(period):
            idx = np.arange(p, n, period)
            cycle[idx] = _loess_1d(detrended[idx], seasonal_span)
        low = _moving_average(cycle, period)
        low = _moving_average(low, period)
        low = _moving_average(low, 3)
        seasonal = cycle - low
        residual = y - trend - seasonal
        weights = _bisquare_weights(residual)
    residual = y - trend - seasonal
    return trend, seasonal, residual


# ----------------------------------------------------------------------
# Main processor
# ----------------------------------------------------------------------
class DataProcessor:
    """Runs the analytics pipeline on the simulated store, sales and warehouse tables."""

    def __init__(self):
        self._store_df = None
        self._sales_df = None
        self._warehouse_df = None

    def load_data(self, store_df, sales_df, warehouse_df):
        self._store_df = store_df.copy()
        self._sales_df = sales_df.copy()
        self._warehouse_df = warehouse_df.copy()

    def _require_loaded(self):
        if self._store_df is None or self._sales_df is None or self._warehouse_df is None:
            raise RuntimeError("Data not loaded. Call load_data() first.")

    # ------------------------------------------------------------------
    # Extraction and integration
    # ------------------------------------------------------------------
    def data_integration(self) -> pd.DataFrame:
        """Join store, sales and warehouse tables and keep relevant high-value stores.

        Store <-> sales is an inner join on store_key (only sales of retained stores).
        Sales <-> warehouse is a left join on biz_id, so no sales row is lost when a
        business group has no warehouse record; its git_repo is set to a placeholder.
        """
        self._require_loaded()
        stores = self._store_df.copy()
        stores = stores[stores["a_value_type"] == HIGH_VALUE_TYPE]
        if RELEVANT_DOMAIN_TYPES is not None:
            stores = stores[stores["private_domain_type"].isin(RELEVANT_DOMAIN_TYPES)]
        else:
            stores = stores[stores["private_domain_type"].notna()]
        stores["opening_date"] = pd.to_datetime(stores["opening_date"])

        sales = self._sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"])
        # Drop columns that would collide with store-table columns (other than the join key)
        overlap = [c for c in sales.columns if c in stores.columns and c != "store_key"]
        sales = sales.drop(columns=overlap)

        warehouse = self._warehouse_df.copy()

        # Join on normalized temporary keys so original column values/dtypes are preserved.
        stores["_join_key"] = stores["store_key"].astype(str).str.strip()
        sales["_join_key"] = sales["store_key"].astype(str).str.strip()
        sales["_biz_key"] = sales["biz_id"].astype(str).str.strip()
        warehouse["_biz_key"] = warehouse["biz_id"].astype(str).str.strip()
        warehouse = warehouse.drop(columns=["biz_id"]).drop_duplicates(subset=["_biz_key"])

        merged = stores.merge(
            sales.drop(columns=["store_key"]), on="_join_key", how="inner"
        )
        merged = merged.merge(warehouse, on="_biz_key", how="left")
        if "git_repo" not in merged.columns:
            merged["git_repo"] = DEFAULT_WAREHOUSE
        merged["git_repo"] = merged["git_repo"].fillna(DEFAULT_WAREHOUSE)
        merged = merged.drop(columns=["_join_key", "_biz_key"])
        return merged.reset_index(drop=True)

    # ------------------------------------------------------------------
    # Cleansing
    # ------------------------------------------------------------------
    def _clean_data(self, df: pd.DataFrame) -> pd.DataFrame:
        if df.empty:
            return df.copy()
        data = df.copy()

        brand = data["brand_name"].replace("", np.nan)
        data["brand_name"] = brand.fillna(DEFAULT_BRAND)

        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data[data["amount"].notna()]
        data = data[data["amount"] > 0]

        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["opening_date"] = pd.to_datetime(data["opening_date"])
        data = data[data["trans_date"] >= data["opening_date"]]

        # Deduplicate on composite key, keeping the latest record.
        data = data.sort_values("trans_date", ascending=False)
        data = data.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")
        return data.reset_index(drop=True)

    # ------------------------------------------------------------------
    # Feature engineering
    # ------------------------------------------------------------------
    def calculate_rfm_metrics(self, df: pd.DataFrame) -> pd.DataFrame:
        """Per-store recency (days), frequency and monetary (per month)."""
        if df is None or df.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")

        grouped = data.groupby("store_id").agg(
            last_date=("trans_date", "max"),
            first_date=("trans_date", "min"),
            tx_count=("trans_date", "size"),
            total_amount=("amount", "sum"),
        ).reset_index()

        now = pd.Timestamp(datetime.now())
        span_days = (grouped["last_date"] - grouped["first_date"]).dt.days
        months = np.maximum(span_days.to_numpy(dtype=float) / 30.0, 1.0)

        result = pd.DataFrame(
            {
                "store_id": grouped["store_id"].to_numpy(),
                "recency": (now - grouped["last_date"]).dt.days.to_numpy(),
                "frequency": grouped["tx_count"].to_numpy(dtype=float) / months,
                "monetary": grouped["total_amount"].to_numpy(dtype=float) / months,
            }
        )
        return result[RFM_COLUMNS]

    def time_series_decomposition(self, df: pd.DataFrame) -> pd.DataFrame:
        """STL decomposition of each store's monthly transaction amount series."""
        if df is None or df.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)

        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["amount"])
        data["month"] = data["trans_date"].dt.to_period("M")

        monthly = data.groupby(["store_id", "month"])["amount"].sum()

        rows = []
        for store_id, series in monthly.groupby(level=0):
            s = series.droplevel(0)
            idx = pd.period_range(s.index.min(), s.index.max(), freq="M")
            values = s.reindex(idx, fill_value=0.0).to_numpy(dtype=float)
            trend, seasonal, residual = _stl_decompose(values, period=STL_PERIOD)
            rows.append(
                {
                    "store_id": store_id,
                    "trend": float(trend[-1]),
                    "seasonal": float(seasonal[-1]),
                    "residual": float(residual[-1]),
                }
            )
        return pd.DataFrame(rows, columns=DECOMP_COLUMNS)

    def generate_value_tags(self, rfm_df: pd.DataFrame, decomp_df: pd.DataFrame) -> pd.DataFrame:
        """Combine RFM metrics and STL trend level into a value_tag per store."""
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=TAG_COLUMNS)

        base = rfm_df[["store_id", "frequency", "monetary"]].copy()
        if decomp_df is not None and not decomp_df.empty:
            trend_part = decomp_df[["store_id", "trend"]]
            merged = base.merge(trend_part, on="store_id", how="left")
        else:
            merged = base.assign(trend=np.nan)

        monetary = merged["monetary"].to_numpy(dtype=float)
        trend = merged["trend"].to_numpy(dtype=float)
        frequency = merged["frequency"].to_numpy(dtype=float)
        freq_median = np.median(frequency)

        with np.errstate(divide="ignore", invalid="ignore"):
            ratio = np.where(monetary > 0, trend / monetary, 1.0)

        conditions = [
            ratio >= TREND_UP_RATIO,
            (ratio <= TREND_DOWN_RATIO) & (frequency < freq_median),
        ]
        choices = ["Growth High Value", "Potential High Value"]
        tags = np.select(conditions, choices, default="Stable High Value")

        return pd.DataFrame({"store_id": merged["store_id"].to_numpy(), "value_tag": tags})[TAG_COLUMNS]

    # ------------------------------------------------------------------
    # RFM segmentation
    # ------------------------------------------------------------------
    @staticmethod
    def _tier_scores(values, higher_is_better: bool) -> np.ndarray:
        """Score 1-3 by percentile rank: 3 = top tier, 1 = bottom tier."""
        series = pd.Series(np.asarray(values, dtype=float))
        series = series.fillna(-np.inf if higher_is_better else np.inf)
        ranking_values = series if higher_is_better else -series
        pct = ranking_values.rank(method="average", pct=True).to_numpy(dtype=float)
        low_cut, high_cut = RFM_TIER_QUANTILES
        return np.where(pct > high_cut, 3, np.where(pct > low_cut, 2, 1)).astype(int)

    def rfm_segmentation(self, rfm_df: pd.DataFrame) -> pd.DataFrame:
        """Score each RFM dimension 1-3 and map the high/low pattern to one of 8 segments."""
        df = rfm_df.copy()
        if df.empty:
            for col in ["R_score", "F_score", "M_score", "segment"]:
                df[col] = pd.Series(dtype=object)
            return df

        recency = pd.to_numeric(df["recency"], errors="coerce").to_numpy(dtype=float)
        frequency = pd.to_numeric(df["frequency"], errors="coerce").to_numpy(dtype=float)
        monetary = pd.to_numeric(df["monetary"], errors="coerce").to_numpy(dtype=float)

        r_score = self._tier_scores(recency, higher_is_better=False)
        f_score = self._tier_scores(frequency, higher_is_better=True)
        m_score = self._tier_scores(monetary, higher_is_better=True)

        df["R_score"] = r_score
        df["F_score"] = f_score
        df["M_score"] = m_score
        df["segment"] = [
            SEGMENT_MAP[(bool(r == 3), bool(f == 3), bool(m == 3))]
            for r, f, m in zip(r_score, f_score, m_score)
        ]
        return df.reset_index(drop=True)

    # ------------------------------------------------------------------
    # Full pipeline
    # ------------------------------------------------------------------
    def _empty_result(self) -> pd.DataFrame:
        columns = [
            "store_key", "store_id", "brand_name", "org_path", "private_domain_type",
            "a_value_type", "opening_date", "trans_date", "amount", "biz_id", "git_repo",
            "recency", "frequency", "monetary", "segment", "value_tag", "detail_link",
        ]
        return pd.DataFrame(columns=columns)

    def process_all(self) -> pd.DataFrame:
        """Run the whole pipeline; returns one row per transaction."""
        self._require_loaded()
        integrated = self.data_integration()
        if integrated.empty:
            return self._empty_result()

        cleaned = self._clean_data(integrated)
        if cleaned.empty:
            return self._empty_result()

        core = cleaned[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(core)
        rfm_seg = self.rfm_segmentation(rfm)
        decomp = self.time_series_decomposition(core)
        tags = self.generate_value_tags(rfm_seg, decomp)

        result = cleaned.merge(
            rfm_seg[["store_id", "recency", "frequency", "monetary", "segment"]],
            on="store_id",
            how="left",
        )
        result = result.merge(tags, on="store_id", how="left")

        date_strings = result["trans_date"].dt.strftime("%Y-%m-%d").tolist()
        result["detail_link"] = [
            REPO_URI_TEMPLATE.format(
                repo=repo, store_key=key, store_id=sid, date=date
            )
            for repo, key, sid, date in zip(
                result["git_repo"], result["store_key"], result["store_id"], date_strings
            )
        ]

        result = result.sort_values(["biz_id", "trans_date"]).reset_index(drop=True)
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        return result
