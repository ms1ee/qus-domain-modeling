import numpy as np
import pandas as pd
from datetime import datetime
from urllib.parse import quote

# ---------------------------------------------------------------------------
# Business constants / configurable thresholds
# ---------------------------------------------------------------------------

HIGH_VALUE_LABEL = "High Value"
DEFAULT_BRAND = "Unknown Brand"

# Private domain types used by the simulated data (reference list only;
# high-value stores are retained regardless of their private domain type).
RELEVANT_PRIVATE_DOMAIN_TYPES = [
    "Mini Program",
    "Official Account",
    "Enterprise WeChat",
    "Community Group",
    "Standalone App",
]

# Base URL of the simulated data-detail pages (warehouse repositories).
DETAIL_LINK_BASE = "https://git.example.com"

# RFM tier thresholds (industry-style, configurable here).
#   recency  (days since last transaction): <= high -> 3, <= mid -> 2, else 1 (lower is better)
#   frequency (avg transactions per month): >= high -> 3, >= mid -> 2, else 1
#   monetary  (avg monthly transaction amount): >= high -> 3, >= mid -> 2, else 1
RFM_THRESHOLDS = {
    "recency": {"high": 30, "mid": 90},
    "frequency": {"high": 1.0, "mid": 0.5},
    "monetary": {"high": 10000.0, "mid": 3000.0},
}

# Time-series / value tag configuration
STL_PERIOD = 12                  # monthly seasonality
TREND_THRESHOLD = 0.02           # relative monthly growth threshold for trend direction
DORMANT_RECENCY_DAYS = 180       # stores silent longer than this cannot be "Growth"

VALUE_TAG_GROWTH = "Growth High Value"
VALUE_TAG_STABLE = "Stable High Value"
VALUE_TAG_POTENTIAL = "Potential High Value"

# (R_high, F_high, M_high) -> segment name
SEGMENT_MAP = {
    (1, 1, 1): "High-Value Customer",
    (0, 1, 1): "Important Retention Customer",
    (1, 0, 1): "Important Development Customer",
    (0, 0, 1): "Important Recovery Customer",
    (1, 1, 0): "General Value Customer",
    (0, 1, 0): "General Retained Customer",
    (1, 0, 0): "General New Customer",
    (0, 0, 0): "General Development Customer",
}
SEGMENT_NAMES = list(SEGMENT_MAP.values())

RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
DECOMP_COLUMNS = ["store_id", "trend", "seasonal", "residual"]
TAG_COLUMNS = ["store_id", "value_tag"]
SEGMENT_RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary",
                       "R_score", "F_score", "M_score", "segment"]
PROCESSED_COLUMNS = [
    "store_key", "store_id", "brand_name", "org_path", "private_domain_type",
    "a_value_type", "opening_date", "biz_id", "trans_date", "amount", "git_repo",
    "recency", "frequency", "monetary", "segment", "value_tag", "detail_link",
]

_SK = "_join_store_key"
_BK = "_join_biz_id"


def _join_key(series):
    """Normalize a join key so that int/str or padded values still match."""
    return series.astype(str).str.strip()


