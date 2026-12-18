"""Data integration, cleansing, feature engineering and RFM segmentation."""

from datetime import datetime

import numpy as np
import pandas as pd

HIGH_VALUE_TYPES = ("High", "High Value")
ALLOWED_PRIVATE_DOMAIN_TYPES = ("Headquarters Direct", "Regional Focus")
UNKNOWN_BRAND = "Unknown Brand"
UNKNOWN_REPO = "unknown_repo"
DEDUP_KEYS = ["biz_id", "trans_date", "store_id"]

# Configurable industry thresholds.
# Recency is compared in weeks (lower is better); score 3 if <= high, 2 if <= medium, else 1.
# Frequency and monetary are monthly averages (higher is better); score 3 if >= high, 2 if >= medium, else 1.
RFM_THRESHOLDS = {
    "recency_weeks": {"high": 4.0, "medium": 12.0},
    "frequency": {"high": 1.0, "medium": 0.5},
    "monetary": {"high": 10000.0, "medium": 3000.0},
}

# Value tag rule: ratio = STL trend / average monthly amount.
TREND_GROWTH_RATIO = 1.05
TREND_STABLE_RATIO = 0.95

# Key: (R is high, F is high, M is high) where "high" means score 3.
SEGMENT_NAMES = {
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
TAG_COLUMNS = ["store_id", "value_tag"]
SEGMENT_COLUMNS = ["store_id", "recency", "frequency", "monetary",
                   "R_score", "F_score", "M_score", "segment"]
RESULT_EXTRA_COLUMNS = ["recency", "frequency", "monetary", "segment", "value_tag", "detail_link"]
STATS_COLUMNS = ["segment", "store_count", "store_count_proportion",
                 "total_amount", "amount_contribution_proportion"]


def _loess(y, window):
    """Locally weighted linear regression (tricube weights) evaluated at every point."""
    y = np.asarray(y, dtype=float)
    n = len(y)
    x = np.arange(n, dtype=float)
    k = max(2, min(int(window), n))
    out = np.empty(n, dtype=float)
    for i in range(n):
        d = np.abs(x - x[i])
        h = np.sort(d)[k - 1] + 1e-9
        w = np.clip(1.0 - (d / h) ** 3, 0.0, None) ** 3
        sw = np.sqrt(w)
        design = np.column_stack([np.ones(n), x - x[i]])
        beta = np.linalg.lstsq(design * sw[:, None], y * sw, rcond=None)[0]
        out[i] = beta[0]
    return out


def _stl_last_components(values):
    """Simplified STL decomposition; returns the trend, seasonal and residual of the latest period."""
    values = np.asarray(values, dtype=float)
    n = len(values)
    if n == 0:
        return 0.0, 0.0, 0.0
    if n < 4:
        trend = float(np.mean(values))
        return trend, 0.0, float(values[-1] - trend)

    period = 12 if n >= 24 else max(2, n // 2)
    window = min(n, 2 * period + 1)
    seasonal = np.zeros(n)
    trend = np.zeros(n)
    positions = np.arange(n) % period

    for _ in range(2):  # inner loop iterations
        trend = _loess(values - seasonal, window)
        detrended = values - trend
        cycle = np.array([detrended[positions == p].mean() for p in range(period)])
        cycle = cycle - cycle.mean()
        seasonal = cycle[positions]

    residual = values - trend - seasonal
    return float(trend[-1]), float(seasonal[-1]), float(residual[-1])


class DataProcessor:
    """Loads simulated tables, cleanses and integrates them, and computes analytics features."""

    def __init__(self):
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None
        self.integrated_df = None

    # ------------------------------------------------------------------ loading
    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy() if store_df is not None else pd.DataFrame()
        self.sales_df = sales_df.copy() if sales_df is not None else pd.DataFrame()
        self.warehouse_df = warehouse_df.copy() if warehouse_df is not None else pd.DataFrame()
        self.integrated_df = None

    # ------------------------------------------------------- integration/cleansing
    def data_integration(self):
        """Clean, join and filter the loaded tables; returns one row per valid transaction."""
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise ValueError("load_data must be called before data_integration")

        # Store dimension: fill brand names, keep high-value stores in allowed domains.
        stores = self.store_df.copy()
        stores["brand_name"] = stores["brand_name"].fillna("").astype(str).str.strip()
        stores.loc[stores["brand_name"] == "", "brand_name"] = UNKNOWN_BRAND
        stores["a_value_type"] = stores["a_value_type"].astype(str).str.strip()
        stores = stores[stores["a_value_type"].isin(HIGH_VALUE_TYPES)]
        stores = stores[stores["private_domain_type"].isin(ALLOWED_PRIVATE_DOMAIN_TYPES)]
        stores = stores.drop_duplicates(subset=["store_key"]).copy()
        stores["opening_date"] = pd.to_datetime(stores["opening_date"], errors="coerce")

        # Sales detail: drop NULL amounts and invalid dates.
        sales = self.sales_df.copy()
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales = sales.dropna(subset=["amount", "trans_date"])
        sales["trans_date"] = sales["trans_date"].dt.normalize()
        # store_id comes from the store dimension to avoid a duplicated column.
        sales = sales.drop(columns=["store_id"], errors="ignore")

        merged = sales.merge(stores, on="store_key", how="inner")

        # Outlier filtering: non-positive amounts and transactions before opening.
        merged = merged[(merged["amount"] > 0) & (merged["trans_date"] >= merged["opening_date"])]

        # Warehouse information via biz_id.
        warehouses = self.warehouse_df[["biz_id", "git_repo"]].drop_duplicates(subset=["biz_id"])
        merged = merged.merge(warehouses, on="biz_id", how="left")
        merged["git_repo"] = merged["git_repo"].fillna(UNKNOWN_REPO)

        # Deduplication: keep the latest record per (biz_id, trans_date, store_id).
        merged = merged.sort_values("trans_date", ascending=False, kind="mergesort")
        merged = merged.drop_duplicates(subset=DEDUP_KEYS, keep="first")
        merged = merged.sort_values(["biz_id", "trans_date", "store_id"]).reset_index(drop=True)

        self.integrated_df = merged
        return merged

    # ------------------------------------------------------------ RFM metrics
    def calculate_rfm_metrics(self, df):
        """One row per store: recency (days to now), frequency and monetary (monthly averages)."""
        if df is None or df.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["amount"])
        now = datetime.now()

        rows = []
        for store_id, group in data.groupby("store_id"):
            first = group["trans_date"].min()
            last = group["trans_date"].max()
            months = max((last - first).days / 30.0, 1.0)
            recency = max((now - last).days, 0)
            frequency = len(group) / months
            monetary = float(group["amount"].sum()) / months
            rows.append({
                "store_id": store_id,
                "recency": int(recency),
                "frequency": float(frequency),
                "monetary": float(monetary),
            })
        return pd.DataFrame(rows, columns=RFM_COLUMNS)

    # ------------------------------------------------------ STL decomposition
    def time_series_decomposition(self, df):
        """One row per store: STL trend, seasonal and residual of the monthly transaction amount."""
        if df is None or df.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["amount"]).sort_values("trans_date")

        rows = []
        for store_id, group in data.groupby("store_id"):
            monthly = group.set_index("trans_date")["amount"].resample("MS").sum().astype(float)
            trend, seasonal, residual = _stl_last_components(monthly.values)
            rows.append({
                "store_id": store_id,
                "trend": trend,
                "seasonal": seasonal,
                "residual": residual,
            })
        return pd.DataFrame(rows, columns=DECOMP_COLUMNS)

    # ------------------------------------------------------------ value tags
    def generate_value_tags(self, rfm_df, decomp_df):
        """One row per store with value_tag derived from the STL trend relative to monthly average."""
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=TAG_COLUMNS)

        decomp = decomp_df if decomp_df is not None else pd.DataFrame(columns=DECOMP_COLUMNS)
        merged = rfm_df[["store_id", "monetary"]].merge(
            decomp[["store_id", "trend"]], on="store_id", how="left"
        )
        trend = merged["trend"].fillna(merged["monetary"])
        base = merged["monetary"].replace(0, np.nan)
        ratio = (trend / base).replace([np.inf, -np.inf], np.nan).fillna(1.0)

        tags = np.select(
            [ratio >= TREND_GROWTH_RATIO, ratio >= TREND_STABLE_RATIO],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return pd.DataFrame({"store_id": merged["store_id"].values, "value_tag": tags},
                            columns=TAG_COLUMNS)

    # ------------------------------------------------------- RFM segmentation
    def rfm_segmentation(self, rfm_df):
        """Adds R/F/M scores (1-3) and an 8-way segment label to the RFM metrics."""
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=SEGMENT_COLUMNS)

        result = rfm_df[RFM_COLUMNS].copy().reset_index(drop=True)
        weeks = result["recency"].astype(float) / 7.0
        r_t = RFM_THRESHOLDS["recency_weeks"]
        f_t = RFM_THRESHOLDS["frequency"]
        m_t = RFM_THRESHOLDS["monetary"]

        result["R_score"] = np.select([weeks <= r_t["high"], weeks <= r_t["medium"]],
                                      [3, 2], default=1).astype(int)
        result["F_score"] = np.select([result["frequency"] >= f_t["high"],
                                       result["frequency"] >= f_t["medium"]],
                                      [3, 2], default=1).astype(int)
        result["M_score"] = np.select([result["monetary"] >= m_t["high"],
                                       result["monetary"] >= m_t["medium"]],
                                      [3, 2], default=1).astype(int)

        result["segment"] = [
            SEGMENT_NAMES[(bool(r >= 3), bool(f >= 3), bool(m >= 3))]
            for r, f, m in zip(result["R_score"], result["F_score"], result["M_score"])
        ]
        return result[SEGMENT_COLUMNS]

    # ----------------------------------------------------------- full pipeline
    def process_all(self):
        """Run the whole pipeline; returns one row per valid transaction with analytics columns."""
        integrated = self.data_integration()
        result_columns = list(integrated.columns) + RESULT_EXTRA_COLUMNS
        if integrated.empty:
            return pd.DataFrame(columns=result_columns)

        base = integrated[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(base)
        decomp = self.time_series_decomposition(base)
        tags = self.generate_value_tags(rfm, decomp)
        segments = self.rfm_segmentation(rfm)

        metrics = segments[["store_id", "recency", "frequency", "monetary", "segment"]]
        result = integrated.merge(metrics, on="store_id", how="left")
        result = result.merge(tags, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        result["detail_link"] = (
            "repo://" + result["git_repo"].astype(str)
            + "/detail?store_id=" + result["store_id"].astype(str)
            + "&date=" + result["trans_date"].dt.strftime("%Y-%m-%d")
        )
        return result[result_columns].reset_index(drop=True)

    # ------------------------------------------------------- statistics
    @staticmethod
    def segment_statistics(df):
        """Store count and transaction amount contribution proportions per segment."""
        if df is None or df.empty or "segment" not in df.columns:
            return pd.DataFrame(columns=STATS_COLUMNS)

        store_seg = df.drop_duplicates(subset=["store_id"])
        counts = store_seg.groupby("segment")["store_id"].nunique()
        amounts = df.groupby("segment")["amount"].sum()
        stats = pd.DataFrame({"store_count": counts, "total_amount": amounts}).fillna(0)

        total_stores = float(stats["store_count"].sum())
        total_amount = float(stats["total_amount"].sum())
        stats["store_count_proportion"] = (
            stats["store_count"] / total_stores if total_stores else 0.0
        )
        stats["amount_contribution_proportion"] = (
            stats["total_amount"] / total_amount if total_amount else 0.0
        )
        return stats.reset_index()[STATS_COLUMNS]
