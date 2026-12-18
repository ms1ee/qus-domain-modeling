"""Data integration, cleansing, feature engineering, RFM segmentation and
time-series decomposition for high-value store analytics."""

import copy
from datetime import datetime

import numpy as np
import pandas as pd

HIGH_VALUE_TYPE = "High Value"
RELEVANT_PRIVATE_DOMAIN_TYPES = ["Brand Mall", "Community Group", "Mini Program", "Membership"]
DEFAULT_BRAND_NAME = "Unknown Brand"
DEFAULT_REPO = "UNKNOWN_REPO"

# Relative growth of the STL trend slope (per month, relative to average monthly amount)
GROWTH_THRESHOLD = 0.02

# Configurable RFM tier thresholds (score 3 = high tier, 2 = medium tier, 1 = low tier)
#   recency   : days since last transaction; lower is better
#   frequency : average monthly transactions; higher is better
#   monetary  : average monthly transaction amount; higher is better
DEFAULT_RFM_THRESHOLDS = {
    "recency": {"high": 30.0, "medium": 90.0},
    "frequency": {"high": 4.0, "medium": 2.0},
    "monetary": {"high": 10000.0, "medium": 3000.0},
}

# Key: (R is high, F is high, M is high)
SEGMENT_MAP = {
    (True, True, True): "High-Value Customer",
    (False, True, True): "Important Retention Customer",
    (True, False, True): "Important Development Customer",
    (False, False, True): "Important Recovery Customer",
    (True, True, False): "General Value Customer",
    (False, True, False): "General Retained Customer",
    (True, False, False): "General New Customer",
    (False, False, False): "General Development Customer",
}

REQUIRED_STORE_COLUMNS = [
    "store_key", "store_id", "brand_name", "org_path",
    "private_domain_type", "a_value_type", "opening_date",
]
REQUIRED_SALES_COLUMNS = ["trans_date", "store_key", "amount", "biz_id"]
REQUIRED_WAREHOUSE_COLUMNS = ["biz_id", "git_repo"]

RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]


