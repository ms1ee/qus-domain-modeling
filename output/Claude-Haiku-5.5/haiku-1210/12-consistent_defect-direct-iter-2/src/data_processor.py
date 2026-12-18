"""Data integration, cleansing, feature engineering, RFM segmentation and pipeline."""

import numpy as np
import pandas as pd
from datetime import datetime

HIGH_VALUE_TYPES = ("High", "High Value")
VALID_PRIVATE_DOMAIN_TYPES = ("Headquarters Direct", "Regional Focus")
DEFAULT_BRAND = "Unknown Brand"
COMPOSITE_KEY = ["biz_id", "trans_date", "store_id"]

# Configurable industry thresholds.
# Recency is compared in weeks (lower is better); frequency and monetary higher is better.
RFM_THRESHOLDS = {
    "recency_weeks": {"high": 4.0, "medium": 12.0},
    "frequency": {"high": 1.0, "medium": 0.5},          # average monthly transactions
    "monetary": {"high": 5000.0, "medium": 2000.0},     # average monthly transaction amount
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

GROWTH_RATIO = 1.05
STABLE_RATIO = 0.95

RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
DECOMP_COLUMNS = ["store_id", "trend", "seasonal", "residual"]
PROCESSED_EXTRA_COLUMNS = ["recency", "frequency", "monetary", "segment", "value_tag", "detail_link"]


class DataProcessor:
    """Processes the loaded store, sales and warehouse tables."""

    def __init__(self):
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None

    # ------------------------------------------------------------------ loading
    def load_data(self, store_df, sales_df, warehouse_df):
        store = store_df.copy()
        store["brand_name"] = store["brand_name"].apply(
            lambda v: DEFAULT_BRAND if pd.isna(v) or str(v).strip() == "" else v
        )
        store["opening_date"] = pd.to_datetime(store["opening_date"], errors="coerce")

        sales = sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")

        warehouse = warehouse_df.copy().drop_duplicates(subset=["biz_id"])

        self.store_df = store
        self.sales_df = sales
        self.warehouse_df = warehouse

    # ------------------------------------------------------------- integration
    def data_integration(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise RuntimeError("Data has not been loaded. Call load_data first.")

        store = self.store_df
        store = store[
            store["a_value_type"].isin(HIGH_VALUE_TYPES)
            & store["private_domain_type"].isin(VALID_PRIVATE_DOMAIN_TYPES)
        ]

        joined = self.sales_df.merge(store, on="store_key", how="inner")
        joined = joined.merge(self.warehouse_df, on="biz_id", how="inner")
        return joined.reset_index(drop=True)

    # ---------------------------------------------------------------- cleansing
    def _cleanse(self, df):
        out = df.copy()
        if "brand_name" in out.columns:
            out["brand_name"] = out["brand_name"].apply(
                lambda v: DEFAULT_BRAND if pd.isna(v) or str(v).strip() == "" else v
            )
        out["amount"] = pd.to_numeric(out["amount"], errors="coerce")
        out["trans_date"] = pd.to_datetime(out["trans_date"], errors="coerce")
        out["opening_date"] = pd.to_datetime(out["opening_date"], errors="coerce")

        # Missing values
        out = out[out["amount"].notna()]
        out = out.dropna(subset=["trans_date"])

        # Outliers: non-positive amounts and transactions before opening date
        out = out[out["amount"] > 0]
        out = out[out["trans_date"] >= out["opening_date"]]

        # Deduplication: keep latest record per composite key
        out = out.sort_values("trans_date", ascending=False)
        out = out.drop_duplicates(subset=COMPOSITE_KEY, keep="first")
        return out.reset_index(drop=True)

    # --------------------------------------------------------------- RFM metrics
    def calculate_rfm_metrics(self, df):
        now = datetime.now()
        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["trans_date", "amount"])

        rows = []
        for store_id, g in data.groupby("store_id"):
            first = g["trans_date"].min()
            last = g["trans_date"].max()
            months = max((last - first).days / 30.0, 1.0)
            recency = max((now - last.to_pydatetime()).days, 0)
            frequency = len(g) / months
            monetary = float(g["amount"].sum()) / months
            rows.append({
                "store_id": store_id,
                "recency": int(recency),
                "frequency": float(frequency),
                "monetary": float(monetary),
            })
        return pd.DataFrame(rows, columns=RFM_COLUMNS)

    # ------------------------------------------------------ time series decomposition
    @staticmethod
    def _stl_like(values):
        """Simplified STL-style decomposition (moving-average trend, periodic seasonal).

        Returns the trend, seasonal and residual values of the last observation.
        """
        n = len(values)
        if n == 0:
            return 0.0, 0.0, 0.0
        if n < 3:
            trend_last = float(np.mean(values))
            return trend_last, 0.0, float(values[-1] - trend_last)

        if n >= 24:
            period = 12
        elif n >= 6:
            period = 3
        else:
            period = 0

        if period == 0:
            trend = pd.Series(values).rolling(3, center=True, min_periods=1).mean().to_numpy()
            seasonal = np.zeros(n)
        else:
            trend = pd.Series(values).rolling(period, center=True, min_periods=1).mean().to_numpy()
            detrended = values - trend
            pos = np.arange(n) % period
            seasonal_means = np.array([detrended[pos == k].mean() for k in range(period)])
            seasonal_means = seasonal_means - seasonal_means.mean()
            seasonal = seasonal_means[pos]

        residual = values - trend - seasonal
        return float(trend[-1]), float(seasonal[-1]), float(residual[-1])

    def time_series_decomposition(self, df):
        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["trans_date", "amount"])

        rows = []
        for store_id, g in data.groupby("store_id"):
            monthly = g.set_index("trans_date")["amount"].resample("MS").sum()
            values = monthly.to_numpy(dtype=float)
            trend, seasonal, residual = self._stl_like(values)
            rows.append({
                "store_id": store_id,
                "trend": trend,
                "seasonal": seasonal,
                "residual": residual,
            })
        return pd.DataFrame(rows, columns=DECOMP_COLUMNS)

    # ------------------------------------------------------------ value tags
    def generate_value_tags(self, rfm_df, decomp_df):
        merged = rfm_df[["store_id", "monetary"]].merge(
            decomp_df[["store_id", "trend"]], on="store_id", how="inner"
        )
        trend = merged["trend"].to_numpy(dtype=float)
        monetary = merged["monetary"].to_numpy(dtype=float)

        conditions = [
            trend > monetary * GROWTH_RATIO,
            trend >= monetary * STABLE_RATIO,
        ]
        choices = ["Growth High Value", "Stable High Value"]
        tags = np.select(conditions, choices, default="Potential High Value")

        return pd.DataFrame({
            "store_id": merged["store_id"].to_numpy(),
            "value_tag": tags,
        })

    # ------------------------------------------------------------ segmentation
    @staticmethod
    def _tier(values, high, medium):
        return np.where(values >= high, 3, np.where(values >= medium, 2, 1))

    def rfm_segmentation(self, rfm_df):
        out = rfm_df.copy()
        weeks = out["recency"].to_numpy(dtype=float) / 7.0
        rec = RFM_THRESHOLDS["recency_weeks"]
        r_score = np.where(weeks <= rec["high"], 3, np.where(weeks <= rec["medium"], 2, 1))
        f_score = self._tier(
            out["frequency"].to_numpy(dtype=float),
            RFM_THRESHOLDS["frequency"]["high"],
            RFM_THRESHOLDS["frequency"]["medium"],
        )
        m_score = self._tier(
            out["monetary"].to_numpy(dtype=float),
            RFM_THRESHOLDS["monetary"]["high"],
            RFM_THRESHOLDS["monetary"]["medium"],
        )
        out["R_score"] = r_score.astype(int)
        out["F_score"] = f_score.astype(int)
        out["M_score"] = m_score.astype(int)
        out["segment"] = [
            SEGMENT_MAP[(int(r) == 3, int(f) == 3, int(m) == 3)]
            for r, f, m in zip(out["R_score"], out["F_score"], out["M_score"])
        ]
        return out

    # ------------------------------------------------------------ pipeline
    def process_all(self):
        joined = self.data_integration()
        base_columns = list(joined.columns)
        output_columns = base_columns + PROCESSED_EXTRA_COLUMNS

        if joined.empty:
            return pd.DataFrame(columns=output_columns)

        clean = self._cleanse(joined)
        if clean.empty:
            return pd.DataFrame(columns=output_columns)

        metric_input = clean[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(metric_input)
        decomp = self.time_series_decomposition(metric_input)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        result = clean.merge(
            seg[["store_id", "recency", "frequency", "monetary", "segment"]],
            on="store_id", how="left",
        )
        result = result.merge(tags, on="store_id", how="left")

        result["trans_date"] = pd.to_datetime(result["trans_date"])
        result["detail_link"] = [
            f"repo://{repo}/detail?store_id={sid}&date={dt.strftime('%Y-%m-%d')}"
            for repo, sid, dt in zip(result["git_repo"], result["store_id"], result["trans_date"])
        ]

        result = result.sort_values(["biz_id", "trans_date"]).reset_index(drop=True)
        return result[output_columns]
