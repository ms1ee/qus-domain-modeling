"""Data integration, cleansing, feature engineering and RFM segmentation."""
from datetime import datetime

import numpy as np
import pandas as pd

from data_generator import HIGH_VALUE_LABEL

# Configurable industry thresholds used for RFM tiering (score 3 = best tier).
RFM_THRESHOLDS = {
    "recency": {"high": 90, "medium": 365},          # days since last transaction, lower is better
    "frequency": {"high": 4.0, "medium": 2.0},       # average monthly transactions, higher is better
    "monetary": {"high": 5000.0, "medium": 1000.0},  # average monthly amount, higher is better
}

# Period (in months) used by the STL-style seasonal component.
STL_PERIOD = 12
# Trend-to-monetary ratio thresholds used for value tags.
VALUE_TAG_GROWTH_RATIO = 1.05
VALUE_TAG_STABLE_RATIO = 0.95

# Key: (recency is high, frequency is high, monetary is high)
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

RFM_OUTPUT_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
DECOMP_OUTPUT_COLUMNS = ["store_id", "trend", "seasonal", "residual"]
TAG_OUTPUT_COLUMNS = ["store_id", "value_tag"]
PROCESSED_COLUMNS = [
    "store_key",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "a_value_type",
    "opening_date",
    "trans_date",
    "biz_id",
    "amount",
    "git_repo",
    "recency",
    "frequency",
    "monetary",
    "segment",
    "value_tag",
    "detail_link",
]


def _normalize_key(series):
    """Normalize join key values so that int/str or whitespace differences do not break joins."""
    return series.astype(str).str.strip()


