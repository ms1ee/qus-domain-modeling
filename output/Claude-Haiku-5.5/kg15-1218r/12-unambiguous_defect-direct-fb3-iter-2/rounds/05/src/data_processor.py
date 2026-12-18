"""Data cleansing, feature engineering, RFM segmentation and STL-style decomposition."""

from datetime import datetime

import numpy as np
import pandas as pd

HIGH_VALUE_TYPE = "High Value"
# Private domain types treated as relevant. None -> no private-domain restriction
# (only the high-value rule applies). Set to a list of type names to restrict.
RELEVANT_PRIVATE_DOMAIN_TYPES = None
DEFAULT_BRAND = "Unknown Brand"
DETAIL_LINK_PREFIX = "git://"

# Decomposition settings
STL_PERIOD = 12
STL_INNER_ITER = 2
SEASONAL_SPAN = 7
TREND_SPAN = 23
TREND_THRESHOLD = 0.05

# RFM tier thresholds (configurable).
# None -> tiers are derived from the data being scored (tertiles: top third = 3,
# middle third = 2, bottom third = 1; recency is reversed since lower is better).
# A tuple of two cut-offs -> fixed thresholds:
#   Recency (days):          score 3 if <= first, 2 if <= second, else 1
#   Frequency (per month):   score 3 if >= first, 2 if >= second, else 1
#   Monetary (per month):    score 3 if >= first, 2 if >= second, else 1
RECENCY_THRESHOLDS = None
FREQUENCY_THRESHOLDS = None
MONETARY_THRESHOLDS = None

# (R high, F high, M high) -> segment name, following the standard 8-type RFM table
# in the order the segments are listed in the PRD.
SEGMENT_TYPES = {
    (True, True, True): "High-Value Customer",
    (False, True, True): "Important Retention Customer",
    (True, False, True): "Important Development Customer",
    (False, False, True): "Important Recovery Customer",
    (True, True, False): "General Value Customer",
    (False, True, False): "General Retained Customer",
    (True, False, False): "General Development Customer",
    (False, False, False): "General New Customer",
}

STORE_COLUMNS = [
    "store_key",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "a_value_type",
    "opening_date",
]
SALES_COLUMNS = ["store_key", "store_id", "biz_id", "trans_date", "amount"]
WAREHOUSE_COLUMNS = ["biz_id", "git_repo"]
RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
DECOMP_COLUMNS = ["store_id", "trend", "seasonal", "residual"]
VALUE_TAG_COLUMNS = ["store_id", "value_tag"]
PROCESSED_COLUMNS = [
    "store_key",
    "store_id",
    "biz_id",
    "trans_date",
    "amount",
    "brand_name",
    "org_path",
    "private_domain_type",
    "a_value_type",
    "opening_date",
    "git_repo",
    "recency",
    "frequency",
    "monetary",
    "segment",
    "value_tag",
    "detail_link",
]
SEGMENT_STAT_COLUMNS = [
    "segment",
    "store_count",
    "store_ratio_pct",
    "amount_total",
    "amount_ratio_pct",
]


def _clean_brand(value):
    if pd.isna(value) or str(value).strip() == "":
        return DEFAULT_BRAND
    return value


def _ensure_columns(df, columns):
    out = df.copy() if df is not None else pd.DataFrame()
    for col in columns:
        if col not in out.columns:
            out[col] = np.nan
    return out


def _rolling_mean(x, window):
    """Centered moving average with edge padding; output has the same length as input."""
    x = np.asarray(x, dtype=float)
    pad = window // 2
    xp = np.pad(x, (pad, window - 1 - pad), mode="edge")
    return np.convolve(xp, np.ones(window) / window, mode="valid")


