"""Data integration, cleansing, feature engineering, RFM segmentation and STL decomposition."""

from datetime import datetime

import numpy as np
import pandas as pd

HIGH_VALUE_TYPES = ("High", "High Value")
DOMAIN_TYPES = ("Headquarters Direct", "Regional Focus")
DEFAULT_BRAND = "Unknown Brand"

# Configurable industry thresholds
TREND_THRESHOLD = 0.01          # monthly relative trend growth threshold for value tags
LAPSING_DAYS = 84               # 12 weeks without transaction -> potential high value
STL_PERIOD = 12                 # monthly seasonality
RECENCY_WEEK_THRESHOLDS = (4, 12)   # weeks since last transaction: <=4 -> 3, <=12 -> 2, else 1
FREQUENCY_THRESHOLDS = (4, 2)       # avg monthly transactions: >=4 -> 3, >=2 -> 2, else 1
MONETARY_QUANTILES = (0.67, 0.33)   # avg monthly amount tiers via quantiles of the data

# (R high, F high, M high) -> segment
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
SEGMENTS = list(SEGMENT_MAP.values())

INTEGRATED_COLUMNS = [
    "biz_id",
    "trans_date",
    "store_key",
    "amount",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "a_value_type",
    "opening_date",
    "git_repo",
]
RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
DECOMP_COLUMNS = ["store_id", "trend", "seasonal", "residual"]
PROCESSED_COLUMNS = INTEGRATED_COLUMNS + [
    "recency",
    "frequency",
    "monetary",
    "segment",
    "value_tag",
    "detail_link",
]


def _loess(y, span, x_eval=None):
    """Local linear LOESS smoothing with tricube weights."""
    y = np.asarray(y, dtype=float)
    n = len(y)
    x = np.arange(n, dtype=float)
    if x_eval is None:
        x_eval = x
    x_eval = np.asarray(x_eval, dtype=float)
    span = int(max(1, min(span, n)))
    out = np.empty(len(x_eval), dtype=float)
    for i, x0 in enumerate(x_eval):
        dist = np.abs(x - x0)
        idx = np.argsort(dist, kind="mergesort")[:span]
        d = dist[idx]
        h = d.max() + 1.0
        w = (1.0 - (d / h) ** 3) ** 3
        xi = x[idx]
        yi = y[idx]
        sw = w.sum()
        if sw <= 0:
            out[i] = yi.mean()
            continue
        xm = (w * xi).sum() / sw
        ym = (w * yi).sum() / sw
        sxx = (w * (xi - xm) ** 2).sum()
        if sxx < 1e-12:
            out[i] = ym
        else:
            b = (w * (xi - xm) * (yi - ym)).sum() / sxx
            out[i] = ym + b * (x0 - xm)
    return out


def _odd(v):
    v = int(v)
    return v if v % 2 == 1 else v + 1


def _stl(y, period, n_inner=2, seasonal_span=7):
    """Simplified STL decomposition (inner loop only) built on LOESS."""
    y = np.asarray(y, dtype=float)
    n = len(y)
    trend_span = _odd(np.ceil(1.5 * period / (1.0 - 1.5 / seasonal_span)))
    low_span = _odd(period)
    trend = np.zeros(n)
    seasonal = np.zeros(n)
    for _ in range(n_inner):
        detrended = y - trend
        cycle = np.zeros(n)
        for k in range(period):
            sub = detrended[k::period]
            if len(sub) == 0:
                continue
            sm = _loess(sub, seasonal_span, x_eval=np.arange(-1, len(sub) + 1))
            cycle[k::period] = sm[1:-1]
        low = _loess(cycle, low_span)
        seasonal = cycle - low
        trend = _loess(y - seasonal, trend_span)
    return trend, seasonal


def _decompose(y):
    """Return (trend, seasonal, residual) arrays for a monthly series."""
    y = np.asarray(y, dtype=float)
    n = len(y)
    if n == 1:
        return y.copy(), np.zeros(n), np.zeros(n)
    if n < 2 * STL_PERIOD:
        trend = _loess(y, min(n, 7))
        seasonal = np.zeros(n)
    else:
        trend, seasonal = _stl(y, STL_PERIOD)
    residual = y - trend - seasonal
    return trend, seasonal, residual