class DataProcessor:
    """Processes the loaded store, sales and warehouse tables."""

    def __init__(self):
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None
        self.processed_df = None

    # ------------------------------------------------------------------ #
    # Loading and integration
    # ------------------------------------------------------------------ #
    def load_data(self, store_df, sales_df, warehouse_df):
        store = store_df.copy()
        sales = sales_df.copy()
        warehouse = warehouse_df.copy()
        if "opening_date" in store.columns:
            store["opening_date"] = pd.to_datetime(store["opening_date"], errors="coerce")
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        self.store_df = store
        self.sales_df = sales
        self.warehouse_df = warehouse

    def data_integration(self):
        """Join store, sales and warehouse tables and keep high-value stores with a relevant private domain type."""
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise ValueError("No data loaded. Call load_data() first.")

        stores = self.store_df.copy()
        sales = self.sales_df.copy()
        warehouse = self.warehouse_df.copy()

        # Conditional filter; each condition is applied only when its column is available.
        mask = pd.Series(True, index=stores.index)
        if "a_value_type" in stores.columns:
            value_type = stores["a_value_type"].fillna("").astype(str).str.strip()
            mask &= value_type == HIGH_VALUE_LABEL
        if "private_domain_type" in stores.columns:
            private_type = stores["private_domain_type"].fillna("").astype(str).str.strip()
            mask &= private_type != ""
        stores = stores[mask]

        stores["_join_store_key"] = _normalize_key(stores["store_key"])
        sales["_join_store_key"] = _normalize_key(sales["store_key"])
        sales["_join_biz_id"] = _normalize_key(sales["biz_id"])
        warehouse["_join_biz_id"] = _normalize_key(warehouse["biz_id"])

        joined = stores.merge(sales, on="_join_store_key", how="inner", suffixes=("", "_sales"))
        joined = joined.merge(warehouse, on="_join_biz_id", how="inner", suffixes=("", "_wh"))

        # Restore the original biz_id / store_key values and drop helper keys.
        joined["biz_id"] = joined["biz_id"].fillna(joined["_join_biz_id"])
        joined = joined.drop(columns=["_join_store_key", "_join_biz_id"], errors="ignore")
        for col in ["biz_id_wh", "store_key_sales"]:
            if col in joined.columns:
                joined = joined.drop(columns=[col])
        return joined.reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # Cleansing
    # ------------------------------------------------------------------ #
    def _cleanse(self, df):
        if df.empty:
            return df.copy()
        out = df.copy()

        if "brand_name" in out.columns:
            brand = out["brand_name"].fillna("").astype(str).str.strip()
        else:
            brand = pd.Series("", index=out.index)
        brand = brand.mask(brand == "", "Unknown Brand")
        out["brand_name"] = brand

        out = out.dropna(subset=["amount"])
        out = out[out["amount"] > 0]
        if "opening_date" in out.columns:
            out = out[out["trans_date"] >= out["opening_date"]]

        out = out.sort_values("trans_date", ascending=False, kind="mergesort")
        out = out.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")
        return out.reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # Feature engineering
    # ------------------------------------------------------------------ #
    def calculate_rfm_metrics(self, df):
        if df is None or df.empty:
            return pd.DataFrame(columns=RFM_OUTPUT_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")

        grouped = data.groupby("store_id").agg(
            first_date=("trans_date", "min"),
            last_date=("trans_date", "max"),
            tx_count=("amount", "size"),
            total_amount=("amount", "sum"),
        ).reset_index()

        months = ((grouped["last_date"] - grouped["first_date"]).dt.days / 30.0).clip(lower=1.0)
        recency = (pd.Timestamp(datetime.now()) - grouped["last_date"]).dt.days
        frequency = grouped["tx_count"] / months
        monetary = grouped["total_amount"] / months

        return pd.DataFrame(
            {
                "store_id": grouped["store_id"].values,
                "recency": recency.astype(float).values,
                "frequency": frequency.astype(float).values,
                "monetary": monetary.astype(float).values,
            }
        )

    def _monthly_series(self, df):
        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["month"] = data["trans_date"].dt.to_period("M").dt.to_timestamp()
        return data.groupby(["store_id", "month"])["amount"].sum()

    def time_series_decomposition(self, df):
        if df is None or df.empty:
            return pd.DataFrame(columns=DECOMP_OUTPUT_COLUMNS)

        monthly = self._monthly_series(df)
        rows = []
        for store_id, series in monthly.groupby(level=0):
            s = series.droplevel(0)
            full_range = pd.date_range(s.index.min(), s.index.max(), freq="MS")
            s = s.reindex(full_range, fill_value=0.0)
            y = s.to_numpy(dtype=float)
            trend, seasonal, residual = self._stl_decompose(y)
            rows.append(
                {
                    "store_id": store_id,
                    "trend": float(trend[-1]),
                    "seasonal": float(seasonal[-1]),
                    "residual": float(residual[-1]),
                }
            )
        return pd.DataFrame(rows, columns=DECOMP_OUTPUT_COLUMNS)

    def _stl_decompose(self, y):
        """Simplified STL: alternating seasonal-cycle averaging and LOESS trend smoothing."""
        n = len(y)
        if n == 0:
            empty = np.zeros(0)
            return empty, empty, empty
        if n == 1:
            zeros = np.zeros(1)
            return y.copy(), zeros, zeros.copy()

        period = STL_PERIOD if n >= 2 * STL_PERIOD else 0
        span = min(n, 13 if period else max(3, (n // 2) | 1))

        trend = np.full(n, y.mean())
        seasonal = np.zeros(n)
        for _ in range(2):
            if period:
                detrended = y - trend
                cycle = np.array(
                    [detrended[j::period].mean() for j in range(period)], dtype=float
                )
                cycle = cycle - cycle.mean()
                seasonal = cycle[np.arange(n) % period]
            else:
                seasonal = np.zeros(n)
            deseasonalized = y - seasonal
            trend = self._loess(deseasonalized, span)

        residual = y - trend - seasonal
        return trend, seasonal, residual

    def _loess(self, y, span):
        """Tricube-weighted local linear smoothing."""
        n = len(y)
        k = min(int(span), n)
        if k < 2:
            return np.full(n, float(np.mean(y)))

        x = np.arange(n, dtype=float)
        out = np.zeros(n)
        for i in range(n):
            dist = np.abs(x - i)
            idx = np.argsort(dist, kind="mergesort")[:k]
            h = dist[idx].max()
            if h <= 0:
                h = 1.0
            w = np.clip((1.0 - (dist[idx] / h) ** 3) ** 3, 0.0, None)
            total = w.sum()
            xs = x[idx]
            ys = y[idx]
            if total <= 0:
                out[i] = ys.mean()
                continue
            xbar = (w * xs).sum() / total
            ybar = (w * ys).sum() / total
            sxx = (w * (xs - xbar) ** 2).sum()
            sxy = (w * (xs - xbar) * (ys - ybar)).sum()
            slope = sxy / sxx if sxx > 1e-12 else 0.0
            out[i] = ybar + slope * (i - xbar)
        return out

    def generate_value_tags(self, rfm_df, decomp_df):
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=TAG_OUTPUT_COLUMNS)

        merged = rfm_df[["store_id", "monetary"]].merge(
            decomp_df[["store_id", "trend"]], on="store_id", how="left"
        )
        monetary = merged["monetary"].astype(float)
        trend = merged["trend"].astype(float).fillna(monetary)
        safe_monetary = monetary.where(monetary > 0, np.nan)
        ratio = trend / safe_monetary

        tags = np.select(
            [ratio > VALUE_TAG_GROWTH_RATIO, ratio >= VALUE_TAG_STABLE_RATIO],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return pd.DataFrame({"store_id": merged["store_id"].values, "value_tag": tags})

    # ------------------------------------------------------------------ #
    # RFM segmentation
    # ------------------------------------------------------------------ #
    @staticmethod
    def _score(values, thresholds, higher_is_better):
        values = np.asarray(values, dtype=float)
        high = thresholds["high"]
        medium = thresholds["medium"]
        if higher_is_better:
            return np.where(values >= high, 3, np.where(values >= medium, 2, 1))
        return np.where(values <= high, 3, np.where(values <= medium, 2, 1))

    def rfm_segmentation(self, rfm_df):
        out = rfm_df.copy()
        if out.empty:
            for col in ["R_score", "F_score", "M_score"]:
                out[col] = pd.Series(dtype=int)
            out["segment"] = pd.Series(dtype=object)
            return out

        out["R_score"] = self._score(out["recency"], RFM_THRESHOLDS["recency"], False).astype(int)
        out["F_score"] = self._score(out["frequency"], RFM_THRESHOLDS["frequency"], True).astype(int)
        out["M_score"] = self._score(out["monetary"], RFM_THRESHOLDS["monetary"], True).astype(int)

        keys = zip(
            (out["R_score"] == 3).tolist(),
            (out["F_score"] == 3).tolist(),
            (out["M_score"] == 3).tolist(),
        )
        out["segment"] = [SEGMENT_MAP[k] for k in keys]
        return out

    # ------------------------------------------------------------------ #
    # Whole pipeline
    # ------------------------------------------------------------------ #
    @staticmethod
    def _build_detail_links(df):
        """Repository URI: warehouse as host, store as path, business group and date as parameters."""
        repo = df["git_repo"].fillna("unknown-warehouse").astype(str).str.strip()
        store = df["store_id"].fillna("unknown-store").astype(str).str.strip()
        biz = df["biz_id"].fillna("unknown-biz").astype(str).str.strip()
        date_str = pd.to_datetime(df["trans_date"]).dt.strftime("%Y-%m-%d")
        return (
            "git://" + repo
            + "/stores/" + store
            + "?biz_id=" + biz
            + "&trans_date=" + date_str
        )

    def process_all(self):
        integrated = self.data_integration()
        cleaned = self._cleanse(integrated)
        if cleaned.empty:
            self.processed_df = pd.DataFrame(columns=PROCESSED_COLUMNS)
            return self.processed_df.copy()

        metrics_input = cleaned[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(metrics_input)
        decomp = self.time_series_decomposition(metrics_input)
        seg = self.rfm_segmentation(rfm)
        tags = self.generate_value_tags(rfm, decomp)

        stats = seg[["store_id", "recency", "frequency", "monetary", "segment"]].merge(
            tags, on="store_id", how="left"
        )
        stats["value_tag"] = stats["value_tag"].fillna("Potential High Value")

        result = cleaned.merge(stats, on="store_id", how="inner")
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        result["detail_link"] = self._build_detail_links(result)
        result = result.sort_values(["biz_id", "trans_date"], kind="mergesort")
        result = result.reset_index(drop=True)
        result = result.reindex(columns=PROCESSED_COLUMNS)

        self.processed_df = result
        return result.copy()
