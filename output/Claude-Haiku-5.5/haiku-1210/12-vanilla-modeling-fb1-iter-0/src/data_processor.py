"""Data integration, cleansing, feature engineering, STL decomposition and RFM segmentation."""

from datetime import datetime

import numpy as np
import pandas as pd


HIGH_VALUE_LABEL = "High Value"
VALID_PRIVATE_DOMAIN_TYPES = ("Headquarters Direct", "Regional Focus")
UNKNOWN_BRAND = "Unknown Brand"
DEDUP_KEYS = ["biz_id", "trans_date", "store_id"]
STL_PERIOD = 12

# Configurable industry thresholds.
# Recency (days since last transaction): lower is better -> score 3 if <= high, 2 if <= medium, else 1.
# Frequency / Monetary: higher is better -> score 3 if >= high, 2 if >= medium, else 1.
DEFAULT_RFM_THRESHOLDS = {
    "recency": {"high": 90, "medium": 180},
    "frequency": {"high": 1.0, "medium": 0.5},
    "monetary": {"high": 2500.0, "medium": 1200.0},
}

# (R is high, F is high, M is high) -> segment name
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

RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
DECOMP_COLUMNS = ["store_id", "trend", "seasonal", "residual"]


def _odd(value):
    value = int(value)
    return value if value % 2 == 1 else value + 1


def _loess(values, span):
    """Local linear loess smoothing over an equally spaced series (tricube weights)."""
    y = np.asarray(values, dtype=float)
    n = len(y)
    if n < 3:
        return y.copy()
    span = int(min(max(span, 3), n))
    x = np.arange(n, dtype=float)
    out = np.empty(n)
    for i in range(n):
        d = np.abs(x - i)
        idx = np.argsort(d, kind="stable")[:span]
        h = d[idx].max() + 1.0
        w = (1.0 - (d[idx] / h) ** 3) ** 3
        sw = np.sqrt(np.clip(w, 0.0, None))
        design = np.column_stack([np.ones(span), x[idx] - i]) * sw[:, None]
        target = y[idx] * sw
        beta = np.linalg.lstsq(design, target, rcond=None)[0]
        out[i] = beta[0]
    return out


def _moving_average(values, window):
    values = np.asarray(values, dtype=float)
    if len(values) < window:
        return np.array([], dtype=float)
    return np.convolve(values, np.ones(window) / window, mode="valid")


