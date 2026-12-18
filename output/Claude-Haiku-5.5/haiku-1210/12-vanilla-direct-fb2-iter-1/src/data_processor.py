"""Data integration, cleansing, feature engineering, RFM segmentation and STL decomposition."""

from datetime import datetime

import numpy as np
import pandas as pd

DEFAULT_BRAND_NAME = "Unknown Brand"
DEFAULT_GIT_REPO = "unknown-repo"
TARGET_A_VALUE_TYPE = "High Value"
VALID_PRIVATE_DOMAIN_TYPES = ("Headquarters Direct", "Regional Focus")
STL_PERIOD = 12
GROWTH_RATIO = 1.05   # trend / monetary at or above this -> Growth High Value
STABLE_RATIO = 0.95   # trend / monetary at or above this -> Stable High Value

# Configurable RFM industry thresholds.
# Recency: days since last transaction (lower is better).
# Frequency: average transactions per month (higher is better).
# Monetary: average monthly transaction amount (higher is better).
RFM_THRESHOLDS = {
    "recency_high": 30,
    "recency_mid": 90,
    "frequency_high": 1.0,
    "frequency_mid": 0.5,
    "monetary_high": 2000.0,
    "monetary_mid": 800.0,
}

# Key: (R is high, F is high, M is high) where "high" means score 3.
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
SEGMENT_NAMES = list(SEGMENT_MAP.values())

STORE_REQUIRED = [
    "store_key",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "a_value_type",
    "opening_date",
]
SALES_REQUIRED = ["trans_date", "store_key", "amount", "biz_id"]
WAREHOUSE_REQUIRED = ["biz_id", "git_repo"]


# ----------------------------------------------------------------------------
# Numeric helpers (STL implemented with numpy only)
# ----------------------------------------------------------------------------

def _loess(y, x, window, xeval=None):
    """Local linear LOESS smoother with tricube weights."""
    y = np.asarray(y, dtype=float)
    x = np.asarray(x, dtype=float)
    xeval = x if xeval is None else np.asarray(xeval, dtype=float)
    n = y.size
    window = int(max(1, min(window, n)))
    out = np.empty(xeval.size, dtype=float)

    for j, x0 in enumerate(xeval):
        d = np.abs(x - x0)
        idx = np.argsort(d, kind="stable")[:window]
        h = d[idx].max()
        if h <= 0:
            h = 1.0
        h *= 1.0001
        u = np.clip(d[idx] / h, 0.0, 1.0)
        w = (1.0 - u ** 3) ** 3
        xs = x[idx]
        ys = y[idx]
        sw = w.sum()
        if sw <= 0:
            out[j] = ys.mean()
            continue
        if window < 3:
            out[j] = np.sum(w * ys) / sw
            continue
        mx = np.sum(w * xs) / sw
        my = np.sum(w * ys) / sw
        vx = np.sum(w * (xs - mx) ** 2)
        if vx <= 1e-12:
            out[j] = my
        else:
            slope = np.sum(w * (xs - mx) * (ys - my)) / vx
            out[j] = my + slope * (x0 - mx)
    return out


def _moving_average(a, w):
    """Centered moving average of length w with edge padding; output length equals input."""
    a = np.asarray(a, dtype=float)
    if w <= 1 or a.size == 0:
        return a.copy()
    pad_left = w // 2
    pad_right = w - 1 - pad_left
    padded = np.pad(a, (pad_left, pad_right), mode="edge")
    kernel = np.full(w, 1.0 / w)
    return np.convolve(padded, kernel, mode="valid")


def _odd(value):
    value = int(value)
    return value if value % 2 == 1 else value + 1


def _stl_decompose(y, period=STL_PERIOD, inner_iter=2, seasonal_window=7):
    """Simplified STL decomposition returning (trend, seasonal, residual) arrays."""
    y = np.asarray(y, dtype=float)
    n = y.size
    x = np.arange(n, dtype=float)

    if n < 2 * period:
        # Not enough history for a seasonal cycle: loess trend only.
        trend = _loess(y, x, window=min(n, 7))
        seasonal = np.zeros(n)
        residual = y - trend - seasonal
        return trend, seasonal, residual

    trend_window = _odd(np.ceil(1.5 * period / (1.0 - 1.5 / seasonal_window)))
    trend = np.zeros(n)
    seasonal = np.zeros(n)

    for _ in range(inner_iter):
        detrended = y - trend
        cycle = np.zeros(n)
        for k in range(period):
            idx = np.arange(k, n, period)
            if idx.size == 0:
                continue
            cycle[idx] = _loess(
                detrended[idx],
                idx.astype(float),
                window=min(seasonal_window, idx.size),
            )
        low = _moving_average(cycle, period)
        low = _moving_average(low, period)
        low = _moving_average(low, 3)
        seasonal = cycle - low
        trend = _loess(y - seasonal, x, window=trend_window)

    residual = y - trend - seasonal
    return trend, seasonal, residual


