"""Data integration, cleansing, feature engineering, RFM segmentation and STL decomposition."""

from datetime import datetime

import numpy as np
import pandas as pd


RELEVANT_PRIVATE_DOMAIN_TYPES = (
    "Private Domain Community",
    "Mini Program Member",
    "Official Account Fans",
)
HIGH_VALUE_LABEL = "High Value"
DEFAULT_BRAND = "Unknown Brand"
DEDUP_KEYS = ["biz_id", "trans_date", "store_id"]
LINK_PREFIX = "git://"

# Configurable industry thresholds for RFM scoring (3 = best tier)
# recency: days since last transaction, lower is better -> (score-3 max, score-2 max)
# frequency: average monthly transactions, higher is better -> (score-3 min, score-2 min)
# monetary: average monthly transaction amount, higher is better -> (score-3 min, score-2 min)
RFM_THRESHOLDS = {
    "recency": (30, 90),
    "frequency": (2.0, 1.0),
    "monetary": (1000.0, 500.0),
}

# Relative monthly trend slope above/below which the trend is considered growth/decline
TREND_THRESHOLD = 0.02
STL_PERIOD = 12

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
SEGMENT_COLUMNS = ["R_score", "F_score", "M_score", "segment"]
PROCESS_EXTRA_COLUMNS = [
    "recency",
    "frequency",
    "monetary",
    "segment",
    "value_tag",
    "detail_link",
]


def _odd(x):
    x = int(x)
    return x if x % 2 == 1 else x + 1


def _loess(y, window):
    """Local linear LOESS smoothing with tricube weights evaluated on the same grid."""
    y = np.asarray(y, dtype=float)
    n = len(y)
    if n == 0:
        return y.copy()
    if n < 3:
        return np.full(n, y.mean())
    window = max(2, min(int(window), n))
    x = np.arange(n, dtype=float)
    out = np.empty(n)
    for i in range(n):
        d = np.abs(x - i)
        idx = np.argsort(d, kind="stable")[:window]
        h = d[idx].max() * 1.0001
        w = np.clip(1.0 - (d[idx] / h) ** 3, 0.0, None) ** 3
        if w.sum() <= 0:
            out[i] = y[idx].mean()
            continue
        sw = np.sqrt(w)
        design = np.column_stack([np.ones(window), x[idx] - i]) * sw[:, None]
        target = y[idx] * sw
        coef = np.linalg.lstsq(design, target, rcond=None)[0]
        out[i] = coef[0]
    return out


