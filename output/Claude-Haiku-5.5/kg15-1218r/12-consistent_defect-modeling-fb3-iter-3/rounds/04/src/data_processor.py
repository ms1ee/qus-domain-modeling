from datetime import datetime

import numpy as np
import pandas as pd


# PRD section 1 defines high-value stores as a_value_type='High Value';
# section 2.1 writes 'High'. Both spellings are accepted.
HIGH_VALUE_TYPES = ["High", "High Value"]
ALLOWED_PRIVATE_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus"]
DEFAULT_BRAND_NAME = "Unknown Brand"

# Configurable industry thresholds for RFM scoring (score 3 = best tier)
RFM_THRESHOLDS = {
    "recency_days_high": 28,    # within 4 weeks -> score 3
    "recency_days_mid": 84,     # within 12 weeks -> score 2
    "frequency_high": 4.0,      # >= 4 transactions per month -> score 3
    "frequency_mid": 2.0,       # >= 2 transactions per month -> score 2
    "monetary_high": 5000.0,    # >= 5000 average monthly amount -> score 3
    "monetary_mid": 1000.0,     # >= 1000 average monthly amount -> score 2
}

# Key: (R is high, F is high, M is high)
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

PROCESSED_COLUMNS = [
    "store_key", "store_id", "biz_id", "trans_date", "amount", "brand_name",
    "org_path", "private_domain_type", "a_value_type", "opening_date", "git_repo",
    "recency", "frequency", "monetary", "segment", "value_tag", "detail_link",
    "data_link",
]


def _decompose(values):
    """Simplified STL-style decomposition (trend, seasonal, residual) of the last point.

    Trend: centered moving average. Seasonal: mean detrended value per seasonal
    position (centered). Residual: remainder. Returns latest-observation components.
    """
    arr = np.asarray(values, dtype=float)
    n = len(arr)
    if n == 0:
        return 0.0, 0.0, 0.0
    if n < 4:
        trend = float(arr.mean())
        return trend, 0.0, float(arr[-1] - trend)

    period = 12 if n >= 24 else n // 2
    window = min(period, n)
    trend = pd.Series(arr).rolling(window=window, center=True, min_periods=1).mean().to_numpy()
    detrended = arr - trend
    idx = np.arange(n)
    pattern = np.array([detrended[idx % period == p].mean() for p in range(period)])
    pattern = pattern - pattern.mean()
    seasonal = pattern[idx % period]
    residual = arr - trend - seasonal
    return float(trend[-1]), float(seasonal[-1]), float(residual[-1])


