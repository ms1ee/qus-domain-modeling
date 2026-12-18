"""Data cleansing, feature engineering, RFM segmentation and pipeline logic."""

from datetime import datetime

import numpy as np
import pandas as pd


class DataProcessor:
    """Runs the full analytics pipeline on loaded store, sales and warehouse tables."""

    TARGET_VALUE_TYPE = "High Value"
    DEFAULT_BRAND = "Unknown Brand"
    STL_PERIOD = 12
    TREND_TOLERANCE = 0.02          # relative monthly trend threshold
    STABLE_RECENCY_DAYS = 180

    DEFAULT_RECENCY_THRESHOLDS = {"high": 90, "medium": 180}      # days, lower is better
    DEFAULT_FREQUENCY_THRESHOLDS = {"high": 4.0, "medium": 2.0}   # transactions / month
    DEFAULT_MONETARY_THRESHOLDS = {"high": 2000.0, "medium": 800.0}  # avg monthly amount

    # key: (R is high, F is high, M is high)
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

    STORE_COLUMNS = [
        "store_key",
        "store_id",
        "brand_name",
        "org_path",
        "private_domain_type",
        "a_value_type",
        "opening_date",
    ]
    SALES_COLUMNS = ["trans_date", "store_key", "amount", "biz_id"]
    WAREHOUSE_COLUMNS = ["biz_id", "git_repo"]
    RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
    DECOMP_COLUMNS = ["store_id", "trend", "seasonal", "residual"]

    def __init__(
        self,
        recency_thresholds=None,
        frequency_thresholds=None,
        monetary_thresholds=None,
    ):
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None
        self.recency_thresholds = dict(
            recency_thresholds or self.DEFAULT_RECENCY_THRESHOLDS
        )
        self.frequency_thresholds = dict(
            frequency_thresholds or self.DEFAULT_FREQUENCY_THRESHOLDS
        )
        self.monetary_thresholds = dict(
            monetary_thresholds or self.DEFAULT_MONETARY_THRESHOLDS
        )

    # ------------------------------------------------------------------ loading
    def load_data(self, store_df, sales_df, warehouse_df):
        """Store copies of the three source tables after validating their columns."""
        if store_df is None or sales_df is None:
            raise ValueError("store_df and sales_df are required")
        self._check_columns(store_df, self.STORE_COLUMNS, "store")
        self._check_columns(sales_df, self.SALES_COLUMNS, "sales")
        if warehouse_df is None:
            warehouse_df = pd.DataFrame(columns=self.WAREHOUSE_COLUMNS)
        self._check_columns(warehouse_df, self.WAREHOUSE_COLUMNS, "warehouse")
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()

    @staticmethod
    def _check_columns(df, required, name):
        missing = [c for c in required if c not in df.columns]
        if missing:
            raise ValueError(f"{name} table is missing columns: {missing}")

    def _ensure_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise RuntimeError("No data loaded. Call load_data() first.")

    # ------------------------------------------------------------- integration
    def data_integration(self):
        """Join, cleanse, filter and deduplicate the loaded tables."""
        self._ensure_loaded()

        # Store dimension: fill missing brand names, keep only high-value stores.
        stores = self.store_df.copy()
        stores["brand_name"] = (
            stores["brand_name"].fillna("").astype(str).str.strip()
        )
        stores.loc[stores["brand_name"] == "", "brand_name"] = self.DEFAULT_BRAND
        stores = stores[stores["a_value_type"] == self.TARGET_VALUE_TYPE].copy()
        stores["opening_date"] = pd.to_datetime(stores["opening_date"], errors="coerce")

        # Sales detail: remove NULL amounts and non-positive amounts.
        sales = self.sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales.dropna(subset=["amount", "trans_date"])
        sales = sales[sales["amount"] > 0]

        # Join sales with high-value stores via store_key.
        merged = sales.merge(stores, on="store_key", how="inner")

        # Remove transactions earlier than the store opening date.
        merged = merged[merged["trans_date"] >= merged["opening_date"]]

        # Deduplicate on (biz_id, trans_date, store_id), keeping the latest record.
        merged = merged.sort_values("trans_date", ascending=False, kind="mergesort")
        merged = merged.drop_duplicates(
            subset=["biz_id", "trans_date", "store_id"], keep="first"
        )

        # Link sales with warehouse information via biz_id.
        warehouse = self.warehouse_df[self.WAREHOUSE_COLUMNS].drop_duplicates("biz_id")
        merged = merged.merge(warehouse, on="biz_id", how="left")

        merged = merged.sort_values(["store_id", "trans_date"], kind="mergesort")
        return merged.reset_index(drop=True)

    # ----------------------------------------------------------------- RFM
    @staticmethod
    def _prepare_series_input(df):
        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["store_id", "trans_date", "amount"])
        return data

    def calculate_rfm_metrics(self, df):
        """Per-store recency (days), frequency and monetary metrics."""
        if df is None or df.empty:
            return pd.DataFrame(columns=self.RFM_COLUMNS)

        data = self._prepare_series_input(df)
        if data.empty:
            return pd.DataFrame(columns=self.RFM_COLUMNS)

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

        days = (agg["last_date"] - agg["first_date"]).dt.days.astype(float)
        months = np.maximum(days / 30.0, 1.0)

        result = pd.DataFrame(
            {
                "store_id": agg["store_id"].values,
                "recency": (now - agg["last_date"]).dt.days.astype(int).values,
                "frequency": (agg["tx_count"].astype(float) / months).values,
                "monetary": (agg["total_amount"].astype(float) / months).values,
            }
        )
        return result[self.RFM_COLUMNS]

    # ------------------------------------------------------------ decomposition
    def time_series_decomposition(self, df):
        """STL-style decomposition of each store's monthly transaction amount.

        Returns one row per store with:
          trend    - slope of the trend component (amount change per month)
          seasonal - seasonal amplitude (max - min of the seasonal component)
          residual - standard deviation of the residual component
        """
        if df is None or df.empty:
            return pd.DataFrame(columns=self.DECOMP_COLUMNS)

        data = self._prepare_series_input(df)
        rows = []
        for store_id, group in data.groupby("store_id"):
            monthly = (
                group.set_index("trans_date")["amount"].resample("MS").sum()
            )
            y = monthly.to_numpy(dtype=float)
            trend, seasonal, residual = self._stl_summary(y)
            rows.append(
                {
                    "store_id": store_id,
                    "trend": trend,
                    "seasonal": seasonal,
                    "residual": residual,
                }
            )
        if not rows:
            return pd.DataFrame(columns=self.DECOMP_COLUMNS)
        return pd.DataFrame(rows, columns=self.DECOMP_COLUMNS)

    def _stl_summary(self, y):
        n = len(y)
        if n < 3:
            return 0.0, 0.0, 0.0

        period = self.STL_PERIOD if n >= 2 * self.STL_PERIOD else 0
        trend_window = period if period >= 2 else min(3, n)
        trend_component, seasonal_component, residual_component = self._stl_components(
            y, period, trend_window
        )

        if n >= 2:
            slope = float(np.polyfit(np.arange(n, dtype=float), trend_component, 1)[0])
        else:
            slope = 0.0
        seasonal_amp = float(np.max(seasonal_component) - np.min(seasonal_component))
        residual_std = float(np.std(residual_component))
        return slope, seasonal_amp, residual_std

    @staticmethod
    def _stl_components(y, period, window, n_iter=3):
        """Simplified STL: iterated seasonal means and centered moving-average trend."""
        n = len(y)
        window = max(1, min(window, n))
        trend = pd.Series(y).rolling(window, center=True, min_periods=1).mean().to_numpy()
        seasonal = np.zeros(n)
        for _ in range(n_iter):
            if period >= 2:
                detrended = y - trend
                phase = np.arange(n) % period
                cycle_mean = np.array(
                    [detrended[phase == p].mean() for p in range(period)]
                )
                cycle_mean = cycle_mean - cycle_mean.mean()
                seasonal = cycle_mean[phase]
            deseasonal = y - seasonal
            trend = (
                pd.Series(deseasonal)
                .rolling(window, center=True, min_periods=1)
                .mean()
                .to_numpy()
            )
        residual = y - trend - seasonal
        return trend, seasonal, residual

    # ------------------------------------------------------------- value tags
    def generate_value_tags(self, rfm_df, decomp_df):
        """Combine RFM metrics and STL trend into a value_tag per store."""
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=["store_id", "value_tag"])

        base = rfm_df[["store_id", "recency", "monetary"]].copy()
        if decomp_df is not None and not decomp_df.empty:
            base = base.merge(decomp_df[["store_id", "trend"]], on="store_id", how="left")
        else:
            base["trend"] = 0.0
        base["trend"] = base["trend"].fillna(0.0).astype(float)

        relative_trend = base["trend"] / np.maximum(base["monetary"].astype(float), 1.0)
        growth = relative_trend > self.TREND_TOLERANCE
        stable = (relative_trend.abs() <= self.TREND_TOLERANCE) & (
            base["recency"] <= self.STABLE_RECENCY_DAYS
        )
        base["value_tag"] = np.select(
            [growth, stable],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return base[["store_id", "value_tag"]].reset_index(drop=True)

    # ------------------------------------------------------------ segmentation
    @staticmethod
    def _score(values, thresholds, lower_is_better):
        values = np.asarray(values, dtype=float)
        if lower_is_better:
            conditions = [values <= thresholds["high"], values <= thresholds["medium"]]
        else:
            conditions = [values >= thresholds["high"], values >= thresholds["medium"]]
        return np.select(conditions, [3, 2], default=1).astype(int)

    def rfm_segmentation(self, rfm_df):
        """Add R/F/M scores (1-3, 3 = best) and the 8-way customer segment."""
        out = rfm_df.copy()
        if out.empty:
            out["R_score"] = pd.Series(dtype=int)
            out["F_score"] = pd.Series(dtype=int)
            out["M_score"] = pd.Series(dtype=int)
            out["segment"] = pd.Series(dtype=object)
            return out

        out["R_score"] = self._score(out["recency"], self.recency_thresholds, True)
        out["F_score"] = self._score(out["frequency"], self.frequency_thresholds, False)
        out["M_score"] = self._score(out["monetary"], self.monetary_thresholds, False)
        out["segment"] = [
            self.SEGMENT_MAP[(bool(r == 3), bool(f == 3), bool(m == 3))]
            for r, f, m in zip(out["R_score"], out["F_score"], out["M_score"])
        ]
        return out

    # ---------------------------------------------------------------- pipeline
    @staticmethod
    def _build_detail_link(store_id, trans_date):
        date_str = pd.Timestamp(trans_date).strftime("%Y-%m-%d")
        return (
            "https://datahub.example.com/simulated/stores/"
            f"{store_id}/transactions/{date_str}"
        )

    def process_all(self):
        """Run the whole pipeline and return one row per transaction."""
        integrated = self.data_integration()
        result_columns = list(integrated.columns) + [
            "recency",
            "frequency",
            "monetary",
            "segment",
            "value_tag",
            "detail_link",
        ]
        if integrated.empty:
            return pd.DataFrame(columns=result_columns)

        rfm_input = integrated[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(rfm_input)
        decomp = self.time_series_decomposition(rfm_input)
        tags = self.generate_value_tags(rfm, decomp)
        segments = self.rfm_segmentation(rfm)[["store_id", "segment"]]

        store_info = rfm.merge(tags, on="store_id", how="left").merge(
            segments, on="store_id", how="left"
        )
        result = integrated.merge(store_info, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        result["detail_link"] = [
            self._build_detail_link(s, d)
            for s, d in zip(result["store_id"], result["trans_date"])
        ]
        return result[result_columns].reset_index(drop=True)
