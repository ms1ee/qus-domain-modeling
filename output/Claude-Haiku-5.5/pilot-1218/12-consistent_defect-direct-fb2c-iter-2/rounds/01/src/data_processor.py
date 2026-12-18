"""Data cleansing, RFM metrics, STL-style decomposition and segmentation."""

from datetime import datetime

import numpy as np
import pandas as pd

DEFAULT_BRAND = "Unknown Brand"
HIGH_VALUE_LABELS = ["High", "High Value"]
ALLOWED_PRIVATE_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus"]
DEDUP_KEYS = ["biz_id", "trans_date", "store_id"]

# Configurable RFM industry thresholds.
# Recency is measured in weeks since the last transaction (lower is better).
RECENCY_WEEK_THRESHOLDS = (4, 13)        # <=4 weeks -> 3, <=13 weeks -> 2, else 1
# Frequency: average monthly transaction count (higher is better).
FREQUENCY_THRESHOLDS = (1, 3)            # >=3 -> 3, >=1 -> 2, else 1
# Monetary: average monthly transaction amount (higher is better).
MONETARY_THRESHOLDS = (10000, 30000)     # >=30000 -> 3, >=10000 -> 2, else 1

STL_PERIOD = 12
TREND_TOLERANCE = 0.05

# Key: (R is high, F is high, M is high), where "high" means score 3.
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


