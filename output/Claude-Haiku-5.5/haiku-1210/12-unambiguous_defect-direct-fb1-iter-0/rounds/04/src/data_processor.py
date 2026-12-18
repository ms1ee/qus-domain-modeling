"""Data integration, cleansing, feature engineering, RFM segmentation and pipeline."""

import copy
from datetime import datetime

import numpy as np
import pandas as pd

HIGH_VALUE_LABEL = "High Value"
DEFAULT_BRAND = "Unknown Brand"
# None means no restriction on private_domain_type (all types are relevant unless configured)
DEFAULT_RELEVANT_TYPES = None

# Configurable RFM thresholds.
# recency: days since last transaction; <= high -> 3, <= mid -> 2, else 1 (lower is better)
# frequency: average monthly transactions; >= high -> 3, >= mid -> 2, else 1
# monetary: average monthly transaction amount; >= high -> 3, >= mid -> 2, else 1
DEFAULT_RFM_THRESHOLDS = {
    "recency": {"high": 30, "mid": 90},
    "frequency": {"high": 2, "mid": 1},
    "monetary": {"high": 1000.0, "mid": 300.0},
}

# Key: (R_high, F_high, M_high) where a dimension is "high" only at score 3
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

# Columns that are strictly required to run the pipeline
REQUIRED_STORE = ["store_key", "store_id"]
REQUIRED_SALES = ["store_key", "trans_date", "amount", "biz_id"]
REQUIRED_WAREHOUSE = ["biz_id"]

RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
DECOMP_COLUMNS = ["store_id", "trend", "seasonal", "residual"]
TAG_COLUMNS = ["store_id", "value_tag"]
STAT_COLUMNS = ["segment", "store_count", "store_ratio", "amount_total", "amount_ratio"]


