"""Data integration, cleansing, feature engineering and RFM segmentation.

Pipeline (see DataProcessor.process_all):
  1. data_integration      : brand fill, store filter, sales cleansing,
                             deduplication and multi-table joins
  2. calculate_rfm_metrics : recency / frequency / monetary per store
  3. time_series_decomposition : trend / seasonal / residual per store
  4. generate_value_tags   : value_tag from RFM + trend component
  5. rfm_segmentation      : R/F/M tiers and 8 customer segments
"""

from datetime import datetime

import numpy as np
import pandas as pd


class DataProcessor:
    # The PRD names the high-value label both as 'High' (filter rule) and
    # 'High Value' (definition); both are accepted. Matching is done on
    # trimmed, lower-cased values.
    HIGH_VALUE_TYPES = ("high", "high value")
    VALID_PRIVATE_DOMAIN_TYPES = ("headquarters direct", "regional focus")
    DEFAULT_BRAND_NAME = "Unknown Brand"
    DEDUP_KEYS = ["biz_id", "trans_date", "store_id"]
    STL_PERIOD = 12
    TREND_TOLERANCE = 0.02

    # Configurable industry thresholds used for RFM tiering.
    RECENCY_WEEKS_HIGH = 4      # weeks since last transaction <= this -> score 3
    RECENCY_WEEKS_MID = 12      # <= this -> score 2, otherwise 1
    FREQUENCY_HIGH = 4          # average monthly transactions >= this -> score 3
    FREQUENCY_MID = 2           # >= this -> score 2, otherwise 1
    MONETARY_HIGH = 3000.0      # average monthly transaction amount >= this -> score 3
    MONETARY_MID = 1000.0       # >= this -> score 2, otherwise 1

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
    SEGMENT_NAMES = list(SEGMENT_MAP.values())

    def __init__(self, thresholds=None):
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None
        self._integrated = None
        if thresholds:
            for key, value in thresholds.items():
                if not (key.isupper() and hasattr(self, key)):
                    raise ValueError(f"Unknown threshold: {key}")
                setattr(self, key, value)

    # ------------------------------------------------------------------ #
    # Loading
    # ------------------------------------------------------------------ #
    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy().reset_index(drop=True)
        self.sales_df = sales_df.copy().reset_index(drop=True)
        self.warehouse_df = warehouse_df.copy().reset_index(drop=True)
        self._integrated = None

    def _check_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise RuntimeError("No data loaded. Call load_data() first.")

    # ------------------------------------------------------------------ #
    # 2.1 / 2.2 Integration and cleansing
    # ------------------------------------------------------------------ #
    def data_integration(self):
        self._check_loaded()

        # Store dimension: fill missing brand names, keep high-value stores only.
        stores = self.store_df.copy()
        brand = stores["brand_name"].astype("object")
        valid_brand = brand.notna() & (brand.astype(str).str.strip() != "")
        stores["brand_name"] = brand.where(valid_brand, self.DEFAULT_BRAND_NAME)
        stores["opening_date"] = pd.to_datetime(stores["opening_date"], errors="coerce")

        value_type = stores["a_value_type"].astype(str).str.strip().str.lower()
        domain = stores["private_domain_type"].astype(str).str.strip().str.lower()
        mask = value_type.isin(self.HIGH_VALUE_TYPES) & domain.isin(
            self.VALID_PRIVATE_DOMAIN_TYPES
        )
        stores = stores[mask].reset_index(drop=True)

        # Sales detail: remove NULL / non-positive amounts and invalid dates.
        sales = self.sales_df.copy()
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales[sales["amount"].notna() & (sales["amount"] > 0)]
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales = sales[sales["trans_date"].notna()]

        # Link sales to stores via store_key.
        merged = sales.merge(stores, on="store_key", how="inner")

        # Remove transactions earlier than the store opening date.
        merged = merged[merged["trans_date"] >= merged["opening_date"]]

        # Deduplicate on biz_id + trans_date + store_id, keeping the latest record.
        merged = merged.sort_values("trans_date", ascending=False, kind="mergesort")
        merged = merged.drop_duplicates(subset=self.DEDUP_KEYS, keep="first")

        # Link sales with the warehouse table via biz_id.
        warehouse = self.warehouse_df.drop_duplicates(subset=["biz_id"])
        merged = merged.merge(warehouse, on="biz_id", how="inner")

        merged = merged.sort_values(["biz_id", "trans_date", "store_id"]).reset_index(drop=True)
        self._integrated = merged
        return merged.copy()

    # ------------------------------------------------------------------ #
    # 2.3 RFM metrics
    # ------------------------------------------------------------------ #
    def calculate_rfm_metrics(self, df):
        columns = ["store_id", "recency", "frequency", "monetary"]
        if df is None or len(df) == 0:
            return pd.DataFrame(columns=columns)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")

        now = pd.Timestamp(datetime.now())
        agg = (
            data.groupby("store_id")
            .agg(
                first_date=("trans_date", "min"),
                last_date=("trans_date", "max"),
                txn_count=("amount", "size"),
                total_amount=("amount", "sum"),
            )
            .reset_index()
        )

        agg["recency"] = (now - agg["last_date"]).dt.days.clip(lower=0).astype(int)
        months = ((agg["last_date"] - agg["first_date"]).dt.days / 30.0).clip(lower=1.0)
        agg["frequency"] = agg["txn_count"] / months
        agg["monetary"] = agg["total_amount"] / months
        return agg[columns].reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # 2.3 Time series decomposition
    # ------------------------------------------------------------------ #
    def time_series_decomposition(self, df):
        columns = ["store_id", "trend", "seasonal", "residual"]
        if df is None or len(df) == 0:
            return pd.DataFrame(columns=columns)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")

        rows = []
        for store_id, grp in data.groupby("store_id"):
            monthly = (
                grp.set_index("trans_date")["amount"].sort_index().resample("MS").sum()
            )
            values = monthly.to_numpy(dtype=float)
            positions = np.asarray(monthly.index.month) - 1
            trend, seasonal, residual = self._stl_decompose(values, positions, self.STL_PERIOD)

            if len(trend) >= 2:
                slope = float(np.polyfit(np.arange(len(trend)), trend, 1)[0])
            else:
                slope = 0.0

            rows.append(
                {
                    "store_id": store_id,
                    "trend": slope,
                    "seasonal": float(seasonal[-1]) if len(seasonal) else 0.0,
                    "residual": float(residual[-1]) if len(residual) else 0.0,
                }
            )
        return pd.DataFrame(rows, columns=columns)

    @staticmethod
    def _stl_decompose(values, positions, period):
        """STL-style decomposition (centered moving-average trend plus
        calendar-position seasonal averages). Implemented with pandas/numpy
        only, since statsmodels is not available."""
        values = np.asarray(values, dtype=float)
        n = len(values)
        if n < 3:
            trend = values.copy()
            seasonal = np.zeros(n)
            residual = values - trend - seasonal
            return trend, seasonal, residual

        series = pd.Series(values, dtype=float)
        if n >= 2 * period:
            # Centered 2 x period moving average for an even period.
            ma = series.rolling(period, center=True).mean()
            trend_series = ma.rolling(2).mean().shift(-1)
        else:
            trend_series = series.rolling(3, center=True, min_periods=1).mean()
        trend = (
            trend_series.interpolate(limit_direction="both")
            .ffill()
            .bfill()
            .to_numpy(dtype=float)
        )

        if n >= 2 * period:
            detrended = values - trend
            idx = np.asarray(positions, dtype=int) % period
            means = np.zeros(period)
            for k in range(period):
                mask = idx == k
                if mask.any():
                    means[k] = detrended[mask].mean()
            means = means - means.mean()
            seasonal = means[idx]
        else:
            seasonal = np.zeros(n)

        residual = values - trend - seasonal
        return trend, seasonal, residual

    # ------------------------------------------------------------------ #
    # 2.3 Value tags
    # ------------------------------------------------------------------ #
    def generate_value_tags(self, rfm_df, decomp_df):
        if rfm_df is None or len(rfm_df) == 0:
            return pd.DataFrame(columns=["store_id", "value_tag"])

        base = rfm_df[["store_id", "monetary"]].copy()
        if decomp_df is not None and len(decomp_df) > 0:
            trend_part = decomp_df[["store_id", "trend"]].copy()
        else:
            trend_part = pd.DataFrame({"store_id": [], "trend": []})

        merged = base.merge(trend_part, on="store_id", how="left")
        merged["trend"] = pd.to_numeric(merged["trend"], errors="coerce").fillna(0.0)
        monetary = pd.to_numeric(merged["monetary"], errors="coerce").replace(0, np.nan)
        ratio = (merged["trend"] / monetary).replace([np.inf, -np.inf], np.nan).fillna(0.0)

        tol = self.TREND_TOLERANCE
        merged["value_tag"] = np.select(
            [ratio > tol, ratio < -tol],
            ["Growth High Value", "Potential High Value"],
            default="Stable High Value",
        )
        return merged[["store_id", "value_tag"]].reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # 2.4 RFM segmentation
    # ------------------------------------------------------------------ #
    def rfm_segmentation(self, rfm_df):
        columns = list(rfm_df.columns) + ["R_score", "F_score", "M_score", "segment"]
        if rfm_df is None or len(rfm_df) == 0:
            return pd.DataFrame(columns=columns)

        out = rfm_df.copy()
        weeks = pd.to_numeric(out["recency"], errors="coerce") / 7.0
        frequency = pd.to_numeric(out["frequency"], errors="coerce")
        monetary = pd.to_numeric(out["monetary"], errors="coerce")

        out["R_score"] = np.select(
            [weeks <= self.RECENCY_WEEKS_HIGH, weeks <= self.RECENCY_WEEKS_MID],
            [3, 2],
            default=1,
        ).astype(int)
        out["F_score"] = np.select(
            [frequency >= self.FREQUENCY_HIGH, frequency >= self.FREQUENCY_MID],
            [3, 2],
            default=1,
        ).astype(int)
        out["M_score"] = np.select(
            [monetary >= self.MONETARY_HIGH, monetary >= self.MONETARY_MID],
            [3, 2],
            default=1,
        ).astype(int)

        r_high = (out["R_score"] == 3).to_numpy()
        f_high = (out["F_score"] == 3).to_numpy()
        m_high = (out["M_score"] == 3).to_numpy()
        out["segment"] = [
            self.SEGMENT_MAP[(bool(r), bool(f), bool(m))]
            for r, f, m in zip(r_high, f_high, m_high)
        ]
        return out.reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # Whole pipeline
    # ------------------------------------------------------------------ #
    def process_all(self):
        base = self.data_integration()
        extra_cols = ["recency", "frequency", "monetary", "segment", "value_tag", "detail_link"]
        if base.empty:
            return pd.DataFrame(columns=list(base.columns) + extra_cols)

        metric_input = base[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(metric_input)
        decomp = self.time_series_decomposition(metric_input)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        rfm_full = (
            rfm.merge(seg[["store_id", "segment"]], on="store_id", how="left")
            .merge(tags, on="store_id", how="left")
        )

        result = base.merge(rfm_full, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        result["detail_link"] = (
            "repo://"
            + result["git_repo"].astype(str)
            + "/detail?store_id="
            + result["store_id"].astype(str)
            + "&date="
            + result["trans_date"].dt.strftime("%Y-%m-%d")
        )
        result = result.sort_values(["biz_id", "trans_date"]).reset_index(drop=True)
        return result
