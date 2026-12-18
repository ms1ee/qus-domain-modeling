"""Data integration, cleansing, feature engineering, RFM segmentation and pipeline."""
import copy
from datetime import datetime

import numpy as np
import pandas as pd

HIGH_VALUE_TYPE = "High"
HIGH_VALUE_TYPES = ("High", "High Value")
VALID_PRIVATE_DOMAIN_TYPES = ("Headquarters Direct", "Regional Focus")
DEFAULT_BRAND_NAME = "Unknown Brand"
DEDUP_KEYS = ["biz_id", "trans_date", "store_id"]

# Configurable industry thresholds. Scores: 3 = best tier, 2 = medium, 1 = low.
DEFAULT_RFM_THRESHOLDS = {
    # weeks since last transaction; lower is better
    "recency_weeks": {"high": 4.0, "medium": 12.0},
    # average monthly transactions; higher is better
    "frequency": {"high": 1.0, "medium": 0.5},
    # average monthly transaction amount; higher is better
    "monetary": {"high": 1000.0, "medium": 300.0},
}

# Key: (R_is_high, F_is_high, M_is_high) where 1 means score 3 on that dimension.
SEGMENT_MAP = {
    (1, 1, 1): "High-Value Customer",
    (0, 1, 1): "Important Retention Customer",
    (1, 0, 1): "Important Development Customer",
    (0, 0, 1): "Important Recovery Customer",
    (1, 1, 0): "General Value Customer",
    (0, 1, 0): "General Retained Customer",
    (1, 0, 0): "General Development Customer",
    (0, 0, 0): "General New Customer",
}
SEGMENT_TYPES = list(SEGMENT_MAP.values())

RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
STORE_REQUIRED = ["store_key"]
SALES_REQUIRED = ["store_key"]
WAREHOUSE_REQUIRED = ["biz_id", "git_repo"]


def _normalize_key_pair(store_keys, sales_keys):
    """Return both key columns in a common dtype so that equal keys always match."""
    s_num = pd.to_numeric(store_keys, errors="coerce")
    k_num = pd.to_numeric(sales_keys, errors="coerce")
    if s_num.notna().all() and k_num.notna().all():
        return s_num.astype("int64"), k_num.astype("int64")
    return (
        store_keys.astype(str).str.strip(),
        sales_keys.astype(str).str.strip(),
    )


