"""Data integration, cleansing, feature engineering, RFM segmentation and pipeline."""

from datetime import datetime

import numpy as np
import pandas as pd


class DataProcessor:
    """Processes the loaded store, sales and warehouse tables into analytics output."""

    TARGET_VALUE_TYPE = "High Value"
    VALID_PRIVATE_DOMAIN_TYPES = ("Headquarters Direct", "Regional Focus")
    DEFAULT_BRAND = "Unknown Brand"

    # Configurable industry thresholds.
    # recency: days since last transaction (lower is better)
    # frequency: average monthly transactions (higher is better)
    # monetary: average monthly transaction amount (higher is better)
    DEFAULT_THRESHOLDS = {
        "recency_high": 30,
        "recency_mid": 90,
        "frequency_high": 1.0,
        "frequency_mid": 0.5,
        "monetary_high": 1000.0,
        "monetary_mid": 500.0,
    }

    # key: (R is high, F is high, M is high) where "high" means score 3
    SEGMENT_MAP = {
        (True, True, True): "High-Value Customer",
        (False, True, True): "Important Retention Customer",
        (True, False, True): "Important Development Customer",
        (False, False, True): "Important Recovery Customer",
        (True, True, False): "General Value Customer",
        (False, True, False): "General Retained Customer",
        (True, False, False): "General New Customer",
        (False, False, False): "General Development Customer",
    }
    SEGMENT_TYPES = list(SEGMENT_MAP.values())

    SEASONAL_PERIOD = 12
    TREND_THRESHOLD = 0.01        # relative monthly trend slope threshold
    STABLE_RECENCY_DAYS = 90

    RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
    DERIVED_COLUMNS = ["recency", "frequency", "monetary", "segment", "value_tag", "detail_link"]

    def __init__(self, thresholds=None):
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None
        self.thresholds = dict(self.DEFAULT_THRESHOLDS)
        if thresholds:
            self.thresholds.update(thresholds)

    # ------------------------------------------------------------------
    # Loading and integration
    # ------------------------------------------------------------------
    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy() if store_df is not None else None
        self.sales_df = sales_df.copy() if sales_df is not None else None
        self.warehouse_df = warehouse_df.copy() if warehouse_df is not None else None

    def data_integration(self):
        """Join store, sales and warehouse tables and keep only High Value stores
        with the configured private domain types."""
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise ValueError("Data must be loaded with load_data() before integration")

        joined = (
            self.sales_df.merge(self.store_df, on="store_key", how="inner")
            .merge(self.warehouse_df, on="biz_id", how="inner")
        )
        mask = (joined["a_value_type"] == self.TARGET_VALUE_TYPE) & joined[
            "private_domain_type"
        ].isin(list(self.VALID_PRIVATE_DOMAIN_TYPES))
        return joined[mask].reset_index(drop=True)

    # ------------------------------------------------------------------
    # Cleansing
    # ------------------------------------------------------------------
    def _cleanse(self, df):
        if df.empty:
            return df.copy()
        d = df.copy()

        # Missing values
        brand = d["brand_name"]
        blank = brand.isna() | brand.astype(str).str.strip().eq("")
        d["brand_name"] = brand.mask(blank, self.DEFAULT_BRAND)

        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")
        d = d[d["amount"].notna()]
        d = d[d["store_id"].notna()]

        d["trans_date"] = pd.to_datetime(d["trans_date"])
        d["opening_date"] = pd.to_datetime(d["opening_date"])

        # Outliers: non-positive amount or transaction before store opening
        d = d[(d["amount"] > 0) & (d["trans_date"] >= d["opening_date"])]

        # Deduplication on composite key, keeping latest trans_date
        d = d.sort_values("trans_date", ascending=False)
        d = d.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")

        return d.sort_values(["store_id", "trans_date"]).reset_index(drop=True)

    # ------------------------------------------------------------------
    # Feature engineering
    # ------------------------------------------------------------------
    def calculate_rfm_metrics(self, df):
        if df is None or df.empty:
            return pd.DataFrame(columns=self.RFM_COLUMNS)

        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"])
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")
        d = d.dropna(subset=["amount"])
        if d.empty:
            return pd.DataFrame(columns=self.RFM_COLUMNS)

        agg = (
            d.groupby("store_id")
            .agg(
                first_date=("trans_date", "min"),
                last_date=("trans_date", "max"),
                txn_count=("amount", "size"),
                total_amount=("amount", "sum"),
            )
            .reset_index()
        )

        now = pd.Timestamp(datetime.now())
        recency = (now - agg["last_date"]).dt.days.clip(lower=0)
        months = ((agg["last_date"] - agg["first_date"]).dt.days / 30.0).clip(lower=1.0)

        result = pd.DataFrame(
            {
                "store_id": agg["store_id"],
                "recency": recency.astype(float),
                "frequency": agg["txn_count"].astype(float) / months,
                "monetary": agg["total_amount"].astype(float) / months,
            }
        )
        return result.reset_index(drop=True)

    @staticmethod
    def _decompose_series(values, period_default=12):
        """STL-style decomposition implemented with numpy/pandas only.

        Returns (trend_slope, seasonal, residual):
          trend_slope - average change per month of the trend component
          seasonal    - latest seasonal component value
          residual    - latest residual component value
        """
        y = np.asarray(values, dtype=float)
        n = len(y)
        if n == 0:
            return 0.0, 0.0, 0.0

        if n < 6:
            # Too short for a seasonal cycle: linear trend only
            x = np.arange(n, dtype=float)
            if n >= 2:
                slope, intercept = np.polyfit(x, y, 1)
            else:
                slope, intercept = 0.0, float(y[0])
            fitted = intercept + slope * x
            resid = y - fitted
            return float(slope), 0.0, float(resid[-1])

        period = period_default if n >= 2 * period_default else max(2, n // 2)

        # Trend: centered moving average over one seasonal period
        trend = pd.Series(y).rolling(window=period, center=True, min_periods=1).mean().to_numpy()

        # Seasonal: mean detrended value at each position in the cycle, centered
        detrended = y - trend
        pos = np.arange(n) % period
        seas_idx = np.array([detrended[pos == k].mean() for k in range(period)])
        seas_idx = seas_idx - seas_idx.mean()
        seasonal = seas_idx[pos]

        # Residual
        resid = y - trend - seasonal

        slope = np.polyfit(np.arange(n, dtype=float), trend, 1)[0]
        return float(slope), float(seasonal[-1]), float(resid[-1])

    def time_series_decomposition(self, df):
        cols = ["store_id", "trend", "seasonal", "residual"]
        if df is None or df.empty:
            return pd.DataFrame(columns=cols)

        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"])
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")
        d = d.dropna(subset=["amount"])
        if d.empty:
            return pd.DataFrame(columns=cols)
        d["month"] = d["trans_date"].dt.to_period("M").dt.to_timestamp()

        rows = []
        for store_id, g in d.groupby("store_id"):
            monthly = g.groupby("month")["amount"].mean().sort_index()
            full_idx = pd.date_range(monthly.index.min(), monthly.index.max(), freq="MS")
            monthly = monthly.reindex(full_idx).interpolate(limit_direction="both")
            trend, seasonal, residual = self._decompose_series(
                monthly.to_numpy(), self.SEASONAL_PERIOD
            )
            rows.append(
                {"store_id": store_id, "trend": trend, "seasonal": seasonal, "residual": residual}
            )
        return pd.DataFrame(rows, columns=cols)

    def generate_value_tags(self, rfm_df, decomp_df):
        cols = ["store_id", "value_tag"]
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=cols)

        base = rfm_df[["store_id", "recency", "monetary"]].copy()
        if decomp_df is not None and not decomp_df.empty:
            merged = base.merge(decomp_df[["store_id", "trend"]], on="store_id", how="left")
        else:
            merged = base.assign(trend=0.0)
        merged["trend"] = merged["trend"].fillna(0.0)

        denom = merged["monetary"].astype(float).clip(lower=1e-9)
        rel_trend = merged["trend"].astype(float) / denom

        conditions = [
            rel_trend > self.TREND_THRESHOLD,
            (rel_trend >= -self.TREND_THRESHOLD)
            & (merged["recency"] <= self.STABLE_RECENCY_DAYS),
        ]
        choices = ["Growth High Value", "Stable High Value"]
        merged["value_tag"] = np.select(conditions, choices, default="Potential High Value")
        return merged[cols].reset_index(drop=True)

    # ------------------------------------------------------------------
    # RFM segmentation
    # ------------------------------------------------------------------
    def rfm_segmentation(self, rfm_df):
        out = rfm_df.copy()
        t = self.thresholds
        if out.empty:
            for c in ["R_score", "F_score", "M_score"]:
                out[c] = pd.Series(dtype=int)
            out["segment"] = pd.Series(dtype=object)
            return out

        rec = out["recency"].astype(float)
        freq = out["frequency"].astype(float)
        mon = out["monetary"].astype(float)

        # Lower recency is better, so the 'high' tier is the smallest number of days
        out["R_score"] = np.select(
            [rec <= t["recency_high"], rec <= t["recency_mid"]], [3, 2], default=1
        ).astype(int)
        out["F_score"] = np.select(
            [freq >= t["frequency_high"], freq >= t["frequency_mid"]], [3, 2], default=1
        ).astype(int)
        out["M_score"] = np.select(
            [mon >= t["monetary_high"], mon >= t["monetary_mid"]], [3, 2], default=1
        ).astype(int)

        out["segment"] = [
            self.SEGMENT_MAP[(bool(r == 3), bool(f == 3), bool(m == 3))]
            for r, f, m in zip(out["R_score"], out["F_score"], out["M_score"])
        ]
        return out

    # ------------------------------------------------------------------
    # Whole pipeline
    # ------------------------------------------------------------------
    def process_all(self):
        joined = self.data_integration()
        cleaned = self._cleanse(joined)

        if cleaned.empty:
            result = cleaned.copy()
            for c in self.DERIVED_COLUMNS:
                result[c] = pd.Series(dtype=object)
            return result

        sales_part = cleaned[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(sales_part)
        decomp = self.time_series_decomposition(sales_part)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        result = cleaned.merge(
            seg[["store_id", "recency", "frequency", "monetary", "segment"]],
            on="store_id",
            how="left",
        ).merge(tags, on="store_id", how="left")

        dates = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = (
            "repo://"
            + result["git_repo"].astype(str)
            + "/detail?store_id="
            + result["store_id"].astype(str)
            + "&date="
            + dates
        )

        result["trans_date"] = pd.to_datetime(result["trans_date"])
        return result.sort_values(["biz_id", "trans_date"]).reset_index(drop=True)
