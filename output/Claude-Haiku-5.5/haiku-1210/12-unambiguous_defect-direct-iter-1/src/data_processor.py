"""Data integration, cleansing, RFM analysis, STL-style decomposition and tagging."""

import copy
from datetime import datetime

import numpy as np
import pandas as pd

RELEVANT_PRIVATE_DOMAIN_TYPES = [
    "WeChat Mini Program",
    "WeCom",
    "Official Account",
    "Member Community",
]
HIGH_VALUE_TYPE = "High Value"
DEFAULT_BRAND = "Unknown Brand"
TREND_THRESHOLD = 0.05
STL_SEASONAL_PERIOD = 12

# Configurable industry thresholds.
# recency (days): score 3 if <= high, 2 if <= medium, else 1 (lower is better)
# frequency / monetary: score 3 if >= high, 2 if >= medium, else 1 (higher is better)
DEFAULT_RFM_THRESHOLDS = {
    "recency": {"high": 30.0, "medium": 90.0},
    "frequency": {"high": 2.0, "medium": 1.0},
    "monetary": {"high": 3000.0, "medium": 1000.0},
}

# Key: (R is high, F is high, M is high) where "high" means score 3.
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

STORE_REQUIRED = [
    "store_key",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "a_value_type",
    "opening_date",
]
SALES_REQUIRED = ["trans_date", "store_key", "amount", "biz_id"]
WAREHOUSE_REQUIRED = ["biz_id", "git_repo"]

RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
DECOMP_COLUMNS = ["store_id", "trend", "seasonal", "residual"]
TAG_COLUMNS = ["store_id", "value_tag"]
PROCESSED_EXTRA_COLUMNS = [
    "recency",
    "frequency",
    "monetary",
    "segment",
    "value_tag",
    "detail_link",
]