def stl_decompose(values, period=STL_PERIOD, inner_iter=2, seasonal_span=7):
    """
    Simplified STL (Seasonal-Trend decomposition using Loess) implemented with numpy.
    Returns a dict with arrays 'trend', 'seasonal', 'residual' of the same length as input.
    """
    y = np.asarray(values, dtype=float)
    n = len(y)
    if n == 0:
        return {"trend": np.array([]), "seasonal": np.array([]), "residual": np.array([])}
    if n < 4:
        trend = np.full(n, y.mean())
        seasonal = np.zeros(n)
        return {"trend": trend, "seasonal": seasonal, "residual": y - trend - seasonal}

    period = max(2, min(int(period), n // 2))
    trend_span = _odd(min(n, max(3, int(np.ceil(1.5 * period)))))
    trend = np.zeros(n)
    seasonal = np.zeros(n)

    for _ in range(inner_iter):
        detrended = y - trend
        # Cycle-subseries smoothing
        cycle = np.empty(n)
        for k in range(period):
            pos = np.arange(k, n, period)
            sub = detrended[pos]
            if len(sub) >= 3:
                cycle[pos] = _loess(sub, _odd(seasonal_span))
            else:
                cycle[pos] = sub.mean()
        # Low-pass filter of the cycle-subseries smooth
        low = _moving_average(cycle, period)
        low = _moving_average(low, period)
        low = _moving_average(low, 3)
        if len(low) >= 2:
            low_full = np.interp(np.arange(n), np.arange(len(low)) + period, low)
        else:
            low_full = np.full(n, cycle.mean())
        seasonal = cycle - low_full
        # Trend smoothing on the deseasonalized series
        trend = _loess(y - seasonal, trend_span)

    residual = y - trend - seasonal
    return {"trend": trend, "seasonal": seasonal, "residual": residual}


class DataProcessor:
    """Runs the full analytics pipeline on loaded store, sales and warehouse tables."""

    def __init__(self, rfm_thresholds=None):
        self.thresholds = {k: dict(v) for k, v in DEFAULT_RFM_THRESHOLDS.items()}
        if rfm_thresholds:
            for key, value in rfm_thresholds.items():
                if key in self.thresholds:
                    self.thresholds[key].update(value)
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

    # ------------------------------------------------------- integration/cleansing
    @staticmethod
    def _fill_brand(value):
        if pd.isna(value) or str(value).strip() == "":
            return UNKNOWN_BRAND
        return value

    def data_integration(self):
        """Cleanse, join and filter the loaded tables; returns one row per deduplicated transaction."""
        self._check_loaded()
        store = self.store_df.copy()
        sales = self.sales_df.copy()
        wh = self.warehouse_df.copy()

        # Missing value handling on store dimension
        store["brand_name"] = store["brand_name"].apply(self._fill_brand)
        store["opening_date"] = pd.to_datetime(store["opening_date"], errors="coerce")
        store["a_value_type"] = store["a_value_type"].astype(str).str.strip()
        store["private_domain_type"] = store["private_domain_type"].astype(str).str.strip()

        # Conditional filtering on stores
        store_f = store[
            (store["a_value_type"] == HIGH_VALUE_LABEL)
            & (store["private_domain_type"].isin(VALID_PRIVATE_DOMAIN_TYPES))
        ]

        # Missing value handling and outlier filtering on sales
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales[sales["amount"].notna()]
        sales = sales[sales["amount"] > 0]
        sales = sales[sales["trans_date"].notna()]
        sales = sales.drop(columns=["store_id"], errors="ignore")

        # Join store dimension and sales via store_key
        merged = sales.merge(store_f, on="store_key", how="inner")
        # Drop transactions earlier than store opening date
        merged = merged[merged["trans_date"] >= merged["opening_date"]]

        # Join warehouse information via biz_id
        wh = wh.drop_duplicates(subset=["biz_id"])
        merged = merged.merge(wh[["biz_id", "git_repo"]], on="biz_id", how="inner")

        # Deduplication: keep latest record per composite key
        merged = merged.sort_values("trans_date", ascending=False, kind="mergesort")
        merged = merged.drop_duplicates(subset=DEDUP_KEYS, keep="first")
        merged = merged.sort_values(["biz_id", "trans_date"], kind="mergesort")
        return merged.reset_index(drop=True)

    # ----------------------------------------------------------------- helpers
    @staticmethod
    def _prepare_sales(df):
        if df is None or len(df) == 0:
            return pd.DataFrame(columns=["store_id", "trans_date", "amount"])
        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"], errors="coerce")
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")
        d = d.dropna(subset=["store_id", "trans_date", "amount"])
        return d.reset_index(drop=True)

    # --------------------------------------------------------------- RFM metrics
    def calculate_rfm_metrics(self, df):
        """One row per store: store_id, recency (days), frequency (avg monthly txns), monetary (avg monthly amount)."""
        now = datetime.now()
        d = self._prepare_sales(df)
        if d.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        g = (
            d.groupby("store_id")
            .agg(
                first_date=("trans_date", "min"),
                last_date=("trans_date", "max"),
                txn_count=("amount", "size"),
                total_amount=("amount", "sum"),
            )
            .reset_index()
        )
        span_days = (g["last_date"] - g["first_date"]).dt.days.to_numpy(dtype=float)
        months = np.maximum(span_days / 30.0, 1.0)
        recency = (now - g["last_date"]).dt.days.to_numpy(dtype=int)

        return pd.DataFrame({
            "store_id": g["store_id"].to_numpy(),
            "recency": recency.astype(int),
            "frequency": g["txn_count"].to_numpy(dtype=float) / months,
            "monetary": g["total_amount"].to_numpy(dtype=float) / months,
        }, columns=RFM_COLUMNS)

    # ----------------------------------------------------- STL decomposition
    def time_series_decomposition(self, df):
        """One row per store: latest trend, seasonal and residual components of monthly amounts."""
        d = self._prepare_sales(df)
        if d.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)

        d["month"] = d["trans_date"].dt.to_period("M")
        monthly = d.groupby(["store_id", "month"])["amount"].sum()

        rows = []
        for store_id, s in monthly.groupby(level=0):
            s = s.droplevel(0)
            periods = pd.period_range(s.index.min(), s.index.max(), freq="M")
            series = s.reindex(periods, fill_value=0.0).to_numpy(dtype=float)
            comp = stl_decompose(series, period=STL_PERIOD)
            rows.append({
                "store_id": store_id,
                "trend": float(comp["trend"][-1]),
                "seasonal": float(comp["seasonal"][-1]),
                "residual": float(comp["residual"][-1]),
            })
        return pd.DataFrame(rows, columns=DECOMP_COLUMNS)

    # ------------------------------------------------------------ value tags
    def generate_value_tags(self, rfm_df, decomp_df):
        """
        value_tag rule (trend ratio = STL trend / monthly monetary):
          ratio >= 1.05 -> 'Growth High Value'
          ratio >= 0.95 -> 'Stable High Value'
          otherwise     -> 'Potential High Value' (also used when no decomposition is available)
        """
        if rfm_df is None or len(rfm_df) == 0:
            return pd.DataFrame(columns=["store_id", "value_tag"])

        decomp_cols = decomp_df[["store_id", "trend"]] if len(decomp_df) else pd.DataFrame(columns=["store_id", "trend"])
        base = rfm_df[["store_id", "monetary"]].merge(decomp_cols, on="store_id", how="left")
        trend = base["trend"].to_numpy(dtype=float)
        mon = base["monetary"].to_numpy(dtype=float)
        valid = (~np.isnan(trend)) & (mon > 0)
        with np.errstate(divide="ignore", invalid="ignore"):
            ratio = np.where(valid, trend / np.where(mon > 0, mon, 1.0), 0.0)

        tags = np.select(
            [valid & (ratio >= 1.05), valid & (ratio >= 0.95)],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return pd.DataFrame({"store_id": base["store_id"].to_numpy(), "value_tag": tags})

    # --------------------------------------------------------- RFM segmentation
    def rfm_segmentation(self, rfm_df):
        """Adds R_score, F_score, M_score (1-3) and segment name."""
        out = rfm_df.copy().reset_index(drop=True)
        if out.empty:
            for col in ["R_score", "F_score", "M_score"]:
                out[col] = pd.Series(dtype=int)
            out["segment"] = pd.Series(dtype=object)
            return out

        r = self.thresholds["recency"]
        f = self.thresholds["frequency"]
        m = self.thresholds["monetary"]
        rec = out["recency"].to_numpy(dtype=float)
        freq = out["frequency"].to_numpy(dtype=float)
        mon = out["monetary"].to_numpy(dtype=float)

        r_score = np.where(rec <= r["high"], 3, np.where(rec <= r["medium"], 2, 1))
        f_score = np.where(freq >= f["high"], 3, np.where(freq >= f["medium"], 2, 1))
        m_score = np.where(mon >= m["high"], 3, np.where(mon >= m["medium"], 2, 1))

        out["R_score"] = r_score.astype(int)
        out["F_score"] = f_score.astype(int)
        out["M_score"] = m_score.astype(int)
        out["segment"] = [
            SEGMENT_MAP[(rs == 3, fs == 3, ms == 3)]
            for rs, fs, ms in zip(r_score, f_score, m_score)
        ]
        return out

    # ------------------------------------------------------------- full pipeline
    def process_all(self):
        """Whole pipeline; returns one row per transaction with metrics, segment, value tag and detail link."""
        integrated = self.data_integration()
        extra_cols = ["recency", "frequency", "monetary", "segment", "value_tag", "detail_link"]
        if integrated.empty:
            empty = integrated.copy()
            for col in extra_cols:
                empty[col] = pd.Series(dtype=object)
            return empty

        metric_input = integrated[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(metric_input)
        decomp = self.time_series_decomposition(metric_input)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        result = integrated.merge(
            seg[["store_id", "recency", "frequency", "monetary", "segment"]],
            on="store_id",
            how="left",
        )
        result = result.merge(tags, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        result["detail_link"] = (
            "repo://"
            + result["git_repo"].astype(str)
            + "/detail?store_id="
            + result["store_id"].astype(str)
            + "&date="
            + result["trans_date"].dt.strftime("%Y-%m-%d")
        )
        return result.reset_index(drop=True)
