"""Data cleansing, feature engineering, RFM segmentation and value tagging."""

import numpy as np
import pandas as pd
from datetime import datetime

# Configurable industry thresholds
# Recency (days since last transaction): <= first value -> 3, <= second value -> 2, else 1
RECENCY_THRESHOLDS = (30, 90)
# Frequency (average transactions per month): >= second value -> 3, >= first value -> 2, else 1
FREQUENCY_THRESHOLDS = (3, 8)
# Monetary (average monthly transaction amount): >= second value -> 3, >= first value -> 2, else 1
MONETARY_THRESHOLDS = (500.0, 2000.0)

# Key: (R is high, F is high, M is high) -> segment name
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

PROCESSED_COLUMNS = [
    "store_key", "store_id", "brand_name", "org_path", "private_domain_type", "a_value_type",
    "opening_date", "biz_id", "trans_date", "amount", "git_repo",
    "recency", "frequency", "monetary", "segment", "value_tag", "detail_link",
]

HIGH_VALUE_LABEL = "high value"
DETAIL_LINK_BASE = "https://retail-analytics.local/detail"


def _norm_key(series):
    """Normalise a join key to a comparable string (handles int/float/str mismatches)."""
    def _one(v):
        if v is None or (isinstance(v, float) and np.isnan(v)):
            return None
        if isinstance(v, (float, np.floating)) and float(v).is_integer():
            return str(int(v))
        s = str(v).strip()
        if s.endswith(".0") and s[:-2].lstrip("-").isdigit():
            s = s[:-2]
        return s
    return series.map(_one)


def _loess(y, window):
    """Local weighted linear regression smoother (tricube weights), evaluated at each point."""
    y = np.asarray(y, dtype=float)
    n = len(y)
    if n == 0:
        return y.copy()
    window = max(1, min(int(window), n))
    x = np.arange(n, dtype=float)
    out = np.empty(n, dtype=float)
    for i in range(n):
        d = np.abs(x - i)
        idx = np.argsort(d, kind="stable")[:window]
        dd = d[idx]
        h = dd.max() + 1.0
        w = (1.0 - (dd / h) ** 3) ** 3
        yy = y[idx]
        dx = x[idx] - i
        sw = w.sum()
        if sw <= 0:
            out[i] = yy.mean()
            continue
        sx = (w * dx).sum()
        sxx = (w * dx * dx).sum()
        sy = (w * yy).sum()
        sxy = (w * dx * yy).sum()
        det = sw * sxx - sx * sx
        if abs(det) < 1e-12:
            out[i] = sy / sw
        else:
            out[i] = (sxx * sy - sx * sxy) / det
    return out