class DataProcessor:
    """Cleansing, integration, RFM analysis, STL decomposition and segmentation."""

    def __init__(self):
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None

    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()

    # ------------------------------------------------------------------
    # Cleansing helpers
    # ------------------------------------------------------------------
    def _clean_stores(self):
        stores = self.store_df.copy()
        brand = stores["brand_name"]
        mask = brand.isna() | (brand.astype(str).str.strip() == "")
        stores.loc[mask, "brand_name"] = DEFAULT_BRAND_NAME
        stores["opening_date"] = pd.to_datetime(stores["opening_date"])
        stores = stores[stores["a_value_type"].astype(str).str.strip().isin(HIGH_VALUE_TYPES)]
        stores = stores[stores["private_domain_type"].isin(ALLOWED_PRIVATE_DOMAIN_TYPES)]
        return stores.reset_index(drop=True)

    def _clean_sales(self):
        sales = self.sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales.dropna(subset=["amount", "trans_date"])
        sales = sales[sales["amount"] > 0]
        return sales.reset_index(drop=True)

    def data_integration(self):
        """Clean, join and filter the loaded tables; return one row per retained transaction."""
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise RuntimeError("No data loaded. Call load_data first.")

        stores = self._clean_stores()
        sales = self._clean_sales()

        # Join sales to the store dimension via store_key. The store dimension is the
        # authority for store_id; its column is kept under a distinct name during the join.
        store_part = stores.rename(columns={"store_id": "store_id_dim"})
        merged = sales.merge(store_part, on="store_key", how="inner")
        merged["store_id"] = merged["store_id_dim"]
        merged = merged.drop(columns=["store_id_dim"])

        # Outlier filter: transactions before the store opening date
        merged = merged[merged["trans_date"] >= merged["opening_date"]]

        # Join sales to warehouse info via biz_id
        warehouse = self.warehouse_df.drop_duplicates(subset=["biz_id"])
        merged = merged.merge(warehouse, on="biz_id", how="inner")

        # Deduplication on (biz_id, trans_date, store_id), keeping latest-sorted first row
        merged = merged.sort_values("trans_date", ascending=False, kind="mergesort")
        merged = merged.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")

        return merged.reset_index(drop=True)

    # ------------------------------------------------------------------
    # Feature engineering
    # ------------------------------------------------------------------
    def calculate_rfm_metrics(self, df):
        now = pd.Timestamp(datetime.now())
        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")

        rows = []
        for store_id, group in data.groupby("store_id"):
            first = group["trans_date"].min()
            last = group["trans_date"].max()
            recency = max(int((now - last).days), 0)
            months = max((last - first).days / 30.0, 1.0)
            frequency = len(group) / months
            monetary = float(group["amount"].sum()) / months
            rows.append({
                "store_id": store_id,
                "recency": recency,
                "frequency": float(frequency),
                "monetary": float(monetary),
            })
        return pd.DataFrame(rows, columns=["store_id", "recency", "frequency", "monetary"])

    def time_series_decomposition(self, df):
        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data["month"] = data["trans_date"].dt.to_period("M").dt.to_timestamp()

        rows = []
        for store_id, group in data.groupby("store_id"):
            monthly = group.groupby("month")["amount"].mean()
            full_index = pd.date_range(monthly.index.min(), monthly.index.max(), freq="MS")
            monthly = monthly.reindex(full_index).interpolate(limit_direction="both")
            trend, seasonal, residual = _decompose(monthly.to_numpy())
            rows.append({
                "store_id": store_id,
                "trend": trend,
                "seasonal": seasonal,
                "residual": residual,
            })
        return pd.DataFrame(rows, columns=["store_id", "trend", "seasonal", "residual"])

    def generate_value_tags(self, rfm_df, decomp_df):
        merged = rfm_df.merge(decomp_df, on="store_id", how="inner")
        tags = []
        for _, row in merged.iterrows():
            monetary = float(row["monetary"])
            ratio = float(row["trend"]) / monetary if monetary > 0 else 1.0
            recency = int(row["recency"])
            if ratio > 1.05 and recency <= 90:
                tag = "Growth High Value"
            elif ratio < 0.95 or recency > 90:
                tag = "Potential High Value"
            else:
                tag = "Stable High Value"
            tags.append(tag)
        return pd.DataFrame({
            "store_id": merged["store_id"].values,
            "value_tag": tags,
        }, columns=["store_id", "value_tag"])

    def rfm_segmentation(self, rfm_df):
        out = rfm_df.copy()
        rec = out["recency"].to_numpy(dtype=float)
        freq = out["frequency"].to_numpy(dtype=float)
        mon = out["monetary"].to_numpy(dtype=float)

        out["R_score"] = np.where(
            rec <= RFM_THRESHOLDS["recency_days_high"], 3,
            np.where(rec <= RFM_THRESHOLDS["recency_days_mid"], 2, 1)
        ).astype(int)
        out["F_score"] = np.where(
            freq >= RFM_THRESHOLDS["frequency_high"], 3,
            np.where(freq >= RFM_THRESHOLDS["frequency_mid"], 2, 1)
        ).astype(int)
        out["M_score"] = np.where(
            mon >= RFM_THRESHOLDS["monetary_high"], 3,
            np.where(mon >= RFM_THRESHOLDS["monetary_mid"], 2, 1)
        ).astype(int)

        segments = [
            SEGMENT_MAP[(int(r) == 3, int(f) == 3, int(m) == 3)]
            for r, f, m in zip(out["R_score"], out["F_score"], out["M_score"])
        ]
        out["segment"] = pd.Series(segments, index=out.index, dtype=object)
        return out

    # ------------------------------------------------------------------
    # Whole pipeline
    # ------------------------------------------------------------------
    def process_all(self):
        data = self.data_integration()
        if data.empty:
            return pd.DataFrame(columns=PROCESSED_COLUMNS)

        base = data[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(base)
        decomp = self.time_series_decomposition(base)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        result = data.merge(rfm[["store_id", "recency", "frequency", "monetary"]], on="store_id", how="left")
        result = result.merge(seg[["store_id", "segment"]], on="store_id", how="left")
        result = result.merge(tags, on="store_id", how="left")

        result["trans_date"] = pd.to_datetime(result["trans_date"])
        date_strings = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = [
            f"repo://{repo}/detail?store_id={sid}&date={d}"
            for repo, sid, d in zip(result["git_repo"], result["store_id"], date_strings)
        ]
        result["data_link"] = [
            f"repo://{repo}/{sid}?date={d}"
            for repo, sid, d in zip(result["git_repo"], result["store_id"], date_strings)
        ]
        result = result.sort_values(["biz_id", "trans_date"]).reset_index(drop=True)
        return result
