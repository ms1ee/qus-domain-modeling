"""Data cleansing, feature engineering, RFM segmentation and value tagging."""

import copy
from datetime import datetime

import numpy as np
import pandas as pd

HIGH_VALUE_TYPE = "High Value"
VALID_PRIVATE_DOMAIN_TYPES = ("Headquarters Direct", "Regional Focus")
DEFAULT_BRAND_NAME = "Unknown Brand"
TREND_THRESHOLD = 0.01
SEASONAL_PERIOD = 12

# Score 3 = best tier.
#   recency_days : score 3 if recency <= high, 2 if <= medium, else 1
#   frequency    : score 3 if >= high, 2 if >= medium, else 1 (avg monthly transactions)
#   monetary     : score 3 if >= high, 2 if >= medium, else 1 (avg monthly amount)
DEFAULT_RFM_THRESHOLDS = {
    "recency_days": {"high": 90, "medium": 180},
    "frequency": {"high": 3.0, "medium": 1.0},
    "monetary": {"high": 1000.0, "medium": 300.0},
}

# Keys: (R_high, F_high, M_high) where "high" means score 3.
SEGMENT_NAMES = {
    (True, True, True): "High-Value Customer",
    (False, True, True): "Important Retention Customer",
    (True, False, True): "Important Development Customer",
    (False, False, True): "Important Recovery Customer",
    (True, True, False): "General Value Customer",
    (False, True, False): "General Retained Customer",
    (True, False, False): "General Development Customer",
    (False, False, False): "General New Customer",
}

JOINED_COLUMNS = [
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
]

OUTPUT_COLUMNS = JOINED_COLUMNS + [
    "recency",
    "frequency",
    "monetary",
    "segment",
    "value_tag",
    "detail_link",
]