class DataProcessor:
    """Runs the full cleansing, feature engineering and analysis pipeline."""

    def __init__(self, rfm_thresholds=None):
        self.rfm_thresholds = copy.deepcopy(DEFAULT_RFM_THRESHOLDS)
        if rfm_thresholds:
            for dim, values in rfm_thresholds.items():
                if dim in self.rfm_thresholds:
                    self.rfm_thresholds[dim].update(values)
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None

    # ------------------------------------------------------------------ #
    # Loading
    # ------------------------------------------------------------------ #
    def load_data(self, store_df, sales_df, warehouse_df):
        self._check_columns(store_df, REQUIRED_STORE_COLUMNS, "store_df")
        self._check_columns(sales_df, REQUIRED_SALES_COLUMNS, "sales_df")
        self._check_columns(warehouse_df, REQUIRED_WAREHOUSE_COLUMNS, "warehouse_df")
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()

    @staticmethod
    def _check_columns(df, required, name):
        if df is None:
            raise ValueError(f"{name} is None")
        missing = [c for c in required if c not in df.columns]
        if missing:
            raise ValueError(f"{name} is missing columns: {missing}")

    def _ensure_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise RuntimeError("No data loaded. Call load_data() first.")

    # ------------------------------------------------------------------ #
    # Integration, cleansing and deduplication
    # ------------------------------------------------------------------ #
    def data_integration(self):
        self._ensure_loaded()

        # Store dimension: fill missing brand names, keep high-value relevant stores.
        stores = self.store_df.copy()
        stores["brand_name"] = stores["brand_name"].apply(
            lambda x: DEFAULT_BRAND_NAME
            if x is None or (isinstance(x, float) and np.isnan(x)) or str(x).strip() == ""
            else x
        )
        stores["opening_date"] = pd.to_datetime(stores["opening_date"], errors="coerce")
        stores = stores[
            (stores["a_value_type"] == HIGH_VALUE_TYPE)
            & (stores["private_domain_type"].isin(RELEVANT_PRIVATE_DOMAIN_TYPES))
        ]

        # Sales detail: remove NULL amounts and invalid dates.
        sales = self.sales_df.copy()
        # Avoid column-name collisions: attributes that belong to the store or
        # warehouse dimensions are taken from those dimension tables only.
        dim_cols = set(stores.columns) | set(self.warehouse_df.columns)
        collide = [c for c in sales.columns if c in dim_cols and c not in ("store_key", "biz_id")]
        sales = sales.drop(columns=collide)
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales.dropna(subset=["amount", "trans_date"])

        # Multi-table join: store dimension <-> sales detail via store_key.
        merged = sales.merge(stores, on="store_key", how="inner")

        # Outlier filtering: amount <= 0 or transaction before store opening date.
        merged = merged[(merged["amount"] > 0) & (merged["trans_date"] >= merged["opening_date"])]

        # Deduplication on biz_id + trans_date + store_id, keeping latest (trans_date desc).
        merged = merged.sort_values("trans_date", ascending=False, kind="mergesort")
        merged = merged.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")

        # Join with warehouse information via biz_id.
        warehouse = self.warehouse_df[["biz_id", "git_repo"]].drop_duplicates(subset=["biz_id"])
        merged = merged.drop(columns=["git_repo"], errors="ignore")
        result = merged.merge(warehouse, on="biz_id", how="left")
        result["git_repo"] = result["git_repo"].fillna(DEFAULT_REPO)

        return result.reset_index(drop=True)

    @staticmethod
    def _prepare_transactions(df):
        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        return data.dropna(subset=["store_id", "trans_date", "amount"])

    # ------------------------------------------------------------------ #
    # Feature engineering
    # ------------------------------------------------------------------ #
    def calculate_rfm_metrics(self, df):
        """One row per store: store_id, recency (days), frequency (avg monthly
        transactions), monetary (avg monthly transaction amount)."""
        data = self._prepare_transactions(df)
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
        span_days = (grouped["last_date"] - grouped["first_date"]).dt.days.astype(float)
        months = np.maximum(span_days / 30.0, 1.0)

        rfm = pd.DataFrame(
            {
                "store_id": grouped["store_id"],
                "recency": (now - grouped["last_date"]).dt.days.astype(float),
                "frequency": grouped["txn_count"].to_numpy(dtype=float) / months,
                "monetary": grouped["total_amount"].to_numpy(dtype=float) / months,
            }
        )
        return rfm.reset_index(drop=True)

    def time_series_decomposition(self, df):
        """STL-style decomposition of each store's monthly transaction amount.

        Returns one row per store with:
          trend    : slope of the trend component (change per month)
          seasonal : latest seasonal component value
          residual : latest residual component value
        """
        data = self._prepare_transactions(df)
        columns = ["store_id", "trend", "seasonal", "residual"]
        if data.empty:
            return pd.DataFrame(columns=columns)

        rows = []
        for store_id, group in data.groupby("store_id"):
            monthly = (
                group.set_index("trans_date")["amount"]
                .sort_index()
                .resample("MS")
                .sum()
            )
            y = monthly.to_numpy(dtype=float)
            n = len(y)
            trend, seasonal, residual = self._stl_components(y)
            slope = float(np.polyfit(np.arange(n), trend, 1)[0]) if n >= 2 else 0.0
            rows.append(
                {
                    "store_id": store_id,
                    "trend": slope,
                    "seasonal": float(seasonal[-1]),
                    "residual": float(residual[-1]),
                }
            )
        return pd.DataFrame(rows, columns=columns)

    @staticmethod
    def _stl_components(y, max_period=12, inner_iter=2):
        """Simplified STL: iterative centered moving-average trend plus
        periodic seasonal profile. Returns (trend, seasonal, residual)."""
        n = len(y)
        period = min(max_period, n // 2)
        if period < 2:
            trend = np.full(n, float(np.mean(y)) if n else 0.0)
            seasonal = np.zeros(n)
            return trend, seasonal, y - trend - seasonal

        positions = np.arange(n) % period
        seasonal = np.zeros(n)
        trend = np.zeros(n)
        for _ in range(inner_iter):
            deseasoned = y - seasonal
            trend = (
                pd.Series(deseasoned)
                .rolling(window=period, center=True, min_periods=1)
                .mean()
                .to_numpy()
            )
            detrended = y - trend
            profile = np.array(
                [detrended[positions == p].mean() for p in range(period)]
            )
            profile = profile - profile.mean()
            seasonal = profile[positions]
        residual = y - trend - seasonal
        return trend, seasonal, residual

    def generate_value_tags(self, rfm_df, decomp_df):
        """One row per store with value_tag derived from RFM monetary level and
        STL trend slope."""
        columns = ["store_id", "value_tag"]
        if rfm_df is None or decomp_df is None or rfm_df.empty or decomp_df.empty:
            return pd.DataFrame(columns=columns)

        merged = rfm_df[["store_id", "monetary"]].merge(
            decomp_df[["store_id", "trend"]], on="store_id", how="inner"
        )
        if merged.empty:
            return pd.DataFrame(columns=columns)

        monetary = merged["monetary"].to_numpy(dtype=float)
        trend = merged["trend"].to_numpy(dtype=float)
        relative_trend = trend / np.maximum(np.abs(monetary), 1.0)

        tags = np.select(
            [relative_trend >= GROWTH_THRESHOLD, relative_trend > -GROWTH_THRESHOLD],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return pd.DataFrame({"store_id": merged["store_id"], "value_tag": tags})

    # ------------------------------------------------------------------ #
    # RFM segmentation
    # ------------------------------------------------------------------ #
    @staticmethod
    def _score(values, high, medium, higher_is_better):
        v = np.asarray(values, dtype=float)
        if higher_is_better:
            cond_high = v >= high
            cond_medium = v >= medium
        else:
            cond_high = v <= high
            cond_medium = v <= medium
        return np.select([cond_high, cond_medium], [3, 2], default=1)

    def rfm_segmentation(self, rfm_df):
        """Adds R_score, F_score, M_score (1-3) and segment columns."""
        out = rfm_df.copy()
        if out.empty:
            for col in ["R_score", "F_score", "M_score", "segment"]:
                out[col] = pd.Series(dtype=object)
            return out

        t = self.rfm_thresholds
        out["R_score"] = self._score(out["recency"], t["recency"]["high"], t["recency"]["medium"], False)
        out["F_score"] = self._score(out["frequency"], t["frequency"]["high"], t["frequency"]["medium"], True)
        out["M_score"] = self._score(out["monetary"], t["monetary"]["high"], t["monetary"]["medium"], True)

        segments = []
        for r, f, m in zip(out["R_score"], out["F_score"], out["M_score"]):
            key = (int(r) == 3, int(f) == 3, int(m) == 3)
            segments.append(SEGMENT_MAP[key])
        out["segment"] = segments
        return out.reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # Whole pipeline
    # ------------------------------------------------------------------ #
    def process_all(self):
        """Run the full pipeline; one row per transaction."""
        integrated = self.data_integration()

        rfm_df = self.calculate_rfm_metrics(integrated)
        decomp_df = self.time_series_decomposition(integrated)
        tags_df = self.generate_value_tags(rfm_df, decomp_df)
        seg_df = self.rfm_segmentation(rfm_df)

        result = integrated.copy()
        result["trans_date"] = pd.to_datetime(result["trans_date"])

        if not rfm_df.empty:
            result = result.merge(rfm_df[RFM_COLUMNS], on="store_id", how="left")
            result = result.merge(seg_df[["store_id", "segment"]], on="store_id", how="left")
        else:
            for col in ["recency", "frequency", "monetary", "segment"]:
                result[col] = pd.Series(dtype=object)
        if not tags_df.empty:
            result = result.merge(tags_df, on="store_id", how="left")
        else:
            result["value_tag"] = pd.Series(dtype=object)

        dates = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = (
            "repo://"
            + result["git_repo"].astype(str)
            + "/stores/"
            + result["store_id"].astype(str)
            + "/transactions/"
            + dates.astype(str)
        )

        result = result.sort_values(["biz_id", "trans_date"], kind="mergesort")
        return result.reset_index(drop=True)
