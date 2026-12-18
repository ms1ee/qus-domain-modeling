"""Data cleansing, feature engineering, RFM segmentation and STL-based analysis."""

import numpy as np
import pandas as pd
from datetime import datetime

HIGH_VALUE_TYPE = "High Value"
UNKNOWN_BRAND = "Unknown Brand"
RELEVANT_PRIVATE_DOMAIN_TYPES = ["Community", "Mini Program", "Official Account"]
DEDUP_KEYS = ["biz_id", "trans_date", "store_id"]
SEASONAL_PERIOD = 12
TREND_GROWTH_RATIO = 0.05
DETAIL_LINK_BASE = "https://retail-repo.example.com"

# Score 3 = high tier, 2 = medium tier, 1 = low tier.
# recency_days: score 3 if recency <= first value, 2 if <= second value, else 1.
# frequency / monetary: score 3 if >= first value, 2 if >= second value, else 1.
DEFAULT_RFM_THRESHOLDS = {
    "recency_days": (90, 180),
    "frequency": (1.0, 0.5),       # average monthly transactions
    "monetary": (3000.0, 1500.0),  # average monthly transaction amount
}

# Keys: (recency high, frequency high, monetary high)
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

RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
DECOMP_COLUMNS = ["store_id", "trend", "seasonal", "residual"]
TAG_COLUMNS = ["store_id", "value_tag"]
PROCESSED_COLUMNS = [
    "store_key", "store_id", "brand_name", "org_path", "private_domain_type",
    "opening_date", "a_value_type", "trans_date", "amount", "biz_id", "git_repo",
    "recency", "frequency", "monetary", "segment", "value_tag", "detail_link",
]


def _loess(x, y, xout, q):
    """Local linear LOESS smoother with tricube weights using the q nearest points."""
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    xout = np.asarray(xout, dtype=float)
    n = len(x)
    q = int(min(max(q, 1), n))
    out = np.empty(len(xout), dtype=float)
    for i, x0 in enumerate(xout):
        d = np.abs(x - x0)
        order = np.argsort(d, kind="mergesort")[:q]
        dn = d[order]
        h = dn.max()
        if h > 0:
            w = (1.0 - (dn / h) ** 3) ** 3
        else:
            w = np.ones(q)
        w = np.clip(w, 0.0, None)
        dx = x[order] - x0
        yy = y[order]
        W = w.sum()
        if W <= 0:
            out[i] = yy.mean()
            continue
        Sx = (w * dx).sum()
        Sxx = (w * dx * dx).sum()
        Sy = (w * yy).sum()
        Sxy = (w * dx * yy).sum()
        den = W * Sxx - Sx * Sx
        if abs(den) < 1e-12 * max(1.0, W * W):
            out[i] = Sy / W
        else:
            out[i] = (Sxx * Sy - Sx * Sxy) / den
    return out


def _next_odd(v):
    v = int(v)
    return v if v % 2 == 1 else v + 1


def _norm_key(series):
    """Normalize identifier/categorical columns to stripped strings so joins match reliably."""
    return series.astype(str).str.strip()