# ----------------------------------------------------------------------------
# Processor
# ----------------------------------------------------------------------------

class DataProcessor:
    """Runs the cleansing, feature engineering and segmentation pipeline."""

    def __init__(self):
        self._store_df = None
        self._sales_df = None
        self._warehouse_df = None

    # ----- loading -------------------------------------------------------

    def load_data(self, store_df, sales_df, warehouse_df):
        for name, frame, required in (
            ("store_df", store_df, STORE_REQUIRED),
            ("sales_df", sales_df, SALES_REQUIRED),
            ("warehouse_df", warehouse_df, WAREHOUSE_REQUIRED),
        ):
            if frame is None:
                raise ValueError(f"{name} must not be None")
            missing = [c for c in required if c not in frame.columns]
            if missing:
                raise ValueError(f"{name} is missing columns: {missing}")

        self._store_df = store_df.copy()
        self._sales_df = sales_df.copy()
        self._warehouse_df = warehouse_df.copy()

    def _require_loaded(self):
        if self._store_df is None or self._sales_df is None or self._warehouse_df is None:
            raise RuntimeError("No data loaded; call load_data() first")

    # ----- integration and cleansing ------------------------------------

    def data_integration(self):
        """Join, cleanse, filter and deduplicate the loaded tables."""
        self._require_loaded()

        # Store dimension: fill missing brand names and keep High Value stores
        # with the target private domain types.
        store = self._store_df.copy()
        brand = store["brand_name"]
        blank = brand.isna() | (brand.astype(str).str.strip() == "")
        store["brand_name"] = brand.where(~blank, DEFAULT_BRAND_NAME)
        store["opening_date"] = pd.to_datetime(store["opening_date"])
        store = store[
            (store["a_value_type"] == TARGET_A_VALUE_TYPE)
            & (store["private_domain_type"].isin(VALID_PRIVATE_DOMAIN_TYPES))
        ]
        store = store.drop_duplicates(subset=["store_key"], keep="first")

        # Sales detail: remove NULL amounts and abnormal (<=0) amounts.
        sales = self._sales_df.copy()
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales = sales.dropna(subset=["amount", "trans_date", "store_key"])
        sales = sales[sales["amount"] > 0]

        # Join sales with stores on store_key.
        store_cols = list(store.columns)
        if "store_id" in sales.columns and "store_id" in store_cols:
            store_cols.remove("store_id")
        merged = sales.merge(store[store_cols], on="store_key", how="inner")

        # Drop transactions earlier than the store opening date.
        merged = merged[merged["trans_date"] >= merged["opening_date"]]

        # Deduplicate on biz_id + trans_date + store_id, keeping the latest record.
        merged = merged.sort_values("trans_date", ascending=False, kind="mergesort")
        merged = merged.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")

        # Link with warehouse information via biz_id.
        warehouse = self._warehouse_df[["biz_id", "git_repo"]].drop_duplicates(subset=["biz_id"])
        merged = merged.merge(warehouse, on="biz_id", how="left")
        merged["git_repo"] = merged["git_repo"].fillna(DEFAULT_GIT_REPO)

        merged = merged.sort_values(["biz_id", "trans_date"], kind="mergesort")
        return merged.reset_index(drop=True)

    # ----- RFM -----------------------------------------------------------

    def calculate_rfm_metrics(self, df):
        """Per-store recency (days), frequency (transactions/month) and monetary (amount/month)."""
        cols = ["store_id", "recency", "frequency", "monetary"]
        if df is None or df.empty:
            return pd.DataFrame(columns=cols)

        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"])
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")
        d = d.dropna(subset=["store_id", "trans_date", "amount"])

        now = datetime.now()
        rows = []
        for store_id, group in d.groupby("store_id"):
            first = group["trans_date"].min()
            last = group["trans_date"].max()
            months = max(1.0, (last - first).days / 30)
            recency = max(0, (now - last.to_pydatetime()).days)
            frequency = len(group) / months
            monetary = float(group["amount"].sum()) / months
            rows.append(
                {
                    "store_id": store_id,
                    "recency": int(recency),
                    "frequency": float(frequency),
                    "monetary": float(monetary),
                }
            )
        return pd.DataFrame(rows, columns=cols)

    # ----- STL -----------------------------------------------------------

    def time_series_decomposition(self, df):
        """STL decomposition of each store's monthly transaction amount (latest component values)."""
        cols = ["store_id", "trend", "seasonal", "residual"]
        if df is None or df.empty:
            return pd.DataFrame(columns=cols)

        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"])
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")
        d = d.dropna(subset=["store_id", "trans_date", "amount"])

        rows = []
        for store_id, group in d.groupby("store_id"):
            monthly = (
                group.set_index("trans_date")["amount"]
                .sort_index()
                .resample("MS")
                .sum()
            )
            values = monthly.to_numpy(dtype=float)
            if values.size == 0:
                continue
            trend, seasonal, residual = _stl_decompose(values, STL_PERIOD)
            rows.append(
                {
                    "store_id": store_id,
                    "trend": float(trend[-1]),
                    "seasonal": float(seasonal[-1]),
                    "residual": float(residual[-1]),
                }
            )
        return pd.DataFrame(rows, columns=cols)

    # ----- value tags ----------------------------------------------------

    def generate_value_tags(self, rfm_df, decomp_df):
        """Tag each store by comparing STL trend level with its average monthly amount."""
        cols = ["store_id", "value_tag"]
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=cols)

        base = rfm_df[["store_id", "monetary"]].copy()
        if decomp_df is not None and not decomp_df.empty:
            base = base.merge(decomp_df[["store_id", "trend"]], on="store_id", how="left")
        else:
            base["trend"] = np.nan
        base["trend"] = base["trend"].fillna(base["monetary"])

        monetary = base["monetary"].to_numpy(dtype=float)
        trend = base["trend"].to_numpy(dtype=float)
        ratio = np.divide(
            trend,
            monetary,
            out=np.zeros_like(trend),
            where=monetary > 0,
        )
        tags = np.select(
            [ratio >= GROWTH_RATIO, ratio >= STABLE_RATIO],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return pd.DataFrame({"store_id": base["store_id"].values, "value_tag": tags}, columns=cols)

    # ----- RFM segmentation ---------------------------------------------

    def rfm_segmentation(self, rfm_df):
        """Score R/F/M into tiers 1-3 and assign one of the 8 segment types."""
        d = rfm_df.copy()
        th = RFM_THRESHOLDS

        recency = d["recency"].to_numpy(dtype=float)
        frequency = d["frequency"].to_numpy(dtype=float)
        monetary = d["monetary"].to_numpy(dtype=float)

        d["R_score"] = np.select(
            [recency <= th["recency_high"], recency <= th["recency_mid"]],
            [3, 2],
            default=1,
        ).astype(int)
        d["F_score"] = np.select(
            [frequency >= th["frequency_high"], frequency >= th["frequency_mid"]],
            [3, 2],
            default=1,
        ).astype(int)
        d["M_score"] = np.select(
            [monetary >= th["monetary_high"], monetary >= th["monetary_mid"]],
            [3, 2],
            default=1,
        ).astype(int)

        segments = []
        for r, f, m in zip(d["R_score"], d["F_score"], d["M_score"]):
            key = (bool(r == 3), bool(f == 3), bool(m == 3))
            segments.append(SEGMENT_MAP[key])
        d["segment"] = segments
        return d

    # ----- pipeline ------------------------------------------------------

    def process_all(self):
        """Run the full pipeline; returns one row per transaction."""
        df = self.data_integration()
        out_cols = list(df.columns) + [
            "recency",
            "frequency",
            "monetary",
            "segment",
            "value_tag",
            "detail_link",
        ]
        if df.empty:
            return pd.DataFrame(columns=out_cols)

        base = df[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(base)
        decomp = self.time_series_decomposition(base)
        tags = self.generate_value_tags(rfm, decomp)
        segmented = self.rfm_segmentation(rfm)

        store_level = segmented[["store_id", "recency", "frequency", "monetary", "segment"]].merge(
            tags, on="store_id", how="left"
        )

        result = df.merge(store_level, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        result["detail_link"] = [
            f"repo://{repo}/detail?store_id={sid}&date={dt:%Y-%m-%d}"
            for repo, sid, dt in zip(result["git_repo"], result["store_id"], result["trans_date"])
        ]
        result = result.sort_values(["biz_id", "trans_date"], kind="mergesort")
        return result.reset_index(drop=True)

    # ----- statistics and filtering -------------------------------------

    def segment_statistics(self, df):
        """Store-count and amount-contribution proportions per segment type."""
        cols = ["segment", "store_count", "store_ratio", "amount_total", "amount_ratio"]
        if df is None or df.empty:
            return pd.DataFrame(columns=cols)

        total_stores = df["store_id"].nunique()
        total_amount = float(df["amount"].sum())
        grouped = (
            df.groupby("segment")
            .agg(store_count=("store_id", "nunique"), amount_total=("amount", "sum"))
            .reindex(SEGMENT_NAMES, fill_value=0)
            .reset_index()
            .rename(columns={"index": "segment"})
        )
        grouped["store_ratio"] = grouped["store_count"] / total_stores if total_stores else 0.0
        grouped["amount_ratio"] = grouped["amount_total"] / total_amount if total_amount else 0.0
        return grouped[cols]

    def filter_by_segment(self, df, segment):
        """Return the rows of df belonging to the given segment type."""
        if df is None or df.empty:
            return pd.DataFrame(columns=df.columns if df is not None else [])
        target = str(segment).strip().lower()
        mask = df["segment"].astype(str).str.strip().str.lower() == target
        return df[mask].reset_index(drop=True)
