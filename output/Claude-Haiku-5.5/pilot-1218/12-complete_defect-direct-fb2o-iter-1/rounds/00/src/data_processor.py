"""Data cleansing, feature engineering, RFM segmentation and value tagging."""

from datetime import datetime

import numpy as np
import pandas as pd

DEFAULT_BRAND_NAME = "Unknown Brand"
DEFAULT_WAREHOUSE = "Unknown Warehouse"
HIGH_VALUE_TYPE = "High Value"
DETAIL_LINK_PREFIX = "https://simulated.retail.local/detail"
SEASONAL_PERIOD = 12
TREND_THRESHOLD = 0.05  # relative trend change used for value tags

# Configurable industry thresholds
#   recency  (days since last transaction): <= high -> 3, <= medium -> 2, else 1
#   frequency (avg monthly transactions):   >= high -> 3, >= medium -> 2, else 1
#   monetary  (avg monthly amount):         >= high -> 3, >= medium -> 2, else 1
RFM_THRESHOLDS = {
    "recency": {"high": 90, "medium": 365},
    "frequency": {"high": 1.0, "medium": 0.5},
    "monetary": {"high": 1000.0, "medium": 300.0},
}

# Keys: (R is high, F is high, M is high) where "high" means score 3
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


class DataProcessor:
    """Runs the cleansing, integration, feature engineering and segmentation pipeline."""

    def __init__(self):
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None
        self.rfm_thresholds = {k: dict(v) for k, v in RFM_THRESHOLDS.items()}

    # ---------------------------------------------------------------- loading
    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()

    def _check_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise RuntimeError("No data loaded. Call load_data() first.")

    # ------------------------------------------------- integration / cleansing
    def data_integration(self):
        """Clean, join and filter the loaded tables; returns one row per transaction."""
        self._check_loaded()

        # Store dimension: fill missing brands, keep only high-value stores
        store = self.store_df.copy()
        store["brand_name"] = store["brand_name"].fillna(DEFAULT_BRAND_NAME)
        store = store[store["a_value_type"] == HIGH_VALUE_TYPE].copy()
        store["opening_date"] = pd.to_datetime(store["opening_date"])
        store_cols = [
            "store_key",
            "store_id",
            "brand_name",
            "org_path",
            "private_domain_type",
            "a_value_type",
            "opening_date",
        ]
        store = store[store_cols].drop_duplicates(subset=["store_key"])

        # Sales detail: missing values and outliers
        sales = self.sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales.dropna(subset=["amount", "trans_date"])
        sales = sales[sales["amount"] > 0]

        # store_id is taken from the store dimension
        sales = sales.drop(columns=["store_id"], errors="ignore")
        joined = sales.merge(store, on="store_key", how="inner")

        # Transactions earlier than the store opening date are abnormal
        joined = joined[joined["trans_date"] >= joined["opening_date"]]

        # Deduplicate on biz_id + trans_date + store_id, keeping the latest record
        joined = joined.sort_values("trans_date", ascending=False, kind="mergesort")
        joined = joined.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")

        # Warehouse information
        warehouse = self.warehouse_df[["biz_id", "git_repo"]].drop_duplicates(subset=["biz_id"])
        joined = joined.merge(warehouse, on="biz_id", how="left")
        joined["git_repo"] = joined["git_repo"].fillna(DEFAULT_WAREHOUSE)

        return joined.reset_index(drop=True)

    # ------------------------------------------------------------- RFM metrics
    def calculate_rfm_metrics(self, df):
        """Return one row per store: store_id, recency, frequency, monetary."""
        cols = ["store_id", "recency", "frequency", "monetary"]
        if df is None or df.empty:
            return pd.DataFrame(columns=cols)

        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")

        grouped = data.groupby("store_id")
        stats = grouped.agg(
            first_date=("trans_date", "min"),
            last_date=("trans_date", "max"),
            txn_count=("trans_date", "size"),
            total_amount=("amount", "sum"),
        ).reset_index()

        now = pd.Timestamp(datetime.now())
        span_days = (stats["last_date"] - stats["first_date"]).dt.days.to_numpy(dtype=float)
        months = np.maximum(span_days / 30.0, 1.0)
        recency = np.maximum((now - stats["last_date"]).dt.days.to_numpy(dtype=float), 0.0)

        result = pd.DataFrame(
            {
                "store_id": stats["store_id"].to_numpy(),
                "recency": recency.astype(int),
                "frequency": stats["txn_count"].to_numpy(dtype=float) / months,
                "monetary": stats["total_amount"].to_numpy(dtype=float) / months,
            }
        )
        return result[cols]

    # ------------------------------------------------------ time series STL-like
    @staticmethod
    def _simple_stl(values, months, period=SEASONAL_PERIOD):
        """Simplified STL-style decomposition (trend, seasonal, residual) using pandas/numpy."""
        y = pd.Series(np.asarray(values, dtype=float), index=months)
        n = len(y)
        if n < 2 * period:
            trend = y.rolling(3, center=True, min_periods=1).mean()
            seasonal = pd.Series(0.0, index=y.index)
        else:
            ma = y.rolling(period, center=True, min_periods=1).mean()
            trend = ma.rolling(2, min_periods=1).mean()
            detrended = y - trend
            month_effect = detrended.groupby(detrended.index.month).mean()
            month_effect = month_effect - month_effect.mean()
            seasonal = pd.Series(
                month_effect.reindex(y.index.month).to_numpy(dtype=float), index=y.index
            )
        residual = y - trend - seasonal
        return trend, seasonal, residual

    def time_series_decomposition(self, df):
        """Return one row per store: store_id, trend, seasonal, residual (numbers).

        trend    : net change of the trend component over the observed months
        seasonal : latest seasonal component value
        residual : latest residual component value
        """
        cols = ["store_id", "trend", "seasonal", "residual"]
        if df is None or df.empty:
            return pd.DataFrame(columns=cols)

        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")

        records = []
        for store_id, grp in data.groupby("store_id"):
            monthly = (
                grp.dropna(subset=["amount"])
                .set_index("trans_date")["amount"]
                .sort_index()
                .resample("MS")
                .mean()
            )
            if monthly.empty:
                records.append({"store_id": store_id, "trend": 0.0, "seasonal": 0.0, "residual": 0.0})
                continue
            full_range = pd.date_range(monthly.index.min(), monthly.index.max(), freq="MS")
            monthly = monthly.reindex(full_range).interpolate(limit_direction="both")
            monthly = monthly.fillna(0.0)

            trend, seasonal, residual = self._simple_stl(monthly.to_numpy(), full_range)
            records.append(
                {
                    "store_id": store_id,
                    "trend": float(trend.iloc[-1] - trend.iloc[0]),
                    "seasonal": float(seasonal.iloc[-1]),
                    "residual": float(residual.iloc[-1]),
                }
            )
        return pd.DataFrame(records, columns=cols)

    # --------------------------------------------------------------- value tags
    def generate_value_tags(self, rfm_df, decomp_df):
        """Return one row per store: store_id, value_tag."""
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=["store_id", "value_tag"])

        base = rfm_df[["store_id", "monetary"]].copy()
        if decomp_df is not None and not decomp_df.empty:
            base = base.merge(decomp_df[["store_id", "trend"]], on="store_id", how="left")
        else:
            base["trend"] = 0.0
        trend = base["trend"].fillna(0.0).to_numpy(dtype=float)
        monetary = base["monetary"].to_numpy(dtype=float)

        with np.errstate(divide="ignore", invalid="ignore"):
            rel = np.where(monetary > 0, trend / np.where(monetary > 0, monetary, 1.0), 0.0)

        tags = np.select(
            [rel > TREND_THRESHOLD, rel < -TREND_THRESHOLD],
            ["Growth High Value", "Potential High Value"],
            default="Stable High Value",
        )
        return pd.DataFrame({"store_id": base["store_id"].to_numpy(), "value_tag": tags})

    # ---------------------------------------------------------- RFM segmentation
    def rfm_segmentation(self, rfm_df):
        """Add R_score, F_score, M_score (1-3) and segment columns."""
        df = rfm_df.copy()
        t = self.rfm_thresholds

        rec = df["recency"].astype(float).to_numpy()
        freq = df["frequency"].astype(float).to_numpy()
        mon = df["monetary"].astype(float).to_numpy()

        r = np.where(rec <= t["recency"]["high"], 3,
                     np.where(rec <= t["recency"]["medium"], 2, 1))
        f = np.where(freq >= t["frequency"]["high"], 3,
                     np.where(freq >= t["frequency"]["medium"], 2, 1))
        m = np.where(mon >= t["monetary"]["high"], 3,
                     np.where(mon >= t["monetary"]["medium"], 2, 1))

        df["R_score"] = r.astype(int)
        df["F_score"] = f.astype(int)
        df["M_score"] = m.astype(int)
        df["segment"] = [
            SEGMENT_MAP[(int(a) == 3, int(b) == 3, int(c) == 3)]
            for a, b, c in zip(r, f, m)
        ]
        return df

    # ------------------------------------------------------------- full pipeline
    def process_all(self):
        """Run the whole pipeline; returns one row per transaction."""
        df = self.data_integration()
        base_columns = list(df.columns)
        extra_columns = ["recency", "frequency", "monetary", "segment", "value_tag", "detail_link"]

        if df.empty:
            return pd.DataFrame(columns=base_columns + extra_columns)

        series_df = df[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(series_df)
        rfm = self.rfm_segmentation(rfm)
        decomp = self.time_series_decomposition(series_df)
        tags = self.generate_value_tags(rfm, decomp)

        result = df.merge(
            rfm[["store_id", "recency", "frequency", "monetary", "segment"]],
            on="store_id",
            how="left",
        ).merge(tags, on="store_id", how="left")

        result["trans_date"] = pd.to_datetime(result["trans_date"])
        date_str = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = [
            f"{DETAIL_LINK_PREFIX}/{store}/{date}"
            for store, date in zip(result["store_id"], date_str)
        ]
        return result.reset_index(drop=True)
