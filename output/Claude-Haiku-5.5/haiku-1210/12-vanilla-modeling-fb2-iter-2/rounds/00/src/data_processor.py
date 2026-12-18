"""Data integration, cleansing, RFM metrics, STL-style decomposition, segmentation and pipeline."""
import copy
from datetime import datetime

import numpy as np
import pandas as pd

HIGH_VALUE_TYPE = "High Value"
ALLOWED_PRIVATE_DOMAIN_TYPES = ("Headquarters Direct", "Regional Focus")
DEFAULT_BRAND_NAME = "Unknown Brand"
SEASONAL_PERIOD = 12
DETAIL_LINK_TEMPLATE = "repo://{git_repo}/detail?store_id={store_id}&date={date}"

# Key: (Recency high, Frequency high, Monetary high); a dimension is "high" only at score 3.
SEGMENT_TYPES = {
    (True, True, True): "High-Value Customer",
    (False, True, True): "Important Retention Customer",
    (True, False, True): "Important Development Customer",
    (False, False, True): "Important Recovery Customer",
    (True, True, False): "General Value Customer",
    (False, True, False): "General Retained Customer",
    (True, False, False): "General New Customer",
    (False, False, False): "General Development Customer",
}
SEGMENT_NAMES = list(SEGMENT_TYPES.values())

# Configurable industry thresholds.
# recency (days): <= high -> 3, <= medium -> 2, else 1
# frequency / monetary: >= high -> 3, >= medium -> 2, else 1
DEFAULT_RFM_THRESHOLDS = {
    "recency": {"high": 30, "medium": 90},
    "frequency": {"high": 3.0, "medium": 1.0},
    "monetary": {"high": 2000.0, "medium": 500.0},
}

SALES_REQUIRED = ["trans_date", "store_key", "amount", "biz_id"]
STORE_REQUIRED = [
    "store_key",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "a_value_type",
    "opening_date",
]
WAREHOUSE_REQUIRED = ["biz_id", "git_repo"]
RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
DECOMP_COLUMNS = ["store_id", "trend", "seasonal", "residual"]
PROCESSED_EXTRA_COLUMNS = [
    "recency",
    "frequency",
    "monetary",
    "R_score",
    "F_score",
    "M_score",
    "segment",
    "value_tag",
    "detail_link",
]