class DataProcessor:
    """Loads source tables, cleanses them and runs the analytics pipeline."""

    def __init__(self, rfm_thresholds=None, relevant_private_domain_types=None):
        self._store_df = None
        self._sales_df = None
        self._warehouse_df = None
        self.rfm_thresholds = dict(DEFAULT_RFM_THRESHOLDS)
        if rfm_thresholds:
            self.rfm_thresholds.update(rfm_thresholds)
        self.relevant_types = list(relevant_private_domain_types or RELEVANT_PRIVATE_DOMAIN_TYPES)

    # ------------------------------------------------------------------ loading
    def load_data(self, store_df, sales_df, warehouse_df):
        for name, df in (("store_df", store_df), ("sales_df", sales_df), ("warehouse_df", warehouse_df)):
            if not isinstance(df, pd.DataFrame):
                raise TypeError(f"{name} must be a pandas DataFrame")
        self._store_df = store_df.copy()
        self._sales_df = sales_df.copy()
        self._warehouse_df = warehouse_df.copy()

    def _ensure_loaded(self):
        if self._store_df is None or self._sales_df is None or self._warehouse_df is None:
            raise RuntimeError("No data loaded. Call load_data() first.")

    # ------------------------------------------------------- integration/cleanse
    def data_integration(self):
        """Join, cleanse, filter and deduplicate the loaded tables."""
        self._ensure_loaded()

        store = self._store_df.copy()
        store["store_key"] = _norm_key(store["store_key"])
        store["store_id"] = _norm_key(store["store_id"])
        store["brand_name"] = store["brand_name"].replace("", np.nan).fillna(UNKNOWN_BRAND)
        store["private_domain_type"] = _norm_key(store["private_domain_type"])
        store["a_value_type"] = _norm_key(store["a_value_type"])
        store["opening_date"] = pd.to_datetime(store["opening_date"], errors="coerce")
        store = store[
            (store["a_value_type"] == HIGH_VALUE_TYPE)
            & (store["private_domain_type"].isin(self.relevant_types))
        ]
        store = store.drop_duplicates(subset=["store_key"])

        sales = self._sales_df.copy()
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales.dropna(subset=["amount"])
        sales = sales[sales["amount"] > 0]
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales = sales.dropna(subset=["trans_date"])
        sales["store_key"] = _norm_key(sales["store_key"])
        sales["biz_id"] = _norm_key(sales["biz_id"])
        # The store dimension table is the authoritative source of store_id.
        sales = sales.drop(columns=["store_id"], errors="ignore")

        # Join store dimension and sales detail via store_key (many sales rows per store).
        merged = sales.merge(store, on="store_key", how="inner", validate="many_to_one")
        merged = merged[merged["trans_date"] >= merged["opening_date"]]

        # Join sales detail with warehouse information via biz_id.
        warehouse = self._warehouse_df.copy()
        warehouse["biz_id"] = _norm_key(warehouse["biz_id"])
        warehouse = warehouse.drop_duplicates(subset=["biz_id"])
        merged = merged.merge(warehouse, on="biz_id", how="inner", validate="many_to_one")

        # Keep the latest record per composite key (sorted by trans_date descending, first row kept).
        merged = merged.sort_values("trans_date", ascending=False, kind="mergesort")
        merged = merged.drop_duplicates(subset=DEDUP_KEYS, keep="first")
        merged = merged.sort_values(["biz_id", "trans_date"], kind="mergesort").reset_index(drop=True)
        return merged

    # ----------------------------------------------------------------- RFM
    def calculate_rfm_metrics(self, df):
        """One row per store: recency (days), frequency and monetary (per month)."""
        columns = RFM_COLUMNS
        if df is None or len(df) == 0:
            return pd.DataFrame(columns=columns)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["trans_date", "amount"])
        if data.empty:
            return pd.DataFrame(columns=columns)

        now = pd.Timestamp(datetime.now())
        grouped = data.groupby("store_id").agg(
            first_date=("trans_date", "min"),
            last_date=("trans_date", "max"),
            tx_count=("amount", "size"),
            total_amount=("amount", "sum"),
        ).reset_index()

        span_days = (grouped["last_date"] - grouped["first_date"]).dt.days.to_numpy(dtype=float)
        months = np.maximum(span_days / 30.0, 1.0)

        result = pd.DataFrame({
            "store_id": grouped["store_id"].to_numpy(),
            "recency": np.maximum((now - grouped["last_date"]).dt.days.to_numpy(), 0).astype(int),
            "frequency": grouped["tx_count"].to_numpy(dtype=float) / months,
            "monetary": grouped["total_amount"].to_numpy(dtype=float) / months,
        })
        return result[columns]

    # ------------------------------------------------------------ STL
    def _stl(self, y, period=SEASONAL_PERIOD, inner=2):
        """Simplified STL decomposition (inner loop with cycle-subseries LOESS and low-pass filter)."""
        n = len(y)
        x = np.arange(n, dtype=float)
        trend_win = _next_odd(np.ceil(1.5 * period / (1 - 1.5 / 7)))
        trend = np.zeros(n)
        seasonal = np.zeros(n)
        for _ in range(inner):
            detrended = y - trend
            cycle = np.zeros(n)
            for k in range(period):
                idx = np.arange(k, n, period)
                if len(idx) == 0:
                    continue
                sub = detrended[idx]
                m = len(sub)
                xs = np.arange(m, dtype=float)
                smooth = _loess(xs, sub, np.arange(-1, m + 1, dtype=float), q=min(7, m))
                cycle[idx] = smooth[1:m + 1]
            low = pd.Series(cycle).rolling(period, center=True, min_periods=1).mean()
            low = low.rolling(period, center=True, min_periods=1).mean()
            low = low.rolling(3, center=True, min_periods=1).mean().to_numpy()
            seasonal = cycle - low
            deseason = y - seasonal
            trend = _loess(x, deseason, x, q=trend_win)
        residual = y - trend - seasonal
        return trend, seasonal, residual

    def _decompose_series(self, y):
        n = len(y)
        if n == 0:
            return 0.0, 0.0, 0.0
        if n == 1:
            return float(y[0]), 0.0, 0.0
        if n < 2 * SEASONAL_PERIOD:
            x = np.arange(n, dtype=float)
            trend = _loess(x, y, x, q=min(n, max(2, n // 2)))
            seasonal = np.zeros(n)
            residual = y - trend
        else:
            trend, seasonal, residual = self._stl(y, SEASONAL_PERIOD)
        return float(trend[-1]), float(seasonal[-1]), float(residual[-1])

    def time_series_decomposition(self, df):
        """Decompose each store's monthly transaction amount; one row per store."""
        if df is None or len(df) == 0:
            return pd.DataFrame(columns=DECOMP_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["trans_date", "amount"])

        rows = []
        for store_id, group in data.groupby("store_id"):
            monthly = (
                group.set_index("trans_date")["amount"]
                .sort_index()
                .resample("MS")
                .sum()
            )
            values = monthly.to_numpy(dtype=float)
            trend, seasonal, residual = self._decompose_series(values)
            rows.append({
                "store_id": store_id,
                "trend": trend,
                "seasonal": seasonal,
                "residual": residual,
            })
        return pd.DataFrame(rows, columns=DECOMP_COLUMNS)

    # ------------------------------------------------------------ value tags
    def generate_value_tags(self, rfm_df, decomp_df):
        """Combine RFM monetary value and STL trend into value_tag per store."""
        if rfm_df is None or decomp_df is None or len(rfm_df) == 0 or len(decomp_df) == 0:
            return pd.DataFrame(columns=TAG_COLUMNS)

        merged = rfm_df[["store_id", "monetary"]].merge(
            decomp_df[["store_id", "trend"]], on="store_id", how="inner"
        )
        if merged.empty:
            return pd.DataFrame(columns=TAG_COLUMNS)

        monetary = merged["monetary"].to_numpy(dtype=float)
        trend = merged["trend"].to_numpy(dtype=float)
        denom = np.where(np.abs(monetary) > 1e-9, monetary, np.nan)
        ratio = np.nan_to_num(trend / denom, nan=0.0, posinf=0.0, neginf=0.0)

        tags = np.select(
            [ratio > TREND_GROWTH_RATIO, ratio >= -TREND_GROWTH_RATIO],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return pd.DataFrame({"store_id": merged["store_id"].to_numpy(), "value_tag": tags})

    # ------------------------------------------------------------ segmentation
    def rfm_segmentation(self, rfm_df):
        """Score R/F/M in tiers 1-3 and assign one of 8 segment types."""
        out = rfm_df.copy()
        if out.empty:
            for col in ["R_score", "F_score", "M_score"]:
                out[col] = pd.Series(dtype=int)
            out["segment"] = pd.Series(dtype=object)
            return out

        th = self.rfm_thresholds
        rec = out["recency"].to_numpy(dtype=float)
        freq = out["frequency"].to_numpy(dtype=float)
        mon = out["monetary"].to_numpy(dtype=float)

        r_t1, r_t2 = th["recency_days"]
        f_t1, f_t2 = th["frequency"]
        m_t1, m_t2 = th["monetary"]

        r_score = np.select([rec <= r_t1, rec <= r_t2], [3, 2], default=1).astype(int)
        f_score = np.select([freq >= f_t1, freq >= f_t2], [3, 2], default=1).astype(int)
        m_score = np.select([mon >= m_t1, mon >= m_t2], [3, 2], default=1).astype(int)

        keys = zip(r_score == 3, f_score == 3, m_score == 3)
        out["R_score"] = r_score
        out["F_score"] = f_score
        out["M_score"] = m_score
        out["segment"] = [SEGMENT_MAP[(bool(r), bool(f), bool(m))] for r, f, m in keys]
        return out

    # ------------------------------------------------------------ pipeline
    def process_all(self):
        """Run the full pipeline; one row per transaction."""
        integrated = self.data_integration()
        if integrated.empty:
            return pd.DataFrame(columns=PROCESSED_COLUMNS)

        metrics_input = integrated[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(metrics_input)
        decomp = self.time_series_decomposition(metrics_input)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        result = integrated.merge(
            seg[["store_id", "recency", "frequency", "monetary", "segment"]],
            on="store_id", how="left",
        )
        result = result.merge(tags, on="store_id", how="left")

        # Data detail link: https URI with the warehouse code, store ID and transaction date
        # (YYYY-MM-DD) filled into the path.
        dates = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = (
            DETAIL_LINK_BASE
            + "/" + result["git_repo"].astype(str)
            + "/stores/" + result["store_id"].astype(str)
            + "/transactions/" + dates
        )
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        return result[PROCESSED_COLUMNS].reset_index(drop=True)
