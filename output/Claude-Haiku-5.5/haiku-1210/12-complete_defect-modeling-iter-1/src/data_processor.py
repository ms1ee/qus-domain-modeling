"""Data cleansing, feature engineering, RFM segmentation and pipeline orchestration."""

from datetime import datetime

import numpy as np
import pandas as pd


class DataProcessor:
    """Runs the end-to-end analytics pipeline on loaded store, sales and warehouse tables."""

    HIGH_VALUE_TYPE = "High Value"
    UNKNOWN_BRAND = "Unknown Brand"
    UNKNOWN_WAREHOUSE = "Unknown"
    DETAIL_BASE_URL = "https://retail-analytics.local/store-details"

    # Configurable industry thresholds (edit here to change the segmentation model).
    STL_PERIOD = 12                       # seasonal period in months
    RECENCY_THRESHOLDS = (30, 90)         # days: <=30 -> 3, <=90 -> 2, else 1
    FREQUENCY_THRESHOLDS = (2.0, 4.0)     # transactions per month: >=4 -> 3, >=2 -> 2, else 1
    MONETARY_QUANTILES = (0.33, 0.67)     # monetary tiers by quantile: >=q67 -> 3, >=q33 -> 2
    GROWTH_RATIO = 1.05                   # trend >= monetary * 1.05 -> Growth
    STABLE_RATIO = 0.95                   # trend >= monetary * 0.95 -> Stable, else Potential

    SEGMENT_MAP = {
        # (R is high, F is high, M is high) -> segment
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
    DECOMP_COLUMNS = ["store_id", "trend", "seasonal", "residual"]
    DEDUP_KEYS = ["biz_id", "trans_date", "store_id"]
    PROCESSED_COLUMNS = [
        "store_key",
        "store_id",
        "brand_name",
        "org_path",
        "private_domain_type",
        "a_value_type",
        "opening_date",
        "trans_date",
        "biz_id",
        "amount",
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
        self.integrated_df = None
        self.processed_df = None

    # ------------------------------------------------------------------ loading
    def load_data(self, store_df, sales_df, warehouse_df):
        """Store copies of the three source tables for later processing."""
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()

    def _check_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise RuntimeError("No data loaded. Call load_data() first.")

    # ------------------------------------------------- integration and cleansing
    def data_integration(self):
        """Cleanse, filter (High Value only), join and deduplicate the loaded tables."""
        self._check_loaded()

        # Store dimension: keep High Value stores and fill missing brand names.
        stores = self.store_df.copy()
        stores = stores[stores["a_value_type"] == self.HIGH_VALUE_TYPE].copy()
        brand = stores["brand_name"].fillna("").astype(str).str.strip()
        brand = brand.mask(brand == "", self.UNKNOWN_BRAND)
        stores["brand_name"] = brand
        stores["opening_date"] = pd.to_datetime(stores["opening_date"])

        # Sales detail: remove NULL amounts and non-positive amounts.
        sales = self.sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"])
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales.dropna(subset=["amount"])
        sales = sales[sales["amount"] > 0]

        # Link sales to stores via store_key (inner join keeps only High Value stores).
        joined = sales.merge(stores, on="store_key", how="inner")

        # Remove transactions earlier than the store opening date.
        joined = joined[joined["trans_date"] >= joined["opening_date"]]

        # Link to warehouse information via biz_id.
        warehouse = self.warehouse_df.drop_duplicates(subset=["biz_id"])
        joined = joined.merge(warehouse, on="biz_id", how="left")
        joined["git_repo"] = joined["git_repo"].fillna(self.UNKNOWN_WAREHOUSE)

        # Deduplicate on biz_id + trans_date + store_id, keeping the latest
        # record (first row after sorting by trans_date descending).
        joined = joined.sort_values("trans_date", ascending=False, kind="mergesort")
        joined = joined.drop_duplicates(subset=self.DEDUP_KEYS, keep="first")
        joined = joined.sort_values(
            ["biz_id", "trans_date", "store_id"], kind="mergesort"
        ).reset_index(drop=True)

        self.integrated_df = joined
        return joined

    # ----------------------------------------------------------- RFM metrics
    def calculate_rfm_metrics(self, df):
        """One row per store: recency (days to today), frequency and monetary per month."""
        if df is None or df.empty:
            return pd.DataFrame(columns=self.RFM_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["amount"])

        now = datetime.now()
        rows = []
        for store_id, group in data.groupby("store_id"):
            first = group["trans_date"].min()
            last = group["trans_date"].max()
            months = max((last - first).days / 30, 1.0)
            recency = max(int((now - last).days), 0)
            frequency = float(len(group)) / months
            monetary = float(group["amount"].sum()) / months
            rows.append(
                {
                    "store_id": store_id,
                    "recency": recency,
                    "frequency": frequency,
                    "monetary": monetary,
                }
            )
        return pd.DataFrame(rows, columns=self.RFM_COLUMNS)

    # ---------------------------------------------------- time-series decomposition
    def time_series_decomposition(self, df):
        """Decompose each store's monthly average transaction amount.

        Returns one row per store with the latest trend, seasonal and residual values.
        Uses a classical additive STL-style decomposition (moving-average trend,
        seasonal means per calendar position) implemented with pandas/numpy.
        """
        if df is None or df.empty:
            return pd.DataFrame(columns=self.DECOMP_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["amount"])

        rows = []
        for store_id, group in data.groupby("store_id"):
            monthly = (
                group.set_index("trans_date")["amount"]
                .sort_index()
                .resample("MS")
                .mean()
            )
            monthly = monthly.interpolate(limit_direction="both").fillna(0.0)
            trend, seasonal, residual = self._stl_decompose(monthly.to_numpy(dtype=float))
            rows.append(
                {
                    "store_id": store_id,
                    "trend": float(trend[-1]),
                    "seasonal": float(seasonal[-1]),
                    "residual": float(residual[-1]),
                }
            )
        return pd.DataFrame(rows, columns=self.DECOMP_COLUMNS)

    def _stl_decompose(self, y):
        """Return (trend, seasonal, residual) arrays for series y."""
        y = np.asarray(y, dtype=float)
        n = len(y)
        if n == 0:
            empty = np.zeros(0)
            return empty, empty, empty

        period = self.STL_PERIOD
        if n < 2 * period:
            window = max(1, min(n, 3))
            trend = pd.Series(y).rolling(window, center=True, min_periods=1).mean().to_numpy()
            seasonal = np.zeros(n)
        else:
            trend = pd.Series(y).rolling(period, center=True, min_periods=1).mean().to_numpy()
            detrended = y - trend
            positions = np.arange(n) % period
            pattern = np.array(
                [detrended[positions == k].mean() for k in range(period)]
            )
            pattern = pattern - pattern.mean()
            seasonal = pattern[positions]
        residual = y - trend - seasonal
        return trend, seasonal, residual

    # ------------------------------------------------------------- value tags
    def generate_value_tags(self, rfm_df, decomp_df):
        """One row per store with value_tag based on RFM monetary level and STL trend."""
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=["store_id", "value_tag"])

        base = rfm_df[["store_id", "monetary"]].copy()
        if decomp_df is not None and not decomp_df.empty:
            trend = decomp_df[["store_id", "trend"]]
            base = base.merge(trend, on="store_id", how="left")
        else:
            base["trend"] = np.nan
        base["trend"] = base["trend"].fillna(base["monetary"])

        monetary = base["monetary"].to_numpy(dtype=float)
        trend = base["trend"].to_numpy(dtype=float)
        growth = trend >= monetary * self.GROWTH_RATIO
        stable = trend >= monetary * self.STABLE_RATIO
        base["value_tag"] = np.select(
            [growth, stable],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return base[["store_id", "value_tag"]].reset_index(drop=True)

    # --------------------------------------------------------- RFM segmentation
    def _score_recency(self, recency):
        high, mid = self.RECENCY_THRESHOLDS
        return np.where(recency <= high, 3, np.where(recency <= mid, 2, 1))

    def _score_frequency(self, frequency):
        low, high = self.FREQUENCY_THRESHOLDS
        return np.where(frequency >= high, 3, np.where(frequency >= low, 2, 1))

    def _score_monetary(self, monetary):
        q_low_p, q_high_p = self.MONETARY_QUANTILES
        q_low = np.quantile(monetary, q_low_p)
        q_high = np.quantile(monetary, q_high_p)
        return np.where(monetary >= q_high, 3, np.where(monetary >= q_low, 2, 1))

    def rfm_segmentation(self, rfm_df):
        """Add R_score, F_score, M_score (1-3) and the 8-way segment label."""
        df = rfm_df.copy()
        if df.empty:
            for col in ["R_score", "F_score", "M_score"]:
                df[col] = pd.Series(dtype=int)
            df["segment"] = pd.Series(dtype=object)
            return df

        df["R_score"] = self._score_recency(df["recency"].to_numpy(dtype=float)).astype(int)
        df["F_score"] = self._score_frequency(df["frequency"].to_numpy(dtype=float)).astype(int)
        df["M_score"] = self._score_monetary(df["monetary"].to_numpy(dtype=float)).astype(int)

        df["segment"] = [
            self.SEGMENT_MAP[(int(r) == 3, int(f) == 3, int(m) == 3)]
            for r, f, m in zip(df["R_score"], df["F_score"], df["M_score"])
        ]
        return df

    # ------------------------------------------------------------ pipeline
    def _build_detail_link(self, store_id, biz_id, trans_date):
        date_text = pd.Timestamp(trans_date).strftime("%Y-%m-%d")
        return (
            f"{self.DETAIL_BASE_URL}?store_id={store_id}"
            f"&biz_id={biz_id}&trans_date={date_text}"
        )

    def process_all(self):
        """Run the whole pipeline; returns one row per transaction."""
        integrated = self.data_integration()
        if integrated.empty:
            self.processed_df = pd.DataFrame(columns=self.PROCESSED_COLUMNS)
            return self.processed_df

        rfm_input = integrated[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(rfm_input)
        decomp = self.time_series_decomposition(rfm_input)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        result = integrated.merge(rfm, on="store_id", how="left")
        result = result.merge(seg[["store_id", "segment"]], on="store_id", how="left")
        result = result.merge(tags, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        result["detail_link"] = [
            self._build_detail_link(s, b, d)
            for s, b, d in zip(result["store_id"], result["biz_id"], result["trans_date"])
        ]
        result = result[self.PROCESSED_COLUMNS].reset_index(drop=True)

        self.processed_df = result
        return result