class DataProcessor:
    """Runs the cleansing, feature engineering and segmentation pipeline."""

    def __init__(self, rfm_thresholds=None):
        self.rfm_thresholds = self._merge_thresholds(rfm_thresholds)
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None

    @staticmethod
    def _merge_thresholds(overrides):
        result = copy.deepcopy(DEFAULT_RFM_THRESHOLDS)
        if overrides:
            for key, values in overrides.items():
                if key in result:
                    result[key].update(values)
        return result

    @staticmethod
    def _check_columns(df, required, name):
        if df is None:
            raise ValueError("{} must not be None".format(name))
        missing = [c for c in required if c not in df.columns]
        if missing:
            raise ValueError("{} is missing columns: {}".format(name, missing))

    def load_data(self, store_df, sales_df, warehouse_df):
        """Load the three source tables."""
        self._check_columns(store_df, STORE_REQUIRED, "store_df")
        self._check_columns(sales_df, SALES_REQUIRED, "sales_df")
        self._check_columns(warehouse_df, WAREHOUSE_REQUIRED, "warehouse_df")
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()

    def _check_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise RuntimeError("No data loaded; call load_data() first")

    def data_integration(self):
        """Join store, sales and warehouse tables and keep high-value stores
        whose private domain type is relevant."""
        self._check_loaded()
        store = self.store_df.copy()
        store["opening_date"] = pd.to_datetime(store["opening_date"], errors="coerce")
        sales = self.sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")

        merged = sales.merge(store, on="store_key", how="inner")
        merged = merged.merge(self.warehouse_df, on="biz_id", how="inner")

        mask = (merged["a_value_type"] == HIGH_VALUE_TYPE) & merged[
            "private_domain_type"
        ].isin(RELEVANT_PRIVATE_DOMAIN_TYPES)
        return merged.loc[mask].reset_index(drop=True)

    def _cleanse(self, df):
        """Fill missing values, remove outliers and deduplicate."""
        data = df.copy()
        if data.empty:
            return data

        data["brand_name"] = data["brand_name"].apply(
            lambda v: DEFAULT_BRAND if pd.isna(v) or str(v).strip() == "" else v
        )
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data[data["amount"].notna()]
        data = data[data["trans_date"].notna() & data["opening_date"].notna()]
        data = data[(data["amount"] > 0) & (data["trans_date"] >= data["opening_date"])]

        # Keep the latest record (first row after sorting trans_date descending)
        data = data.sort_values("trans_date", ascending=False)
        data = data.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")
        data = data.sort_values(["biz_id", "trans_date"]).reset_index(drop=True)
        return data

    @staticmethod
    def _prepare_amounts(df):
        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        return data.dropna(subset=["store_id", "trans_date", "amount"])

    def calculate_rfm_metrics(self, df):
        """Compute recency (days to now), frequency and monetary per store."""
        if df is None or df.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        data = self._prepare_amounts(df)
        now = pd.Timestamp(datetime.now())
        rows = []
        for store_id, group in data.groupby("store_id"):
            first = group["trans_date"].min()
            last = group["trans_date"].max()
            months = max((last - first).days / 30.0, 1.0)
            recency = int((now - last).days)
            frequency = len(group) / months
            monetary = float(group["amount"].sum()) / months
            rows.append(
                {
                    "store_id": store_id,
                    "recency": recency,
                    "frequency": float(frequency),
                    "monetary": float(monetary),
                }
            )
        return pd.DataFrame(rows, columns=RFM_COLUMNS)

    @staticmethod
    def _decompose_series(y):
        """Simplified STL-style decomposition (moving-average trend and
        period-averaged seasonal profile). Returns (trend_growth, seasonal,
        residual), where trend_growth is the relative change of the trend
        component from its first to its last point."""
        n = len(y)
        if n < 3:
            return 0.0, 0.0, 0.0

        period = STL_SEASONAL_PERIOD if n >= 2 * STL_SEASONAL_PERIOD else 0
        window = period + 1 if period else 3
        trend = pd.Series(y).rolling(window=window, center=True, min_periods=1).mean().to_numpy()

        seasonal = np.zeros(n)
        if period:
            detrended = y - trend
            profile = np.array(
                [detrended[i::period].mean() for i in range(period)], dtype=float
            )
            profile = profile - profile.mean()
            seasonal = profile[np.arange(n) % period]

        residual = y - trend - seasonal
        first = float(trend[0])
        last = float(trend[-1])
        growth = (last - first) / abs(first) if abs(first) > 1e-9 else 0.0
        return float(growth), float(seasonal[-1]), float(residual[-1])

    def time_series_decomposition(self, df):
        """Decompose each store's monthly transaction amount series."""
        if df is None or df.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)

        data = self._prepare_amounts(df)
        rows = []
        for store_id, group in data.groupby("store_id"):
            monthly = group.groupby(group["trans_date"].dt.to_period("M"))["amount"].sum()
            full_index = pd.period_range(monthly.index.min(), monthly.index.max(), freq="M")
            series = monthly.reindex(full_index, fill_value=0.0).to_numpy(dtype=float)
            trend, seasonal, residual = self._decompose_series(series)
            rows.append(
                {
                    "store_id": store_id,
                    "trend": trend,
                    "seasonal": seasonal,
                    "residual": residual,
                }
            )
        return pd.DataFrame(rows, columns=DECOMP_COLUMNS)

    def generate_value_tags(self, rfm_df, decomp_df):
        """Create value_tag per store from RFM rows and STL trend components."""
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=TAG_COLUMNS)

        if decomp_df is not None and not decomp_df.empty:
            trend_map = dict(zip(decomp_df["store_id"], decomp_df["trend"]))
        else:
            trend_map = {}
        trend = rfm_df["store_id"].map(trend_map).fillna(0.0).astype(float).to_numpy()
        tags = np.select(
            [trend > TREND_THRESHOLD, trend < -TREND_THRESHOLD],
            ["Growth High Value", "Potential High Value"],
            default="Stable High Value",
        )
        return pd.DataFrame({"store_id": rfm_df["store_id"].to_numpy(), "value_tag": tags})

    def _score(self, values, high, medium, higher_is_better):
        if higher_is_better:
            conds = [values >= high, values >= medium]
        else:
            conds = [values <= high, values <= medium]
        return np.select(conds, [3, 2], default=1)

    def rfm_segmentation(self, rfm_df):
        """Add R_score, F_score, M_score and segment columns."""
        out = rfm_df.copy()
        if out.empty:
            for col in ["R_score", "F_score", "M_score"]:
                out[col] = pd.Series(dtype=int)
            out["segment"] = pd.Series(dtype=object)
            return out

        t = self.rfm_thresholds
        recency = out["recency"].to_numpy(dtype=float)
        frequency = out["frequency"].to_numpy(dtype=float)
        monetary = out["monetary"].to_numpy(dtype=float)

        out["R_score"] = self._score(
            recency, t["recency"]["high"], t["recency"]["medium"], higher_is_better=False
        )
        out["F_score"] = self._score(
            frequency, t["frequency"]["high"], t["frequency"]["medium"], higher_is_better=True
        )
        out["M_score"] = self._score(
            monetary, t["monetary"]["high"], t["monetary"]["medium"], higher_is_better=True
        )

        segments = []
        for r, f, m in zip(out["R_score"], out["F_score"], out["M_score"]):
            key = (int(r) == 3, int(f) == 3, int(m) == 3)
            segments.append(SEGMENT_MAP[key])
        out["segment"] = segments
        return out

    def process_all(self):
        """Run the whole pipeline; returns one row per transaction."""
        integrated = self.data_integration()
        clean = self._cleanse(integrated)

        if clean.empty:
            return pd.DataFrame(columns=list(integrated.columns) + PROCESSED_EXTRA_COLUMNS)

        rfm_source = clean[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(rfm_source)
        decomp = self.time_series_decomposition(rfm_source)
        segmented = self.rfm_segmentation(rfm)
        tags = self.generate_value_tags(rfm, decomp)

        result = clean.merge(
            segmented[["store_id", "recency", "frequency", "monetary", "segment"]],
            on="store_id",
            how="left",
        )
        result = result.merge(tags, on="store_id", how="left")

        date_str = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = (
            "repo://"
            + result["git_repo"].astype(str)
            + "/stores/"
            + result["store_id"].astype(str)
            + "/transactions/"
            + date_str
        )
        result = result.sort_values(["biz_id", "trans_date"]).reset_index(drop=True)
        return result