def _decompose_series(y):
    """Additive STL-like decomposition (trend via centered moving average,
    seasonal via period averages of detrended values, residual remainder).
    Returns the last (trend, seasonal, residual) values."""
    y = np.asarray(y, dtype=float)
    n = len(y)
    if n == 0:
        return 0.0, 0.0, 0.0
    if n < 4:
        trend = np.full(n, float(np.mean(y)))
        seasonal = np.zeros(n)
    else:
        period = min(12, n // 2)
        trend = pd.Series(y).rolling(window=period, center=True, min_periods=1).mean().to_numpy()
        detrended = y - trend
        pattern = np.zeros(period)
        for p in range(period):
            pattern[p] = np.nanmean(detrended[p::period])
        pattern = np.nan_to_num(pattern)
        pattern -= pattern.mean()
        seasonal = pattern[np.arange(n) % period]
    residual = y - trend - seasonal
    return float(trend[-1]), float(seasonal[-1]), float(residual[-1])


class DataProcessor:
    """Runs the analytics pipeline on loaded store, sales and warehouse tables."""

    def __init__(self, rfm_thresholds=None, relevant_private_domain_types=None):
        self.rfm_thresholds = copy.deepcopy(rfm_thresholds or DEFAULT_RFM_THRESHOLDS)
        if relevant_private_domain_types is None:
            self.relevant_types = None if DEFAULT_RELEVANT_TYPES is None else list(DEFAULT_RELEVANT_TYPES)
        else:
            self.relevant_types = list(relevant_private_domain_types)
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None
        self.processed_df = None

    # ------------------------------------------------------------------ loading
    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()

    def _check_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise ValueError("No data loaded. Call load_data() first.")
        for name, df, cols in [
            ("store", self.store_df, REQUIRED_STORE),
            ("sales", self.sales_df, REQUIRED_SALES),
            ("warehouse", self.warehouse_df, REQUIRED_WAREHOUSE),
        ]:
            missing = [c for c in cols if c not in df.columns]
            if missing:
                raise ValueError(f"{name} table is missing columns: {missing}")

    # --------------------------------------------------------- integration
    def data_integration(self):
        """Join store <-> sales (store_key), sales <-> warehouse (biz_id), and keep only
        high-value stores (of relevant private domain types if configured)."""
        self._check_loaded()
        stores = self.store_df.copy()
        sales = self.sales_df.copy()
        warehouse = self.warehouse_df.drop_duplicates(subset=["biz_id"]).copy()

        if "brand_name" not in stores.columns:
            stores["brand_name"] = None
        if "opening_date" in stores.columns:
            stores["opening_date"] = pd.to_datetime(stores["opening_date"])
        if "private_domain_type" not in stores.columns:
            stores["private_domain_type"] = None
        sales["trans_date"] = pd.to_datetime(sales["trans_date"])

        # Conditional filtering: high-value stores (and relevant private domain types if configured)
        mask = pd.Series(True, index=stores.index)
        if "a_value_type" in stores.columns:
            mask = mask & (stores["a_value_type"] == HIGH_VALUE_LABEL)
        if self.relevant_types is not None:
            mask = mask & stores["private_domain_type"].isin(self.relevant_types)
        stores = stores[mask]

        joined = stores.merge(sales, on="store_key", how="inner")
        if "git_repo" in warehouse.columns:
            joined = joined.merge(warehouse, on="biz_id", how="left")
        else:
            joined = joined.merge(warehouse, on="biz_id", how="left")
        if "git_repo" not in joined.columns:
            joined["git_repo"] = None
        joined["git_repo"] = joined["git_repo"].fillna("UNKNOWN_REPO").astype(str)
        return joined.reset_index(drop=True)

    # ------------------------------------------------------------ cleansing
    def cleanse_data(self, df):
        """Missing value handling, outlier filtering and deduplication."""
        if df is None:
            return pd.DataFrame()
        if df.empty:
            return df.reset_index(drop=True)
        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])

        # Missing value handling
        if "brand_name" not in data.columns:
            data["brand_name"] = None
        brand = data["brand_name"].fillna("").astype(str).str.strip()
        data["brand_name"] = brand.replace("", DEFAULT_BRAND)
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data[data["amount"].notna()]

        # Outlier filtering
        data = data[data["amount"] > 0]
        if "opening_date" in data.columns:
            data["opening_date"] = pd.to_datetime(data["opening_date"])
            data = data[data["trans_date"] >= data["opening_date"]]

        # Deduplication on biz_id + trans_date + store_id; keep latest record
        data = data.sort_values("trans_date", ascending=False)
        dedup_cols = [c for c in ["biz_id", "trans_date", "store_id"] if c in data.columns]
        data = data.drop_duplicates(subset=dedup_cols, keep="first")

        sort_cols = [c for c in ["biz_id", "trans_date"] if c in data.columns]
        return data.sort_values(sort_cols).reset_index(drop=True)

    # ----------------------------------------------------------------- RFM
    def calculate_rfm_metrics(self, df):
        if df is None or df.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)
        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")

        agg = data.groupby("store_id").agg(
            first=("trans_date", "min"),
            last=("trans_date", "max"),
            count=("amount", "size"),
            total=("amount", "sum"),
        ).reset_index()

        now = pd.Timestamp(datetime.now())
        months = np.maximum((agg["last"] - agg["first"]).dt.days / 30.0, 1.0)
        recency = np.maximum((now - agg["last"]).dt.days, 0).astype(float)

        result = pd.DataFrame({
            "store_id": agg["store_id"].values,
            "recency": recency.values,
            "frequency": (agg["count"] / months).values,
            "monetary": (agg["total"] / months).values,
        })
        return result[RFM_COLUMNS]

    # ------------------------------------------------------ decomposition
    def time_series_decomposition(self, df):
        if df is None or df.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)
        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")

        rows = []
        for store_id, g in data.groupby("store_id"):
            monthly = g.set_index("trans_date")["amount"].sort_index().resample("MS").sum()
            trend, seasonal, residual = _decompose_series(monthly.values)
            rows.append({
                "store_id": store_id,
                "trend": trend,
                "seasonal": seasonal,
                "residual": residual,
            })
        return pd.DataFrame(rows, columns=DECOMP_COLUMNS)

    # ------------------------------------------------------------ tags
    def generate_value_tags(self, rfm_df, decomp_df):
        if rfm_df is None or decomp_df is None or rfm_df.empty or decomp_df.empty:
            return pd.DataFrame(columns=TAG_COLUMNS)
        merged = rfm_df[["store_id", "monetary"]].merge(
            decomp_df[["store_id", "trend"]], on="store_id", how="inner"
        )
        if merged.empty:
            return pd.DataFrame(columns=TAG_COLUMNS)
        base = merged["monetary"].abs().replace(0, np.nan)
        ratio = (merged["trend"] / base).replace([np.inf, -np.inf], np.nan).fillna(1.0)
        tags = np.select(
            [ratio > 1.05, ratio >= 0.95],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return pd.DataFrame({"store_id": merged["store_id"].values, "value_tag": tags})[TAG_COLUMNS]

    # ----------------------------------------------------- segmentation
    def rfm_segmentation(self, rfm_df):
        out = rfm_df.copy()
        if out.empty:
            for c in ["R_score", "F_score", "M_score"]:
                out[c] = pd.Series(dtype=int)
            out["segment"] = pd.Series(dtype=object)
            return out
        t = self.rfm_thresholds
        rec = out["recency"].astype(float)
        freq = out["frequency"].astype(float)
        mon = out["monetary"].astype(float)

        out["R_score"] = np.select(
            [rec <= t["recency"]["high"], rec <= t["recency"]["mid"]], [3, 2], default=1
        ).astype(int)
        out["F_score"] = np.select(
            [freq >= t["frequency"]["high"], freq >= t["frequency"]["mid"]], [3, 2], default=1
        ).astype(int)
        out["M_score"] = np.select(
            [mon >= t["monetary"]["high"], mon >= t["monetary"]["mid"]], [3, 2], default=1
        ).astype(int)

        out["segment"] = [
            SEGMENT_MAP[(int(r == 3), int(f == 3), int(m == 3))]
            for r, f, m in zip(out["R_score"], out["F_score"], out["M_score"])
        ]
        return out

    def segment_statistics(self, df=None):
        """Store count and transaction amount proportions per segment type."""
        df = self.processed_df if df is None else df
        if df is None or df.empty:
            return pd.DataFrame(columns=STAT_COLUMNS)
        stores = df[["store_id", "segment"]].drop_duplicates()
        store_count = stores.groupby("segment")["store_id"].nunique()
        amount = df.groupby("segment")["amount"].sum()
        total_stores = stores["store_id"].nunique()
        total_amount = float(amount.sum())
        out = pd.DataFrame({"store_count": store_count, "amount_total": amount}).reset_index()
        out["store_ratio"] = out["store_count"] / total_stores if total_stores else 0.0
        out["amount_ratio"] = out["amount_total"] / total_amount if total_amount else 0.0
        return out[STAT_COLUMNS]

    @staticmethod
    def filter_by_segment(segment, df):
        """Return rows whose segment matches the given segment type."""
        if df is None or df.empty:
            return df
        return df[df["segment"] == segment].reset_index(drop=True)

    # ---------------------------------------------------------- pipeline
    def process_all(self):
        integrated = self.cleanse_data(self.data_integration())
        result_cols = list(integrated.columns) + [
            "recency", "frequency", "monetary", "segment", "value_tag", "detail_link"
        ]
        if integrated.empty:
            self.processed_df = pd.DataFrame(columns=result_cols)
            return self.processed_df

        rfm_input = integrated[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(rfm_input)
        decomp = self.time_series_decomposition(rfm_input)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        store_info = seg[["store_id", "recency", "frequency", "monetary", "segment"]].merge(
            tags, on="store_id", how="left"
        )
        result = integrated.merge(store_info, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        result["detail_link"] = (
            "repo://" + result["git_repo"].astype(str)
            + "/" + result["store_id"].astype(str)
            + "/" + result["trans_date"].dt.strftime("%Y-%m-%d")
        )
        result = result[result_cols].reset_index(drop=True)
        self.processed_df = result
        return result
