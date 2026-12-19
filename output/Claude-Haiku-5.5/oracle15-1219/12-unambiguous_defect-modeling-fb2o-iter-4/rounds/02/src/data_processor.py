"""Data integration, cleansing, RFM metrics, STL decomposition and segmentation."""

from datetime import datetime

import numpy as np
import pandas as pd

# Relevant private domain types. None means no private-domain restriction is applied
# beyond the high-value store filter (a_value_type == 'High Value'). Set a list of
# type names here to restrict the stores further.
RELEVANT_PRIVATE_DOMAIN_TYPES = None
HIGH_VALUE_TYPE = "High Value"
DEFAULT_BRAND_NAME = "Unknown Brand"
DETAIL_LINK_BIZ_PARAM = "biz_id"
DETAIL_LINK_STORE_PARAM = "store_id"
DETAIL_LINK_DATE_PARAM = "trans_date"

# Configurable industry thresholds. For recency a lower value is better (days since last
# transaction); for frequency and monetary a higher value is better.
RFM_THRESHOLDS = {
    "recency": {"high": 90, "medium": 180, "higher_is_better": False},
    "frequency": {"high": 0.5, "medium": 0.3, "higher_is_better": True},        # transactions / month
    "monetary": {"high": 1500.0, "medium": 700.0, "higher_is_better": True},   # amount / month
}

# Keys are (R_high, F_high, M_high) where 1 means the dimension scored 3 (high tier).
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

GROWTH_RATIO = 1.05          # trend level above monthly average by 5% -> growth
STABLE_RATIO = 0.95          # within +-5% of the monthly average -> stable
STABLE_MAX_RECENCY = 180     # stable tag additionally requires recent activity

RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
DECOMP_COLUMNS = ["store_id", "trend", "seasonal", "residual"]
TAG_COLUMNS = ["store_id", "value_tag"]
SEGMENT_STAT_COLUMNS = [
    "segment", "store_count", "store_count_proportion",
    "amount_total", "amount_contribution_proportion",
]
OUTPUT_EXTRA_COLUMNS = ["recency", "frequency", "monetary", "segment", "value_tag", "detail_link"]


# ----------------------------------------------------------------- module helpers
def _odd(value):
    value = int(value)
    return value if value % 2 == 1 else value + 1


def _loess(values, span):
    """Local linear LOESS smoother with tricube weights (pure numpy)."""
    y = np.asarray(values, dtype=float)
    n = y.size
    if n == 0:
        return y.copy()
    if n < 3:
        return np.full(n, y.mean())
    span = int(min(max(span, 3), n))
    half = span // 2
    x = np.arange(n, dtype=float)
    fitted = np.empty(n)
    for i in range(n):
        lo = min(max(i - half, 0), n - span)
        hi = lo + span
        xs = x[lo:hi]
        ys = y[lo:hi]
        dist = np.abs(xs - i)
        max_dist = dist.max() * 1.0001 + 1e-12
        w = (1.0 - (dist / max_dist) ** 3) ** 3
        sw = w.sum()
        mx = (w * xs).sum() / sw
        my = (w * ys).sum() / sw
        sxx = (w * (xs - mx) ** 2).sum()
        sxy = (w * (xs - mx) * (ys - my)).sum()
        slope = sxy / sxx if sxx > 1e-12 else 0.0
        fitted[i] = my + slope * (i - mx)
    return fitted


