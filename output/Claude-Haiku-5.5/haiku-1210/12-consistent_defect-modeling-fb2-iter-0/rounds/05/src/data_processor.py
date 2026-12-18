"""Data integration, cleansing, feature engineering, RFM segmentation and pipeline."""

from datetime import datetime

import numpy as np
import pandas as pd


SEGMENT_NAMES = [
    "High-Value Customer",
    "Important Retention Customer",
    "Important Development Customer",
    "Important Recovery Customer",
    "General Value Customer",
    "General Retained Customer",
    "General Development Customer",
    "General New Customer",
]


class DataProcessor:
    """Processes the simulated store, sales and warehouse tables."""

    HIGH_VALUE_TYPES = ("High", "High Value")
    VALID_DOMAIN_TYPES = ("Headquarters Direct", "Regional Focus")
    DEFAULT_BRAND = "Unknown Brand"
    UNKNOWN_REPO = "UNKNOWN_REPO"

    # Configurable RFM thresholds.
    # Recency is measured in weeks; a score of 3 requires recency <= 'high'.
    # Frequency is average monthly transactions; score 3 requires >= 'high'.
    # Monetary is average monthly transaction amount; score 3 requires >= 'high'.
    RFM_THRESHOLDS = {
        "recency_weeks": {"high": 4, "medium": 12},
        "frequency": {"high": 4, "medium": 2},
        "monetary": {"high": 5000, "medium": 1000},
    }

    # Segment lookup keyed by (R_high, F_high, M_high) as 4*R + 2*F + M.
    SEGMENT_MAP = {
        7: "High-Value Customer",
        3: "Important Retention Customer",
        5: "Important Development Customer",
        1: "Important Recovery Customer",
        6: "General Value Customer",
        2: "General Retained Customer",
        4: "General Development Customer",
        0: "General New Customer",
    }

    TREND_THRESHOLD = 0.05
    RECENT_DAYS = 30
    STL_PERIOD = 12

    STORE_REQUIRED = ["store_key", "store_id", "brand_name", "org_path",
                      "private_domain_type", "a_value_type", "opening_date"]
    SALES_REQUIRED = ["trans_date", "store_key", "amount", "biz_id"]
    WAREHOUSE_REQUIRED = ["biz_id", "git_repo"]

    RESULT_COLUMNS = [
        "store_key", "store_id", "brand_name", "org_path", "private_domain_type",
        "a_value_type", "opening_date", "trans_date", "amount", "biz_id", "git_repo",
        "recency", "frequency", "monetary", "segment", "value_tag", "detail_link",
    ]

    def __init__(self):
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None

    # ------------------------------------------------------------------
    # Loading
    # ------------------------------------------------------------------
    def load_data(self, store_df, sales_df, warehouse_df):
        """Load the three source tables."""
        self._check_columns(store_df, self.STORE_REQUIRED, "store")
        self._check_columns(sales_df, self.SALES_REQUIRED, "sales")
        self._check_columns(warehouse_df, self.WAREHOUSE_REQUIRED, "warehouse")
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
            raise RuntimeError("No data loaded. Call load_data() first.")

    # ------------------------------------------------------------------
    # Extraction, filtering and join
    # ------------------------------------------------------------------
    @staticmethod
    def _int_keys(series):
        """Return (numeric_int64_values, valid_mask) for integer key columns."""
        numeric = pd.to_numeric(series, errors="coerce")
        valid = numeric.notna()
        return numeric[valid].astype("int64"), valid

    def _filter_stores(self):
        """Conditional filtering of the store dimension table."""
        stores = self.store_df.copy()
        keys, valid = self._int_keys(stores["store_key"])
        stores = stores[valid].copy()
        stores["store_key"] = keys.values
        stores = stores[
            stores["a_value_type"].astype(str).str.strip().isin(self.HIGH_VALUE_TYPES)
            & stores["private_domain_type"].astype(str).str.strip().isin(self.VALID_DOMAIN_TYPES)
        ]
        stores = stores.drop_duplicates(subset=["store_key"], keep="first")
        # The store master's store_id is kept under a separate name; the sales
        # transaction's own store_id is the one carried into the joined rows.
        stores = stores.rename(columns={"store_id": "store_master_id"})
        return stores

    def _prepare_sales(self):
        sales = self.sales_df.copy()
        keys, valid = self._int_keys(sales["store_key"])
        sales = sales[valid].copy()
        sales["store_key"] = keys.values
        return sales

    def _clean_warehouse(self):
        warehouse = self.warehouse_df.dropna(subset=["biz_id"]).copy()
        warehouse = warehouse.drop_duplicates(subset=["biz_id"], keep="first")
        return warehouse

    def data_integration(self):
        """Join the store dimension and sales detail on store_key, apply the
        store-level filters, and link warehouse information on biz_id."""
        self._ensure_loaded()
        stores = self._filter_stores()
        sales = self._prepare_sales()

        # Multi-table join: store dimension <-> sales detail on store_key.
        merged = sales.merge(stores, on="store_key", how="inner")

        if "store_id" not in merged.columns:
            merged["store_id"] = merged["store_master_id"]
        merged = merged.drop(columns=["store_master_id"], errors="ignore")

        # Sales detail <-> warehouse information on biz_id. Left join so that
        # store_key matches are not lost when a warehouse record is missing.
        warehouse = self._clean_warehouse()
        merged = merged.merge(warehouse, on="biz_id", how="left")
        merged["git_repo"] = merged["git_repo"].where(
            merged["git_repo"].notna(), self.UNKNOWN_REPO
        )
        return merged.sort_values(["biz_id", "trans_date"], kind="mergesort").reset_index(drop=True)

    # ------------------------------------------------------------------
    # Data cleansing and deduplication
    # ------------------------------------------------------------------
    def cleanse_data(self, df):
        """Missing-value handling, outlier filtering and deduplication."""
        if df is None or len(df) == 0:
            return df

        d = df.copy()
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")
        d["trans_date"] = pd.to_datetime(d["trans_date"], errors="coerce")
        d["opening_date"] = pd.to_datetime(d["opening_date"], errors="coerce")

        # Missing values: default brand name, drop NULL amounts.
        brand = d["brand_name"]
        valid_brand = brand.notna() & (brand.astype(str).str.strip() != "")
        d["brand_name"] = brand.where(valid_brand, self.DEFAULT_BRAND)
        d = d.dropna(subset=["amount", "trans_date"])

        # Outlier filtering: non-positive amounts and transactions before opening.
        opening = d["opening_date"]
        keep = (d["amount"] > 0) & (opening.isna() | (d["trans_date"] >= opening))
        d = d[keep]

        # Deduplicate on biz_id + trans_date + store_id, keeping the latest record.
        d = d.sort_values("trans_date", ascending=False, kind="mergesort")
        d = d.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")

        d = d.sort_values(["biz_id", "trans_date"], kind="mergesort")
        return d.reset_index(drop=True)

    # ------------------------------------------------------------------
    # RFM metrics
    # ------------------------------------------------------------------
    def calculate_rfm_metrics(self, df):
        """Compute per-store recency (days), frequency and monetary metrics."""
        columns = ["store_id", "recency", "frequency", "monetary"]
        if df is None or len(df) == 0:
            return pd.DataFrame(columns=columns)

        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"])
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")
        today = pd.Timestamp(datetime.now().date())

        agg = d.groupby("store_id").agg(
            last=("trans_date", "max"),
            first=("trans_date", "min"),
            n=("amount", "size"),
            total=("amount", "sum"),
        ).reset_index()

        agg["recency"] = (today - agg["last"]).dt.days.clip(lower=0).astype(int)
        agg["months"] = ((agg["last"] - agg["first"]).dt.days / 30.0).clip(lower=1.0)
        agg["frequency"] = agg["n"] / agg["months"]
        agg["monetary"] = agg["total"] / agg["months"]
        return agg[columns].reset_index(drop=True)

    # ------------------------------------------------------------------
    # Time series decomposition
    # ------------------------------------------------------------------
    def _stl_like(self, series):
        """Simplified STL-style decomposition.

        Returns (trend_growth, last_seasonal, last_residual).
        trend_growth is the relative change of the trend component from its
        first to its last value.
        """
        series = np.asarray(series, dtype=float)
        n = len(series)
        if n < 2:
            return 0.0, 0.0, 0.0

        period = min(self.STL_PERIOD, n // 2)
        s = pd.Series(series)

        if period >= 2:
            window = period if period % 2 == 1 else period + 1
            trend = s.rolling(window=window, center=True, min_periods=1).mean()
            detrended = s - trend
            pos = np.arange(n) % period
            seas_by_pos = pd.Series(detrended.values).groupby(pos).mean()
            seas_by_pos = seas_by_pos - seas_by_pos.mean()
            seasonal = seas_by_pos.reindex(pos).values.astype(float)
        else:
            trend = pd.Series(np.full(n, s.mean()))
            seasonal = np.zeros(n)

        trend_vals = trend.values.astype(float)
        resid = series - trend_vals - seasonal

        first = trend_vals[0]
        last = trend_vals[-1]
        growth = (last - first) / abs(first) if abs(first) > 1e-9 else 0.0

        return (
            float(np.nan_to_num(growth)),
            float(np.nan_to_num(seasonal[-1])),
            float(np.nan_to_num(resid[-1])),
        )

    def time_series_decomposition(self, df):
        """Decompose each store's monthly transaction amount series."""
        columns = ["store_id", "trend", "seasonal", "residual"]
        if df is None or len(df) == 0:
            return pd.DataFrame(columns=columns)

        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"])
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")
        d["month"] = d["trans_date"].dt.to_period("M")

        rows = []
        for store_id, g in d.groupby("store_id"):
            monthly = g.groupby("month")["amount"].sum().sort_index()
            full = pd.period_range(monthly.index.min(), monthly.index.max(), freq="M")
            series = monthly.reindex(full, fill_value=0.0).astype(float).values
            trend, seasonal, residual = self._stl_like(series)
            rows.append(
                {
                    "store_id": store_id,
                    "trend": trend,
                    "seasonal": seasonal,
                    "residual": residual,
                }
            )
        return pd.DataFrame(rows, columns=columns)

    # ------------------------------------------------------------------
    # Value tags
    # ------------------------------------------------------------------
    def generate_value_tags(self, rfm_df, decomp_df):
        """Create value_tag per store from RFM recency and STL trend."""
        columns = ["store_id", "value_tag"]
        if rfm_df is None or len(rfm_df) == 0:
            return pd.DataFrame(columns=columns)

        base = rfm_df[["store_id", "recency"]].copy()
        if decomp_df is not None and len(decomp_df) > 0:
            base = base.merge(decomp_df[["store_id", "trend"]], on="store_id", how="left")
        else:
            base["trend"] = 0.0
        base["trend"] = base["trend"].fillna(0.0)

        growth = base["trend"] > self.TREND_THRESHOLD
        stable = (base["trend"] >= -self.TREND_THRESHOLD) & (base["recency"] <= self.RECENT_DAYS)
        base["value_tag"] = np.select(
            [growth, stable],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return base[columns].reset_index(drop=True)

    # ------------------------------------------------------------------
    # RFM segmentation
    # ------------------------------------------------------------------
    def rfm_segmentation(self, rfm_df):
        """Add R_score, F_score, M_score (1-3) and segment columns."""
        d = rfm_df.copy()
        if len(d) == 0:
            for col in ["R_score", "F_score", "M_score"]:
                d[col] = pd.Series(dtype=int)
            d["segment"] = pd.Series(dtype=object)
            return d

        t = self.RFM_THRESHOLDS
        weeks = d["recency"].astype(float) / 7.0
        freq = d["frequency"].astype(float)
        mon = d["monetary"].astype(float)

        r_score = np.where(
            weeks <= t["recency_weeks"]["high"], 3,
            np.where(weeks <= t["recency_weeks"]["medium"], 2, 1),
        )
        f_score = np.where(
            freq >= t["frequency"]["high"], 3,
            np.where(freq >= t["frequency"]["medium"], 2, 1),
        )
        m_score = np.where(
            mon >= t["monetary"]["high"], 3,
            np.where(mon >= t["monetary"]["medium"], 2, 1),
        )

        d["R_score"] = r_score.astype(int)
        d["F_score"] = f_score.astype(int)
        d["M_score"] = m_score.astype(int)

        r_high = (d["R_score"] == 3).astype(int).values
        f_high = (d["F_score"] == 3).astype(int).values
        m_high = (d["M_score"] == 3).astype(int).values
        key = 4 * r_high + 2 * f_high + m_high
        d["segment"] = [self.SEGMENT_MAP[int(k)] for k in key]
        return d.reset_index(drop=True)

    # ------------------------------------------------------------------
    # Whole pipeline
    # ------------------------------------------------------------------
    def process_all(self):
        """Run the full pipeline; one row per transaction."""
        self._ensure_loaded()
        df = self.cleanse_data(self.data_integration())
        if len(df) == 0:
            result = pd.DataFrame(columns=self.RESULT_COLUMNS)
            result["trans_date"] = pd.to_datetime(result["trans_date"])
            return result

        metric_input = df[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(metric_input)
        decomp = self.time_series_decomposition(metric_input)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        result = df.merge(
            seg[["store_id", "recency", "frequency", "monetary", "segment"]],
            on="store_id",
            how="left",
        ).merge(tags, on="store_id", how="left")

        result["trans_date"] = pd.to_datetime(result["trans_date"])
        date_str = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = (
            "repo://" + result["git_repo"].astype(str)
            + "/detail?store_id=" + result["store_id"].astype(str)
            + "&date=" + date_str
        )
        result = result.sort_values(["biz_id", "trans_date"], kind="mergesort")
        return result.reset_index(drop=True)
