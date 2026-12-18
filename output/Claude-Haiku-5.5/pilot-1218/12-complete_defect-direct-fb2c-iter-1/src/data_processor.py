"""Data cleansing, feature engineering, RFM segmentation and STL decomposition."""

from datetime import datetime

import numpy as np
import pandas as pd

HIGH_VALUE_LABEL = "High Value"
DEFAULT_BRAND = "Unknown Brand"
DETAIL_LINK_SCHEME = "repo://"

# (high_cut, mid_cut). recency: score 3 if value <= high_cut, 2 if <= mid_cut.
# frequency / monetary: score 3 if value >= high_cut, 2 if >= mid_cut.
# None means the cut-off is derived from data quantiles.
DEFAULT_RFM_THRESHOLDS = {
    "recency": (30, 90),
    "frequency": (4, 2),
    "monetary": (None, None),
}

GROWTH_RATIO = 1.05
STABLE_RATIO = 0.95

# Keys: (R is high, F is high, M is high)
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


# ----------------------------------------------------------------------
# Join helpers
# ----------------------------------------------------------------------
def _normalize_key(series):
    """Normalize join key values so that 1, 1.0 and '1' compare equal."""
    numeric = pd.to_numeric(series, errors="coerce")
    if numeric.notna().all():
        return numeric.map(
            lambda x: str(int(x)) if float(x).is_integer() else str(x)
        )
    return series.astype(str).str.strip()


def _join(left, right, key, how):
    """Join two tables on a key, keeping left columns and avoiding suffix collisions."""
    left = left.copy().reset_index(drop=True)
    right = right.copy().reset_index(drop=True)
    overlap = [c for c in right.columns if c in left.columns and c != key]
    right = right.drop(columns=overlap)

    lk = "__join_key__"
    left[lk] = _normalize_key(left[key])
    right[lk] = _normalize_key(right[key])
    right = right.drop(columns=[key])
    merged = left.merge(right, on=lk, how=how)
    return merged.drop(columns=[lk]).reset_index(drop=True)


# ----------------------------------------------------------------------
# STL helpers (implemented with numpy only)
# ----------------------------------------------------------------------
def _loess_smooth(y, window):
    """Local linear LOESS smoother with tricube weights."""
    y = np.asarray(y, dtype=float)
    n = len(y)
    if n == 0:
        return y.copy()
    window = max(3, int(window))
    if window % 2 == 0:
        window += 1
    half = window // 2
    x = np.arange(n, dtype=float)
    out = np.empty(n, dtype=float)
    for i in range(n):
        lo = max(0, i - half)
        hi = min(n, i + half + 1)
        xs = x[lo:hi]
        ys = y[lo:hi]
        dist = np.abs(xs - i)
        dmax = dist.max()
        if dmax == 0 or len(xs) < 2:
            out[i] = ys.mean()
            continue
        u = dist / (dmax + 1e-9)
        w = (1.0 - u ** 3) ** 3
        if w.sum() <= 0:
            out[i] = ys.mean()
            continue
        sw = np.sqrt(w)
        design = np.column_stack([np.ones_like(xs), xs - i])
        try:
            beta = np.linalg.lstsq(design * sw[:, None], ys * sw, rcond=None)[0]
            out[i] = beta[0]
        except np.linalg.LinAlgError:
            out[i] = np.average(ys, weights=w)
    return out


