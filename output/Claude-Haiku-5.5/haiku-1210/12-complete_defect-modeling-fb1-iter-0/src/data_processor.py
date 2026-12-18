"""Data integration, cleansing, feature engineering and RFM segmentation."""

from datetime import datetime

import numpy as np
import pandas as pd


class DataProcessor:
    """Processes the high-value store tables end to end."""

    DEFAULT_BRAND = "Unknown Brand"
    HIGH_VALUE_TYPE = "High Value"

    # Relative deviation of the latest STL trend level from the store's
    # average monthly amount, used for value tags.
    TREND_THRESHOLD = 0.02

    # Industry-style configurable RFM thresholds.
    # recency: smaller is better -> (score 3 if <= first, score 2 if <= second, else 1)
    # frequency / monetary: larger is better -> (score 3 if >= first, score 2 if >= second, else 1)
    RFM_THRESHOLDS = {
        "recency": (60, 180),
        "frequency": (1.0, 0.5),
        "monetary": (3000.0, 1500.0),
    }

    # Key: (R is high, F is high, M is high), where "high" means score 3.
    # Ordering follows the Interface segment list.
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

    PROCESSED_COLUMNS = [
        "biz_id",
        "trans_date",
        "store_id",
        "store_key",
        "brand_name",
        "org_path",
        "private_domain_type",
        "a_value_type",
        "opening_date",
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
        self._store_df = None
        self._sales_df = None
        self._warehouse_df = None
        self._integrated = None

    # ------------------------------------------------------------------ #
    # Loading and integration
    # ------------------------------------------------------------------ #
    def load_data(self, store_df, sales_df, warehouse_df):
        """Load the three source tables."""
        self._store_df = store_df.copy()
        self._sales_df = sales_df.copy()
        self._warehouse_df = warehouse_df.copy()
        self._integrated = None

    def _require_loaded(self):
        if self._store_df is None or self._sales_df is None or self._warehouse_df is None:
            raise ValueError("No data loaded. Call load_data() first.")

    def data_integration(self):
        """Join, filter and cleanse the loaded tables.

        Returns a DataFrame with all joined columns for high-value stores only.
        """
        self._require_loaded()
        if self._integrated is not None:
            return self._integrated.copy()

        # Store dimension: fill missing brand names, keep high-value stores only
        store = self._store_df.copy()
        brand = store["brand_name"].fillna("").astype(str).str.strip()
        brand = brand.mask(brand == "", self.DEFAULT_BRAND)
        store["brand_name"] = brand
        store["opening_date"] = pd.to_datetime(store["opening_date"], errors="coerce")
        is_high = store["a_value_type"].astype(str).str.strip() == self.HIGH_VALUE_TYPE
        store = store[is_high]

        # Sales detail: parse types, drop NULL amounts
        sales = self._sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales.dropna(subset=["amount"])

        # Join store dimension and sales detail via store_key
        df = sales.merge(store, on="store_key", how="inner")

        # Join with warehouse information via biz_id (inner join)
        warehouse = self._warehouse_df.drop_duplicates(subset=["biz_id"], keep="first")
        df = df.merge(warehouse, on="biz_id", how="inner")

        # Outlier filtering: invalid dates, non-positive amounts, pre-opening transactions
        df = df.dropna(subset=["trans_date", "opening_date"])
        df = df[(df["amount"] > 0) & (df["trans_date"] >= df["opening_date"])]

        # Deduplication on composite key, keeping the latest transaction record
        df = df.sort_values("trans_date", ascending=False, kind="mergesort")
        df = df.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")

        df = df.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort")
        df = df.reset_index(drop=True)

        self._integrated = df
        return df.copy()

    # ------------------------------------------------------------------ #
    # RFM metrics
    # ------------------------------------------------------------------ #
    def calculate_rfm_metrics(self, df):
        """Compute per-store recency, frequency and monetary metrics.

        df columns: store_id, trans_date, amount.
        Returns one row per store: store_id, recency, frequency, monetary.
        Recency is counted up to datetime.now().
        """
        cols = ["store_id", "recency", "frequency", "monetary"]
        if df is None or df.empty:
            return pd.DataFrame(columns=cols)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["trans_date", "amount"])

        now = pd.Timestamp(datetime.now())
        rows = []
        for store_id, group in data.groupby("store_id"):
            first = group["trans_date"].min()
            last = group["trans_date"].max()
            recency = max(int((now - last).days), 0)
            months = max((last - first).days / 30.0, 1.0)
            frequency = len(group) / months
            monetary = float(group["amount"].sum()) / months
            rows.append(
                {
                    "store_id": store_id,
                    "recency": int(recency),
                    "frequency": float(frequency),
                    "monetary": float(monetary),
                }
            )
        return pd.DataFrame(rows, columns=cols)

    # ------------------------------------------------------------------ #
    # Time series decomposition (STL-style, implemented with numpy/pandas)
    # ------------------------------------------------------------------ #
    def time_series_decomposition(self, df):
        """Decompose each store's average monthly transaction amount.

        df columns: store_id, trans_date, amount.
        Returns one row per store: store_id, trend, seasonal, residual, where
          trend    = latest value of the trend component,
          seasonal = latest value of the seasonal component,
          residual = latest value of the residual component.
        """
        cols = ["store_id", "trend", "seasonal", "residual"]
        if df is None or df.empty:
            return pd.DataFrame(columns=cols)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["trans_date", "amount"])

        rows = []
        for store_id, group in data.groupby("store_id"):
            monthly = (
                group.set_index("trans_date")["amount"]
                .sort_index()
                .resample("MS")
                .mean()
            )
            monthly = monthly.interpolate(limit_direction="both")
            trend, seasonal, residual = self._stl_decompose(monthly)
            rows.append(
                {
                    "store_id": store_id,
                    "trend": float(trend),
                    "seasonal": float(seasonal),
                    "residual": float(residual),
                }
            )
        return pd.DataFrame(rows, columns=cols)

    @staticmethod
    def _stl_decompose(series):
        """Simplified STL decomposition.

        Trend: centered moving average. Seasonal: mean detrended value per
        calendar month (only when at least two years of monthly data exist).
        Residual: remainder. Returns the latest (trend, seasonal, residual).
        """
        values = series.to_numpy(dtype=float)
        n = len(values)
        if n == 0 or np.all(np.isnan(values)):
            return 0.0, 0.0, 0.0
        if n == 1:
            return float(values[0]), 0.0, 0.0

        window = 12 if n >= 24 else max(2, min(3, n))
        trend = (
            pd.Series(values)
            .rolling(window=window, center=True, min_periods=1)
            .mean()
            .to_numpy()
        )

        if n >= 24:
            detrended = values - trend
            months = series.index.month.to_numpy()
            month_means = {m: float(np.mean(detrended[months == m])) for m in np.unique(months)}
            seasonal = np.array([month_means[m] for m in months], dtype=float)
            seasonal = seasonal - seasonal.mean()
        else:
            seasonal = np.zeros(n)

        residual = values - trend - seasonal

        return float(trend[-1]), float(seasonal[-1]), float(residual[-1])

    # ------------------------------------------------------------------ #
    # Value tags
    # ------------------------------------------------------------------ #
    def generate_value_tags(self, rfm_df, decomp_df):
        """Create value_tag per store from RFM metrics and STL trend.

        The latest trend level is compared with the store's average monthly
        amount (RFM monetary):
          deviation = (trend - monetary) / monetary
          Growth High Value:    deviation >  TREND_THRESHOLD
          Potential High Value: deviation < -TREND_THRESHOLD
          Stable High Value:    otherwise
        """
        cols = ["store_id", "value_tag"]
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=cols)

        base = rfm_df[["store_id", "monetary"]].drop_duplicates(subset=["store_id"])
        if decomp_df is not None and not decomp_df.empty:
            trend_df = decomp_df[["store_id", "trend"]].drop_duplicates(subset=["store_id"])
            merged = base.merge(trend_df, on="store_id", how="left")
        else:
            merged = base.assign(trend=np.nan)

        monetary = merged["monetary"].to_numpy(dtype=float)
        trend = merged["trend"].fillna(0.0).to_numpy(dtype=float)
        safe_monetary = np.where(monetary > 0, monetary, np.nan)
        deviation = np.nan_to_num((trend - safe_monetary) / safe_monetary, nan=0.0)

        thr = self.TREND_THRESHOLD
        tags = np.select(
            [deviation > thr, deviation < -thr],
            ["Growth High Value", "Potential High Value"],
            default="Stable High Value",
        )
        return pd.DataFrame(
            {"store_id": merged["store_id"].to_numpy(), "value_tag": tags}, columns=cols
        )

    # ------------------------------------------------------------------ #
    # RFM segmentation
    # ------------------------------------------------------------------ #
    def rfm_segmentation(self, rfm_df):
        """Score R/F/M into tiers 1-3 (3 = best) and assign one of 8 segments."""
        out = rfm_df.copy()
        if out.empty:
            for col in ["R_score", "F_score", "M_score", "segment"]:
                out[col] = pd.Series(dtype=object)
            return out

        r_hi, r_mid = self.RFM_THRESHOLDS["recency"]
        f_hi, f_mid = self.RFM_THRESHOLDS["frequency"]
        m_hi, m_mid = self.RFM_THRESHOLDS["monetary"]

        recency = out["recency"].to_numpy(dtype=float)
        frequency = out["frequency"].to_numpy(dtype=float)
        monetary = out["monetary"].to_numpy(dtype=float)

        out["R_score"] = np.where(recency <= r_hi, 3, np.where(recency <= r_mid, 2, 1)).astype(int)
        out["F_score"] = np.where(frequency >= f_hi, 3, np.where(frequency >= f_mid, 2, 1)).astype(int)
        out["M_score"] = np.where(monetary >= m_hi, 3, np.where(monetary >= m_mid, 2, 1)).astype(int)

        segments = []
        for r, f, m in zip(out["R_score"], out["F_score"], out["M_score"]):
            key = (int(r) == 3, int(f) == 3, int(m) == 3)
            segments.append(self.SEGMENT_MAP[key])
        out["segment"] = segments
        return out

    # ------------------------------------------------------------------ #
    # Whole pipeline
    # ------------------------------------------------------------------ #
    def process_all(self):
        """Run the full pipeline; returns one row per transaction."""
        df = self.data_integration()
        if df.empty:
            return pd.DataFrame(columns=self.PROCESSED_COLUMNS)

        metric_input = df[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(metric_input)
        decomp = self.time_series_decomposition(metric_input)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        result = df.merge(
            rfm[["store_id", "recency", "frequency", "monetary"]], on="store_id", how="left"
        )
        result = result.merge(seg[["store_id", "segment"]], on="store_id", how="left")
        result = result.merge(tags[["store_id", "value_tag"]], on="store_id", how="left")

        result["trans_date"] = pd.to_datetime(result["trans_date"])
        date_str = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = [
            f"https://ops.example.com/high-value/detail?store_id={sid}&biz_id={biz}&trans_date={d}"
            for sid, biz, d in zip(result["store_id"], result["biz_id"], date_str)
        ]

        result = result.reset_index(drop=True)
        return result[self.PROCESSED_COLUMNS].copy()
