"""Data integration, cleansing, RFM analysis, STL decomposition and segmentation."""

from datetime import datetime

import numpy as np
import pandas as pd


PROCESSED_COLUMNS = [
    "store_key", "trans_date", "store_id", "amount", "biz_id", "brand_name",
    "org_path", "private_domain_type", "a_value_type", "opening_date", "git_repo",
    "recency", "frequency", "monetary", "R_score", "F_score", "M_score",
    "segment", "value_tag", "detail_link",
]

INTEGRATED_COLUMNS = [
    "store_key", "trans_date", "amount", "biz_id", "store_id", "brand_name",
    "org_path", "private_domain_type", "a_value_type", "opening_date", "git_repo",
]

ALLOWED_PRIVATE_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus"]

# The PRD uses both 'High' (section 2.1) and 'High Value' (section 1) for the
# high-value attribute; both spellings are accepted.
HIGH_VALUE_TYPES = ["High", "High Value"]

UNKNOWN_WAREHOUSE = "Unknown Warehouse"
UNKNOWN_BRAND = "Unknown Brand"

_JOIN_KEY = "_join_store_key"


def _loess_smooth(values, window):
    """
    Local linear (LOESS-style) smoothing with tricube weights over the
    `window` nearest neighbours of each point (indexed by position).
    """
    y = np.asarray(values, dtype=float)
    n = y.size
    if n == 0:
        return y.copy()
    if n < 3:
        return np.full(n, y.mean())

    x = np.arange(n, dtype=float)
    k = min(n, max(3, int(window)))
    out = np.empty(n)
    for i in range(n):
        d = np.abs(x - x[i])
        idx = np.argsort(d, kind="stable")[:k]
        h = d[idx].max()
        if h <= 0:
            out[i] = y[idx].mean()
            continue
        w = (1.0 - (d[idx] / h) ** 3) ** 3
        sw = w.sum()
        if sw <= 0:
            out[i] = y[idx].mean()
            continue
        xs = x[idx]
        ys = y[idx]
        mx = (w * xs).sum() / sw
        my = (w * ys).sum() / sw
        sxx = (w * (xs - mx) ** 2).sum()
        sxy = (w * (xs - mx) * (ys - my)).sum()
        slope = sxy / sxx if sxx > 1e-12 else 0.0
        out[i] = my + slope * (x[i] - mx)
    return out


def _stl_decompose(y, period, inner_iterations=2):
    """
    STL-style additive decomposition (Loess-based trend, cycle-subseries
    smoothing and low-pass removal) implemented with numpy/pandas only.
    Returns (trend, seasonal, residual) arrays of the same length as y.
    """
    y = np.asarray(y, dtype=float)
    n = y.size
    trend_window = 2 * period + 1
    seasonal = np.zeros(n)
    trend = np.zeros(n)

    for _ in range(inner_iterations):
        trend = _loess_smooth(y - seasonal, trend_window)
        detrended = y - trend
        cycle = np.zeros(n)
        for p in range(period):
            pos = np.arange(p, n, period)
            if pos.size:
                cycle[pos] = _loess_smooth(detrended[pos], min(7, pos.size))
        low = pd.Series(cycle).rolling(window=period, center=True, min_periods=1).mean().to_numpy()
        seasonal = cycle - low

    residual = y - trend - seasonal
    return trend, seasonal, residual