class DataProcessor:
    """Loads simulated tables, cleanses them and runs the analytics pipeline."""

    def __init__(self, rfm_thresholds=None):
        self.rfm_thresholds = self._merge_thresholds(rfm_thresholds)
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None
        self.processed_df = None

    @staticmethod
    def _merge_thresholds(overrides):
        merged = copy.deepcopy(DEFAULT_RFM_THRESHOLDS)
        if overrides:
            for dim, values in overrides.items():
                if dim not in merged:
                    raise ValueError(f"Unknown RFM dimension: {dim}")
                merged[dim].update(values)
        return merged

    @staticmethod
    def _check_columns(df, required, name):
        if df is None:
            raise ValueError(f"{name} table is missing.")
        missing = [c for c in required if c not in df.columns]
        if missing:
            raise ValueError(f"{name} table is missing columns: {missing}")

    def load_data(self, store_df, sales_df, warehouse_df):
        """Load the three source tables."""
        self._check_columns(store_df, STORE_REQUIRED, "Store")
        self._check_columns(sales_df, SALES_REQUIRED, "Sales")
        self._check_columns(warehouse_df, WAREHOUSE_REQUIRED, "Warehouse")
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()
        self.processed_df = None

    def _check_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise ValueError("No data loaded. Call load_data first.")

    def data_integration(self):
        """Join, filter, cleanse and deduplicate the loaded tables."""
        self._check_loaded()

        # Store dimension: fill missing brand names and filter high-value stores.
        stores = self.store_df.copy()
        brand = stores["brand_name"]
        blank = brand.isna() | (brand.astype(str).str.strip() == "")
        stores["brand_name"] = brand.mask(blank, DEFAULT_BRAND_NAME)
        stores = stores[
            (stores["a_value_type"] == HIGH_VALUE_TYPE)
            & (stores["private_domain_type"].isin(ALLOWED_PRIVATE_DOMAIN_TYPES))
        ]
        stores["opening_date"] = pd.to_datetime(stores["opening_date"], errors="coerce")

        # Sales detail: drop NULL amounts and abnormal values.
        sales = self.sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales.dropna(subset=["amount", "trans_date"])
        sales = sales[sales["amount"] > 0]

        # Join store dimension with sales via store_key.
        merged = sales.merge(stores, on="store_key", how="inner")
        # Remove transactions earlier than store opening date.
        merged = merged[merged["trans_date"] >= merged["opening_date"]]

        # Join with warehouse info via biz_id.
        warehouse = self.warehouse_df[WAREHOUSE_REQUIRED].drop_duplicates("biz_id")
        merged = merged.merge(warehouse, on="biz_id", how="inner")

        # Deduplicate on (biz_id, trans_date, store_id), keeping latest trans_date first.
        merged = merged.sort_values("trans_date", ascending=False, kind="mergesort")
        merged = merged.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")
        return merged.reset_index(drop=True)

    def calculate_rfm_metrics(self, df):
        """Compute store-level Recency, Frequency (monthly) and Monetary (monthly)."""
        if df is None or df.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)
        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        now = datetime.now()
        agg = (
            data.groupby("store_id")
            .agg(
                last_date=("trans_date", "max"),
                first_date=("trans_date", "min"),
                txn_count=("amount", "size"),
                total_amount=("amount", "sum"),
            )
            .reset_index()
        )
        agg["recency"] = (now - agg["last_date"]).dt.days.clip(lower=0).astype(int)
        months = ((agg["last_date"] - agg["first_date"]).dt.days / 30.0).clip(lower=1.0)
        agg["frequency"] = agg["txn_count"] / months
        agg["monetary"] = agg["total_amount"] / months
        return agg[RFM_COLUMNS].reset_index(drop=True)

    @staticmethod
    def _decompose_values(values, month_numbers):
        """STL-style decomposition: moving-average trend, calendar-month seasonality, residual."""
        n = len(values)
        if n < 2:
            zeros = np.zeros(n)
            return values.astype(float), zeros, zeros
        use_seasonal = n >= 2 * SEASONAL_PERIOD
        window = SEASONAL_PERIOD if use_seasonal else min(3, n)
        trend = (
            pd.Series(values)
            .rolling(window=window, center=True, min_periods=1)
            .mean()
            .to_numpy(dtype=float)
        )
        if use_seasonal:
            detrended = pd.Series(values - trend)
            month_mean = detrended.groupby(np.asarray(month_numbers)).mean()
            seasonal = np.array([month_mean.get(m, 0.0) for m in month_numbers], dtype=float)
            seasonal = seasonal - seasonal.mean()
        else:
            seasonal = np.zeros(n)
        residual = values - trend - seasonal
        return trend, seasonal, residual

    def time_series_decomposition(self, df):
        """Decompose each store's monthly transaction amount.

        Output per store:
          trend    - slope of the trend component (amount change per month)
          seasonal - seasonal component at the latest month
          residual - residual component at the latest month
        """
        if df is None or df.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)
        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["month"] = data["trans_date"].dt.to_period("M").dt.to_timestamp()
        monthly = data.groupby(["store_id", "month"])["amount"].sum().reset_index()

        rows = []
        for store_id, group in monthly.groupby("store_id"):
            group = group.sort_values("month")
            values = group["amount"].to_numpy(dtype=float)
            month_numbers = group["month"].dt.month.to_numpy()
            trend, seasonal, residual = self._decompose_values(values, month_numbers)
            if len(trend) >= 2:
                slope = float(np.polyfit(np.arange(len(trend)), trend, 1)[0])
            else:
                slope = 0.0
            rows.append(
                {
                    "store_id": store_id,
                    "trend": slope,
                    "seasonal": float(seasonal[-1]),
                    "residual": float(residual[-1]),
                }
            )
        return pd.DataFrame(rows, columns=DECOMP_COLUMNS)

    def generate_value_tags(self, rfm_df, decomp_df):
        """Label each store as Growth / Stable / Potential High Value.

        - Growth High Value: active (recency within medium threshold) and positive trend.
        - Stable High Value: active and non-positive trend.
        - Potential High Value: not recently active.
        """
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=["store_id", "value_tag"])
        base = rfm_df[["store_id", "recency"]].copy()
        if decomp_df is not None and not decomp_df.empty:
            base = base.merge(decomp_df[["store_id", "trend"]], on="store_id", how="left")
        else:
            base["trend"] = 0.0
        trend = base["trend"].fillna(0.0).to_numpy(dtype=float)
        recency = base["recency"].to_numpy(dtype=float)
        active = recency <= self.rfm_thresholds["recency"]["medium"]
        growing = trend > 0
        tags = np.select(
            [growing & active, active],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return pd.DataFrame({"store_id": base["store_id"].to_numpy(), "value_tag": tags})

    def _score_recency(self, values):
        t = self.rfm_thresholds["recency"]
        return np.where(values <= t["high"], 3, np.where(values <= t["medium"], 2, 1))

    def _score_higher_better(self, values, dim):
        t = self.rfm_thresholds[dim]
        return np.where(values >= t["high"], 3, np.where(values >= t["medium"], 2, 1))

    def rfm_segmentation(self, rfm_df):
        """Add R/F/M scores (1-3) and the 8-type customer segment."""
        result = rfm_df.copy()
        recency = result["recency"].to_numpy(dtype=float)
        frequency = result["frequency"].to_numpy(dtype=float)
        monetary = result["monetary"].to_numpy(dtype=float)
        r_score = self._score_recency(recency)
        f_score = self._score_higher_better(frequency, "frequency")
        m_score = self._score_higher_better(monetary, "monetary")
        result["R_score"] = r_score.astype(int)
        result["F_score"] = f_score.astype(int)
        result["M_score"] = m_score.astype(int)
        segments = [
            SEGMENT_TYPES[(bool(r == 3), bool(f == 3), bool(m == 3))]
            for r, f, m in zip(r_score, f_score, m_score)
        ]
        result["segment"] = segments
        return result

    def process_all(self):
        """Run the full pipeline and return one row per transaction."""
        df = self.data_integration()
        base_columns = list(df.columns)
        if df.empty:
            self.processed_df = pd.DataFrame(columns=base_columns + PROCESSED_EXTRA_COLUMNS)
            return self.processed_df

        rfm = self.calculate_rfm_metrics(df[["store_id", "trans_date", "amount"]])
        decomp = self.time_series_decomposition(df[["store_id", "trans_date", "amount"]])
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        store_level = seg.merge(tags, on="store_id", how="left")
        store_level = store_level[
            ["store_id", "recency", "frequency", "monetary", "R_score", "F_score", "M_score", "segment", "value_tag"]
        ]
        result = df.merge(store_level, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        result["detail_link"] = [
            DETAIL_LINK_TEMPLATE.format(
                git_repo=repo, store_id=sid, date=pd.Timestamp(d).strftime("%Y-%m-%d")
            )
            for repo, sid, d in zip(result["git_repo"], result["store_id"], result["trans_date"])
        ]
        self.processed_df = result.reset_index(drop=True)
        return self.processed_df