def _stl_decompose(y):
    """STL-style decomposition (inner loop of loess smoothing) returning trend, seasonal, residual arrays."""
    y = np.asarray(y, dtype=float)
    n = len(y)
    if n < 3:
        trend = np.full(n, y.mean() if n else 0.0)
        seasonal = np.zeros(n)
        return trend, seasonal, y - trend - seasonal

    period = min(12, max(2, n // 2))
    trend_window = min(n, 2 * period + 1)
    if trend_window % 2 == 0:
        trend_window -= 1
    trend_window = max(3, trend_window)

    trend = _loess(y, trend_window)
    seasonal = np.zeros(n)
    for _ in range(2):
        detrended = y - trend
        seasonal = np.zeros(n)
        for p in range(period):
            sub = detrended[p::period]
            seasonal[p::period] = _loess(sub, min(len(sub), 7))
        seasonal = seasonal - seasonal.mean()
        deseasonalized = y - seasonal
        trend = _loess(deseasonalized, trend_window)
    residual = y - trend - seasonal
    return trend, seasonal, residual


class DataProcessor:
    """Processes loaded store, sales and warehouse tables into analysis-ready data."""

    def __init__(self):
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None

    # ------------------------------------------------------------------ loading
    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()

    def _check_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise ValueError("No data loaded. Call load_data() first.")

    # ------------------------------------------------------ multi-table join
    def data_integration(self):
        """Join store dimension and sales on store_key, then sales with warehouse on biz_id.

        Retains only stores with a_value_type = 'High Value'. Returns all columns of the joined rows.
        """
        self._check_loaded()

        stores = self.store_df.copy()
        stores["brand_name"] = stores["brand_name"].replace("", np.nan).fillna("Unknown Brand")
        stores["opening_date"] = pd.to_datetime(stores["opening_date"])
        # Conditional filter: retain only stores with a_value_type = 'High Value'
        value_type = stores["a_value_type"].astype(str).str.strip().str.lower()
        stores = stores[value_type == HIGH_VALUE_LABEL].copy()
        stores["_sk"] = _norm_key(stores["store_key"])

        sales = self.sales_df.copy()
        sales = sales.drop(columns=["store_id", "store_key"], errors="ignore")
        sales["trans_date"] = pd.to_datetime(sales["trans_date"])
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales["_sk"] = _norm_key(self.sales_df.loc[sales.index, "store_key"])
        sales["_bk"] = _norm_key(sales["biz_id"])

        warehouse = self.warehouse_df.copy()
        warehouse["_bk"] = _norm_key(warehouse["biz_id"])
        warehouse = warehouse.drop(columns=["biz_id"], errors="ignore")
        warehouse = warehouse.drop_duplicates(subset=["_bk"], keep="first")

        joined = sales.merge(stores, on="_sk", how="inner")
        joined = joined.merge(warehouse, on="_bk", how="left")
        joined = joined.drop(columns=["_sk", "_bk"], errors="ignore")
        return joined.reset_index(drop=True)

    # ------------------------------------------------- cleansing and dedup
    def _cleanse(self, df):
        """Remove NULL amounts, abnormal transactions and duplicate composite keys."""
        if df.empty:
            return df.reset_index(drop=True)

        cleaned = df.dropna(subset=["amount"])
        # Outlier filtering
        cleaned = cleaned[(cleaned["amount"] > 0) & (cleaned["trans_date"] >= cleaned["opening_date"])]
        if cleaned.empty:
            return cleaned.reset_index(drop=True)

        # Deduplication on composite key, keeping latest trans_date (descending sort, first row)
        cleaned = cleaned.sort_values("trans_date", ascending=False, kind="mergesort")
        cleaned = cleaned.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")
        cleaned = cleaned.sort_values(["biz_id", "trans_date"], kind="mergesort").reset_index(drop=True)
        return cleaned

    # ------------------------------------------------------------ RFM metrics
    def calculate_rfm_metrics(self, df):
        """Per store: recency (days to now), frequency (transactions/month), monetary (amount/month)."""
        columns = ["store_id", "recency", "frequency", "monetary"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        d = df.copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"])
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")
        now = datetime.now()

        rows = []
        for store_id, g in d.groupby("store_id"):
            first = g["trans_date"].min()
            last = g["trans_date"].max()
            months = max((last - first).days / 30.0, 1.0)
            recency = max((now - last).days, 0)
            frequency = len(g) / months
            monetary = g["amount"].sum() / months
            rows.append(
                {
                    "store_id": store_id,
                    "recency": int(recency),
                    "frequency": float(frequency),
                    "monetary": float(monetary),
                }
            )
        return pd.DataFrame(rows, columns=columns)

    # ------------------------------------------------- time series decomposition
    def time_series_decomposition(self, df):
        """STL-style decomposition of each store's monthly transaction amount."""
        columns = ["store_id", "trend", "seasonal", "residual"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        d = df.copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"])
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")

        rows = []
        for store_id, g in d.groupby("store_id"):
            monthly = g.set_index("trans_date")["amount"].resample("MS").sum().sort_index()
            y = monthly.values.astype(float)
            trend, seasonal, residual = _stl_decompose(y)
            rows.append(
                {
                    "store_id": store_id,
                    "trend": float(trend[-1]),
                    "seasonal": float(seasonal[-1]),
                    "residual": float(residual[-1]),
                }
            )
        return pd.DataFrame(rows, columns=columns)

    # ------------------------------------------------------------ value tags
    def generate_value_tags(self, rfm_df, decomp_df):
        """Label each store with value_tag using RFM recency and STL trend."""
        columns = ["store_id", "value_tag"]
        if rfm_df is None or rfm_df.empty or decomp_df is None or decomp_df.empty:
            return pd.DataFrame(columns=columns)

        merged = rfm_df[["store_id", "recency", "monetary"]].merge(
            decomp_df[["store_id", "trend"]], on="store_id", how="inner"
        )
        recent = merged["recency"] <= RECENCY_THRESHOLDS[1]
        growth = merged["trend"] >= merged["monetary"]
        merged["value_tag"] = np.select(
            [recent & growth, recent],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return merged[columns].reset_index(drop=True)

    # ------------------------------------------------------------ segmentation
    def rfm_segmentation(self, rfm_df):
        """Add R_score, F_score, M_score (1-3) and segment label."""
        out = rfm_df.copy()
        rec = pd.to_numeric(out["recency"], errors="coerce").values
        freq = pd.to_numeric(out["frequency"], errors="coerce").values
        mon = pd.to_numeric(out["monetary"], errors="coerce").values

        r1, r2 = RECENCY_THRESHOLDS
        f1, f2 = FREQUENCY_THRESHOLDS
        m1, m2 = MONETARY_THRESHOLDS

        out["R_score"] = np.select([rec <= r1, rec <= r2], [3, 2], default=1).astype(int)
        out["F_score"] = np.select([freq >= f2, freq >= f1], [3, 2], default=1).astype(int)
        out["M_score"] = np.select([mon >= m2, mon >= m1], [3, 2], default=1).astype(int)

        keys = zip(
            (out["R_score"] == 3).tolist(),
            (out["F_score"] == 3).tolist(),
            (out["M_score"] == 3).tolist(),
        )
        out["segment"] = [SEGMENT_MAP[k] for k in keys]
        return out

    # ------------------------------------------------------------ full pipeline
    def process_all(self):
        """Run the whole pipeline; returns one row per transaction."""
        joined = self.data_integration()
        df = self._cleanse(joined)
        if df.empty:
            return pd.DataFrame(columns=PROCESSED_COLUMNS)

        metrics_input = df[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(metrics_input)
        decomp = self.time_series_decomposition(metrics_input)
        seg = self.rfm_segmentation(rfm)
        tags = self.generate_value_tags(rfm, decomp)

        result = df.merge(
            seg[["store_id", "recency", "frequency", "monetary", "segment"]],
            on="store_id",
            how="left",
        )
        result = result.merge(tags, on="store_id", how="left")

        result["trans_date"] = pd.to_datetime(result["trans_date"])
        date_str = result["trans_date"].dt.strftime("%Y-%m-%d")
        # detail_link: standard URL with every identifying field as a named query parameter;
        # trans_date is written as YYYY-MM-DD
        result["detail_link"] = (
            DETAIL_LINK_BASE
            + "?store_id=" + result["store_id"].astype(str)
            + "&store_key=" + result["store_key"].astype(str)
            + "&biz_id=" + result["biz_id"].astype(str)
            + "&trans_date=" + date_str
        )
        result = result.sort_values(["biz_id", "trans_date"], kind="mergesort").reset_index(drop=True)
        return result