class DataProcessor:
    """Runs the analytics pipeline over the loaded simulated tables."""

    STL_PERIOD = 12

    # Configurable industry thresholds for RFM tiers (score 3 = best tier).
    RFM_THRESHOLDS = {
        "recency_weeks": {"high": 4.0, "medium": 12.0},   # lower is better
        "frequency": {"high": 4.0, "medium": 2.0},        # avg monthly transactions
        "monetary": {"high": 50000.0, "medium": 20000.0}, # avg monthly amount
    }

    # (R high, F high, M high) -> segment name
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

    def __init__(self):
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None
        self.integrated_df = None

    # ------------------------------------------------------------------
    # Loading and integration
    # ------------------------------------------------------------------
    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy() if store_df is not None else None
        self.sales_df = sales_df.copy() if sales_df is not None else None
        self.warehouse_df = warehouse_df.copy() if warehouse_df is not None else None
        self.integrated_df = None

    def _require_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise ValueError("Data must be loaded with load_data() before processing")

    def data_integration(self):
        """
        Join and filter the loaded tables:
          - store dimension filtered to high-value stores in the allowed private domain types
            (missing brand_name filled with 'Unknown Brand');
          - sales joined to stores via store_key (inner);
          - joined rows joined to warehouse via biz_id (left, missing codes marked).
        Returns the joined and filtered rows with all their columns.
        Cleansing and deduplication are performed by cleanse_data().
        """
        self._require_loaded()

        # --- Store dimension: missing brand, high-value filter, domain filter.
        store = self.store_df.copy()
        store = store[store["store_key"].notna()].copy()
        store[_JOIN_KEY] = store["store_key"].astype(str).str.strip()
        brand = store["brand_name"]
        valid_brand = brand.notna() & (brand.astype(str).str.strip() != "")
        store["brand_name"] = brand.where(valid_brand, UNKNOWN_BRAND)
        store["a_value_type"] = store["a_value_type"].astype(str).str.strip()
        store["private_domain_type"] = store["private_domain_type"].astype(str).str.strip()
        store = store[
            (store["a_value_type"].str.lower().isin([v.lower() for v in HIGH_VALUE_TYPES]))
            & (store["private_domain_type"].isin(ALLOWED_PRIVATE_DOMAIN_TYPES))
        ].copy()
        store["opening_date"] = pd.to_datetime(store["opening_date"], errors="coerce")
        store = store.drop_duplicates(subset=[_JOIN_KEY])
        # The sales table keeps its own store_key values; the store dimension
        # contributes its attributes (including store_id) through the join key.
        store = store.drop(columns=["store_key"])

        # --- Sales detail: type conversion only (cleansing happens in cleanse_data).
        sales = self.sales_df.copy()
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales = sales[sales["store_key"].notna()].copy()
        sales[_JOIN_KEY] = sales["store_key"].astype(str).str.strip()
        # store_id is taken from the store dimension table
        sales = sales.drop(columns=["store_id"], errors="ignore")

        # --- Join store dimension and sales via store_key.
        merged = sales.merge(store, on=_JOIN_KEY, how="inner")

        # --- Join sales with warehouse via biz_id (left join keeps all store-joined rows).
        wh = self.warehouse_df[["biz_id", "git_repo"]].drop_duplicates(subset=["biz_id"])
        merged = merged.merge(wh, on="biz_id", how="left")
        merged["git_repo"] = merged["git_repo"].fillna(UNKNOWN_WAREHOUSE)

        merged = merged.drop(columns=[_JOIN_KEY], errors="ignore")
        if merged.empty:
            return pd.DataFrame(columns=INTEGRATED_COLUMNS)
        return merged[INTEGRATED_COLUMNS].reset_index(drop=True)

    def cleanse_data(self, df):
        """
        Cleansing on joined rows:
          - remove records where amount is NULL;
          - remove outliers: amount <= 0 or trans_date earlier than opening_date;
          - deduplicate on (biz_id, trans_date, store_id), keeping the latest
            record (first row after sorting by trans_date descending).
        """
        if df is None or len(df) == 0:
            return pd.DataFrame(columns=INTEGRATED_COLUMNS)

        data = df.copy()
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["opening_date"] = pd.to_datetime(data["opening_date"], errors="coerce")

        data = data.dropna(subset=["amount", "trans_date"])
        data = data[data["amount"] > 0]
        data = data[data["trans_date"] >= data["opening_date"]]

        data = data.sort_values("trans_date", ascending=False, kind="mergesort")
        data = data.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")

        result = data.sort_values(["biz_id", "trans_date"], kind="mergesort").reset_index(drop=True)
        if result.empty:
            return pd.DataFrame(columns=INTEGRATED_COLUMNS)
        return result[INTEGRATED_COLUMNS]

    # ------------------------------------------------------------------
    # RFM metrics
    # ------------------------------------------------------------------
    def calculate_rfm_metrics(self, df):
        """
        df columns: store_id, trans_date, amount.
        Returns one row per store: store_id, recency, frequency, monetary.
          recency   - days between the last transaction and now
          frequency - average monthly transaction count
          monetary  - average monthly transaction amount
        """
        columns = ["store_id", "recency", "frequency", "monetary"]
        if df is None or len(df) == 0:
            return pd.DataFrame(columns=columns)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")

        grouped = data.groupby("store_id").agg(
            first_date=("trans_date", "min"),
            last_date=("trans_date", "max"),
            tx_count=("amount", "size"),
            total_amount=("amount", "sum"),
        ).reset_index()

        now = pd.Timestamp(datetime.now())
        grouped["recency"] = (now - grouped["last_date"]).dt.days.clip(lower=0).astype(int)
        months = ((grouped["last_date"] - grouped["first_date"]).dt.days / 30.0).clip(lower=1.0)
        grouped["frequency"] = grouped["tx_count"] / months
        grouped["monetary"] = grouped["total_amount"] / months

        return grouped[columns].reset_index(drop=True)

    # ------------------------------------------------------------------
    # STL decomposition
    # ------------------------------------------------------------------
    def _decompose_last(self, y):
        """Decompose a monthly series and return the latest (trend, seasonal, residual)."""
        n = len(y)
        if n == 0:
            return 0.0, 0.0, 0.0
        if n < 4:
            mean = float(np.mean(y))
            return mean, 0.0, float(y[-1] - mean)
        period = self.STL_PERIOD if n >= 2 * self.STL_PERIOD else max(2, n // 2)
        trend, seasonal, residual = _stl_decompose(y, period)
        return float(trend[-1]), float(seasonal[-1]), float(residual[-1])

    def time_series_decomposition(self, df):
        """
        df columns: store_id, trans_date, amount.
        Applies STL-style decomposition to each store's monthly transaction amount.
        Returns one row per store: store_id, trend, seasonal, residual (latest month).
        """
        columns = ["store_id", "trend", "seasonal", "residual"]
        if df is None or len(df) == 0:
            return pd.DataFrame(columns=columns)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")

        rows = []
        for store_id, g in data.groupby("store_id"):
            monthly = g.groupby(g["trans_date"].dt.to_period("M"))["amount"].sum()
            full_index = pd.period_range(monthly.index.min(), monthly.index.max(), freq="M")
            monthly = monthly.reindex(full_index, fill_value=0.0)
            y = monthly.to_numpy(dtype=float)
            t, s, r = self._decompose_last(y)
            rows.append({"store_id": store_id, "trend": t, "seasonal": s, "residual": r})

        return pd.DataFrame(rows, columns=columns)

    # ------------------------------------------------------------------
    # Value tags
    # ------------------------------------------------------------------
    def generate_value_tags(self, rfm_df, decomp_df):
        """
        Combine RFM metrics and the STL trend into a value_tag per store.
        trend / monetary >= 1.05 -> "Growth High Value"
        0.95 <= ratio < 1.05      -> "Stable High Value"
        otherwise                 -> "Potential High Value"
        """
        columns = ["store_id", "value_tag"]
        if rfm_df is None or len(rfm_df) == 0:
            return pd.DataFrame(columns=columns)

        merged = rfm_df[["store_id", "monetary"]].merge(
            decomp_df[["store_id", "trend"]] if decomp_df is not None and len(decomp_df) else
            pd.DataFrame({"store_id": [], "trend": []}),
            on="store_id",
            how="left",
        )
        merged["trend"] = merged["trend"].fillna(0.0).astype(float)
        monetary = merged["monetary"].astype(float).to_numpy()
        trend = merged["trend"].to_numpy()
        safe_monetary = np.where(monetary > 0, monetary, 1.0)
        ratio = np.where(monetary > 0, trend / safe_monetary, 0.0)

        tags = np.select(
            [ratio >= 1.05, ratio >= 0.95],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return pd.DataFrame({"store_id": merged["store_id"].to_numpy(), "value_tag": tags}, columns=columns)

    # ------------------------------------------------------------------
    # RFM segmentation
    # ------------------------------------------------------------------
    def rfm_segmentation(self, rfm_df):
        """
        Adds R_score, F_score, M_score (1-3, 3 = best tier) and segment.
        """
        out = rfm_df.copy()
        if len(out) == 0:
            for col in ["R_score", "F_score", "M_score", "segment"]:
                out[col] = pd.Series(dtype=object)
            return out

        th = self.RFM_THRESHOLDS
        weeks = out["recency"].astype(float) / 7.0
        out["R_score"] = np.select(
            [weeks <= th["recency_weeks"]["high"], weeks <= th["recency_weeks"]["medium"]],
            [3, 2],
            default=1,
        ).astype(int)

        freq = out["frequency"].astype(float).to_numpy()
        out["F_score"] = np.select(
            [freq >= th["frequency"]["high"], freq >= th["frequency"]["medium"]],
            [3, 2],
            default=1,
        ).astype(int)

        mon = out["monetary"].astype(float).to_numpy()
        out["M_score"] = np.select(
            [mon >= th["monetary"]["high"], mon >= th["monetary"]["medium"]],
            [3, 2],
            default=1,
        ).astype(int)

        segments = []
        for r, f, m in zip(out["R_score"].to_numpy(), out["F_score"].to_numpy(), out["M_score"].to_numpy()):
            key = (bool(r == 3), bool(f == 3), bool(m == 3))
            segments.append(self.SEGMENT_MAP[key])
        out["segment"] = segments
        return out.reset_index(drop=True)

    # ------------------------------------------------------------------
    # Full pipeline
    # ------------------------------------------------------------------
    def process_all(self):
        """
        Run the whole pipeline on the loaded data.
        Returns one row per transaction with joined columns plus analytics columns.
        """
        integ = self.data_integration()
        cleaned = self.cleanse_data(integ)
        self.integrated_df = cleaned
        if cleaned.empty:
            return pd.DataFrame(columns=PROCESSED_COLUMNS)

        base = cleaned[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(base)
        decomp = self.time_series_decomposition(base)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        seg_cols = ["store_id", "recency", "frequency", "monetary",
                    "R_score", "F_score", "M_score", "segment"]
        result = cleaned.merge(seg[seg_cols], on="store_id", how="left")
        result = result.merge(tags, on="store_id", how="left")

        result["trans_date"] = pd.to_datetime(result["trans_date"])
        result["detail_link"] = (
            "repo://" + result["git_repo"].astype(str)
            + "/detail?store_id=" + result["store_id"].astype(str)
            + "&date=" + result["trans_date"].dt.strftime("%Y-%m-%d")
        )
        return result.reset_index(drop=True)[PROCESSED_COLUMNS]

    # ------------------------------------------------------------------
    # Segment statistics
    # ------------------------------------------------------------------
    def segment_statistics(self, processed_df):
        """
        Per segment: store count, store proportion, transaction amount total
        and amount contribution proportion.
        """
        cols = ["segment", "store_count", "store_count_proportion",
                "transaction_amount_total", "amount_contribution_proportion"]
        if processed_df is None or len(processed_df) == 0:
            return pd.DataFrame(columns=cols)

        total_stores = processed_df["store_id"].nunique()
        total_amount = float(pd.to_numeric(processed_df["amount"], errors="coerce").sum())

        stats = processed_df.groupby("segment").agg(
            store_count=("store_id", "nunique"),
            transaction_amount_total=("amount", "sum"),
        ).reset_index()

        stats["store_count_proportion"] = (
            stats["store_count"] / total_stores if total_stores else 0.0
        )
        stats["amount_contribution_proportion"] = (
            stats["transaction_amount_total"] / total_amount if total_amount else 0.0
        )
        stats["store_count_proportion"] = stats["store_count_proportion"].round(4)
        stats["amount_contribution_proportion"] = stats["amount_contribution_proportion"].round(4)
        return stats[cols].sort_values("store_count", ascending=False).reset_index(drop=True)