class DataProcessor:
    """Processes the loaded store, sales and warehouse tables end to end."""

    def __init__(self, rfm_thresholds=None):
        self.thresholds = copy.deepcopy(DEFAULT_RFM_THRESHOLDS)
        if rfm_thresholds:
            for key, value in rfm_thresholds.items():
                if key in self.thresholds:
                    self.thresholds[key].update(value)
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None

    # ------------------------------------------------------------------ loading
    def load_data(self, store_df, sales_df, warehouse_df):
        """Load the three source tables (copies) and normalise date/amount types."""
        self._require_columns(store_df, STORE_REQUIRED, "store_df")
        self._require_columns(sales_df, SALES_REQUIRED, "sales_df")
        if warehouse_df is None:
            raise ValueError("warehouse_df is None")

        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()

        if "trans_date" in self.sales_df.columns:
            self.sales_df["trans_date"] = pd.to_datetime(self.sales_df["trans_date"], errors="coerce")
        if "amount" in self.sales_df.columns:
            self.sales_df["amount"] = pd.to_numeric(self.sales_df["amount"], errors="coerce")
        if "opening_date" in self.store_df.columns:
            self.store_df["opening_date"] = pd.to_datetime(self.store_df["opening_date"], errors="coerce")

    @staticmethod
    def _require_columns(df, required, name):
        if df is None:
            raise ValueError(f"{name} is None")
        missing = [c for c in required if c not in df.columns]
        if missing:
            raise ValueError(f"{name} is missing required columns: {missing}")

    def _check_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise RuntimeError("No data loaded. Call load_data() first.")

    # ------------------------------------------------------------- integration
    def data_integration(self):
        """Join the loaded tables and apply the conditional store filter.

        Store dimension -> sales detail via store_key; sales -> warehouse via biz_id.
        Missing brand names are filled with the default brand value.
        """
        self._check_loaded()

        # Missing value handling for store dimension (brand only; no row removal)
        stores = self.store_df.copy()
        if "brand_name" in stores.columns:
            brand = stores["brand_name"]
            missing_brand = brand.isna() | brand.astype(str).str.strip().eq("")
            stores["brand_name"] = brand.where(~missing_brand, DEFAULT_BRAND_NAME)

        # Conditional filtering of stores
        if "a_value_type" in stores.columns:
            a_type = stores["a_value_type"].astype(str).str.strip()
            stores = stores[a_type.isin(HIGH_VALUE_TYPES)]
        if "private_domain_type" in stores.columns:
            domain = stores["private_domain_type"].astype(str).str.strip()
            stores = stores[domain.isin(VALID_PRIVATE_DOMAIN_TYPES)]

        # Join sales with stores via store_key (normalised temporary join keys)
        sales = self.sales_df.copy()
        if "store_id" in sales.columns and "store_id" in stores.columns:
            sales = sales.drop(columns=["store_id"])
        store_side, sales_side = _normalize_key_pair(stores["store_key"], sales["store_key"])
        stores = stores.assign(_join_key=store_side.to_numpy())
        sales = sales.assign(_join_key=sales_side.to_numpy())
        sales = sales.merge(stores, on="_join_key", how="inner", suffixes=("", "_store"))
        sales = sales.drop(columns=["_join_key"])
        if "store_key_store" in sales.columns:
            sales = sales.drop(columns=["store_key_store"])

        # Link with warehouse info via biz_id (keep sales rows even without a match)
        if "biz_id" in sales.columns and "biz_id" in self.warehouse_df.columns:
            warehouse = self.warehouse_df.drop_duplicates(subset=["biz_id"])
            sales = sales.merge(warehouse, on="biz_id", how="left", suffixes=("", "_wh"))

        return sales.reset_index(drop=True)

    # ------------------------------------------------------------- cleansing
    def cleanse_data(self, df):
        """Remove null amounts, outliers and duplicates from joined data."""
        data = df.copy()

        # Missing value removal
        if "amount" in data.columns:
            data = data[data["amount"].notna()]
        if "trans_date" in data.columns:
            data = data[data["trans_date"].notna()]

        # Outlier filtering: amount <= 0 or trans_date before opening date
        if "amount" in data.columns:
            data = data[data["amount"] > 0]
        if "opening_date" in data.columns and "trans_date" in data.columns:
            data = data[data["trans_date"] >= data["opening_date"]]

        # Deduplication on biz_id + trans_date + store_id; keep first after trans_date desc
        if "trans_date" in data.columns:
            data = data.sort_values("trans_date", ascending=False, kind="mergesort")
        keys = [k for k in DEDUP_KEYS if k in data.columns]
        if keys:
            data = data.drop_duplicates(subset=keys, keep="first")
            data = data.sort_values(keys, kind="mergesort")
        return data.reset_index(drop=True)

    # ----------------------------------------------------------- feature calc
    @staticmethod
    def _prepare_transactions(df):
        required = ["store_id", "trans_date", "amount"]
        missing = [c for c in required if c not in df.columns]
        if missing:
            raise ValueError(f"input is missing required columns: {missing}")
        data = df[required].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        return data.dropna(subset=required)

    def calculate_rfm_metrics(self, df):
        """Per-store recency (days), frequency (avg monthly transactions), monetary (avg monthly amount)."""
        data = self._prepare_transactions(df)
        if data.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        now = pd.Timestamp(datetime.now())
        grp = data.groupby("store_id")
        first = grp["trans_date"].min()
        last = grp["trans_date"].max()
        count = grp["amount"].size()
        total = grp["amount"].sum()

        months = np.maximum((last - first).dt.days.to_numpy() / 30.0, 1.0)
        recency = np.maximum((now - last).dt.days.to_numpy(), 0)

        return pd.DataFrame(
            {
                "store_id": count.index.to_numpy(),
                "recency": recency.astype(int),
                "frequency": count.to_numpy() / months,
                "monetary": total.to_numpy() / months,
            }
        )

    @staticmethod
    def _stl_decompose(values, month_index):
        """Simplified STL-style decomposition: centred moving-average trend,
        seasonal pattern averaged per position, and remainder."""
        n = len(values)
        if n < 4:
            trend = np.full(n, float(np.mean(values)))
            seasonal = np.zeros(n)
            residual = values - trend - seasonal
            return trend, seasonal, residual

        period = min(12, n // 2)
        trend = pd.Series(values).rolling(window=period, center=True, min_periods=1).mean().to_numpy()
        detrended = values - trend

        if period == 12:
            positions = np.asarray(month_index.month) - 1
        else:
            positions = np.arange(n) % period

        pattern = np.zeros(period)
        for k in range(period):
            sel = positions == k
            pattern[k] = detrended[sel].mean() if sel.any() else 0.0
        pattern -= pattern.mean()

        seasonal = pattern[positions]
        residual = values - trend - seasonal
        return trend, seasonal, residual

    def time_series_decomposition(self, df):
        """Decompose each store's monthly average transaction amount.

        Output per store: trend (change of the trend component from the first to
        the last month), seasonal (last seasonal value), residual (last residual value).
        """
        data = self._prepare_transactions(df)
        columns = ["store_id", "trend", "seasonal", "residual"]
        if data.empty:
            return pd.DataFrame(columns=columns)

        data["month"] = data["trans_date"].dt.to_period("M").dt.to_timestamp()
        monthly = data.groupby(["store_id", "month"])["amount"].mean().reset_index()

        rows = []
        for store_id, g in monthly.groupby("store_id"):
            series = g.sort_values("month").set_index("month")["amount"]
            full_index = pd.date_range(series.index.min(), series.index.max(), freq="MS")
            series = series.reindex(full_index).interpolate(limit_direction="both")
            values = series.to_numpy(dtype=float)

            trend, seasonal, residual = self._stl_decompose(values, full_index)
            rows.append(
                {
                    "store_id": store_id,
                    "trend": float(trend[-1] - trend[0]),
                    "seasonal": float(seasonal[-1]),
                    "residual": float(residual[-1]),
                }
            )
        return pd.DataFrame(rows, columns=columns)

    def generate_value_tags(self, rfm_df, decomp_df):
        """Create value_tag per store from RFM monetary value and STL trend."""
        columns = ["store_id", "value_tag"]
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=columns)

        merged = rfm_df[["store_id", "monetary"]].copy()
        if decomp_df is not None and not decomp_df.empty:
            merged = merged.merge(decomp_df[["store_id", "trend"]], on="store_id", how="left")
        if "trend" not in merged.columns:
            merged["trend"] = 0.0
        merged["trend"] = merged["trend"].fillna(0.0)

        monetary = merged["monetary"].to_numpy(dtype=float)
        trend = merged["trend"].to_numpy(dtype=float)
        tolerance = 0.05 * np.abs(monetary)
        median_monetary = np.median(monetary)

        conditions = [
            trend > tolerance,
            (np.abs(trend) <= tolerance) & (monetary >= median_monetary),
        ]
        choices = ["Growth High Value", "Stable High Value"]
        merged["value_tag"] = np.select(conditions, choices, default="Potential High Value")
        return merged[columns].reset_index(drop=True)

    # ------------------------------------------------------------- segmentation
    @staticmethod
    def _tier(values, high, medium, higher_is_better):
        values = np.asarray(values, dtype=float)
        if higher_is_better:
            return np.select([values >= high, values >= medium], [3, 2], default=1)
        return np.select([values <= high, values <= medium], [3, 2], default=1)

    def rfm_segmentation(self, rfm_df):
        """Add R_score, F_score, M_score (1-3) and segment to the RFM table."""
        columns = RFM_COLUMNS + ["R_score", "F_score", "M_score", "segment"]
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=columns)

        df = rfm_df[RFM_COLUMNS].copy().reset_index(drop=True)
        t = self.thresholds
        df["R_score"] = self._tier(
            df["recency"] / 7.0, t["recency_weeks"]["high"], t["recency_weeks"]["medium"], False
        )
        df["F_score"] = self._tier(
            df["frequency"], t["frequency"]["high"], t["frequency"]["medium"], True
        )
        df["M_score"] = self._tier(
            df["monetary"], t["monetary"]["high"], t["monetary"]["medium"], True
        )

        keys = zip(
            (df["R_score"] == 3).astype(int),
            (df["F_score"] == 3).astype(int),
            (df["M_score"] == 3).astype(int),
        )
        df["segment"] = [SEGMENT_MAP[k] for k in keys]
        return df[columns]

    # ----------------------------------------------------------------- pipeline
    def process_all(self):
        """Run the whole pipeline; returns one row per transaction."""
        data = self.cleanse_data(self.data_integration())
        extra_columns = ["recency", "frequency", "monetary", "segment", "value_tag", "detail_link"]

        if data.empty:
            return pd.DataFrame(columns=list(data.columns) + extra_columns)

        base = data[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(base)
        decomp = self.time_series_decomposition(base)
        tags = self.generate_value_tags(rfm, decomp)
        segments = self.rfm_segmentation(rfm)

        result = data.merge(
            segments[["store_id", "recency", "frequency", "monetary", "segment"]],
            on="store_id",
            how="left",
        )
        result = result.merge(tags, on="store_id", how="left")

        result["trans_date"] = pd.to_datetime(result["trans_date"])
        git_repo = result["git_repo"] if "git_repo" in result.columns else ""
        result["detail_link"] = (
            "repo://"
            + pd.Series(git_repo, index=result.index).astype(str)
            + "/detail?store_id="
            + result["store_id"].astype(str)
            + "&date="
            + result["trans_date"].dt.strftime("%Y-%m-%d")
        )
        return result.reset_index(drop=True)