class DataProcessor:
    """Runs the full analytics pipeline on the loaded simulated tables."""

    def __init__(self):
        self._store_df = pd.DataFrame()
        self._sales_df = pd.DataFrame()
        self._warehouse_df = pd.DataFrame()
        self._processed = pd.DataFrame(columns=PROCESSED_COLUMNS)

    def load_data(self, store_df, sales_df, warehouse_df):
        self._store_df = store_df.copy() if store_df is not None else pd.DataFrame()
        self._sales_df = sales_df.copy() if sales_df is not None else pd.DataFrame()
        self._warehouse_df = warehouse_df.copy() if warehouse_df is not None else pd.DataFrame()

    # ------------------------------------------------------------------ #
    # Integration and cleansing
    # ------------------------------------------------------------------ #
    def data_integration(self):
        """Join, cleanse, filter and deduplicate the loaded tables."""
        if self._store_df.empty or self._sales_df.empty or self._warehouse_df.empty:
            return pd.DataFrame(columns=INTEGRATED_COLUMNS)

        # Store dimension: default brand, high-value filter, domain filter
        store = self._store_df.copy()
        brand = store["brand_name"].astype("object")
        blank = brand.isna() | brand.astype(str).str.strip().eq("")
        store["brand_name"] = brand.mask(blank, DEFAULT_BRAND)
        store = store[
            store["a_value_type"].isin(HIGH_VALUE_TYPES)
            & store["private_domain_type"].isin(DOMAIN_TYPES)
        ]
        store = store.drop_duplicates(subset=["store_key"], keep="first")
        store["opening_date"] = pd.to_datetime(store["opening_date"], errors="coerce")

        # Sales detail: remove NULL amounts, bad dates, non-positive amounts
        sales = self._sales_df.copy()
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales[sales["amount"].notna()]
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales = sales[sales["trans_date"].notna()]
        sales = sales[sales["amount"] > 0]

        # Join store dimension and sales detail on store_key
        merged = sales.merge(store, on="store_key", how="inner")
        # Remove transactions earlier than store opening date
        merged = merged[merged["trans_date"] >= merged["opening_date"]]

        # Join warehouse information on biz_id
        warehouse = self._warehouse_df[["biz_id", "git_repo"]].drop_duplicates(
            subset=["biz_id"], keep="first"
        )
        merged = merged.merge(warehouse, on="biz_id", how="inner")

        # Deduplicate on (biz_id, trans_date, store_id), keeping latest trans_date first
        merged = merged.sort_values("trans_date", ascending=False, kind="mergesort")
        merged = merged.drop_duplicates(
            subset=["biz_id", "trans_date", "store_id"], keep="first"
        )
        merged = merged.sort_values(
            ["biz_id", "trans_date", "store_id"], kind="mergesort"
        ).reset_index(drop=True)
        return merged[INTEGRATED_COLUMNS]

    # ------------------------------------------------------------------ #
    # RFM metrics
    # ------------------------------------------------------------------ #
    def calculate_rfm_metrics(self, df):
        """Per-store recency (days), frequency and monetary (monthly averages)."""
        if df is None or df.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)
        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"])
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")
        d = d.dropna(subset=["trans_date", "amount"])
        if d.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        now = pd.Timestamp(datetime.now())
        agg = d.groupby("store_id").agg(
            first_date=("trans_date", "min"),
            last_date=("trans_date", "max"),
            cnt=("amount", "size"),
            total=("amount", "sum"),
        ).reset_index()

        span_days = (agg["last_date"] - agg["first_date"]).dt.days.astype(float)
        months = np.maximum(span_days / 30.0, 1.0)
        recency = (now - agg["last_date"]).dt.days.clip(lower=0)

        result = pd.DataFrame(
            {
                "store_id": agg["store_id"],
                "recency": recency.astype(int),
                "frequency": agg["cnt"].astype(float) / months,
                "monetary": agg["total"].astype(float) / months,
            }
        )
        return result[RFM_COLUMNS].reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # STL time-series decomposition
    # ------------------------------------------------------------------ #
    def time_series_decomposition(self, df):
        """Per-store STL decomposition of the monthly transaction amount.

        Output components are normalised by the store's mean monthly amount:
          trend    - monthly relative growth rate (slope of trend component / level)
          seasonal - relative seasonal amplitude (range of seasonal component / level)
          residual - relative residual volatility (std of residual / level)
        """
        if df is None or df.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)
        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"])
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")
        d = d.dropna(subset=["trans_date", "amount"])
        if d.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)

        d["month"] = d["trans_date"].dt.to_period("M")
        monthly = d.groupby(["store_id", "month"])["amount"].sum().reset_index()

        rows = []
        for store_id, grp in monthly.groupby("store_id"):
            grp = grp.sort_values("month")
            full = pd.period_range(grp["month"].min(), grp["month"].max(), freq="M")
            series = pd.Series(
                grp["amount"].to_numpy(dtype=float),
                index=pd.PeriodIndex(grp["month"], freq="M"),
            ).reindex(full).interpolate(limit_direction="both")
            y = series.to_numpy(dtype=float)

            trend, seasonal, residual = _decompose(y)
            mean_level = float(np.mean(y))
            level = mean_level if abs(mean_level) > 1e-9 else 1.0

            if len(trend) >= 2:
                slope = float(np.polyfit(np.arange(len(trend)), trend, 1)[0])
            else:
                slope = 0.0

            rows.append(
                {
                    "store_id": store_id,
                    "trend": slope / level,
                    "seasonal": float(seasonal.max() - seasonal.min()) / level,
                    "residual": float(np.std(residual)) / level,
                }
            )
        if not rows:
            return pd.DataFrame(columns=DECOMP_COLUMNS)
        return pd.DataFrame(rows, columns=DECOMP_COLUMNS)

    # ------------------------------------------------------------------ #
    # Value tags
    # ------------------------------------------------------------------ #
    def generate_value_tags(self, rfm_df, decomp_df):
        """Combine STL trend and RFM recency into value_tag per store."""
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=["store_id", "value_tag"])

        if decomp_df is not None and not decomp_df.empty:
            trend_map = dict(zip(decomp_df["store_id"], decomp_df["trend"]))
        else:
            trend_map = {}
        trend = rfm_df["store_id"].map(trend_map).astype(float).fillna(0.0).to_numpy()
        recency = rfm_df["recency"].astype(float).to_numpy()

        tags = []
        for t, r in zip(trend, recency):
            if t > TREND_THRESHOLD:
                tags.append("Growth High Value")
            elif t < -TREND_THRESHOLD or r > LAPSING_DAYS:
                tags.append("Potential High Value")
            else:
                tags.append("Stable High Value")
        return pd.DataFrame(
            {"store_id": rfm_df["store_id"].to_numpy(), "value_tag": tags},
            columns=["store_id", "value_tag"],
        )

    # ------------------------------------------------------------------ #
    # RFM segmentation
    # ------------------------------------------------------------------ #
    def rfm_segmentation(self, rfm_df):
        """Score R/F/M into tiers 1-3 (3 = best) and assign one of 8 segments."""
        out = rfm_df.copy() if rfm_df is not None else pd.DataFrame(columns=RFM_COLUMNS)
        score_cols = ["R_score", "F_score", "M_score", "segment"]
        if out.empty:
            for c in score_cols:
                out[c] = pd.Series(dtype=object)
            return out

        weeks = out["recency"].astype(float) / 7.0
        r_hi, r_mid = RECENCY_WEEK_THRESHOLDS
        out["R_score"] = np.where(weeks <= r_hi, 3, np.where(weeks <= r_mid, 2, 1)).astype(int)

        freq = out["frequency"].astype(float)
        f_hi, f_mid = FREQUENCY_THRESHOLDS
        out["F_score"] = np.where(freq >= f_hi, 3, np.where(freq >= f_mid, 2, 1)).astype(int)

        mon = out["monetary"].astype(float)
        q_hi, q_lo = MONETARY_QUANTILES
        m_hi_val = mon.quantile(q_hi)
        m_lo_val = mon.quantile(q_lo)
        out["M_score"] = np.where(mon >= m_hi_val, 3, np.where(mon >= m_lo_val, 2, 1)).astype(int)

        out["segment"] = [
            SEGMENT_MAP[(bool(r == 3), bool(f == 3), bool(m == 3))]
            for r, f, m in zip(out["R_score"], out["F_score"], out["M_score"])
        ]
        return out

    # ------------------------------------------------------------------ #
    # Pipeline
    # ------------------------------------------------------------------ #
    def process_all(self):
        """Run the whole pipeline; returns one row per transaction."""
        data = self.data_integration()
        if data.empty:
            self._processed = pd.DataFrame(columns=PROCESSED_COLUMNS)
            return self._processed.copy()

        base = data[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(base)
        decomp = self.time_series_decomposition(base)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        seg_cols = seg[["store_id", "recency", "frequency", "monetary", "segment"]]
        result = data.merge(seg_cols, on="store_id", how="left")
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
        result = result[PROCESSED_COLUMNS].reset_index(drop=True)
        self._processed = result
        return result.copy()

    def segment_statistics(self, df=None):
        """Store count and transaction amount proportions per segment."""
        source = self._processed if df is None else df
        return compute_segment_statistics(source)


def compute_segment_statistics(df):
    """Store-count and amount-contribution proportions per RFM segment."""
    columns = ["segment", "store_count", "store_ratio", "amount_sum", "amount_ratio"]
    if df is None or df.empty:
        return pd.DataFrame(columns=columns)
    stores = df.drop_duplicates(subset=["store_id"])
    total_stores = max(len(stores), 1)
    total_amount = float(pd.to_numeric(df["amount"], errors="coerce").sum())
    total_amount = total_amount if abs(total_amount) > 1e-12 else 1.0

    store_cnt = stores.groupby("segment")["store_id"].nunique()
    amt = df.groupby("segment")["amount"].sum().astype(float)
    segments = sorted(set(store_cnt.index) | set(amt.index))
    store_cnt = store_cnt.reindex(segments, fill_value=0)
    amt = amt.reindex(segments, fill_value=0.0)

    return pd.DataFrame(
        {
            "segment": segments,
            "store_count": store_cnt.to_numpy(),
            "store_ratio": store_cnt.to_numpy() / total_stores,
            "amount_sum": amt.to_numpy(),
            "amount_ratio": amt.to_numpy() / total_amount,
        },
        columns=columns,
    )
