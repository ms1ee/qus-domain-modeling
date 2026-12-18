"""Data cleansing, feature engineering, RFM segmentation and pipeline for store analytics."""

from datetime import datetime

import numpy as np
import pandas as pd


SEGMENT_MAP = {
    # (R high, F high, M high) -> segment
    (True, True, True): "High-Value Customer",
    (False, True, True): "Important Recovery Customer",
    (True, False, True): "Important Development Customer",
    (False, False, True): "Important Retention Customer",
    (True, True, False): "General Value Customer",
    (False, True, False): "General Retained Customer",
    (True, False, False): "General New Customer",
    (False, False, False): "General Development Customer",
}

SEGMENTS = [
    "High-Value Customer",
    "Important Retention Customer",
    "Important Development Customer",
    "Important Recovery Customer",
    "General Value Customer",
    "General Retained Customer",
    "General Development Customer",
    "General New Customer",
]

PROCESSED_COLUMNS = [
    "store_key", "store_id", "brand_name", "org_path", "private_domain_type",
    "a_value_type", "opening_date", "biz_id", "trans_date", "amount", "git_repo",
    "recency", "frequency", "monetary", "segment", "value_tag", "detail_link",
]


class DataProcessor:
    """Loads simulated tables, cleanses and integrates them, and computes analytics."""

    TARGET_VALUE_TYPE = "High Value"
    VALID_PRIVATE_DOMAIN_TYPES = ("Headquarters Direct", "Regional Focus")
    DEFAULT_BRAND = "Unknown Brand"
    TREND_THRESHOLD = 0.05      # relative annualized trend threshold for value tags
    RECENT_DAYS = 90            # recency (days) under which a store is considered active
    STL_PERIOD = 12             # seasonal period in months
    ANNUAL_PERIODS = 12

    def __init__(self, recency_thresholds=(30, 90), frequency_thresholds=(1.0, 2.0),
                 monetary_thresholds=(500.0, 1000.0)):
        """
        Thresholds (configurable industry cut-offs):
          recency_thresholds: (r3, r2) days; recency <= r3 -> score 3, <= r2 -> score 2, else 1.
          frequency_thresholds: (f2, f3) avg monthly transactions; >= f3 -> 3, >= f2 -> 2, else 1.
          monetary_thresholds: (m2, m3) avg monthly amount; >= m3 -> 3, >= m2 -> 2, else 1.
        """
        self.recency_thresholds = tuple(recency_thresholds)
        self.frequency_thresholds = tuple(frequency_thresholds)
        self.monetary_thresholds = tuple(monetary_thresholds)
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None

    # ------------------------------------------------------------------ loading
    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()

    def _check_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise RuntimeError("Data not loaded. Call load_data() first.")

    # ------------------------------------------------------- integration/cleansing
    def data_integration(self):
        """Cleanse, filter, join and deduplicate the loaded tables."""
        self._check_loaded()

        stores = self.store_df.copy()
        sales = self.sales_df.copy()
        warehouse = self.warehouse_df.copy()

        # Missing value handling for store dimension.
        brand = stores["brand_name"].replace("", np.nan)
        stores["brand_name"] = brand.fillna(self.DEFAULT_BRAND)
        stores["opening_date"] = pd.to_datetime(stores["opening_date"], errors="coerce")

        # Conditional filtering on store attributes.
        value_type_ok = stores["a_value_type"].astype(str).str.strip() == self.TARGET_VALUE_TYPE
        domain_ok = stores["private_domain_type"].isin(self.VALID_PRIVATE_DOMAIN_TYPES)
        stores = stores[value_type_ok & domain_ok]

        # Missing value handling and outlier filtering on sales details.
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales.dropna(subset=["amount", "trans_date"])
        sales = sales[sales["amount"] > 0]

        # Multi-table join: store_key, then biz_id.
        merged = sales.merge(stores, on="store_key", how="inner")
        merged = merged[merged["trans_date"] >= merged["opening_date"]]
        merged = merged.merge(warehouse, on="biz_id", how="inner")

        # Deduplication on biz_id + trans_date + store_id, keeping latest record.
        merged = merged.sort_values("trans_date", ascending=False, kind="mergesort")
        merged = merged.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")
        merged = merged.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort")
        return merged.reset_index(drop=True)

    # ----------------------------------------------------------------- RFM metrics
    def calculate_rfm_metrics(self, df):
        """Return one row per store: store_id, recency, frequency, monetary."""
        columns = ["store_id", "recency", "frequency", "monetary"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")

        summary = data.groupby("store_id").agg(
            first_date=("trans_date", "min"),
            last_date=("trans_date", "max"),
            txn_count=("amount", "size"),
            total_amount=("amount", "sum"),
        ).reset_index()

        months = ((summary["last_date"] - summary["first_date"]).dt.days / 30.0).clip(lower=1.0)
        now = pd.Timestamp(datetime.now())
        recency = (now - summary["last_date"]).dt.days.clip(lower=0)

        frequency = summary["txn_count"] / months
        monetary = summary["total_amount"] / months

        return pd.DataFrame(
            {
                "store_id": summary["store_id"].values,
                "recency": recency.astype(int).values,
                "frequency": frequency.round(4).values,
                "monetary": monetary.round(2).values,
            }
        )

    # ------------------------------------------------------ time-series decomposition
    def time_series_decomposition(self, df):
        """
        Decompose each store's monthly average transaction amount.
        Returns one row per store: store_id, trend, seasonal, residual.
          trend: annualized relative growth rate of the trend component
          seasonal: latest seasonal component value
          residual: latest residual component value
        """
        columns = ["store_id", "trend", "seasonal", "residual"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data["month"] = data["trans_date"].dt.to_period("M")

        rows = []
        for store_id, group in data.groupby("store_id"):
            monthly = group.groupby("month")["amount"].mean().sort_index()
            full_index = pd.period_range(monthly.index.min(), monthly.index.max(), freq="M")
            series = monthly.reindex(full_index).astype(float).interpolate(limit_direction="both")
            y = series.to_numpy(dtype=float)
            trend_growth, seasonal_last, residual_last = self._stl_decompose(y)
            rows.append(
                {
                    "store_id": store_id,
                    "trend": round(float(trend_growth), 4),
                    "seasonal": round(float(seasonal_last), 4),
                    "residual": round(float(residual_last), 4),
                }
            )
        return pd.DataFrame(rows, columns=columns)

    def _stl_decompose(self, y):
        """Simplified STL: moving-average trend, periodic seasonal means, residual remainder."""
        n = len(y)
        if n == 0 or np.all(np.isnan(y)):
            return 0.0, 0.0, 0.0
        period = self.STL_PERIOD
        idx = np.arange(n)

        if n >= 2 * period:
            trend = self._moving_average(y, period)
            detrended = y - trend
            pattern = np.array([detrended[idx % period == k].mean() for k in range(period)])
            pattern = pattern - pattern.mean()
            seasonal = pattern[idx % period]
        else:
            trend = self._moving_average(y, 3 if n >= 3 else 1)
            seasonal = np.zeros(n)

        residual = y - trend - seasonal

        slope = np.polyfit(idx, trend, 1)[0] if n >= 2 else 0.0
        mean_trend = float(np.mean(trend))
        if abs(mean_trend) > 1e-9:
            growth = slope / abs(mean_trend) * self.ANNUAL_PERIODS
        else:
            growth = 0.0

        return float(growth), float(seasonal[-1]), float(residual[-1])

    @staticmethod
    def _moving_average(y, window):
        series = pd.Series(y, dtype=float)
        ma = series.rolling(window, center=True, min_periods=1).mean()
        if window % 2 == 0:
            ma = ma.rolling(2, center=True, min_periods=1).mean()
        return ma.to_numpy(dtype=float)

    # ------------------------------------------------------------ value tags
    def generate_value_tags(self, rfm_df, decomp_df):
        """Return one row per store: store_id, value_tag."""
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=["store_id", "value_tag"])

        base = rfm_df[["store_id", "recency"]].copy()
        if decomp_df is not None and not decomp_df.empty:
            base = base.merge(decomp_df[["store_id", "trend"]], on="store_id", how="left")
        else:
            base["trend"] = np.nan
        base["trend"] = base["trend"].fillna(0.0).astype(float)
        recency = base["recency"].astype(float)
        trend = base["trend"]
        t = self.TREND_THRESHOLD

        conditions = [
            trend > t,
            (trend >= -t) & (recency <= self.RECENT_DAYS),
        ]
        choices = ["Growth High Value", "Stable High Value"]
        base["value_tag"] = np.select(conditions, choices, default="Potential High Value")
        return base[["store_id", "value_tag"]].reset_index(drop=True)

    # ---------------------------------------------------------- RFM segmentation
    def rfm_segmentation(self, rfm_df):
        """Add R_score, F_score, M_score (1-3) and segment columns."""
        out = rfm_df.copy()
        if out.empty:
            for col in ["R_score", "F_score", "M_score"]:
                out[col] = pd.Series(dtype=int)
            out["segment"] = pd.Series(dtype=object)
            return out

        recency = out["recency"].astype(float)
        frequency = out["frequency"].astype(float)
        monetary = out["monetary"].astype(float)
        r2, r3 = self.recency_thresholds
        f2, f3 = self.frequency_thresholds
        m2, m3 = self.monetary_thresholds

        out["R_score"] = np.select([recency <= r2, recency <= r3], [3, 2], default=1).astype(int)
        out["F_score"] = np.select([frequency >= f3, frequency >= f2], [3, 2], default=1).astype(int)
        out["M_score"] = np.select([monetary >= m3, monetary >= m2], [3, 2], default=1).astype(int)

        out["segment"] = [
            SEGMENT_MAP[(bool(r == 3), bool(f == 3), bool(m == 3))]
            for r, f, m in zip(out["R_score"], out["F_score"], out["M_score"])
        ]
        return out

    # ----------------------------------------------------------------- pipeline
    def process_all(self):
        """Run the whole pipeline; returns one row per transaction."""
        self._check_loaded()
        integrated = self.data_integration()
        if integrated.empty:
            return pd.DataFrame(columns=PROCESSED_COLUMNS)

        metric_input = integrated[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(metric_input)
        decomp = self.time_series_decomposition(metric_input)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        seg_cols = seg[["store_id", "recency", "frequency", "monetary", "segment"]]
        result = integrated.merge(seg_cols, on="store_id", how="left")
        result = result.merge(tags, on="store_id", how="left")

        result["trans_date"] = pd.to_datetime(result["trans_date"])
        date_str = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = (
            "repo://" + result["git_repo"].astype(str)
            + "/detail?store_id=" + result["store_id"].astype(str)
            + "&date=" + date_str
        )
        return result.reset_index(drop=True)