class DataProcessor:
    """Runs the full cleansing / analytics pipeline on loaded tables."""

    def __init__(self, rfm_thresholds=None, trend_threshold=TREND_THRESHOLD):
        self.rfm_thresholds = self._merge_thresholds(rfm_thresholds)
        self.trend_threshold = float(trend_threshold)
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None
        self._joined_df = None

    # ------------------------------------------------------------------ #
    # Loading and integration
    # ------------------------------------------------------------------ #
    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()
        self._joined_df = None

    def _check_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise RuntimeError("Data has not been loaded. Call load_data() first.")

    def data_integration(self):
        """Cleanse, filter and join the loaded tables."""
        self._check_loaded()
        stores = self.store_df.copy()
        sales = self.sales_df.copy()
        warehouse = self.warehouse_df.copy()

        # --- store dimension: missing brand handling and filtering ---
        brand = stores["brand_name"]
        blank = brand.isna() | brand.astype(str).str.strip().eq("")
        stores["brand_name"] = brand.where(~blank, DEFAULT_BRAND_NAME)
        stores["opening_date"] = pd.to_datetime(stores["opening_date"], errors="coerce")
        store_mask = (stores["a_value_type"] == HIGH_VALUE_TYPE) & stores[
            "private_domain_type"
        ].isin(VALID_PRIVATE_DOMAIN_TYPES)
        stores = stores[store_mask].drop_duplicates(subset=["store_key"])

        # --- sales detail: NULL amount removal and outlier filtering ---
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales.dropna(subset=["amount", "trans_date", "store_key", "biz_id"])
        sales = sales[sales["amount"] > 0]

        # --- join store dimension via store_key ---
        joined = sales.merge(stores, on="store_key", how="inner")
        # Remove transactions earlier than the store opening date.
        joined = joined[
            joined["trans_date"].dt.normalize() >= joined["opening_date"].dt.normalize()
        ]

        # --- deduplication on biz_id + trans_date + store_id, keep latest ---
        joined = joined.sort_values("trans_date", ascending=False, kind="mergesort")
        joined = joined.drop_duplicates(
            subset=["biz_id", "trans_date", "store_id"], keep="first"
        )

        # --- join warehouse information via biz_id ---
        warehouse = warehouse.drop_duplicates(subset=["biz_id"])
        result = joined.merge(warehouse, on="biz_id", how="inner")
        result = result[JOINED_COLUMNS]
        result = result.sort_values(
            ["biz_id", "trans_date", "store_id"], kind="mergesort"
        ).reset_index(drop=True)

        self._joined_df = result
        return result.copy()

    def _get_joined(self):
        if self._joined_df is None:
            self.data_integration()
        return self._joined_df

    # ------------------------------------------------------------------ #
    # RFM metrics
    # ------------------------------------------------------------------ #
    def calculate_rfm_metrics(self, df):
        """Per-store recency (days), frequency and monetary (monthly averages)."""
        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        columns = ["store_id", "recency", "frequency", "monetary"]
        if data.empty:
            return pd.DataFrame(columns=columns)

        now = datetime.now()
        agg = data.groupby("store_id").agg(
            first_date=("trans_date", "min"),
            last_date=("trans_date", "max"),
            tx_count=("amount", "size"),
            total_amount=("amount", "sum"),
        ).reset_index()

        agg["recency"] = (now - agg["last_date"]).dt.days.clip(lower=0).astype(int)
        span_days = (agg["last_date"] - agg["first_date"]).dt.days
        months = (span_days / 30.0).clip(lower=1.0)
        agg["frequency"] = agg["tx_count"] / months
        agg["monetary"] = agg["total_amount"] / months
        return agg[columns].reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # Time-series decomposition (STL-style, implemented with numpy/pandas)
    # ------------------------------------------------------------------ #
    def time_series_decomposition(self, df):
        """Per-store STL-style decomposition of monthly transaction amounts.

        Output columns:
          trend    : relative monthly slope of the trend component
          seasonal : standard deviation of the seasonal component
          residual : standard deviation of the residual component
        """
        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        columns = ["store_id", "trend", "seasonal", "residual"]
        if data.empty:
            return pd.DataFrame(columns=columns)

        data = data.assign(period=data["trans_date"].dt.to_period("M"))
        rows = []
        for store_id, grp in data.groupby("store_id"):
            monthly = grp.groupby("period")["amount"].sum()
            full_range = pd.period_range(
                monthly.index.min(), monthly.index.max(), freq="M"
            )
            series = monthly.reindex(full_range, fill_value=0.0).to_numpy(dtype=float)

            trend, seasonal, residual = self._stl(series, SEASONAL_PERIOD)
            x = np.arange(len(trend), dtype=float)
            slope = float(np.polyfit(x, trend, 1)[0]) if len(trend) >= 2 else 0.0
            level = float(np.mean(np.abs(trend))) if len(trend) else 0.0
            rel_slope = slope / level if level > 1e-9 else 0.0

            rows.append(
                {
                    "store_id": store_id,
                    "trend": float(rel_slope),
                    "seasonal": float(np.std(seasonal)) if len(seasonal) else 0.0,
                    "residual": float(np.std(residual)) if len(residual) else 0.0,
                }
            )
        return pd.DataFrame(rows, columns=columns)

    @classmethod
    def _stl(cls, y, period=SEASONAL_PERIOD, n_iter=2):
        """Simplified STL decomposition returning (trend, seasonal, residual)."""
        y = np.asarray(y, dtype=float)
        n = len(y)
        if n == 0:
            return np.zeros(0), np.zeros(0), np.zeros(0)
        x = np.arange(n, dtype=float)

        if n < 2 * period:
            # Not enough history for a seasonal cycle: loess trend only.
            trend = cls._loess(x, y, span=max(3, int(round(0.6 * n))))
            seasonal = np.zeros(n)
        else:
            trend_span = int(np.ceil(1.5 * period / (1.0 - 1.5 / 7.0)))
            if trend_span % 2 == 0:
                trend_span += 1
            trend = np.zeros(n)
            seasonal = np.zeros(n)
            for _ in range(n_iter):
                detrended = y - trend
                cycle = np.empty(n)
                for k in range(period):
                    idx = np.arange(k, n, period)
                    sub = detrended[idx]
                    if len(idx) >= 3:
                        sx = np.arange(len(idx), dtype=float)
                        cycle[idx] = cls._loess(sx, sub, span=min(len(idx), 7))
                    else:
                        cycle[idx] = sub.mean()
                low = pd.Series(cycle).rolling(period, center=True, min_periods=1).mean()
                low = low.rolling(period, center=True, min_periods=1).mean()
                low = low.rolling(3, center=True, min_periods=1).mean().to_numpy()
                seasonal = cycle - low
                trend = cls._loess(x, y - seasonal, span=trend_span)

        residual = y - trend - seasonal
        return trend, seasonal, residual

    @staticmethod
    def _loess(x, y, span):
        """Local linear regression with tricube weights."""
        y = np.asarray(y, dtype=float)
        x = np.asarray(x, dtype=float)
        n = len(y)
        if n == 0:
            return np.zeros(0)
        if n == 1:
            return y.copy()
        span = max(2, min(int(span), n))
        out = np.empty(n)
        for i in range(n):
            d = np.abs(x - x[i])
            h = np.partition(d, span - 1)[span - 1]
            if h <= 0:
                h = 1.0
            u = np.minimum(d / h, 1.0)
            w = (1.0 - u ** 3) ** 3
            if w.sum() <= 0:
                out[i] = y[i]
                continue
            sw = np.sqrt(w)
            design = np.column_stack((sw, sw * (x - x[i])))
            coef = np.linalg.lstsq(design, sw * y, rcond=None)[0]
            out[i] = coef[0]
        return out

    # ------------------------------------------------------------------ #
    # Value tags
    # ------------------------------------------------------------------ #
    def generate_value_tags(self, rfm_df, decomp_df):
        """Tag each store as Growth / Stable / Potential High Value.

        Growth    : relative trend slope above +threshold
        Potential : relative trend slope below -threshold (declining, needs intervention)
        Stable    : otherwise
        """
        columns = ["store_id", "value_tag"]
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=columns)

        stores = rfm_df[["store_id"]].drop_duplicates()
        if decomp_df is not None and not decomp_df.empty:
            merged = stores.merge(
                decomp_df[["store_id", "trend"]].drop_duplicates("store_id"),
                on="store_id",
                how="left",
            )
            trend = merged["trend"].fillna(0.0).to_numpy(dtype=float)
        else:
            trend = np.zeros(len(stores))

        thr = self.trend_threshold
        tags = np.select(
            [trend > thr, trend < -thr],
            ["Growth High Value", "Potential High Value"],
            default="Stable High Value",
        )
        return pd.DataFrame({"store_id": stores["store_id"].to_numpy(), "value_tag": tags})

    # ------------------------------------------------------------------ #
    # RFM segmentation
    # ------------------------------------------------------------------ #
    def rfm_segmentation(self, rfm_df):
        """Add R_score, F_score, M_score (1-3) and segment columns."""
        df = rfm_df.copy()
        if df.empty:
            for col in ["R_score", "F_score", "M_score", "segment"]:
                df[col] = pd.Series(dtype=object)
            return df

        th = self.rfm_thresholds
        rec = df["recency"].to_numpy(dtype=float)
        freq = df["frequency"].to_numpy(dtype=float)
        mon = df["monetary"].to_numpy(dtype=float)

        r_score = np.where(
            rec <= th["recency_days"]["high"],
            3,
            np.where(rec <= th["recency_days"]["medium"], 2, 1),
        )
        f_score = np.where(
            freq >= th["frequency"]["high"],
            3,
            np.where(freq >= th["frequency"]["medium"], 2, 1),
        )
        m_score = np.where(
            mon >= th["monetary"]["high"],
            3,
            np.where(mon >= th["monetary"]["medium"], 2, 1),
        )

        df["R_score"] = r_score.astype(int)
        df["F_score"] = f_score.astype(int)
        df["M_score"] = m_score.astype(int)
        df["segment"] = [
            SEGMENT_NAMES[(bool(r == 3), bool(f == 3), bool(m == 3))]
            for r, f, m in zip(r_score, f_score, m_score)
        ]
        return df.reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # Whole pipeline
    # ------------------------------------------------------------------ #
    def process_all(self):
        """Run the complete pipeline; one row per transaction."""
        joined = self._get_joined()
        if joined.empty:
            return pd.DataFrame(columns=OUTPUT_COLUMNS)

        source = joined[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(source)
        decomp = self.time_series_decomposition(source)
        tags = self.generate_value_tags(rfm, decomp)
        segments = self.rfm_segmentation(rfm)

        result = joined.merge(
            segments[["store_id", "recency", "frequency", "monetary", "segment"]],
            on="store_id",
            how="left",
        )
        result = result.merge(tags, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])

        date_text = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = (
            "repo://"
            + result["git_repo"].astype(str)
            + "/detail?store_id="
            + result["store_id"].astype(str)
            + "&date="
            + date_text
        )
        result = result[OUTPUT_COLUMNS].reset_index(drop=True)
        return result

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    @staticmethod
    def _merge_thresholds(custom):
        merged = copy.deepcopy(DEFAULT_RFM_THRESHOLDS)
        if custom:
            for dim, values in custom.items():
                if dim in merged:
                    merged[dim].update(values)
        return merged