def _stl_like(values, period):
    """
    Simplified STL-style additive decomposition using only numpy/pandas.
    Returns (trend, seasonal, residual) numpy arrays with the same length as values.
    """
    values = np.asarray(values, dtype=float)
    n = len(values)
    if n == 0:
        empty = np.zeros(0)
        return empty, empty, empty

    series = pd.Series(values)
    if period < 2 or n < 2 * period:
        window = min(3, n)
        trend = series.rolling(window, center=True, min_periods=1).mean().to_numpy()
        seasonal = np.zeros(n)
    else:
        trend = series.rolling(period, center=True,
                               min_periods=period // 2 + 1).mean().to_numpy()
        trend = pd.Series(trend).bfill().ffill().to_numpy()
        detrended = values - trend
        positions = np.arange(n) % period
        pos_means = np.zeros(period)
        for p in range(period):
            d = detrended[positions == p]
            d = d[~np.isnan(d)]
            pos_means[p] = d.mean() if d.size else 0.0
        pos_means -= pos_means.mean()
        seasonal = pos_means[positions]

    trend = np.asarray(trend, dtype=float)
    trend = np.where(np.isnan(trend), 0.0, trend)
    residual = values - trend - seasonal
    return trend, seasonal, residual


def _normalized_slope(trend):
    """Linear slope of the trend component divided by its mean (relative growth per month)."""
    trend = np.asarray(trend, dtype=float)
    if trend.size < 2:
        return 0.0
    x = np.arange(trend.size, dtype=float)
    slope = float(np.polyfit(x, trend, 1)[0])
    mean_abs = float(np.abs(trend.mean()))
    return slope / mean_abs if mean_abs > 0 else 0.0


class DataProcessor:
    def __init__(self):
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None

    # ------------------------------------------------------------------
    # Loading and integration
    # ------------------------------------------------------------------
    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()

    def data_integration(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise ValueError("No data loaded. Call load_data() first.")

        # Store dimension: fill missing brand, keep high-value stores
        stores = self.store_df.copy()
        brand = stores["brand_name"].astype(object)
        brand = brand.where(brand.notna() & (brand.astype(str).str.strip() != ""), DEFAULT_BRAND)
        stores["brand_name"] = brand
        stores["opening_date"] = pd.to_datetime(stores["opening_date"], errors="coerce")
        value_type = stores["a_value_type"].astype(str).str.strip().str.lower()
        stores = stores[value_type == HIGH_VALUE_LABEL.lower()].copy()
        stores[_SK] = _join_key(stores["store_key"])
        # store_key is taken from the sales side; avoid _x/_y column collisions
        stores = stores.drop(columns=["store_key"])

        # Sales detail: drop NULL amounts and invalid dates
        sales = self.sales_df.copy()
        # store_id comes from the store dimension (authoritative), not from sales
        sales = sales.drop(columns=[c for c in ["store_id"] if c in sales.columns])
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales.dropna(subset=["amount", "trans_date"])
        sales[_SK] = _join_key(sales["store_key"])
        sales[_BK] = _join_key(sales["biz_id"])

        # Warehouse dimension
        warehouse = self.warehouse_df.copy()
        warehouse[_BK] = _join_key(warehouse["biz_id"])
        warehouse = warehouse.drop(columns=["biz_id"])
        warehouse = warehouse.drop(columns=[c for c in ["store_key"] if c in warehouse.columns])
        warehouse = warehouse.drop_duplicates(subset=[_BK], keep="first")

        # Multi-table join: store_key (store <-> sales), biz_id (sales <-> warehouse)
        joined = sales.merge(stores, on=_SK, how="inner")
        joined = joined.merge(warehouse, on=_BK, how="inner")
        joined = joined.drop(columns=[_SK, _BK])

        # Outlier filtering: amount <= 0 or trans_date before opening date
        joined = joined[
            (joined["amount"] > 0)
            & (joined["trans_date"] >= joined["opening_date"])
        ]

        # Deduplication on biz_id + trans_date + store_id, keep latest (desc sort, first row)
        joined = joined.sort_values("trans_date", ascending=False, kind="mergesort")
        joined = joined.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")

        joined = joined.sort_values(["store_id", "trans_date"]).reset_index(drop=True)
        return joined

    # ------------------------------------------------------------------
    # RFM metrics
    # ------------------------------------------------------------------
    def calculate_rfm_metrics(self, df):
        if df is None or df.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["amount", "trans_date"])

        now = datetime.now()
        rows = []
        for store_id, group in data.groupby("store_id"):
            first_date = group["trans_date"].min()
            last_date = group["trans_date"].max()
            months = max(1.0, (last_date - first_date).days / 30)
            recency = max(0, (now - last_date.to_pydatetime()).days)
            frequency = len(group) / months
            monetary = group["amount"].sum() / months
            rows.append({
                "store_id": store_id,
                "recency": int(recency),
                "frequency": float(frequency),
                "monetary": float(monetary),
            })
        return pd.DataFrame(rows, columns=RFM_COLUMNS)

    # ------------------------------------------------------------------
    # Time-series decomposition
    # ------------------------------------------------------------------
    def time_series_decomposition(self, df):
        if df is None or df.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["amount", "trans_date"])

        rows = []
        for store_id, group in data.groupby("store_id"):
            monthly = group.set_index("trans_date")["amount"].sort_index().resample("MS").sum()
            values = monthly.to_numpy(dtype=float)
            trend, seasonal, residual = _stl_like(values, STL_PERIOD)
            rows.append({
                "store_id": store_id,
                # relative monthly growth rate of the trend component
                "trend": float(_normalized_slope(trend)),
                # seasonal amplitude
                "seasonal": float(np.max(seasonal) - np.min(seasonal)) if seasonal.size else 0.0,
                # residual volatility
                "residual": float(np.std(residual)) if residual.size else 0.0,
            })
        return pd.DataFrame(rows, columns=DECOMP_COLUMNS)

    # ------------------------------------------------------------------
    # Value tags (RFM + STL trend)
    # ------------------------------------------------------------------
    def generate_value_tags(self, rfm_df, decomp_df):
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=TAG_COLUMNS)

        decomp_part = decomp_df[["store_id", "trend"]] if decomp_df is not None and not decomp_df.empty \
            else pd.DataFrame(columns=["store_id", "trend"])
        merged = rfm_df[["store_id", "recency"]].merge(decomp_part, on="store_id", how="left")
        trend = pd.to_numeric(merged["trend"], errors="coerce").fillna(0.0).to_numpy()
        recency = merged["recency"].to_numpy()

        growth = (trend > TREND_THRESHOLD) & (recency <= DORMANT_RECENCY_DAYS)
        potential = (trend < -TREND_THRESHOLD) | (recency > DORMANT_RECENCY_DAYS)
        tags = np.select(
            [growth, potential],
            [VALUE_TAG_GROWTH, VALUE_TAG_POTENTIAL],
            default=VALUE_TAG_STABLE,
        )
        return pd.DataFrame({"store_id": merged["store_id"].to_numpy(), "value_tag": tags},
                            columns=TAG_COLUMNS)

    # ------------------------------------------------------------------
    # RFM segmentation
    # ------------------------------------------------------------------
    def rfm_segmentation(self, rfm_df):
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=SEGMENT_RFM_COLUMNS)

        out = rfm_df.copy()
        rec = out["recency"].to_numpy(dtype=float)
        freq = out["frequency"].to_numpy(dtype=float)
        mon = out["monetary"].to_numpy(dtype=float)

        r_t = RFM_THRESHOLDS["recency"]
        f_t = RFM_THRESHOLDS["frequency"]
        m_t = RFM_THRESHOLDS["monetary"]

        r_score = np.select([rec <= r_t["high"], rec <= r_t["mid"]], [3, 2], default=1)
        f_score = np.select([freq >= f_t["high"], freq >= f_t["mid"]], [3, 2], default=1)
        m_score = np.select([mon >= m_t["high"], mon >= m_t["mid"]], [3, 2], default=1)

        out["R_score"] = r_score.astype(int)
        out["F_score"] = f_score.astype(int)
        out["M_score"] = m_score.astype(int)

        segments = []
        for r, f, m in zip(out["R_score"], out["F_score"], out["M_score"]):
            key = (int(r == 3), int(f == 3), int(m == 3))
            segments.append(SEGMENT_MAP[key])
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

        result = df.merge(
            seg[["store_id", "recency", "frequency", "monetary", "segment"]],
            on="store_id", how="left",
        )
        result = result.merge(tags, on="store_id", how="left")

        result["trans_date"] = pd.to_datetime(result["trans_date"])
        date_str = result["trans_date"].dt.strftime("%Y-%m-%d")
        # Detail link: https://<base>/<warehouse>/stores/<store>/<YYYY-MM-DD>
        # Each path parameter is percent-encoded so the URL stays valid and copyable.
        result["detail_link"] = (
            DETAIL_LINK_BASE
            + "/" + result["git_repo"].astype(str).map(lambda v: quote(v, safe=""))
            + "/stores/" + result["store_id"].astype(str).map(lambda v: quote(v, safe=""))
            + "/" + date_str
        )
        return result.reset_index(drop=True)

    # ------------------------------------------------------------------
    # Segment statistics
    # ------------------------------------------------------------------
    def segment_statistics(self, df):
        columns = ["store_count", "store_ratio", "amount_total", "amount_ratio"]
        if df is None or df.empty:
            stat = pd.DataFrame(0, index=SEGMENT_NAMES, columns=columns, dtype=float)
            stat["store_count"] = stat["store_count"].astype(int)
            stat.index.name = "segment"
            return stat

        stores = df.drop_duplicates("store_id")
        total_stores = stores["store_id"].nunique()
        total_amount = float(df["amount"].sum())

        store_counts = stores.groupby("segment")["store_id"].nunique()
        amounts = df.groupby("segment")["amount"].sum()

        stat = pd.DataFrame(index=SEGMENT_NAMES)
        stat["store_count"] = store_counts.reindex(SEGMENT_NAMES).fillna(0).astype(int)
        stat["store_ratio"] = stat["store_count"] / total_stores if total_stores else 0.0
        stat["amount_total"] = amounts.reindex(SEGMENT_NAMES).fillna(0.0).astype(float)
        stat["amount_ratio"] = stat["amount_total"] / total_amount if total_amount else 0.0
        stat.index.name = "segment"
        return stat.round(4)
