"""Data cleansing, feature engineering, RFM segmentation and pipeline orchestration."""

import copy
from datetime import datetime

import numpy as np
import pandas as pd

HIGH_VALUE_TYPE = "High Value"
UNKNOWN_BRAND = "Unknown Brand"
TREND_GROWTH_RATE = 0.05  # relative monthly trend slope threshold for growth/decline

# Configurable industry thresholds.
# recency: days since last transaction (lower is better)
# frequency: average monthly transactions (higher is better)
# monetary: average monthly transaction amount (higher is better)
DEFAULT_THRESHOLDS = {
    "recency": {"high": 90, "mid": 365},
    "frequency": {"high": 0.5, "mid": 0.2},
    "monetary": {"high": 300.0, "mid": 100.0},
}

# Key: (R is high, F is high, M is high) where "high" means score 3.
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

RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
DECOMP_COLUMNS = ["store_id", "trend", "seasonal", "residual"]
TAG_COLUMNS = ["store_id", "value_tag"]
SEGMENT_COLUMNS = ["store_id", "recency", "frequency", "monetary", "R_score", "F_score", "M_score", "segment"]
PROCESS_EXTRA_COLUMNS = ["recency", "frequency", "monetary", "segment", "value_tag", "detail_link"]


def _score_lower_better(values, high, mid):
    values = np.asarray(values, dtype=float)
    return np.where(values <= high, 3, np.where(values <= mid, 2, 1)).astype(int)


def _score_higher_better(values, high, mid):
    values = np.asarray(values, dtype=float)
    return np.where(values >= high, 3, np.where(values >= mid, 2, 1)).astype(int)