def _stl_decompose(y):
    """Simplified STL decomposition (inner loop, 2 iterations) using LOESS smoothing.

    Returns (trend, seasonal, residual) arrays of the same length as y.
    """
    y = np.asarray(y, dtype=float)
    n = len(y)
    if n == 0:
        return y.copy(), y.copy(), y.copy()
    if n < 4:
        trend = np.full(n, y.mean())
        return trend, np.zeros(n), y - trend

    period = STL_PERIOD if n >= 2 * STL_PERIOD else max(2, n // 2)
    trend_window = min(n, max(3, _odd(np.ceil(1.5 * period / (1 - 1.5 / 7)))))

    trend = np.zeros(n)
    seasonal = np.zeros(n)
    for _ in range(2):
        detrended = y - trend
        cycle = np.empty(n)
        for k in range(period):
            idx = np.arange(k, n, period)
            cycle[idx] = _loess(detrended[idx], 7)
        low = pd.Series(cycle).rolling(period, center=True, min_periods=1).mean().to_numpy()
        low = _loess(low, max(3, period))
        seasonal = cycle - low
        trend = _loess(y - seasonal, trend_window)
    residual = y - trend - seasonal
    return trend, seasonal, residual


class DataProcessor:
    """Runs the full analytics pipeline on the loaded simulated tables."""

    def __init__(self):
        self._store_df = None
        self._sales_df = None
        self._warehouse_df = None

    def load_data(self, store_df, sales_df, warehouse_df):
        self._store_df = store_df.copy() if store_df is not None else pd.DataFrame()
        self._sales_df = sales_df.copy() if sales_df is not None else pd.DataFrame()
        self._warehouse_df = warehouse_df.copy() if warehouse_df is not None else pd.DataFrame()

    def data_integration(self):
        """Join, filter, cleanse and deduplicate the loaded tables."""
        if self._store_df is None or self._sales_df is None or self._warehouse_df is None:
            raise ValueError("No data loaded; call load_data() first.")

        # Store dimension: fill missing brand names, keep relevant high-value stores
        stores = self._store_df.copy()
        if "brand_name" not in stores.columns:
            stores["brand_name"] = None
        blank_brand = stores["brand_name"].isna() | stores["brand_name"].astype(str).str.strip().eq("")
        stores.loc[blank_brand, "brand_name"] = DEFAULT_BRAND
        stores = stores[
            (stores["a_value_type"] == HIGH_VALUE_LABEL)
            & (stores["private_domain_type"].isin(RELEVANT_PRIVATE_DOMAIN_TYPES))
        ].copy()
        stores["opening_date"] = pd.to_datetime(stores["opening_date"], errors="coerce")

        # Sales detail: remove NULL and non-positive amounts, parse dates
        sales = self._sales_df.copy()
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales[sales["amount"].notna() & (sales["amount"] > 0)].copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales = sales[sales["trans_date"].notna()].copy()

        # Warehouse information
        warehouse = self._warehouse_df.drop_duplicates(subset=["biz_id"]).copy()

        # Multi-table joins
        merged = sales.merge(stores, on="store_key", how="inner")
        merged = merged.merge(warehouse, on="biz_id", how="inner")

        # Outlier filter: transactions before the store opening date
        merged = merged[merged["trans_date"] >= merged["opening_date"]].copy()

        # Deduplication on composite key, keeping latest transaction (sorted desc, first row)
        merged = merged.sort_values("trans_date", ascending=False, kind="mergesort")
        merged = merged.drop_duplicates(subset=DEDUP_KEYS, keep="first")
        merged = merged.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort")
        return merged.reset_index(drop=True)

    def calculate_rfm_metrics(self, df):
        """Per-store recency (days to now), monthly frequency and monthly monetary value."""
        if df is None or df.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")

        now = pd.Timestamp(datetime.now())
        grouped = data.groupby("store_id")
        first = grouped["trans_date"].min()
        last = grouped["trans_date"].max()
        count = grouped.size()
        total = grouped["amount"].sum()

        span_days = (last - first).dt.days
        months = (span_days / 30).clip(lower=1)
        recency = (now - last).dt.days.clip(lower=0)

        result = pd.DataFrame(
            {
                "recency": recency,
                "frequency": count / months,
                "monetary": total / months,
            }
        )
        result.index.name = "store_id"
        return result.reset_index()[RFM_COLUMNS]

    def time_series_decomposition(self, df):
        """STL-style decomposition of each store's monthly transaction amounts.

        Output per store:
          trend    -> relative monthly trend slope (slope / mean monthly amount)
          seasonal -> peak-to-trough amplitude of the seasonal component
          residual -> standard deviation of the residual component
        """
        if df is None or df.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")

        rows = []
        for store_id, grp in data.groupby("store_id"):
            monthly = (
                grp.set_index("trans_date")["amount"]
                .sort_index()
                .resample("MS")
                .sum()
            )
            y = monthly.to_numpy(dtype=float)
            n = len(y)
            trend, seasonal, residual = _stl_decompose(y)

            mean_amount = float(np.mean(y)) if n else 0.0
            if n >= 2:
                slope = float(np.polyfit(np.arange(n, dtype=float), trend, 1)[0])
            else:
                slope = 0.0
            trend_rel = slope / mean_amount if abs(mean_amount) > 1e-12 else 0.0

            rows.append(
                {
                    "store_id": store_id,
                    "trend": float(trend_rel),
                    "seasonal": float(np.ptp(seasonal)) if n else 0.0,
                    "residual": float(np.std(residual)) if n else 0.0,
                }
            )
        return pd.DataFrame(rows, columns=DECOMP_COLUMNS)

    def generate_value_tags(self, rfm_df, decomp_df):
        """Combine the STL trend direction into a value_tag per store."""
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=TAG_COLUMNS)

        base = rfm_df[["store_id"]].drop_duplicates().reset_index(drop=True)
        if decomp_df is not None and not decomp_df.empty and "trend" in decomp_df.columns:
            trend_df = decomp_df[["store_id", "trend"]].drop_duplicates(subset=["store_id"])
            merged = base.merge(trend_df, on="store_id", how="left")
        else:
            merged = base.assign(trend=np.nan)
        merged["trend"] = merged["trend"].fillna(0.0)

        t = merged["trend"].to_numpy(dtype=float)
        tags = np.select(
            [t > TREND_THRESHOLD, t < -TREND_THRESHOLD],
            ["Growth High Value", "Potential High Value"],
            default="Stable High Value",
        )
        return pd.DataFrame({"store_id": merged["store_id"], "value_tag": tags})

    @staticmethod
    def _score_lower_better(values, high_cut, mid_cut):
        return np.where(values <= high_cut, 3, np.where(values <= mid_cut, 2, 1))

    @staticmethod
    def _score_higher_better(values, high_cut, mid_cut):
        return np.where(values >= high_cut, 3, np.where(values >= mid_cut, 2, 1))

    def rfm_segmentation(self, rfm_df):
        """Score R/F/M into tiers 1-3 and map the 8-way combination to a segment name."""
        out = rfm_df.copy() if rfm_df is not None else pd.DataFrame(columns=RFM_COLUMNS)
        if out.empty:
            for col in SEGMENT_COLUMNS:
                out[col] = pd.Series(dtype=object)
            return out

        r_high, r_mid = RFM_THRESHOLDS["recency"]
        f_high, f_mid = RFM_THRESHOLDS["frequency"]
        m_high, m_mid = RFM_THRESHOLDS["monetary"]

        recency = out["recency"].astype(float).to_numpy()
        frequency = out["frequency"].astype(float).to_numpy()
        monetary = out["monetary"].astype(float).to_numpy()

        r_score = self._score_lower_better(recency, r_high, r_mid)
        f_score = self._score_higher_better(frequency, f_high, f_mid)
        m_score = self._score_higher_better(monetary, m_high, m_mid)

        out["R_score"] = r_score.astype(int)
        out["F_score"] = f_score.astype(int)
        out["M_score"] = m_score.astype(int)
        out["segment"] = [
            SEGMENT_MAP[(int(r) == 3, int(f) == 3, int(m) == 3)]
            for r, f, m in zip(r_score, f_score, m_score)
        ]
        return out.reset_index(drop=True)

    def process_all(self):
        """Run the whole pipeline; returns one row per transaction."""
        df = self.data_integration()
        if df.empty:
            return pd.DataFrame(columns=list(df.columns) + PROCESS_EXTRA_COLUMNS)

        rfm = self.calculate_rfm_metrics(df)
        decomp = self.time_series_decomposition(df)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        seg_cols = seg[["store_id", "recency", "frequency", "monetary", "segment"]]
        result = df.merge(seg_cols, on="store_id", how="left")
        result = result.merge(tags, on="store_id", how="left")

        trans_str = pd.to_datetime(result["trans_date"]).dt.strftime("%Y-%m-%d")
        result["detail_link"] = (
            LINK_PREFIX
            + result["git_repo"].astype(str)
            + "/stores/"
            + result["store_id"].astype(str)
            + "/transactions/"
            + trans_str
        )
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        return result.reset_index(drop=True)