def _stl_decompose(y, period=None, inner=2):
    """Simplified STL decomposition: returns (trend, seasonal, residual) arrays."""
    y = np.asarray(y, dtype=float)
    n = len(y)
    if n < 4:
        trend = y.copy()
        seasonal = np.zeros(n)
        residual = y - trend - seasonal
        return trend, seasonal, residual

    if period is None:
        period = 12 if n >= 24 else max(2, n // 2)
    period = max(2, min(int(period), n // 2))

    trend_window = period if period % 2 == 1 else period + 1
    trend_window = max(3, trend_window)

    seasonal = np.zeros(n)
    trend = np.zeros(n)
    for _ in range(inner):
        deseason = y - seasonal
        trend = _loess_smooth(deseason, trend_window)
        detrend = y - trend
        cycle = np.array([detrend[k::period].mean() for k in range(period)])
        cycle = cycle - cycle.mean()
        seasonal = cycle[np.arange(n) % period]
    residual = y - trend - seasonal
    return trend, seasonal, residual


# ----------------------------------------------------------------------
class DataProcessor:
    """Runs the integration, cleansing, feature engineering and segmentation pipeline."""

    def __init__(self, rfm_thresholds=None):
        self.rfm_thresholds = dict(DEFAULT_RFM_THRESHOLDS)
        if rfm_thresholds:
            self.rfm_thresholds.update(rfm_thresholds)
        self._store_df = None
        self._sales_df = None
        self._warehouse_df = None

    # ------------------------------------------------------------------
    def load_data(self, store_df, sales_df, warehouse_df):
        self._store_df = store_df.copy()
        self._sales_df = sales_df.copy()
        self._warehouse_df = warehouse_df.copy()

    # ------------------------------------------------------------------
    def data_integration(self):
        """Join the loaded tables and keep only High Value stores (all columns kept)."""
        if self._store_df is None or self._sales_df is None or self._warehouse_df is None:
            raise ValueError("No data loaded. Call load_data() first.")

        store = self._store_df.copy()
        store = store[store["a_value_type"] == HIGH_VALUE_LABEL]

        sales = self._sales_df.copy()
        warehouse = self._warehouse_df.copy()

        # Sales detail is linked with the store dimension via store_key,
        # then with the warehouse information via biz_id (sales rows preserved).
        merged = _join(sales, store, "store_key", how="inner")
        merged = _join(merged, warehouse, "biz_id", how="left")
        return merged.reset_index(drop=True)

    # ------------------------------------------------------------------
    def cleanse_data(self, df):
        """Missing value handling, outlier filtering and deduplication."""
        if df is None or df.empty:
            return pd.DataFrame(columns=list(df.columns) if df is not None else [])

        data = df.copy()
        if "brand_name" not in data.columns:
            data["brand_name"] = DEFAULT_BRAND
        data["brand_name"] = data["brand_name"].replace("", np.nan).fillna(DEFAULT_BRAND)

        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["amount"])
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data = data.dropna(subset=["trans_date"])

        # Outlier filtering
        data = data[data["amount"] > 0]
        if "opening_date" in data.columns:
            data["opening_date"] = pd.to_datetime(data["opening_date"], errors="coerce")
            valid_date = data["opening_date"].isna() | (data["trans_date"] >= data["opening_date"])
            data = data[valid_date]

        # Deduplication on composite key, keeping the latest record
        data = data.sort_values("trans_date", ascending=False, kind="mergesort")
        data = data.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")
        data = data.sort_values(["biz_id", "trans_date"], kind="mergesort").reset_index(drop=True)
        return data

    # ------------------------------------------------------------------
    def calculate_rfm_metrics(self, df):
        """Return one row per store: store_id, recency, frequency, monetary."""
        cols = ["store_id", "recency", "frequency", "monetary"]
        if df is None or df.empty:
            return pd.DataFrame(columns=cols)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["amount"])
        if data.empty:
            return pd.DataFrame(columns=cols)

        now = pd.Timestamp(datetime.now())
        agg = (
            data.groupby("store_id")
            .agg(
                first_date=("trans_date", "min"),
                last_date=("trans_date", "max"),
                txn_count=("amount", "size"),
                total_amount=("amount", "sum"),
            )
            .reset_index()
        )
        months = ((agg["last_date"] - agg["first_date"]).dt.days / 30.0).clip(lower=1.0)
        result = pd.DataFrame(
            {
                "store_id": agg["store_id"],
                "recency": (now - agg["last_date"]).dt.days.astype(int),
                "frequency": agg["txn_count"] / months,
                "monetary": agg["total_amount"] / months,
            }
        )
        return result.reset_index(drop=True)

    # ------------------------------------------------------------------
    def time_series_decomposition(self, df):
        """Return one row per store with the latest trend, seasonal and residual values."""
        cols = ["store_id", "trend", "seasonal", "residual"]
        if df is None or df.empty:
            return pd.DataFrame(columns=cols)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["amount"])

        records = []
        for store_id, g in data.groupby("store_id"):
            monthly = g.groupby(g["trans_date"].dt.to_period("M"))["amount"].sum()
            full_index = pd.period_range(monthly.index.min(), monthly.index.max(), freq="M")
            monthly = monthly.reindex(full_index, fill_value=0.0)
            y = monthly.to_numpy(dtype=float)
            trend, seasonal, residual = _stl_decompose(y)
            records.append(
                {
                    "store_id": store_id,
                    "trend": float(trend[-1]),
                    "seasonal": float(seasonal[-1]),
                    "residual": float(residual[-1]),
                }
            )
        return pd.DataFrame(records, columns=cols)

    # ------------------------------------------------------------------
    def generate_value_tags(self, rfm_df, decomp_df):
        """Return one row per store with value_tag."""
        cols = ["store_id", "value_tag"]
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=cols)

        merged = rfm_df[["store_id", "monetary"]].merge(
            decomp_df[["store_id", "trend"]], on="store_id", how="left"
        )
        merged["trend"] = merged["trend"].fillna(0.0).astype(float)
        monetary = merged["monetary"].astype(float)

        ratio = pd.Series(0.0, index=merged.index)
        valid = monetary > 0
        ratio[valid] = merged.loc[valid, "trend"] / monetary[valid]

        tags = np.select(
            [ratio >= GROWTH_RATIO, ratio >= STABLE_RATIO],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return pd.DataFrame({"store_id": merged["store_id"].to_numpy(), "value_tag": tags})

    # ------------------------------------------------------------------
    def _score(self, values, key, higher_better):
        high_cut, mid_cut = self.rfm_thresholds.get(key, (None, None))
        v = values.astype(float)
        if high_cut is None:
            high_cut = float(v.quantile(0.67 if higher_better else 0.33))
        if mid_cut is None:
            mid_cut = float(v.quantile(0.33 if higher_better else 0.67))
        if higher_better:
            scores = np.where(v >= high_cut, 3, np.where(v >= mid_cut, 2, 1))
        else:
            scores = np.where(v <= high_cut, 3, np.where(v <= mid_cut, 2, 1))
        return pd.Series(scores.astype(int), index=values.index)

    def rfm_segmentation(self, rfm_df):
        """Add R_score, F_score, M_score and segment columns."""
        out = rfm_df.copy()
        if out.empty:
            out["R_score"] = pd.Series(dtype="int64")
            out["F_score"] = pd.Series(dtype="int64")
            out["M_score"] = pd.Series(dtype="int64")
            out["segment"] = pd.Series(dtype="object")
            return out

        out["R_score"] = self._score(out["recency"], "recency", higher_better=False)
        out["F_score"] = self._score(out["frequency"], "frequency", higher_better=True)
        out["M_score"] = self._score(out["monetary"], "monetary", higher_better=True)

        segments = []
        for r, f, m in zip(out["R_score"].tolist(), out["F_score"].tolist(), out["M_score"].tolist()):
            segments.append(SEGMENT_MAP[(r == 3, f == 3, m == 3)])
        out["segment"] = segments
        return out

    # ------------------------------------------------------------------
    def process_all(self):
        """Run the whole pipeline; returns one row per transaction."""
        integrated = self.cleanse_data(self.data_integration())
        extra_cols = ["recency", "frequency", "monetary", "R_score", "F_score", "M_score",
                      "segment", "value_tag", "detail_link"]
        if integrated.empty:
            return pd.DataFrame(columns=list(integrated.columns) + extra_cols)

        base = integrated[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(base)
        decomp = self.time_series_decomposition(base)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        store_level = seg[
            ["store_id", "recency", "frequency", "monetary", "R_score", "F_score", "M_score", "segment"]
        ].merge(tags, on="store_id", how="left")

        result = integrated.merge(store_level, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        date_str = result["trans_date"].dt.strftime("%Y-%m-%d")
        repo = result["git_repo"].fillna("").astype(str) if "git_repo" in result.columns \
            else pd.Series("", index=result.index)
        result["detail_link"] = (
            DETAIL_LINK_SCHEME + repo
            + "/detail?store_id=" + result["store_id"].astype(str)
            + "&date=" + date_str
        )
        return result.reset_index(drop=True)
