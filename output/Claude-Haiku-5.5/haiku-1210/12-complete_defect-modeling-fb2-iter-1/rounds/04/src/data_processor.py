"""Data integration, cleansing, RFM metrics, STL-style decomposition and segmentation."""

from datetime import datetime
from urllib.parse import urlencode

import numpy as np
import pandas as pd

HIGH_VALUE_TYPE = "High Value"
DEFAULT_BRAND_NAME = "Unknown Brand"

# Key: (R is high, F is high, M is high) -> segment name.
SEGMENT_BY_HIGH_PATTERN = {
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
SEGMENT_COLUMNS = ["R_score", "F_score", "M_score", "segment"]


def _align_key_types(left, right):
    """Return (left, right) key series with a common dtype for safe merging."""
    if pd.api.types.is_numeric_dtype(left) and pd.api.types.is_numeric_dtype(right):
        return left.astype("int64"), right.astype("int64")
    return left.astype(str).str.strip(), right.astype(str).str.strip()


class DataProcessor:
    """Runs the cleansing, feature engineering and segmentation pipeline."""

    # Configurable industry thresholds (score 3 = best tier).
    RECENCY_THRESHOLDS = (30, 90)          # days since last transaction: <=30 -> 3, <=90 -> 2
    FREQUENCY_THRESHOLDS = (2.0, 1.0)      # avg monthly transactions: >=2 -> 3, >=1 -> 2
    MONETARY_THRESHOLDS = (3000.0, 1000.0)  # avg monthly amount: >=3000 -> 3, >=1000 -> 2
    STL_PERIOD = 12
    STL_ITERATIONS = 2
    GROWTH_RATIO = 1.05
    STABLE_RATIO = 0.95
    DETAIL_URL_BASE = "https://detail.simulated.local/store/detail"

    def __init__(self):
        self._store_df = None
        self._sales_df = None
        self._warehouse_df = None

    # ------------------------------------------------------------------ loading
    def load_data(self, store_df, sales_df, warehouse_df):
        """Store copies of the three source tables."""
        self._store_df = store_df.copy()
        self._sales_df = sales_df.copy()
        self._warehouse_df = warehouse_df.copy()

    def _check_loaded(self):
        if self._store_df is None or self._sales_df is None or self._warehouse_df is None:
            raise RuntimeError("No data loaded. Call load_data() first.")

    # ------------------------------------------------------- integration/cleanse
    def data_integration(self):
        """Join, cleanse, filter and deduplicate the loaded tables."""
        self._check_loaded()

        # Store dimension: default brand name and high-value filter.
        store = self._store_df.copy()
        brand = store["brand_name"]
        blank = brand.isna() | brand.astype(str).str.strip().eq("")
        store["brand_name"] = brand.where(~blank, DEFAULT_BRAND_NAME)
        store = store[store["a_value_type"].astype(str).str.strip() == HIGH_VALUE_TYPE].copy()
        store["opening_date"] = pd.to_datetime(store["opening_date"], errors="coerce")
        store = store.drop_duplicates(subset=["store_key"], keep="first").reset_index(drop=True)

        # Sales detail: remove NULL amounts, invalid dates and non-positive amounts.
        sales = self._sales_df.copy()
        sales = sales[sales["amount"].notna()].copy()
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales[sales["amount"].notna()].copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales = sales[sales["trans_date"].notna()].copy()
        sales = sales[sales["amount"] > 0].copy()

        # Link sales to high-value stores via store_key.
        sales_key, store_key = _align_key_types(sales["store_key"], store["store_key"])
        sales = sales.assign(_join_key=sales_key.values)
        store = store.assign(_join_key=store_key.values)
        merged = sales.merge(
            store.drop(columns=["store_key"]), on="_join_key", how="inner"
        ).drop(columns=["_join_key"])
        merged["store_key"] = store_key.reindex(range(len(store_key))).values[
            pd.Index(store_key.values).get_indexer(merged.index.map(lambda _: None)) if False else 0
        ] if False else merged["store_key"] if "store_key" in merged.columns else None

        # Outlier: transactions before the store opening date.
        merged = merged[merged["trans_date"] >= merged["opening_date"]].copy()

        # Link sales to warehouse information via biz_id (keep all sales rows).
        biz_sales, biz_wh = _align_key_types(merged["biz_id"], self._warehouse_df["biz_id"])
        warehouse = self._warehouse_df[["biz_id", "git_repo"]].copy()
        warehouse["_biz_key"] = biz_wh.values
        warehouse = warehouse.drop_duplicates("_biz_key")
        merged = merged.assign(_biz_key=biz_sales.values)
        merged = merged.merge(
            warehouse[["_biz_key", "git_repo"]], on="_biz_key", how="left"
        ).drop(columns=["_biz_key"])

        # Deduplicate on biz_id + trans_date + store_id, keeping the latest record.
        merged = merged.sort_values("trans_date", ascending=False, kind="mergesort")
        merged = merged.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")
        merged = merged.sort_values(["biz_id", "trans_date"], kind="mergesort").reset_index(drop=True)
        return merged

    # ------------------------------------------------------------- RFM metrics
    def calculate_rfm_metrics(self, df):
        """Per-store recency (days), frequency and monetary (monthly averages)."""
        if df is None or df.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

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
        months = ((agg["last_date"] - agg["first_date"]).dt.days / 30.0).clip(lower=1.0)
        recency = (now - agg["last_date"]).dt.days.astype(int)

        return pd.DataFrame(
            {
                "store_id": agg["store_id"].values,
                "recency": recency.values,
                "frequency": (agg["tx_count"] / months).astype(float).values,
                "monetary": (agg["total_amount"] / months).astype(float).values,
            },
            columns=RFM_COLUMNS,
        )

    # ------------------------------------------------- STL-style decomposition
    @staticmethod
    def _moving_average(values, window):
        return (
            pd.Series(values, dtype=float)
            .rolling(window=window, center=True, min_periods=1)
            .mean()
            .to_numpy()
        )

    @staticmethod
    def _seasonal_component(values, period):
        n = values.size
        pos = np.arange(n) % period
        means = np.zeros(period)
        for k in range(period):
            mask = pos == k
            means[k] = values[mask].mean() if mask.any() else 0.0
        means = means - means.mean()
        return means[pos]

    @classmethod
    def _stl_like_decompose(cls, values, period, iterations=None):
        """Lightweight STL-style decomposition (loess-like smoothing + seasonal means)."""
        iterations = cls.STL_ITERATIONS if iterations is None else iterations
        y = np.asarray(values, dtype=float)
        n = y.size
        if n == 0:
            empty = np.zeros(0)
            return empty, empty.copy(), empty.copy()

        window = max(1, min(period, n))
        if window > 1 and window % 2 == 0:
            window -= 1
        seasonal = np.zeros(n)
        trend = cls._moving_average(y, window)
        if n >= 2 * period:
            for _ in range(iterations):
                seasonal = cls._seasonal_component(y - trend, period)
                trend = cls._moving_average(y - seasonal, window)
        residual = y - trend - seasonal
        return trend, seasonal, residual

    def time_series_decomposition(self, df):
        """Per-store decomposition of the monthly transaction amount (last-period components)."""
        if df is None or df.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")

        rows = []
        for store_id, group in data.groupby("store_id"):
            monthly = group.set_index("trans_date")["amount"].sort_index().resample("MS").sum()
            trend, seasonal, residual = self._stl_like_decompose(
                monthly.to_numpy(dtype=float), self.STL_PERIOD
            )
            rows.append(
                {
                    "store_id": store_id,
                    "trend": float(trend[-1]),
                    "seasonal": float(seasonal[-1]),
                    "residual": float(residual[-1]),
                }
            )
        return pd.DataFrame(rows, columns=DECOMP_COLUMNS)

    # ------------------------------------------------------------ value tags
    def generate_value_tags(self, rfm_df, decomp_df):
        """Label each store by comparing its STL trend with its average monthly amount."""
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=TAG_COLUMNS)

        merged = rfm_df[["store_id", "monetary"]].merge(
            decomp_df[["store_id", "trend"]], on="store_id", how="left"
        )
        monetary = merged["monetary"].astype(float).replace(0.0, np.nan)
        ratio = (merged["trend"].astype(float) / monetary).to_numpy()

        tags = np.where(
            ratio >= self.GROWTH_RATIO,
            "Growth High Value",
            np.where(ratio >= self.STABLE_RATIO, "Stable High Value", "Potential High Value"),
        )
        return pd.DataFrame({"store_id": merged["store_id"].values, "value_tag": tags}, columns=TAG_COLUMNS)

    # ----------------------------------------------------------- segmentation
    @staticmethod
    def _tier_score(values, thresholds, lower_is_better):
        hi, mid = thresholds
        v = np.asarray(values, dtype=float)
        if lower_is_better:
            conditions = [v <= hi, v <= mid]
        else:
            conditions = [v >= hi, v >= mid]
        return np.select(conditions, [3, 2], default=1).astype(int)

    def rfm_segmentation(self, rfm_df):
        """Add R/F/M scores (1-3, 3 best) and the 8-way segment label."""
        out = rfm_df.copy()
        if out.empty:
            for col in SEGMENT_COLUMNS[:3]:
                out[col] = pd.Series(dtype=int)
            out["segment"] = pd.Series(dtype=object)
            return out

        out["R_score"] = self._tier_score(out["recency"], self.RECENCY_THRESHOLDS, lower_is_better=True)
        out["F_score"] = self._tier_score(out["frequency"], self.FREQUENCY_THRESHOLDS, lower_is_better=False)
        out["M_score"] = self._tier_score(out["monetary"], self.MONETARY_THRESHOLDS, lower_is_better=False)

        segments = []
        for r, f, m in zip(out["R_score"], out["F_score"], out["M_score"]):
            key = (r == 3, f == 3, m == 3)
            segments.append(SEGMENT_BY_HIGH_PATTERN[key])
        out["segment"] = segments
        return out

    # ----------------------------------------------------------- detail links
    def build_detail_link(self, store_key, store_id, biz_id, trans_date):
        """Detail link with every key as a named, URL-encoded query parameter."""
        date_str = pd.Timestamp(trans_date).strftime("%Y-%m-%d")
        params = {
            "store_key": str(store_key),
            "store_id": str(store_id),
            "biz_id": str(biz_id),
            "trans_date": date_str,
        }
        return f"{self.DETAIL_URL_BASE}?{urlencode(params)}"

    # ---------------------------------------------------------------- pipeline
    def process_all(self):
        """Run the whole pipeline; returns one row per transaction."""
        integrated = self.data_integration()
        result_columns = list(integrated.columns) + [
            "recency", "frequency", "monetary", "segment", "value_tag", "detail_link",
        ]
        if integrated.empty:
            return pd.DataFrame(columns=result_columns)

        base = integrated[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(base)
        decomp = self.time_series_decomposition(base)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        result = integrated.merge(
            seg[["store_id", "recency", "frequency", "monetary", "segment"]],
            on="store_id",
            how="left",
        )
        result = result.merge(tags, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        result["detail_link"] = [
            self.build_detail_link(store_key, store_id, biz_id, date)
            for store_key, store_id, biz_id, date in zip(
                result["store_key"], result["store_id"], result["biz_id"], result["trans_date"]
            )
        ]
        return result.reset_index(drop=True)