def _loess(y, span):
    """Local linear regression with tricube weights, evaluated at every point."""
    y = np.asarray(y, dtype=float)
    n = len(y)
    if n == 0:
        return y.copy()
    span = min(max(int(span), 1), n)
    if span <= 2 or n <= 2:
        return y.copy()
    out = np.empty(n, dtype=float)
    x = np.arange(n, dtype=float)
    for i in range(n):
        d = np.abs(x - i)
        h = np.partition(d, span - 1)[span - 1]
        if h <= 0:
            out[i] = y[i]
            continue
        w = np.clip(1.0 - (d / h) ** 3, 0.0, None) ** 3
        xc = x - i
        sw = w.sum()
        if sw <= 0:
            out[i] = y[i]
            continue
        swx = (w * xc).sum()
        swy = (w * y).sum()
        swxx = (w * xc * xc).sum()
        swxy = (w * xc * y).sum()
        denom = sw * swxx - swx * swx
        if abs(denom) < 1e-12:
            out[i] = swy / sw
        else:
            slope = (sw * swxy - swx * swy) / denom
            out[i] = (swy - slope * swx) / sw
    return out


def _stl_decompose(y, period):
    """Simplified STL decomposition (loess-based) returning (trend, seasonal, residual)."""
    y = np.asarray(y, dtype=float)
    n = len(y)
    if n == 0:
        return y.copy(), y.copy(), y.copy()
    if n < 3:
        zeros = np.zeros(n)
        return y.copy(), zeros, zeros.copy()

    if n < 2 * period:
        seasonal = np.zeros(n)
        trend = _loess(y, min(n, TREND_SPAN))
    else:
        trend = np.zeros(n)
        seasonal = np.zeros(n)
        for _ in range(STL_INNER_ITER):
            detrended = y - trend
            cycle = np.zeros(n)
            for k in range(period):
                sub = detrended[k::period]
                cycle[k::period] = _loess(sub, min(len(sub), SEASONAL_SPAN))
            low = _rolling_mean(_rolling_mean(cycle, period), 3)
            seasonal = cycle - low
            for k in range(period):
                seasonal[k::period] -= seasonal[k::period].mean()
            trend = _loess(y - seasonal, min(n, TREND_SPAN))
    residual = y - trend - seasonal
    return trend, seasonal, residual


def _score_dimension(values, higher_is_better, thresholds):
    """Return integer tier scores (1-3, 3 = best) for one RFM dimension."""
    values = np.asarray(values, dtype=float)
    if values.size == 0:
        return np.array([], dtype=int)
    if thresholds is not None:
        first, second = thresholds
        if higher_is_better:
            return np.select([values >= first, values >= second], [3, 2], default=1).astype(int)
        return np.select([values <= first, values <= second], [3, 2], default=1).astype(int)
    q1, q2 = np.quantile(values, [1.0 / 3.0, 2.0 / 3.0])
    if higher_is_better:
        return np.select([values >= q2, values >= q1], [3, 2], default=1).astype(int)
    return np.select([values <= q1, values <= q2], [3, 2], default=1).astype(int)


def compute_segment_statistics(df):
    """Store-count and transaction-amount proportions per segment type."""
    if df is None or df.empty:
        return pd.DataFrame(columns=SEGMENT_STAT_COLUMNS)
    store_counts = df.groupby("segment")["store_id"].nunique()
    amount_totals = df.groupby("segment")["amount"].sum()
    stats = pd.DataFrame({"store_count": store_counts, "amount_total": amount_totals}).reset_index()
    total_stores = df["store_id"].nunique()
    total_amount = float(df["amount"].sum())
    if total_stores:
        stats["store_ratio_pct"] = (stats["store_count"] / total_stores * 100).round(2)
    else:
        stats["store_ratio_pct"] = 0.0
    if total_amount:
        stats["amount_ratio_pct"] = (stats["amount_total"] / total_amount * 100).round(2)
    else:
        stats["amount_ratio_pct"] = 0.0
    stats["amount_total"] = stats["amount_total"].round(2)
    stats = stats[SEGMENT_STAT_COLUMNS].sort_values("store_count", ascending=False)
    return stats.reset_index(drop=True)


