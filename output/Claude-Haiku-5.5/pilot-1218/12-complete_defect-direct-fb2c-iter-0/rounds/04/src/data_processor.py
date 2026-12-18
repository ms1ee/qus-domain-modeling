"""Data cleansing, feature engineering, RFM segmentation and value tagging."""
from datetime import datetime

import numpy as np
import pandas as pd


class DataProcessor:
    """Runs the analytics pipeline on the simulated store, sales and warehouse tables."""

    HIGH_VALUE_TYPE = "High Value"
    DEFAULT_BRAND = "Unknown Brand"
    DETAIL_LINK_TEMPLATE = "repo://{git_repo}/detail?store_id={store_id}&date={trans_date}"

    # Configurable industry thresholds
    RECENCY_THRESHOLDS = (30, 90)   # days: <=30 -> score 3, <=90 -> score 2, otherwise 1
    FREQUENCY_THRESHOLDS = None     # (mid, high) absolute avg monthly transactions; None -> tertile quantiles
    MONETARY_THRESHOLDS = None      # (mid, high) absolute avg monthly amount; None -> tertile quantiles
    STL_PERIOD = 12                 # seasonal period in months
    TREND_THRESHOLD = 0.02          # relative monthly trend slope threshold for growth/stable tags
    ACTIVE_RECENCY_DAYS = 90        # stores with recency within this window are considered active

    # Keyed by (R is high, F is high, M is high); high means score 3.
    SEGMENT_NAMES = {
        (True, True, True): "High-Value Customer",
        (False, True, True): "Important Retention Customer",
        (True, False, True): "Important Development Customer",
        (False, False, True): "Important Recovery Customer",
        (True, True, False): "General Value Customer",
        (False, True, False): "General Retained Customer",
        (True, False, False): "General New Customer",
        (False, False, False): "General Development Customer",
    }

    OUTPUT_COLUMNS = [
        "store_key",
        "trans_date",
        "amount",
        "biz_id",
        "store_id",
        "brand_name",
        "org_path",
        "private_domain_type",
        "a_value_type",
        "opening_date",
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
        """Load the three source tables and normalise their key data types."""
        store = store_df.copy() if store_df is not None else pd.DataFrame()
        sales = sales_df.copy() if sales_df is not None else pd.DataFrame()
        warehouse = warehouse_df.copy() if warehouse_df is not None else pd.DataFrame()

        if "opening_date" in store.columns:
            store["opening_date"] = pd.to_datetime(store["opening_date"], errors="coerce")
        if "trans_date" in sales.columns:
            sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        if "amount" in sales.columns:
            sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")

        self.store_df = store
        self.sales_df = sales
        self.warehouse_df = warehouse

    def _check_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise ValueError("No data loaded. Call load_data() first.")

    @staticmethod
    def _align_key_dtypes(left, right, key):
        """Make the join key share one dtype on both sides so the merge matches correctly."""
        if key not in left.columns or key not in right.columns:
            return left, right
        if left[key].dtype != right[key].dtype:
            left = left.copy()
            right = right.copy()
            left[key] = left[key].astype(str).str.strip()
            right[key] = right[key].astype(str).str.strip()
        return left, right

    def data_integration(self):
        """Cleanse, join and filter the loaded tables.

        Steps:
          1. Fill empty brand_name with 'Unknown Brand' in the store dimension.
          2. Drop sales rows with NULL amount.
          3. Join store dimension and sales on store_key.
          4. Remove outliers: amount <= 0 or trans_date earlier than opening_date.
          5. Keep only High Value stores.
          6. Left-join warehouse information on biz_id (sales rows are kept).
        """
        self._check_loaded()

        stores = self.store_df.drop_duplicates(subset=["store_key"], keep="first").copy()
        brand = stores["brand_name"]
        missing_brand = brand.isna() | brand.astype(str).str.strip().eq("")
        stores.loc[missing_brand, "brand_name"] = self.DEFAULT_BRAND

        sales = self.sales_df.copy()
        sales = sales[sales["amount"].notna() & sales["trans_date"].notna() & sales["store_key"].notna()]

        sales, stores = self._align_key_dtypes(sales, stores, "store_key")
        joined = sales.merge(stores, on="store_key", how="inner")
        joined = joined[(joined["amount"] > 0) & (joined["trans_date"] >= joined["opening_date"])]
        joined = joined[joined["a_value_type"] == self.HIGH_VALUE_TYPE]

        warehouse = self.warehouse_df.drop_duplicates(subset=["biz_id"], keep="first")
        joined, warehouse = self._align_key_dtypes(joined, warehouse, "biz_id")
        joined = joined.merge(warehouse, on="biz_id", how="left")

        return joined.reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # Feature engineering
    # ------------------------------------------------------------------ #
    def calculate_rfm_metrics(self, df):
        """Compute per-store Recency, Frequency (avg monthly transactions) and Monetary (avg monthly amount)."""
        columns = ["store_id", "recency", "frequency", "monetary"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["trans_date", "amount"])
        if data.empty:
            return pd.DataFrame(columns=columns)

        agg = (
            data.groupby("store_id")
            .agg(
                first_date=("trans_date", "min"),
                last_date=("trans_date", "max"),
                tx_count=("amount", "size"),
                total_amount=("amount", "sum"),
            )
            .reset_index()
        )

        now = pd.Timestamp(datetime.now())
        months = ((agg["last_date"] - agg["first_date"]).dt.days / 30.0).clip(lower=1.0)

        result = pd.DataFrame(
            {
                "store_id": agg["store_id"].values,
                "recency": (now - agg["last_date"]).dt.days.astype(float).values,
                "frequency": (agg["tx_count"] / months).values,
                "monetary": (agg["total_amount"] / months).values,
            }
        )
        return result.reset_index(drop=True)

    @staticmethod
    def _decompose(y, period):
        """Additive trend/seasonal/residual decomposition (STL-style, numpy/pandas only)."""
        n = len(y)
        if n < 4:
            zeros = np.zeros(n)
            return zeros, zeros.copy(), zeros.copy()

        trend = pd.Series(y).rolling(window=period, center=True, min_periods=1).mean().to_numpy()
        detrended = y - trend
        idx = np.arange(n) % period
        season_means = np.array([detrended[idx == k].mean() for k in range(period)])
        season_means = season_means - season_means.mean()
        seasonal = season_means[idx]
        residual = y - trend - seasonal
        return trend, seasonal, residual

    def time_series_decomposition(self, df):
        """Decompose each store's monthly transaction amount series.

        Returns one row per store with relative (scale-free) components:
          trend    - monthly relative slope of the trend component
          seasonal - relative amplitude of the seasonal component
          residual - relative standard deviation of the residual component
        """
        columns = ["store_id", "trend", "seasonal", "residual"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["trans_date", "amount"])

        rows = []
        for store_id, group in data.groupby("store_id"):
            monthly = (
                group.set_index("trans_date")["amount"].astype(float).resample("MS").sum()
            )
            y = monthly.to_numpy(dtype=float)
            n = len(y)
            if n >= 2 * self.STL_PERIOD:
                period = self.STL_PERIOD
            else:
                period = max(2, n // 2)

            trend, seasonal, residual = self._decompose(y, period)
            scale = max(abs(float(np.mean(y))) if n else 0.0, 1e-9)
            slope = float(np.polyfit(np.arange(n), trend, 1)[0]) if n >= 2 else 0.0

            rows.append(
                {
                    "store_id": store_id,
                    "trend": slope / scale,
                    "seasonal": float(np.ptp(seasonal)) / scale if n else 0.0,
                    "residual": float(np.std(residual)) / scale if n else 0.0,
                }
            )

        return pd.DataFrame(rows, columns=columns)

    def generate_value_tags(self, rfm_df, decomp_df):
        """Generate value_tag per store from RFM recency and STL trend.

        - Growth High Value:    trend > TREND_THRESHOLD and active
        - Stable High Value:    |trend| <= TREND_THRESHOLD and active
        - Potential High Value: declining trend or inactive store
        """
        base = rfm_df[["store_id", "recency"]].copy() if rfm_df is not None and not rfm_df.empty \
            else pd.DataFrame(columns=["store_id", "recency"])
        if decomp_df is not None and not decomp_df.empty:
            trend_df = decomp_df[["store_id", "trend"]]
        else:
            trend_df = pd.DataFrame(columns=["store_id", "trend"])

        merged = base.merge(trend_df, on="store_id", how="left")
        merged["trend"] = pd.to_numeric(merged["trend"], errors="coerce").fillna(0.0)
        merged["recency"] = pd.to_numeric(merged["recency"], errors="coerce")

        def _tag(row):
            active = row["recency"] <= self.ACTIVE_RECENCY_DAYS
            if active and row["trend"] > self.TREND_THRESHOLD:
                return "Growth High Value"
            if active and abs(row["trend"]) <= self.TREND_THRESHOLD:
                return "Stable High Value"
            return "Potential High Value"

        merged["value_tag"] = [_tag(row) for _, row in merged.iterrows()] if not merged.empty else []
        return merged[["store_id", "value_tag"]].reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # RFM segmentation
    # ------------------------------------------------------------------ #
    @staticmethod
    def _tier_scores(series, cuts):
        """Score 1-3 (3 = best tier) using absolute cuts (mid, high) or tertile quantiles."""
        values = pd.to_numeric(series, errors="coerce").astype(float)
        if cuts is None:
            mid = values.quantile(0.33)
            high = values.quantile(0.67)
        else:
            mid, high = cuts
        return np.where(values >= high, 3, np.where(values >= mid, 2, 1)).astype(int)

    def rfm_segmentation(self, rfm_df):
        """Add R_score, F_score, M_score (1-3) and segment to the RFM table."""
        out = rfm_df.copy().reset_index(drop=True)
        if out.empty:
            for col in ["R_score", "F_score", "M_score"]:
                out[col] = pd.Series(dtype=int)
            out["segment"] = pd.Series(dtype=object)
            return out

        recency = pd.to_numeric(out["recency"], errors="coerce").astype(float)
        low_days, mid_days = self.RECENCY_THRESHOLDS
        out["R_score"] = np.where(recency <= low_days, 3, np.where(recency <= mid_days, 2, 1)).astype(int)
        out["F_score"] = self._tier_scores(out["frequency"], self.FREQUENCY_THRESHOLDS)
        out["M_score"] = self._tier_scores(out["monetary"], self.MONETARY_THRESHOLDS)

        out["segment"] = [
            self.SEGMENT_NAMES[(bool(r == 3), bool(f == 3), bool(m == 3))]
            for r, f, m in zip(out["R_score"], out["F_score"], out["M_score"])
        ]
        return out

    def segment_statistics(self, df):
        """Store-count and amount-contribution proportions per segment type."""
        columns = ["segment", "store_count", "store_ratio", "amount_total", "amount_ratio"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        grouped = df.groupby("segment").agg(
            store_count=("store_id", "nunique"),
            amount_total=("amount", "sum"),
        ).reset_index()
        total_stores = grouped["store_count"].sum()
        total_amount = grouped["amount_total"].sum()
        grouped["store_ratio"] = grouped["store_count"] / total_stores if total_stores else 0.0
        grouped["amount_ratio"] = grouped["amount_total"] / total_amount if total_amount else 0.0
        return grouped.sort_values("store_count", ascending=False).reset_index(drop=True)

    def filter_by_segment(self, df, segment):
        """Return rows of df whose segment matches (case-insensitive)."""
        if df is None or df.empty:
            return df
        target = str(segment).strip().lower()
        return df[df["segment"].astype(str).str.lower() == target].reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # Pipeline
    # ------------------------------------------------------------------ #
    def process_all(self):
        """Run the whole pipeline; returns one row per transaction."""
        integrated = self.data_integration()
        if integrated.empty:
            return pd.DataFrame(columns=self.OUTPUT_COLUMNS)

        # Deduplicate on biz_id + trans_date + store_id, keeping the first row
        # after sorting by trans_date in descending order.
        dedup = integrated.sort_values("trans_date", ascending=False, kind="mergesort")
        dedup = dedup.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")
        dedup = dedup.sort_values(["trans_date", "store_id"], kind="mergesort").reset_index(drop=True)

        rfm_input = dedup[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(rfm_input)
        decomp = self.time_series_decomposition(rfm_input)
        tags = self.generate_value_tags(rfm, decomp)
        segments = self.rfm_segmentation(rfm)

        result = dedup.merge(
            segments[["store_id", "recency", "frequency", "monetary", "segment"]],
            on="store_id",
            how="left",
        )
        result = result.merge(tags, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        result["detail_link"] = [
            self.DETAIL_LINK_TEMPLATE.format(
                git_repo=git_repo,
                store_id=store_id,
                trans_date=trans_date.strftime("%Y-%m-%d"),
            )
            for git_repo, store_id, trans_date in zip(
                result["git_repo"], result["store_id"], result["trans_date"]
            )
        ]

        for col in self.OUTPUT_COLUMNS:
            if col not in result.columns:
                result[col] = np.nan
        return result[self.OUTPUT_COLUMNS].reset_index(drop=True)
