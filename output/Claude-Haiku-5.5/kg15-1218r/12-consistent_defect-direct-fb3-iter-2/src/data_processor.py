"""Data integration, cleansing, feature engineering, RFM segmentation and pipeline."""
import numpy as np
import pandas as pd
from datetime import datetime


class DataProcessor:
    """Loads simulated tables and runs the full analytics pipeline."""

    HIGH_VALUE_TYPES = ("High Value", "High")
    VALID_PRIVATE_DOMAIN_TYPES = ("Headquarters Direct", "Regional Focus")
    DEFAULT_BRAND = "Unknown Brand"
    DEDUP_KEY = ["biz_id", "trans_date", "store_id"]

    # Recency thresholds in weeks: <= first -> score 3, <= second -> score 2, else 1.
    RECENCY_WEEK_THRESHOLDS = (4.0, 12.0)
    # Frequency / monetary thresholds: None means data-driven tertiles.
    FREQUENCY_THRESHOLDS = None
    MONETARY_THRESHOLDS = None

    GROWTH_RATIO = 1.05
    STABLE_RATIO = 0.95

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
    PROCESSED_COLUMNS = [
        "store_key",
        "store_id",
        "brand_name",
        "org_path",
        "private_domain_type",
        "a_value_type",
        "opening_date",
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

    def __init__(self):
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None

    # ------------------------------------------------------------------ #
    # Loading and integration
    # ------------------------------------------------------------------ #
    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()

    def _require_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise ValueError("No data loaded. Call load_data() first.")

    @staticmethod
    def _check_columns(df, columns, name):
        missing = [c for c in columns if c not in df.columns]
        if missing:
            raise ValueError(f"{name} is missing columns: {missing}")

    def data_integration(self):
        """Join, cleanse, filter and deduplicate the loaded tables."""
        self._require_loaded()
        self._check_columns(
            self.store_df,
            ["store_key", "store_id", "brand_name", "org_path", "private_domain_type", "a_value_type", "opening_date"],
            "store table",
        )
        self._check_columns(self.sales_df, ["trans_date", "store_key", "amount", "biz_id"], "sales table")
        self._check_columns(self.warehouse_df, ["biz_id", "git_repo"], "warehouse table")

        # Store dimension: fill missing brand names, parse dates, filter high-value stores.
        stores = self.store_df.copy()
        brand = stores["brand_name"].astype("object")
        blank = brand.isna() | (brand.astype(str).str.strip() == "")
        stores["brand_name"] = brand.where(~blank, self.DEFAULT_BRAND)
        stores["opening_date"] = pd.to_datetime(stores["opening_date"], errors="coerce")
        stores = stores[
            stores["a_value_type"].isin(self.HIGH_VALUE_TYPES)
            & stores["private_domain_type"].isin(self.VALID_PRIVATE_DOMAIN_TYPES)
        ]

        # Sales detail: remove NULL amounts and unparseable dates.
        sales = self.sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales.dropna(subset=["amount", "trans_date"])

        # Link sales to stores via store_key.
        merged = sales.merge(stores, on="store_key", how="inner")

        # Outlier filtering: non-positive amounts or transactions before opening.
        merged = merged[(merged["amount"] > 0) & (merged["trans_date"] >= merged["opening_date"])]

        # Link to warehouse information via biz_id (one row per biz_id to avoid fan-out).
        warehouses = self.warehouse_df[["biz_id", "git_repo"]].drop_duplicates(subset=["biz_id"])
        merged = merged.merge(warehouses, on="biz_id", how="inner")

        # Deduplicate on the composite key, keeping the latest transaction record.
        merged = merged.sort_values("trans_date", ascending=False, kind="mergesort")
        merged = merged.drop_duplicates(subset=self.DEDUP_KEY, keep="first")
        merged = merged.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort").reset_index(drop=True)
        return merged

    # ------------------------------------------------------------------ #
    # Feature engineering
    # ------------------------------------------------------------------ #
    @staticmethod
    def _prepare_sales(df):
        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        return data.dropna(subset=["store_id", "trans_date", "amount"])

    def calculate_rfm_metrics(self, df):
        """Return one row per store: store_id, recency (days), frequency and monetary (monthly averages)."""
        data = self._prepare_sales(df)
        if data.empty:
            return pd.DataFrame(columns=self.RFM_COLUMNS)

        today = pd.Timestamp(datetime.now().date())
        grouped = data.groupby("store_id").agg(
            last_date=("trans_date", "max"),
            first_date=("trans_date", "min"),
            txn_count=("amount", "size"),
            total_amount=("amount", "sum"),
        )
        day_span = (grouped["last_date"] - grouped["first_date"]).dt.days
        months = np.maximum(day_span / 30.0, 1.0)

        result = pd.DataFrame(index=grouped.index)
        result["recency"] = (today - grouped["last_date"]).dt.days.clip(lower=0).astype(int)
        result["frequency"] = grouped["txn_count"].astype(float) / months
        result["monetary"] = grouped["total_amount"].astype(float) / months
        return result.reset_index()[self.RFM_COLUMNS]

    @staticmethod
    def _stl_like_components(series):
        """Simplified STL-style decomposition returning the latest (trend, seasonal, residual)."""
        y = np.asarray(series, dtype=float)
        n = len(y)
        if n == 0:
            return 0.0, 0.0, 0.0
        period = max(1, min(12, n // 2))
        trend = pd.Series(y).rolling(window=period, center=True, min_periods=1).mean().to_numpy()
        detrended = y - trend
        positions = np.arange(n) % period
        seasonal_means = np.array(
            [detrended[positions == k].mean() if np.any(positions == k) else 0.0 for k in range(period)]
        )
        seasonal_means = seasonal_means - seasonal_means.mean()
        seasonal = seasonal_means[positions]
        residual = y - trend - seasonal
        return float(trend[-1]), float(seasonal[-1]), float(residual[-1])

    def time_series_decomposition(self, df):
        """Decompose each store's monthly transaction amount; one row per store."""
        data = self._prepare_sales(df)
        columns = ["store_id", "trend", "seasonal", "residual"]
        if data.empty:
            return pd.DataFrame(columns=columns)

        rows = []
        for store_id, group in data.groupby("store_id"):
            monthly = group.groupby(group["trans_date"].dt.to_period("M"))["amount"].sum().sort_index()
            full_index = pd.period_range(monthly.index.min(), monthly.index.max(), freq="M")
            series = monthly.reindex(full_index, fill_value=0.0).astype(float)
            trend, seasonal, residual = self._stl_like_components(series.to_numpy())
            rows.append({"store_id": store_id, "trend": trend, "seasonal": seasonal, "residual": residual})
        return pd.DataFrame(rows, columns=columns)

    def generate_value_tags(self, rfm_df, decomp_df):
        """Combine RFM monetary value and STL trend into value_tag per store."""
        columns = ["store_id", "value_tag"]
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=columns)

        base = rfm_df[["store_id", "monetary"]].copy()
        if decomp_df is not None and not decomp_df.empty:
            base = base.merge(decomp_df[["store_id", "trend"]], on="store_id", how="left")
        else:
            base["trend"] = np.nan

        monetary = base["monetary"].to_numpy(dtype=float)
        trend = base["trend"].to_numpy(dtype=float)
        with np.errstate(divide="ignore", invalid="ignore"):
            ratio = np.where(monetary > 0, trend / monetary, np.nan)

        tags = np.select(
            [ratio >= self.GROWTH_RATIO, ratio >= self.STABLE_RATIO],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return pd.DataFrame({"store_id": base["store_id"].to_numpy(), "value_tag": tags}, columns=columns)

    # ------------------------------------------------------------------ #
    # RFM segmentation
    # ------------------------------------------------------------------ #
    @staticmethod
    def _quantile_cuts(values):
        """Return (high_cut, mid_cut) at the 2/3 and 1/3 quantiles."""
        high, mid = np.quantile(values, [2.0 / 3.0, 1.0 / 3.0])
        return float(high), float(mid)

    def _recency_scores(self, recency_days):
        weeks = np.asarray(recency_days, dtype=float) / 7.0
        high_w, mid_w = self.RECENCY_WEEK_THRESHOLDS
        return np.where(weeks <= high_w, 3, np.where(weeks <= mid_w, 2, 1))

    def _frequency_scores(self, frequency):
        values = np.asarray(frequency, dtype=float)
        if self.FREQUENCY_THRESHOLDS is None:
            high, mid = self._quantile_cuts(values)
        else:
            high, mid = self.FREQUENCY_THRESHOLDS
        return np.where(values >= high, 3, np.where(values >= mid, 2, 1))

    def _monetary_scores(self, monetary):
        values = np.asarray(monetary, dtype=float)
        if self.MONETARY_THRESHOLDS is None:
            high, mid = self._quantile_cuts(values)
        else:
            high, mid = self.MONETARY_THRESHOLDS
        return np.where(values >= high, 3, np.where(values >= mid, 2, 1))

    def rfm_segmentation(self, rfm_df):
        """Add R_score, F_score, M_score (1-3) and the 8-way segment label."""
        columns = list(rfm_df.columns) + ["R_score", "F_score", "M_score", "segment"] if rfm_df is not None else []
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=columns)

        out = rfm_df.copy().reset_index(drop=True)
        out["R_score"] = self._recency_scores(out["recency"])
        out["F_score"] = self._frequency_scores(out["frequency"])
        out["M_score"] = self._monetary_scores(out["monetary"])
        out["segment"] = [
            self.SEGMENT_MAP[(int(r) == 3, int(f) == 3, int(m) == 3)]
            for r, f, m in zip(out["R_score"], out["F_score"], out["M_score"])
        ]
        return out

    # ------------------------------------------------------------------ #
    # Pipeline
    # ------------------------------------------------------------------ #
    def process_all(self):
        """Run the whole pipeline; returns one row per transaction."""
        integrated = self.data_integration()
        if integrated.empty:
            return pd.DataFrame(columns=self.PROCESSED_COLUMNS)

        base = integrated[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(base)
        decomp = self.time_series_decomposition(base)
        tags = self.generate_value_tags(rfm, decomp)
        segments = self.rfm_segmentation(rfm)

        seg_cols = segments[["store_id", "recency", "frequency", "monetary", "segment"]]
        result = integrated.merge(seg_cols, on="store_id", how="left")
        result = result.merge(tags, on="store_id", how="left")
        result["value_tag"] = result["value_tag"].fillna("Potential High Value")

        result["trans_date"] = pd.to_datetime(result["trans_date"])
        dates = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = (
            "repo://"
            + result["git_repo"].astype(str)
            + "/detail?store_id="
            + result["store_id"].astype(str)
            + "&date="
            + dates
        )
        return result.reset_index(drop=True)