class DataProcessor:
    """Cleans, integrates and analyses the loaded store, sales and warehouse tables."""

    def __init__(self):
        self._store_df = None
        self._sales_df = None
        self._warehouse_df = None
        self._integrated_df = None

    def load_data(self, store_df, sales_df, warehouse_df):
        self._store_df = store_df.copy()
        self._sales_df = sales_df.copy()
        self._warehouse_df = warehouse_df.copy()
        self._integrated_df = None

    def data_integration(self):
        """Join and filter the loaded tables (no cleansing or deduplication).

        - Store dimension: fill missing brand names, keep high-value stores in the
          allowed private domain types.
        - Link store dimension and sales detail via store_key.
        - Link the result with warehouse information via biz_id.
        """
        if self._store_df is None or self._sales_df is None or self._warehouse_df is None:
            raise ValueError("No data loaded. Call load_data() first.")

        stores = self._store_df.copy()
        stores["brand_name"] = stores["brand_name"].where(
            stores["brand_name"].notna() & (stores["brand_name"].astype(str).str.strip() != ""),
            DEFAULT_BRAND,
        )
        stores["a_value_type"] = stores["a_value_type"].astype(str).str.strip()
        stores["private_domain_type"] = stores["private_domain_type"].astype(str).str.strip()
        stores = stores[stores["a_value_type"].isin(HIGH_VALUE_LABELS)]
        stores = stores[stores["private_domain_type"].isin(ALLOWED_PRIVATE_DOMAIN_TYPES)]
        stores["opening_date"] = pd.to_datetime(stores["opening_date"], errors="coerce")
        stores = stores.drop_duplicates(subset=["store_key"])

        sales = self._sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")

        # Link sales with store dimension via store_key.
        joined = sales.merge(stores, on="store_key", how="inner")

        # Link with warehouse information via biz_id.
        warehouse = self._warehouse_df.drop_duplicates(subset=["biz_id"])
        joined = joined.merge(warehouse, on="biz_id", how="inner")

        self._integrated_df = joined.reset_index(drop=True)
        return self._integrated_df.copy()

    def _cleanse(self, df):
        """Missing-value handling, outlier removal and deduplication."""
        if df is None or df.empty:
            return df.copy() if df is not None else pd.DataFrame()

        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data["opening_date"] = pd.to_datetime(data["opening_date"], errors="coerce")

        # Remove NULL amounts (and unparseable dates).
        data = data.dropna(subset=["amount", "trans_date"])
        # Remove non-positive amounts.
        data = data[data["amount"] > 0]
        # Remove transactions earlier than the store opening date.
        data = data[data["trans_date"] >= data["opening_date"]]

        # Deduplicate on composite key, keeping the latest transaction record.
        data = data.sort_values("trans_date", ascending=False, kind="mergesort")
        data = data.drop_duplicates(subset=DEDUP_KEYS, keep="first")

        data = data.sort_values(["biz_id", "trans_date"], kind="mergesort")
        return data.reset_index(drop=True)

    def calculate_rfm_metrics(self, df):
        """Compute per-store recency (days), frequency and monetary metrics."""
        if df is None or df.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["amount"])

        now = pd.Timestamp(datetime.now())
        grouped = data.groupby("store_id").agg(
            first_date=("trans_date", "min"),
            last_date=("trans_date", "max"),
            txn_count=("amount", "size"),
            total_amount=("amount", "sum"),
        ).reset_index()

        grouped["recency"] = (now - grouped["last_date"]).dt.days.astype(int)
        span_months = (grouped["last_date"] - grouped["first_date"]).dt.days / 30.0
        months = span_months.clip(lower=1.0)
        grouped["frequency"] = grouped["txn_count"] / months
        grouped["monetary"] = grouped["total_amount"] / months
        return grouped[RFM_COLUMNS].reset_index(drop=True)

    def time_series_decomposition(self, df):
        """STL-style decomposition of each store's monthly transaction amount."""
        if df is None or df.empty:
            return pd.DataFrame(columns=["store_id", "trend", "seasonal", "residual"])

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["amount"])
        data["month_start"] = data["trans_date"].dt.to_period("M").dt.to_timestamp()

        monthly = (
            data.groupby(["store_id", "month_start"])["amount"]
            .sum()
            .reset_index()
            .sort_values(["store_id", "month_start"], kind="mergesort")
        )

        rows = []
        for store_id, group in monthly.groupby("store_id", sort=True):
            y = group["amount"].astype(float).to_numpy()
            moy = group["month_start"].dt.month.to_numpy()
            trend, seasonal, residual = _decompose_last_values(y, moy)
            rows.append({
                "store_id": store_id,
                "trend": trend,
                "seasonal": seasonal,
                "residual": residual,
            })
        return pd.DataFrame(rows, columns=["store_id", "trend", "seasonal", "residual"])

    def generate_value_tags(self, rfm_df, decomp_df):
        """Label stores by comparing STL trend level with average monthly amount.

        Growth High Value: trend is more than TREND_TOLERANCE above monetary average.
        Potential High Value: trend is more than TREND_TOLERANCE below monetary average.
        Stable High Value: otherwise.
        """
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=["store_id", "value_tag"])

        decomp_part = (
            decomp_df[["store_id", "trend"]]
            if decomp_df is not None and not decomp_df.empty
            else pd.DataFrame(columns=["store_id", "trend"])
        )
        merged = rfm_df[["store_id", "monetary"]].merge(decomp_part, on="store_id", how="left")
        monetary = merged["monetary"].astype(float)
        trend = merged["trend"].astype(float).fillna(monetary)
        safe_monetary = monetary.replace(0, np.nan)
        ratio = (trend / safe_monetary).fillna(1.0).to_numpy()

        tags = np.select(
            [ratio > 1 + TREND_TOLERANCE, ratio < 1 - TREND_TOLERANCE],
            ["Growth High Value", "Potential High Value"],
            default="Stable High Value",
        )
        return pd.DataFrame({
            "store_id": merged["store_id"].to_numpy(),
            "value_tag": tags,
        })

    def rfm_segmentation(self, rfm_df):
        """Score R/F/M into tiers (1-3, 3 = best) and assign one of 8 segments."""
        result = rfm_df.copy()
        if result.empty:
            for col in ["R_score", "F_score", "M_score", "segment"]:
                result[col] = pd.Series(dtype=object)
            return result

        weeks = result["recency"].astype(float) / 7.0
        r1, r2 = RECENCY_WEEK_THRESHOLDS
        f1, f2 = FREQUENCY_THRESHOLDS
        m1, m2 = MONETARY_THRESHOLDS

        freq = result["frequency"].astype(float)
        mon = result["monetary"].astype(float)

        r_score = np.select([weeks <= r1, weeks <= r2], [3, 2], default=1)
        f_score = np.select([freq >= f2, freq >= f1], [3, 2], default=1)
        m_score = np.select([mon >= m2, mon >= m1], [3, 2], default=1)

        result["R_score"] = r_score.astype(int)
        result["F_score"] = f_score.astype(int)
        result["M_score"] = m_score.astype(int)

        keys = [
            (bool(r == 3), bool(f == 3), bool(m == 3))
            for r, f, m in zip(r_score, f_score, m_score)
        ]
        result["segment"] = [SEGMENT_MAP[k] for k in keys]
        return result.reset_index(drop=True)

    def process_all(self):
        """Run the full pipeline; returns one row per transaction."""
        integrated = self._cleanse(self.data_integration())
        extra_cols = ["recency", "frequency", "monetary", "segment", "value_tag", "detail_link"]
        if integrated.empty:
            return pd.DataFrame(columns=list(integrated.columns) + extra_cols)

        base = integrated[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(base)
        decomp = self.time_series_decomposition(base)
        seg = self.rfm_segmentation(rfm)
        tags = self.generate_value_tags(rfm, decomp)

        result = integrated.merge(
            seg[["store_id", "recency", "frequency", "monetary", "segment"]],
            on="store_id",
            how="left",
        )
        result = result.merge(tags, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])

        result["detail_link"] = [
            f"repo://{repo}/detail?store_id={sid}&date={d:%Y-%m-%d}"
            for repo, sid, d in zip(result["git_repo"], result["store_id"], result["trans_date"])
        ]
        return result.reset_index(drop=True)


def _decompose_last_values(y, moy, period=STL_PERIOD):
    """Simplified STL decomposition returning the trend, seasonal and residual
    components at the most recent month.

    Trend: centered moving average. Seasonal: month-of-year profile of the
    detrended series (only when at least two full periods exist).
    Residual: observed - trend - seasonal.
    """
    n = len(y)
    if n == 0:
        return 0.0, 0.0, 0.0

    series = pd.Series(y)
    if n >= 2 * period:
        trend = series.rolling(window=period + 1, center=True, min_periods=1).mean()
        detrended = series - trend
        profile = detrended.groupby(moy).mean()
        profile = profile - profile.mean()
        seasonal = pd.Series(moy).map(profile).fillna(0.0).to_numpy(dtype=float)
    else:
        window = max(1, min(n, 3))
        trend = series.rolling(window=window, center=True, min_periods=1).mean()
        seasonal = np.zeros(n, dtype=float)

    trend_arr = trend.to_numpy(dtype=float)
    residual = y - trend_arr - seasonal
    return float(trend_arr[-1]), float(seasonal[-1]), float(residual[-1])
