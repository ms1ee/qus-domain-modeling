"""Data integration, cleansing, feature engineering and RFM segmentation."""
import copy
from datetime import datetime

import numpy as np
import pandas as pd


class DataProcessor:
    """Runs the end-to-end analytics pipeline on the loaded simulated tables."""

    # Configurable RFM thresholds.
    #   recency   : days since last transaction (lower is better)
    #   frequency : average monthly transaction count (higher is better)
    #   monetary  : average monthly transaction amount (higher is better)
    DEFAULT_RFM_THRESHOLDS = {
        "recency": {"high": 30, "medium": 90},
        "frequency": {"high": 1.0, "medium": 0.5},
        "monetary": {"high": 1000.0, "medium": 500.0},
    }

    # (R high, F high, M high) -> segment, in the standard eight-type RFM order:
    # important: value, retention, development, recovery
    # general:   value, retained, development, new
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

    GROWTH_THRESHOLD = 0.05          # relative trend change treated as growth / decline
    POTENTIAL_RECENCY_DAYS = 180     # long inactive stores are labelled potential
    SEASONAL_PERIOD = 12             # monthly data, yearly seasonality

    PROCESSED_COLUMNS = [
        "biz_id", "trans_date", "store_key", "store_id", "brand_name", "org_path",
        "private_domain_type", "a_value_type", "opening_date", "amount", "git_repo",
        "recency", "frequency", "monetary", "segment", "value_tag", "detail_link",
    ]

    def __init__(self, rfm_thresholds=None):
        self.rfm_thresholds = self._merge_thresholds(rfm_thresholds)
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None

    # ------------------------------------------------------------------ #
    # Loading
    # ------------------------------------------------------------------ #
    @classmethod
    def _merge_thresholds(cls, custom):
        merged = copy.deepcopy(cls.DEFAULT_RFM_THRESHOLDS)
        if custom:
            for dim, values in custom.items():
                if dim in merged:
                    merged[dim].update(values)
        return merged

    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy() if store_df is not None else None
        self.sales_df = sales_df.copy() if sales_df is not None else None
        self.warehouse_df = warehouse_df.copy() if warehouse_df is not None else None

    def _check_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise ValueError("Data must be loaded with load_data() before processing.")

    # ------------------------------------------------------------------ #
    # Integration + cleansing
    # ------------------------------------------------------------------ #
    def data_integration(self):
        """Join, cleanse, filter (High Value only) and deduplicate the tables."""
        self._check_loaded()

        # Store dimension: fill blank brand names, keep High Value stores
        store = self.store_df.copy()
        brand = store["brand_name"]
        blank = brand.isna() | brand.astype(str).str.strip().eq("")
        store["brand_name"] = brand.where(~blank, "Unknown Brand")
        store["opening_date"] = pd.to_datetime(store["opening_date"], errors="coerce")
        store = store[store["a_value_type"].astype(str).str.strip().eq("High Value")]

        # Sales detail: remove NULL amounts, non-positive amounts, invalid dates
        sales = self.sales_df.copy()
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales = sales.dropna(subset=["amount", "trans_date"])
        sales = sales[sales["amount"] > 0]

        # Link sales to stores via store_key
        merged = sales.merge(store, on="store_key", how="inner")

        # Transactions before the store opening date are abnormal
        merged = merged[merged["trans_date"] >= merged["opening_date"]]

        # Link to warehouse information via biz_id
        wh = self.warehouse_df[["biz_id", "git_repo"]].drop_duplicates(subset=["biz_id"])
        merged = merged.merge(wh, on="biz_id", how="inner")

        # Deduplicate on biz_id + trans_date + store_id, keeping the latest record
        merged = merged.sort_values("trans_date", ascending=False, kind="mergesort")
        merged = merged.drop_duplicates(
            subset=["biz_id", "trans_date", "store_id"], keep="first"
        )
        merged = merged.sort_values(["biz_id", "trans_date"], kind="mergesort")
        return merged.reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # RFM metrics
    # ------------------------------------------------------------------ #
    def calculate_rfm_metrics(self, df):
        """Per store: recency (days to now), frequency and monetary per month."""
        cols = ["store_id", "recency", "frequency", "monetary"]
        if df is None or df.empty:
            return pd.DataFrame(columns=cols)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")

        now = pd.Timestamp(datetime.now())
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

        span_days = (agg["last_date"] - agg["first_date"]).dt.days
        months = np.maximum(span_days.astype(float) / 30.0, 1.0)
        agg["recency"] = np.maximum((now - agg["last_date"]).dt.days, 0).astype(int)
        agg["frequency"] = agg["tx_count"].astype(float) / months
        agg["monetary"] = agg["total_amount"].astype(float) / months
        return agg[cols].reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # Time-series decomposition
    # ------------------------------------------------------------------ #
    def time_series_decomposition(self, df):
        """
        Decompose each store's monthly average transaction amount.

        Output per store:
          trend    : relative change of the trend component over the series,
                     normalised by the mean monthly amount (growth rate)
          seasonal : seasonal component in the latest month
          residual : residual component in the latest month
        """
        cols = ["store_id", "trend", "seasonal", "residual"]
        if df is None or df.empty:
            return pd.DataFrame(columns=cols)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")

        rows = []
        for store_id, grp in data.groupby("store_id"):
            monthly = (
                grp.set_index("trans_date")["amount"].sort_index().resample("MS").mean()
            )
            monthly = monthly.interpolate(limit_direction="both")
            y = monthly.to_numpy(dtype=float)
            if len(y) == 0:
                continue
            trend, seasonal, resid = self._stl_decompose(y, self.SEASONAL_PERIOD)
            level = max(abs(float(np.mean(y))), 1e-9)
            growth = float(trend[-1] - trend[0]) / level
            rows.append(
                {
                    "store_id": store_id,
                    "trend": growth,
                    "seasonal": float(seasonal[-1]),
                    "residual": float(resid[-1]),
                }
            )
        return pd.DataFrame(rows, columns=cols)

    @staticmethod
    def _stl_decompose(y, period=12):
        """
        Simplified STL-style decomposition: centred moving-average trend,
        seasonal pattern averaged by position in the period (when at least two
        full periods exist), residual as the remainder.
        """
        y = np.asarray(y, dtype=float)
        n = len(y)
        if n < 3:
            trend = y.copy()
            seasonal = np.zeros(n)
            return trend, seasonal, y - trend - seasonal

        w = min(period, n)
        if w % 2 == 0:
            w -= 1
        w = max(w, 3)
        trend = pd.Series(y).rolling(window=w, center=True, min_periods=1).mean().to_numpy()

        seasonal = np.zeros(n)
        if n >= 2 * period:
            detrended = y - trend
            pos = np.arange(n) % period
            pattern = np.array([detrended[pos == k].mean() for k in range(period)])
            pattern = pattern - pattern.mean()
            seasonal = pattern[pos]

        resid = y - trend - seasonal
        return trend, seasonal, resid

    # ------------------------------------------------------------------ #
    # Value tags
    # ------------------------------------------------------------------ #
    def generate_value_tags(self, rfm_df, decomp_df):
        """
        Label each store with value_tag by combining the STL trend growth with
        RFM recency:
          - Growth High Value   : trend growth above +threshold
          - Potential High Value: trend declining below -threshold, or inactive
                                  beyond POTENTIAL_RECENCY_DAYS
          - Stable High Value   : otherwise
        """
        cols = ["store_id", "value_tag"]
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=cols)

        base = rfm_df[["store_id", "recency"]].copy()
        if decomp_df is not None and not decomp_df.empty:
            merged = base.merge(decomp_df[["store_id", "trend"]], on="store_id", how="left")
        else:
            merged = base.assign(trend=0.0)
        merged["trend"] = merged["trend"].fillna(0.0)

        growth = merged["trend"]
        recent = merged["recency"]
        conditions = [
            growth > self.GROWTH_THRESHOLD,
            (growth < -self.GROWTH_THRESHOLD) | (recent > self.POTENTIAL_RECENCY_DAYS),
        ]
        choices = [
            "Growth High Value",
            "Potential High Value",
        ]
        merged["value_tag"] = np.select(conditions, choices, default="Stable High Value")
        return merged[cols].reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # RFM segmentation
    # ------------------------------------------------------------------ #
    @staticmethod
    def _score_lower_better(values, limits):
        values = np.asarray(values, dtype=float)
        score = np.where(
            values <= limits["high"], 3, np.where(values <= limits["medium"], 2, 1)
        )
        return score.astype(int)

    @staticmethod
    def _score_higher_better(values, limits):
        values = np.asarray(values, dtype=float)
        score = np.where(
            values >= limits["high"], 3, np.where(values >= limits["medium"], 2, 1)
        )
        return score.astype(int)

    def rfm_segmentation(self, rfm_df):
        """Add R_score, F_score, M_score (1-3) and the 8-type segment."""
        result = rfm_df.copy()
        th = self.rfm_thresholds
        result["R_score"] = self._score_lower_better(result["recency"], th["recency"])
        result["F_score"] = self._score_higher_better(result["frequency"], th["frequency"])
        result["M_score"] = self._score_higher_better(result["monetary"], th["monetary"])

        r_high = (result["R_score"] >= 3).to_numpy()
        f_high = (result["F_score"] >= 3).to_numpy()
        m_high = (result["M_score"] >= 3).to_numpy()
        result["segment"] = [
            self.SEGMENT_MAP[(bool(r), bool(f), bool(m))]
            for r, f, m in zip(r_high, f_high, m_high)
        ]
        return result.reset_index(drop=True)

    def segment_statistics(self, processed_df):
        """Store count and transaction amount proportions per segment."""
        cols = ["segment", "store_count", "store_ratio", "amount", "amount_ratio"]
        if processed_df is None or processed_df.empty:
            return pd.DataFrame(columns=cols)

        stores = processed_df.drop_duplicates(subset=["store_id"])
        store_cnt = stores.groupby("segment").size()
        amount = processed_df.groupby("segment")["amount"].sum()
        stat = pd.DataFrame({"store_count": store_cnt, "amount": amount}).fillna(0)
        total_stores = stat["store_count"].sum()
        total_amount = stat["amount"].sum()
        stat["store_ratio"] = stat["store_count"] / total_stores if total_stores > 0 else 0.0
        stat["amount_ratio"] = stat["amount"] / total_amount if total_amount > 0 else 0.0
        return stat.reset_index()[cols]

    # ------------------------------------------------------------------ #
    # Whole pipeline
    # ------------------------------------------------------------------ #
    def process_all(self):
        """Run the full pipeline; returns one row per transaction."""
        df = self.data_integration()
        if df.empty:
            return pd.DataFrame(columns=self.PROCESSED_COLUMNS)

        base = df[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(base)
        decomp = self.time_series_decomposition(base)
        seg = self.rfm_segmentation(rfm)
        tags = self.generate_value_tags(rfm, decomp)

        result = df.merge(
            seg[["store_id", "recency", "frequency", "monetary", "segment"]],
            on="store_id",
            how="left",
        )
        result = result.merge(tags, on="store_id", how="left")

        result["trans_date"] = pd.to_datetime(result["trans_date"])
        date_str = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = (
            "/store-details?biz_id="
            + result["biz_id"].astype(str)
            + "&store_id="
            + result["store_id"].astype(str)
            + "&trans_date="
            + date_str
        )
        return result.reset_index(drop=True)
