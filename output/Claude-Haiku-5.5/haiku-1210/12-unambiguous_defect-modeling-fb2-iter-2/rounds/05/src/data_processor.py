"""Data extraction, cleansing, feature engineering, RFM segmentation and pipeline."""

import re
from datetime import datetime

import numpy as np
import pandas as pd

HIGH_VALUE_LABEL = "High Value"
DEFAULT_BRAND_NAME = "Unknown Brand"
RELEVANT_PRIVATE_DOMAIN_TYPES = ["Mini Program", "Official Account", "Enterprise WeChat"]

# Configurable industry thresholds.
# Recency is in days (lower is better); frequency is average monthly transactions;
# monetary is average monthly transaction amount.
RFM_THRESHOLDS = {
    "recency": {"high": 30, "medium": 90},
    "frequency": {"high": 2.0, "medium": 1.0},
    "monetary": {"high": 3000.0, "medium": 1500.0},
}

# Key: (R_high, F_high, M_high) where a dimension is high only at score 3.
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

GROWTH_RATIO = 1.05
STABLE_RATIO = 0.95
STL_PERIOD = 12
STL_INNER_ITERATIONS = 2

STORE_REQUIRED = [
    "store_key",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "opening_date",
    "a_value_type",
]
SALES_REQUIRED = ["trans_date", "store_key", "amount", "biz_id"]
WAREHOUSE_REQUIRED = ["biz_id", "git_repo"]

RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
DECOMP_COLUMNS = ["store_id", "trend", "seasonal", "residual"]
PROCESSED_COLUMNS = [
    "store_key",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "opening_date",
    "a_value_type",
    "trans_date",
    "amount",
    "biz_id",
    "git_repo",
    "recency",
    "frequency",
    "monetary",
    "segment",
    "value_tag",
    "detail_link",
]

_SK = "_join_store_key"
_BK = "_join_biz_id"