def _stl_decompose(values):
    """Simplified STL decomposition (inner loop of LOESS smoothing) using numpy only.

    Returns (trend, seasonal, residual) arrays of the same length as values.
    """
    y = np.asarray(values, dtype=float)
    n = y.size
    if n < 4:
        return y.copy(), np.zeros(n), np.zeros(n)

    period = min(12, n // 2)
    trend_span = _odd(int(round(1.5 * period)))
    trend = np.zeros(n)
    seasonal = np.zeros(n)

    for _ in range(2):
        detrended = y - trend
        cycle = np.zeros(n)
        for k in range(period):
            idx = np.arange(k, n, period)
            cycle[idx] = _loess(detrended[idx], span=7)
        low = _loess(cycle, span=_odd(period))
        seasonal = cycle - low
        trend = _loess(y - seasonal, span=trend_span)

    residual = y - trend - seasonal
    return trend, seasonal, residual


def _score(series, rule):
    """Map a metric to score 3 (high), 2 (medium) or 1 (low)."""
    values = series.to_numpy(dtype=float)
    high, medium = rule["high"], rule["medium"]
    if rule["higher_is_better"]:
        scores = np.where(values >= high, 3, np.where(values >= medium, 2, 1))
    else:
        scores = np.where(values <= high, 3, np.where(values <= medium, 2, 1))
    return pd.Series(scores, index=series.index, dtype=int)


def compute_segment_statistics(df):
    """Store count proportion and amount contribution proportion per segment."""
    if df is None or df.empty:
        return pd.DataFrame(columns=SEGMENT_STAT_COLUMNS)

    stores = df[["store_id", "segment"]].drop_duplicates()
    total_stores = stores["store_id"].nunique()
    store_counts = stores.groupby("segment")["store_id"].nunique()
    amounts = df.groupby("segment")["amount"].sum()
    total_amount = float(df["amount"].sum())

    result = pd.DataFrame({"store_count": store_counts, "amount_total": amounts})
    result = result.fillna(0).reset_index()
    result["store_count_proportion"] = (
        result["store_count"] / total_stores if total_stores else 0.0
    ).round(4)
    if total_amount:
        result["amount_contribution_proportion"] = (result["amount_total"] / total_amount).round(4)
    else:
        result["amount_contribution_proportion"] = 0.0
    return result[SEGMENT_STAT_COLUMNS].sort_values("store_count", ascending=False).reset_index(drop=True)


# ------------------------------------------------------------------- processor
class DataProcessor:
    """Runs the cleansing, feature engineering and segmentation pipeline."""

    def __init__(self):
        self._store_df = None
        self._sales_df = None
        self._warehouse_df = None

    def load_data(self, store_df, sales_df, warehouse_df):
        for name, frame in (("store_df", store_df), ("sales_df", sales_df), ("warehouse_df", warehouse_df)):
            if not isinstance(frame, pd.DataFrame):
                raise TypeError(f"{name} must be a pandas DataFrame")
        self._store_df = store_df.copy()
        self._sales_df = sales_df.copy()
        self._warehouse_df = warehouse_df.copy()

    def _require_loaded(self):
        if self._store_df is None or self._sales_df is None or self._warehouse_df is None:
            raise RuntimeError("No data loaded. Call load_data() first.")

    def _clean_store_dimension(self):
        store = self._store_df.copy()
        brand = store["brand_name"].astype(object)
        missing = brand.isna() | brand.astype(str).str.strip().eq("")
        store["brand_name"] = brand.where(~missing, DEFAULT_BRAND_NAME)
        store["opening_date"] = pd.to_datetime(store["opening_date"], errors="coerce")
        return store

    def _clean_sales(self):
        sales = self._sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        # remove records where amount is NULL (and unparsable dates)
        return sales.dropna(subset=["trans_date", "amount"])

    def data_integration(self):
        """Join, filter, clean and deduplicate the loaded tables."""
        self._require_loaded()
        store = self._clean_store_dimension()
        sales = self._clean_sales()
        warehouse = self._warehouse_df.drop_duplicates(subset=["biz_id"]).copy()

        high_value_mask = store["a_value_type"] == HIGH_VALUE_TYPE
        if RELEVANT_PRIVATE_DOMAIN_TYPES is not None:
            high_value_mask = high_value_mask & store["private_domain_type"].isin(
                RELEVANT_PRIVATE_DOMAIN_TYPES
            )
        high_value_stores = store[high_value_mask]

        joined = sales.merge(high_value_stores, on="store_key", how="inner")
        joined = joined.merge(warehouse, on="biz_id", how="inner")

        # outlier filtering: non-positive amounts and transactions before opening
        valid = (joined["amount"] > 0) & (joined["trans_date"] >= joined["opening_date"])
        joined = joined[valid]

        # deduplication on biz_id + trans_date + store_id, keep latest by trans_date desc
        joined = joined.sort_values("trans_date", ascending=False, kind="mergesort")
        joined = joined.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")

        joined = joined.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort")
        return joined.reset_index(drop=True)

    @staticmethod
    def _prepare_amount_frame(df):
        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        return data.dropna(subset=["store_id", "trans_date", "amount"])

    def calculate_rfm_metrics(self, df):
        """One row per store: store_id, recency (days), frequency and monetary (per month)."""
        if df is None or df.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        data = self._prepare_amount_frame(df)
        if data.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        now = pd.Timestamp(datetime.now())
        agg = data.groupby("store_id").agg(
            first_date=("trans_date", "min"),
            last_date=("trans_date", "max"),
            tx_count=("amount", "size"),
            total_amount=("amount", "sum"),
        ).reset_index()

        agg["recency"] = (now - agg["last_date"]).dt.days.clip(lower=0).astype(int)
        agg["months"] = ((agg["last_date"] - agg["first_date"]).dt.days / 30.0).clip(lower=1.0)
        agg["frequency"] = agg["tx_count"] / agg["months"]
        agg["monetary"] = agg["total_amount"] / agg["months"]
        return agg[RFM_COLUMNS].reset_index(drop=True)

    def time_series_decomposition(self, df):
        """STL-style decomposition of each store's monthly transaction amount.

        Returns one row per store with the latest trend, seasonal and residual values.
        """
        if df is None or df.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)

        data = self._prepare_amount_frame(df)
        rows = []
        for store_id, group in data.groupby("store_id"):
            monthly = (
                group.set_index("trans_date")["amount"]
                .sort_index()
                .resample("MS")
                .sum()
            )
            values = monthly.to_numpy(dtype=float)
            trend, seasonal, residual = _stl_decompose(values)
            rows.append({
                "store_id": store_id,
                "trend": float(trend[-1]),
                "seasonal": float(seasonal[-1]),
                "residual": float(residual[-1]),
            })
        return pd.DataFrame(rows, columns=DECOMP_COLUMNS)

    def generate_value_tags(self, rfm_df, decomp_df):
        """Combine RFM metrics and STL trend into value_tag per store."""
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=TAG_COLUMNS)

        base = rfm_df[["store_id", "recency", "monetary"]].merge(
            decomp_df[["store_id", "trend"]], on="store_id", how="left"
        )
        monetary = base["monetary"].astype(float)
        safe_monetary = monetary.where(monetary > 0)
        ratio = (base["trend"].astype(float) / safe_monetary)
        ratio = ratio.replace([np.inf, -np.inf], np.nan).fillna(1.0)

        growth = (ratio >= GROWTH_RATIO).to_numpy()
        stable = (
            (ratio >= STABLE_RATIO) & (ratio < GROWTH_RATIO)
            & (base["recency"] <= STABLE_MAX_RECENCY)
        ).to_numpy()

        tags = np.select(
            [growth, stable],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return pd.DataFrame({"store_id": base["store_id"].to_numpy(), "value_tag": tags},
                            columns=TAG_COLUMNS)

    def rfm_segmentation(self, rfm_df):
        """Add R_score, F_score, M_score (1-3) and segment name."""
        out = rfm_df.copy()
        out["R_score"] = _score(out["recency"], RFM_THRESHOLDS["recency"])
        out["F_score"] = _score(out["frequency"], RFM_THRESHOLDS["frequency"])
        out["M_score"] = _score(out["monetary"], RFM_THRESHOLDS["monetary"])

        r_high = (out["R_score"].to_numpy() == 3).astype(int)
        f_high = (out["F_score"].to_numpy() == 3).astype(int)
        m_high = (out["M_score"].to_numpy() == 3).astype(int)
        out["segment"] = [
            SEGMENT_NAMES[(int(r), int(f), int(m))]
            for r, f, m in zip(r_high, f_high, m_high)
        ]
        return out

    def segment_statistics(self, df):
        """Store count and amount contribution proportions per segment."""
        return compute_segment_statistics(df)

    @staticmethod
    def build_detail_link(git_repo, biz_id, store_id, trans_date):
        """Repository URI with query parameters for the warehouse, store and transaction date."""
        date_text = pd.Timestamp(trans_date).strftime("%Y-%m-%d")
        repo = str(git_repo).rstrip("/")
        return (
            f"{repo}?{DETAIL_LINK_BIZ_PARAM}={biz_id}"
            f"&{DETAIL_LINK_STORE_PARAM}={store_id}"
            f"&{DETAIL_LINK_DATE_PARAM}={date_text}"
        )

    def process_all(self):
        """Run the whole pipeline; one row per transaction."""
        integrated = self.data_integration()
        output_columns = list(integrated.columns) + OUTPUT_EXTRA_COLUMNS
        if integrated.empty:
            return pd.DataFrame(columns=output_columns)

        source = integrated[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(source)
        decomp = self.time_series_decomposition(source)
        tags = self.generate_value_tags(rfm, decomp)
        segmented = self.rfm_segmentation(rfm)

        store_level = segmented[["store_id", "recency", "frequency", "monetary", "segment"]].merge(
            tags, on="store_id", how="left"
        )
        result = integrated.merge(store_level, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        result["detail_link"] = [
            self.build_detail_link(repo, biz, store, date)
            for repo, biz, store, date in zip(
                result["git_repo"], result["biz_id"], result["store_id"], result["trans_date"]
            )
        ]
        return result[output_columns].reset_index(drop=True)