class DataProcessor:
    """Processes simulated store, sales and warehouse tables into analytics results."""

    def __init__(self, thresholds=None):
        self.thresholds = copy.deepcopy(DEFAULT_THRESHOLDS)
        if thresholds:
            for dim, values in thresholds.items():
                if dim in self.thresholds:
                    self.thresholds[dim].update(values)
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None
        self._integrated = None

    # ------------------------------------------------------------------ loading
    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()
        self._integrated = None

    def _require_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise RuntimeError("No data loaded. Call load_data() first.")

    # ------------------------------------------------- integration and cleansing
    def data_integration(self):
        """Join, cleanse, filter and deduplicate the loaded tables."""
        self._require_loaded()

        # Store dimension: fill missing brand names, keep only high-value stores.
        store = self.store_df.copy()
        brand = store["brand_name"].astype(object)
        brand_missing = brand.isna() | (brand.astype(str).str.strip() == "")
        store["brand_name"] = brand.where(~brand_missing, UNKNOWN_BRAND)
        store = store[store["a_value_type"] == HIGH_VALUE_TYPE].copy()
        store["opening_date"] = pd.to_datetime(store["opening_date"], errors="coerce")
        store = store.drop_duplicates(subset=["store_key"])

        # Sales detail: parse types, drop NULL amounts, remove non-positive amounts.
        sales = self.sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales.dropna(subset=["trans_date", "amount", "store_key", "biz_id"])
        sales = sales[sales["amount"] > 0]

        # Join store dimension via store_key.
        merged = sales.merge(store, on="store_key", how="inner")
        # Remove transactions earlier than the store opening date.
        merged = merged[merged["trans_date"] >= merged["opening_date"]]

        # Join warehouse information via biz_id.
        warehouse = self.warehouse_df.drop_duplicates(subset=["biz_id"])
        merged = merged.merge(warehouse, on="biz_id", how="left")

        # Deduplicate on biz_id + trans_date + store_id, keeping the latest record
        # (first row after sorting trans_date in descending order).
        merged = merged.sort_values("trans_date", ascending=False, kind="mergesort")
        merged = merged.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")
        merged = merged.sort_values(["trans_date", "store_id"], kind="mergesort").reset_index(drop=True)

        self._integrated = merged
        return merged.copy()

    # ----------------------------------------------------------------- RFM
    def calculate_rfm_metrics(self, df):
        if df is None or df.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["trans_date", "amount"])

        now = datetime.now()
        rows = []
        for store_id, group in data.groupby("store_id"):
            first = group["trans_date"].min()
            last = group["trans_date"].max()
            recency = max((now - last).days, 0)
            months = max((last - first).days / 30.0, 1.0)
            frequency = len(group) / months
            monetary = group["amount"].sum() / months
            rows.append((store_id, float(recency), float(frequency), float(monetary)))
        return pd.DataFrame(rows, columns=RFM_COLUMNS)

    # ------------------------------------------------- time-series decomposition
    @staticmethod
    def _decompose_store(group):
        """STL-style decomposition of the monthly average amount.

        Returns (trend_slope, seasonal, residual):
          trend_slope -> slope of the trend component per month,
          seasonal    -> latest seasonal component value,
          residual    -> latest residual component value.
        """
        series = group.set_index("trans_date")["amount"].sort_index()
        monthly = series.resample("MS").mean()
        if monthly.dropna().empty:
            return 0.0, 0.0, 0.0
        monthly = monthly.interpolate(method="linear", limit_direction="both")
        y = monthly.to_numpy(dtype=float)
        n = len(y)
        x = np.arange(n, dtype=float)
        period = 12

        if n < 2 * period:
            if n > 1:
                slope, intercept = np.polyfit(x, y, 1)
            else:
                slope, intercept = 0.0, y[0]
            trend = slope * x + intercept
            seasonal = np.zeros(n)
        else:
            # Trend: centered moving average over one seasonal period.
            trend = pd.Series(y).rolling(period, center=True, min_periods=1).mean().to_numpy()
            detrended = y - trend
            months = monthly.index.month.to_numpy()
            seasonal_by_month = {m: detrended[months == m].mean() for m in np.unique(months)}
            raw = np.array([seasonal_by_month[m] for m in months], dtype=float)
            seasonal = raw - raw.mean()

        residual = y - trend - seasonal
        trend_slope = np.polyfit(x, trend, 1)[0] if n > 1 else 0.0
        return float(trend_slope), float(seasonal[-1]), float(residual[-1])

    def time_series_decomposition(self, df):
        if df is None or df.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["trans_date", "amount"])

        rows = []
        for store_id, group in data.groupby("store_id"):
            trend, seasonal, residual = self._decompose_store(group)
            rows.append((store_id, trend, seasonal, residual))
        return pd.DataFrame(rows, columns=DECOMP_COLUMNS)

    # ----------------------------------------------------------- value tags
    def generate_value_tags(self, rfm_df, decomp_df):
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=TAG_COLUMNS)

        merged = rfm_df[["store_id", "frequency", "monetary"]].copy()
        if decomp_df is not None and not decomp_df.empty:
            trend_map = decomp_df.drop_duplicates(subset=["store_id"]).set_index("store_id")["trend"]
        else:
            trend_map = pd.Series(dtype=float)
        merged["trend"] = merged["store_id"].map(trend_map).fillna(0.0).astype(float)

        level = merged["monetary"].replace(0, np.nan).fillna(1.0)
        relative_trend = merged["trend"] / level
        median_monetary = merged["monetary"].median()
        median_frequency = merged["frequency"].median()

        growth = relative_trend > TREND_GROWTH_RATE
        stable = (relative_trend >= -TREND_GROWTH_RATE) & (
            (merged["monetary"] >= median_monetary) | (merged["frequency"] >= median_frequency)
        )
        tags = np.where(growth, "Growth High Value",
                        np.where(stable, "Stable High Value", "Potential High Value"))
        return pd.DataFrame({"store_id": merged["store_id"].values, "value_tag": tags})

    # ------------------------------------------------------------ segmentation
    def rfm_segmentation(self, rfm_df):
        out = rfm_df.copy() if rfm_df is not None else pd.DataFrame(columns=RFM_COLUMNS)
        for col in ["recency", "frequency", "monetary"]:
            if col not in out.columns:
                out[col] = pd.Series(dtype=float)

        t = self.thresholds
        out["R_score"] = _score_lower_better(out["recency"].to_numpy(dtype=float),
                                             t["recency"]["high"], t["recency"]["mid"])
        out["F_score"] = _score_higher_better(out["frequency"].to_numpy(dtype=float),
                                              t["frequency"]["high"], t["frequency"]["mid"])
        out["M_score"] = _score_higher_better(out["monetary"].to_numpy(dtype=float),
                                              t["monetary"]["high"], t["monetary"]["mid"])

        r_high = (out["R_score"] == 3).to_numpy()
        f_high = (out["F_score"] == 3).to_numpy()
        m_high = (out["M_score"] == 3).to_numpy()
        out["segment"] = [
            SEGMENT_NAMES[(bool(r), bool(f), bool(m))]
            for r, f, m in zip(r_high, f_high, m_high)
        ]
        return out

    # ---------------------------------------------------------------- pipeline
    def process_all(self):
        integrated = self.data_integration()
        if integrated.empty:
            return pd.DataFrame(columns=list(integrated.columns) + PROCESS_EXTRA_COLUMNS)

        metric_input = integrated[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(metric_input)
        decomp = self.time_series_decomposition(metric_input)
        tags = self.generate_value_tags(rfm, decomp)
        segmented = self.rfm_segmentation(rfm)

        store_info = segmented[["store_id", "recency", "frequency", "monetary", "segment"]].merge(
            tags, on="store_id", how="left"
        )
        result = integrated.merge(store_info, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        result["detail_link"] = (
            "sim://store-detail/" + result["store_id"].astype(str)
            + "?trans_date=" + result["trans_date"].dt.strftime("%Y-%m-%d")
        )
        return result.reset_index(drop=True)