class DataProcessor:
    """Loads simulated tables, cleanses and integrates them, and computes analytics."""

    def __init__(self):
        self.store_df = pd.DataFrame()
        self.sales_df = pd.DataFrame()
        self.warehouse_df = pd.DataFrame()

    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy() if store_df is not None else pd.DataFrame()
        self.sales_df = sales_df.copy() if sales_df is not None else pd.DataFrame()
        self.warehouse_df = warehouse_df.copy() if warehouse_df is not None else pd.DataFrame()

    # ------------------------------------------------------------------
    # Extraction, cleansing and integration
    # ------------------------------------------------------------------
    def data_integration(self):
        # Store dimension: fill brand, deduplicate, keep high-value stores (and
        # relevant private domain types when configured). Each filter is applied
        # only when its column is supplied.
        stores = _ensure_columns(self.store_df, STORE_COLUMNS)
        stores["brand_name"] = stores["brand_name"].apply(_clean_brand)
        stores["opening_date"] = pd.to_datetime(stores["opening_date"], errors="coerce")
        stores = stores.drop_duplicates(subset=["store_key"], keep="first")
        mask = pd.Series(True, index=stores.index)
        if "a_value_type" in self.store_df.columns:
            mask &= stores["a_value_type"] == HIGH_VALUE_TYPE
        if RELEVANT_PRIVATE_DOMAIN_TYPES is not None and "private_domain_type" in self.store_df.columns:
            mask &= stores["private_domain_type"].isin(RELEVANT_PRIVATE_DOMAIN_TYPES)
        stores = stores.loc[mask].copy()

        # Sales detail: drop NULL amounts, non-positive amounts, invalid dates.
        sales = _ensure_columns(self.sales_df, ["store_key", "biz_id", "trans_date", "amount"])
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales.dropna(subset=["amount"])
        sales = sales[sales["amount"] > 0].copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales = sales.dropna(subset=["trans_date"]).copy()

        # The sales table references stores by store_key; the store ID is
        # resolved from the store dimension table.
        store_ids = stores[["store_key", "store_id"]].drop_duplicates(subset=["store_key"], keep="first")
        if "store_id" in sales.columns:
            sales = sales.drop(columns=["store_id"])
        sales = sales.merge(store_ids, on="store_key", how="inner")

        # Deduplicate on biz_id + trans_date + store_id, keeping the latest record.
        sales = sales.sort_values("trans_date", ascending=False).drop_duplicates(
            subset=["biz_id", "trans_date", "store_id"], keep="first"
        )

        # Join sales with store dimension via store_key.
        store_side = stores.drop(columns=["store_id"])
        joined = sales.merge(store_side, on="store_key", how="inner")
        # Remove transactions earlier than the store opening date (outliers).
        # Rows whose store has no known opening date are kept.
        opened = joined["opening_date"].isna() | (joined["trans_date"] >= joined["opening_date"])
        joined = joined[opened].copy()

        # Join sales with warehouse information via biz_id (inner join: only
        # transactions linked to a known warehouse are retained).
        warehouse = _ensure_columns(self.warehouse_df, WAREHOUSE_COLUMNS)[WAREHOUSE_COLUMNS]
        warehouse = warehouse.drop_duplicates(subset=["biz_id"], keep="first")
        joined = joined.merge(warehouse, on="biz_id", how="inner")
        joined = joined.sort_values(["biz_id", "trans_date"]).reset_index(drop=True)
        return joined

    # ------------------------------------------------------------------
    # Feature engineering
    # ------------------------------------------------------------------
    @staticmethod
    def _prepare_sales(df):
        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        return data.dropna(subset=["store_id", "trans_date", "amount"])

    def calculate_rfm_metrics(self, df):
        if df is None or df.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)
        data = self._prepare_sales(df)
        if data.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)
        now = pd.Timestamp(datetime.now())
        grouped = (
            data.groupby("store_id")
            .agg(
                first_date=("trans_date", "min"),
                last_date=("trans_date", "max"),
                txn_count=("amount", "size"),
                total_amount=("amount", "sum"),
            )
            .reset_index()
        )
        months = ((grouped["last_date"] - grouped["first_date"]).dt.days / 30.0).clip(lower=1.0)
        result = pd.DataFrame(
            {
                "store_id": grouped["store_id"].to_numpy(),
                "recency": (now - grouped["last_date"]).dt.days.astype(int).to_numpy(),
                "frequency": (grouped["txn_count"] / months).to_numpy(dtype=float),
                "monetary": (grouped["total_amount"] / months).to_numpy(dtype=float),
            }
        )
        return result[RFM_COLUMNS].reset_index(drop=True)

    def time_series_decomposition(self, df):
        if df is None or df.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)
        data = self._prepare_sales(df)
        rows = []
        for sid, group in data.groupby("store_id"):
            series = group.set_index("trans_date")["amount"].sort_index()
            monthly = series.resample("MS").sum()
            y = monthly.to_numpy(dtype=float)
            if y.size == 0:
                continue
            trend, seasonal, residual = _stl_decompose(y, STL_PERIOD)
            rows.append(
                {
                    "store_id": sid,
                    "trend": float(trend[-1] - trend[0]),
                    "seasonal": float(seasonal[-1]),
                    "residual": float(residual[-1]),
                }
            )
        return pd.DataFrame(rows, columns=DECOMP_COLUMNS)

    def generate_value_tags(self, rfm_df, decomp_df):
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=VALUE_TAG_COLUMNS)
        if decomp_df is not None and not decomp_df.empty and "trend" in decomp_df.columns:
            dec = decomp_df[["store_id", "trend"]]
        else:
            dec = pd.DataFrame(columns=["store_id", "trend"])
        merged = rfm_df[["store_id", "monetary"]].merge(dec, on="store_id", how="left")
        merged["trend"] = merged["trend"].fillna(0.0).astype(float)
        level = np.maximum(merged["monetary"].abs().astype(float).to_numpy(), 1.0)
        rel = merged["trend"].to_numpy(dtype=float) / level
        tags = np.select(
            [rel > TREND_THRESHOLD, rel >= -TREND_THRESHOLD],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return pd.DataFrame({"store_id": merged["store_id"].to_numpy(), "value_tag": tags})

    def rfm_segmentation(self, rfm_df):
        out = rfm_df.copy() if rfm_df is not None else pd.DataFrame(columns=RFM_COLUMNS)
        if out.empty:
            for col in ["R_score", "F_score", "M_score", "segment"]:
                out[col] = pd.Series(dtype=object)
            return out
        rec = out["recency"].astype(float).to_numpy()
        freq = out["frequency"].astype(float).to_numpy()
        mon = out["monetary"].astype(float).to_numpy()
        r_score = _score_dimension(rec, higher_is_better=False, thresholds=RECENCY_THRESHOLDS)
        f_score = _score_dimension(freq, higher_is_better=True, thresholds=FREQUENCY_THRESHOLDS)
        m_score = _score_dimension(mon, higher_is_better=True, thresholds=MONETARY_THRESHOLDS)
        segments = [
            SEGMENT_TYPES[(bool(r == 3), bool(f == 3), bool(m == 3))]
            for r, f, m in zip(r_score, f_score, m_score)
        ]
        out["R_score"] = r_score
        out["F_score"] = f_score
        out["M_score"] = m_score
        out["segment"] = segments
        return out

    # ------------------------------------------------------------------
    # Whole pipeline
    # ------------------------------------------------------------------
    def process_all(self):
        df = self.data_integration()
        if df.empty:
            return pd.DataFrame(columns=PROCESSED_COLUMNS)

        base = df[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(base)
        decomp = self.time_series_decomposition(base)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        result = df.merge(rfm, on="store_id", how="left")
        result = result.merge(seg[["store_id", "segment"]], on="store_id", how="left")
        result = result.merge(tags, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        date_str = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = (
            DETAIL_LINK_PREFIX
            + result["git_repo"].astype(str)
            + "/stores/"
            + result["store_id"].astype(str)
            + "/transactions/"
            + date_str
        )
        result = result.sort_values(["biz_id", "trans_date"]).reset_index(drop=True)
        return result

    def segment_statistics(self, processed_df):
        return compute_segment_statistics(processed_df)