def _stl_decompose(y, period=STL_PERIOD, n_iter=STL_INNER_ITERATIONS):
    """Simplified STL-style decomposition (loess-like trend via centered moving
    average, seasonal via cycle-subseries means), implemented with numpy/pandas only.
    Returns a dict with arrays 'trend', 'seasonal', 'residual'."""
    y = np.asarray(y, dtype=float)
    n = len(y)
    if n == 0:
        empty = np.zeros(0)
        return {"trend": empty, "seasonal": empty, "residual": empty}
    if n < 4:
        trend = np.full(n, y.mean())
        seasonal = np.zeros(n)
        return {"trend": trend, "seasonal": seasonal, "residual": y - trend - seasonal}

    if n < 2 * period:
        period = max(2, n // 2)
    window = period if period % 2 == 1 else period + 1

    seasonal = np.zeros(n)
    trend = np.full(n, y.mean())
    for _ in range(n_iter):
        deseasonal = y - seasonal
        trend = (
            pd.Series(deseasonal)
            .rolling(window=window, center=True, min_periods=1)
            .mean()
            .to_numpy()
        )
        detrended = y - trend
        cycle = np.zeros(period)
        for p in range(period):
            vals = detrended[p::period]
            cycle[p] = vals.mean() if len(vals) else 0.0
        cycle -= cycle.mean()
        seasonal = cycle[np.arange(n) % period]

    residual = y - trend - seasonal
    return {"trend": trend, "seasonal": seasonal, "residual": residual}


def _match_key(value):
    """Normalized key used only for matching across tables (original values are kept)."""
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return None
    text = str(value).strip()
    if re.fullmatch(r"-?\d+\.0+", text):
        text = text.split(".")[0]
    return text


def _url_safe(value):
    """Make a path component safe for use inside a URI."""
    text = re.sub(r"\s+", "-", str(value).strip())
    return re.sub(r"[^A-Za-z0-9._~\-]", "-", text)


class DataProcessor:
    """Loads simulated tables, cleanses and joins them, computes RFM metrics,
    STL-based features, value tags and RFM segments, and runs the full pipeline."""

    def __init__(self, rfm_thresholds=None, relevant_types=None):
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None
        self.rfm_thresholds = rfm_thresholds if rfm_thresholds is not None else RFM_THRESHOLDS
        self.relevant_types = list(
            relevant_types if relevant_types is not None else RELEVANT_PRIVATE_DOMAIN_TYPES
        )

    # ------------------------------------------------------------------ loading
    def load_data(self, store_df, sales_df, warehouse_df):
        """Store the three simulated tables after validating their columns."""
        self._check_columns(store_df, STORE_REQUIRED, "store")
        self._check_columns(sales_df, SALES_REQUIRED, "sales")
        self._check_columns(warehouse_df, WAREHOUSE_REQUIRED, "warehouse")
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()

    @staticmethod
    def _check_columns(df, required, name):
        if df is None:
            raise ValueError(f"{name} table is None")
        missing = [c for c in required if c not in df.columns]
        if missing:
            raise ValueError(f"{name} table is missing columns: {missing}")

    def _ensure_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise ValueError("Data has not been loaded. Call load_data first.")

    # ------------------------------------------------------- integration/cleanse
    def _prepare_stores(self):
        stores = self.store_df.copy()
        stores["brand_name"] = stores["brand_name"].fillna("").astype(str).str.strip()
        stores.loc[stores["brand_name"] == "", "brand_name"] = DEFAULT_BRAND_NAME
        stores["opening_date"] = pd.to_datetime(stores["opening_date"], errors="coerce")
        stores = stores.drop_duplicates(subset=["store_key"], keep="first")
        mask = (stores["a_value_type"].astype(str).str.strip() == HIGH_VALUE_LABEL) & stores[
            "private_domain_type"
        ].astype(str).str.strip().isin(self.relevant_types)
        stores = stores.loc[mask, STORE_REQUIRED].copy()
        stores[_SK] = stores["store_key"].map(_match_key)
        return stores

    def _prepare_sales(self):
        sales = self.sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales.dropna(subset=["amount", "trans_date"])
        sales = sales[sales["amount"] > 0].copy()
        sales[_SK] = sales["store_key"].map(_match_key)
        sales[_BK] = sales["biz_id"].map(_match_key)
        return sales[["trans_date", "store_key", "amount", "biz_id", _SK, _BK]].copy()

    def data_integration(self):
        """Join store, sales and warehouse tables (inner joins), then filter and cleanse.

        Returns the joined rows (all columns of the three tables, cleansed)."""
        self._ensure_loaded()
        stores = self._prepare_stores()
        sales = self._prepare_sales()

        # Link store dimension and sales detail via store_key
        merged = sales.merge(
            stores.drop(columns=["store_key"]), on=_SK, how="inner"
        )
        # Remove transactions earlier than the store opening date
        merged = merged[merged["trans_date"] >= merged["opening_date"]]

        # Link sales detail and warehouse information via biz_id
        warehouse = self.warehouse_df[WAREHOUSE_REQUIRED].copy()
        warehouse[_BK] = warehouse["biz_id"].map(_match_key)
        warehouse = warehouse.dropna(subset=["git_repo"])
        warehouse = warehouse[[_BK, "git_repo"]].drop_duplicates(subset=[_BK], keep="first")
        merged = merged.merge(warehouse, on=_BK, how="inner")

        # Deduplicate on biz_id + trans_date + store_id, keeping the latest record
        merged = merged.sort_values("trans_date", ascending=False, kind="mergesort")
        merged = merged.drop_duplicates(
            subset=["biz_id", "trans_date", "store_id"], keep="first"
        )
        merged = merged.sort_values(["biz_id", "trans_date"], kind="mergesort")
        merged = merged.drop(columns=[_SK, _BK])
        return merged.reset_index(drop=True)

    # ------------------------------------------------------------ RFM metrics
    def calculate_rfm_metrics(self, df):
        """Per-store recency (days to today), frequency and monetary (monthly averages)."""
        if df is None or df.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce").fillna(0.0)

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

        today = pd.Timestamp(datetime.now().date())
        recency = (today - grouped["last_date"]).dt.days.clip(lower=0)
        months = ((grouped["last_date"] - grouped["first_date"]).dt.days / 30).clip(lower=1)

        result = pd.DataFrame(
            {
                "store_id": grouped["store_id"],
                "recency": recency.astype(int),
                "frequency": (grouped["txn_count"] / months).round(4),
                "monetary": (grouped["total_amount"] / months).round(2),
            },
            columns=RFM_COLUMNS,
        )
        return result.reset_index(drop=True)

    # ------------------------------------------------------ STL decomposition
    def time_series_decomposition(self, df):
        """STL-style decomposition of each store's monthly transaction amount.
        Returns the latest trend, seasonal and residual value per store."""
        if df is None or df.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce").fillna(0.0)
        data["month"] = data["trans_date"].dt.to_period("M")

        rows = []
        for store_id, group in data.groupby("store_id", sort=True):
            monthly = group.groupby("month")["amount"].sum()
            full_index = pd.period_range(monthly.index.min(), monthly.index.max(), freq="M")
            series = monthly.reindex(full_index).fillna(0.0).astype(float).to_numpy()
            comps = _stl_decompose(series)
            rows.append(
                {
                    "store_id": store_id,
                    "trend": round(float(comps["trend"][-1]), 4),
                    "seasonal": round(float(comps["seasonal"][-1]), 4),
                    "residual": round(float(comps["residual"][-1]), 4),
                }
            )
        return pd.DataFrame(rows, columns=DECOMP_COLUMNS)

    # ------------------------------------------------------------- value tags
    def generate_value_tags(self, rfm_df, decomp_df):
        """Value tag per store from the STL trend relative to the average monthly amount."""
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=["store_id", "value_tag"])

        base = rfm_df[["store_id", "monetary"]].merge(
            decomp_df[["store_id", "trend"]], on="store_id", how="left"
        )
        base["trend"] = base["trend"].fillna(base["monetary"])
        denom = base["monetary"].where(base["monetary"] > 0)
        ratio = (base["trend"] / denom).fillna(1.0)
        tags = np.select(
            [ratio >= GROWTH_RATIO, ratio >= STABLE_RATIO],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return pd.DataFrame(
            {"store_id": base["store_id"].to_numpy(), "value_tag": tags},
            columns=["store_id", "value_tag"],
        )

    # ---------------------------------------------------------- RFM segmentation
    def _score(self, values, dimension, higher_is_better):
        t = self.rfm_thresholds[dimension]
        values = pd.to_numeric(values, errors="coerce").fillna(0.0)
        if higher_is_better:
            return np.where(
                values >= t["high"], 3, np.where(values >= t["medium"], 2, 1)
            ).astype(int)
        return np.where(
            values <= t["high"], 3, np.where(values <= t["medium"], 2, 1)
        ).astype(int)

    def rfm_segmentation(self, rfm_df):
        """Add R_score, F_score, M_score (1-3) and the 8-way segment label."""
        df = rfm_df.copy()
        if df.empty:
            for col in ["R_score", "F_score", "M_score", "segment"]:
                df[col] = pd.Series(dtype=object if col == "segment" else int)
            return df

        df["R_score"] = self._score(df["recency"], "recency", higher_is_better=False)
        df["F_score"] = self._score(df["frequency"], "frequency", higher_is_better=True)
        df["M_score"] = self._score(df["monetary"], "monetary", higher_is_better=True)

        r_hi = (df["R_score"] == 3).astype(int).to_numpy()
        f_hi = (df["F_score"] == 3).astype(int).to_numpy()
        m_hi = (df["M_score"] == 3).astype(int).to_numpy()
        df["segment"] = [
            SEGMENT_MAP[(int(r), int(f), int(m))] for r, f, m in zip(r_hi, f_hi, m_hi)
        ]
        return df.reset_index(drop=True)

    # ------------------------------------------------------------------ pipeline
    def process_all(self):
        """Run the whole pipeline on the loaded data; one row per transaction."""
        joined = self.data_integration()
        if joined.empty:
            return pd.DataFrame(columns=PROCESSED_COLUMNS)

        base = joined[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(base)
        decomp = self.time_series_decomposition(base)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        result = joined.merge(
            seg[["store_id", "recency", "frequency", "monetary", "segment"]],
            on="store_id",
            how="left",
        )
        result = result.merge(tags, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        repo = result["git_repo"].astype(str).map(_url_safe)
        store_key = result["store_key"].astype(str).map(_url_safe)
        date_text = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = (
            "git://" + repo + "/stores/" + store_key + "/transactions/" + date_text
        )
        return result[PROCESSED_COLUMNS].reset_index(drop=True)
