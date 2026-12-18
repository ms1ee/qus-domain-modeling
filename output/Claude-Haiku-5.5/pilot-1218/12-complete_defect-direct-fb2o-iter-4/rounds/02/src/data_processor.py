"""Data integration, cleansing, feature engineering and RFM segmentation."""

from datetime import datetime
from urllib.parse import quote

import numpy as np
import pandas as pd


DEFAULT_RFM_THRESHOLDS = {
    # recency in days: score 3 if <= first value, 2 if <= second value, else 1
    "recency": (30, 90),
    # frequency in transactions per month: score 3 if >= first, 2 if >= second, else 1
    "frequency": (0.3, 0.1),
    # monetary in average monthly amount: score 3 if >= first, 2 if >= second, else 1
    "monetary": (2000.0, 800.0),
}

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

PROCESSED_EXTRA_COLUMNS = ["recency", "frequency", "monetary", "segment", "value_tag", "detail_link"]


def _norm_key(series):
    """Normalize join keys / labels: string cast with surrounding whitespace removed."""
    return series.astype(str).str.strip()


class DataProcessor:
    """Runs the whole analytics pipeline on the loaded simulated tables."""

    def __init__(self, rfm_thresholds=None, stl_period=12, trend_band=0.05):
        self.thresholds = {k: tuple(v) for k, v in DEFAULT_RFM_THRESHOLDS.items()}
        if rfm_thresholds:
            for key, value in rfm_thresholds.items():
                self.thresholds[key] = tuple(value)
        self.stl_period = int(stl_period)
        self.trend_band = float(trend_band)
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None

    # ------------------------------------------------------------------
    # Loading and integration
    # ------------------------------------------------------------------
    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()

    def _check_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise ValueError("No data loaded. Call load_data() first.")

    def data_integration(self):
        """Join store, sales and warehouse tables and keep only High Value stores."""
        self._check_loaded()

        stores = self.store_df.copy()
        brand = stores["brand_name"]
        empty_brand = brand.isna() | (brand.astype(str).str.strip() == "")
        stores.loc[empty_brand, "brand_name"] = "Unknown Brand"
        stores["opening_date"] = pd.to_datetime(stores["opening_date"], errors="coerce")

        # Conditional filter: only stores with a_value_type = 'High Value'
        value_type = _norm_key(stores["a_value_type"]).str.lower()
        stores = stores[value_type == "high value"].copy()

        sales = self.sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")

        warehouse = self.warehouse_df.drop_duplicates(subset=["biz_id"]).copy()

        # Link sales with store dimension on store_key (type-normalized helper key)
        stores["_join_store_key"] = _norm_key(stores["store_key"])
        sales["_join_store_key"] = _norm_key(sales["store_key"])
        joined = sales.merge(stores, on="_join_store_key", how="inner",
                             suffixes=("", "_store"))
        joined = joined.drop(columns=["_join_store_key"])
        if "store_key_store" in joined.columns:
            joined = joined.drop(columns=["store_key_store"])

        # Link sales with warehouse information on biz_id; keep every linked sales row
        joined["_join_biz_id"] = _norm_key(joined["biz_id"])
        warehouse["_join_biz_id"] = _norm_key(warehouse["biz_id"])
        joined = joined.merge(warehouse, on="_join_biz_id", how="left",
                              suffixes=("", "_wh"))
        joined = joined.drop(columns=["_join_biz_id"])
        if "biz_id_wh" in joined.columns:
            joined = joined.drop(columns=["biz_id_wh"])

        return joined.reset_index(drop=True)

    # ------------------------------------------------------------------
    # Cleansing
    # ------------------------------------------------------------------
    def _cleanse(self, df):
        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        if "opening_date" in data.columns:
            data["opening_date"] = pd.to_datetime(data["opening_date"], errors="coerce")

        # Missing values: amount NULL and missing transaction date
        data = data.dropna(subset=["amount", "trans_date"])

        # Outliers: non-positive amounts and transactions before opening date
        data = data[data["amount"] > 0]
        if "opening_date" in data.columns:
            data = data[~(data["trans_date"] < data["opening_date"])]

        # Deduplication on composite key, keeping the latest transaction record
        data = data.sort_values("trans_date", ascending=False, kind="mergesort")
        data = data.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")

        data = data.sort_values(["store_id", "trans_date"], kind="mergesort")
        return data.reset_index(drop=True)

    @staticmethod
    def _prepare_sales(df):
        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        return data.dropna(subset=["store_id", "trans_date", "amount"])

    # ------------------------------------------------------------------
    # RFM metrics
    # ------------------------------------------------------------------
    def calculate_rfm_metrics(self, df):
        columns = ["store_id", "recency", "frequency", "monetary"]
        data = self._prepare_sales(df)
        if data.empty:
            return pd.DataFrame(columns=columns)

        now = pd.Timestamp(datetime.now())
        grouped = data.groupby("store_id").agg(
            first_date=("trans_date", "min"),
            last_date=("trans_date", "max"),
            txn_count=("amount", "size"),
            total_amount=("amount", "sum"),
        ).reset_index()

        months = ((grouped["last_date"] - grouped["first_date"]).dt.days / 30.0).clip(lower=1.0)
        recency = (now - grouped["last_date"]).dt.days.astype(float)

        out = pd.DataFrame({
            "store_id": grouped["store_id"].values,
            "recency": recency.values,
            "frequency": (grouped["txn_count"] / months).values,
            "monetary": (grouped["total_amount"] / months).values,
        })
        return out.reset_index(drop=True)

    # ------------------------------------------------------------------
    # STL-style decomposition
    # ------------------------------------------------------------------
    @staticmethod
    def _stl(y, period, n_iter=2):
        """Simplified STL: iterative moving-average trend and cycle-subseries seasonal."""
        y = np.asarray(y, dtype=float)
        n = len(y)
        if period < 2 or n < 2 * period:
            trend = np.full(n, y.mean())
            seasonal = np.zeros(n)
            residual = y - trend - seasonal
            return trend, seasonal, residual

        seasonal = np.zeros(n)
        trend = np.full(n, y.mean())
        for _ in range(n_iter):
            deseason = pd.Series(y - seasonal)
            trend = deseason.rolling(window=period, center=True, min_periods=1).mean().to_numpy()
            detrend = y - trend
            cycle = np.array([np.mean(detrend[i::period]) for i in range(period)])
            cycle = cycle - cycle.mean()
            seasonal = np.tile(cycle, n // period + 1)[:n]
        residual = y - trend - seasonal
        return trend, seasonal, residual

    def time_series_decomposition(self, df):
        columns = ["store_id", "trend", "seasonal", "residual"]
        data = self._prepare_sales(df)
        if data.empty:
            return pd.DataFrame(columns=columns)

        data["month"] = data["trans_date"].dt.to_period("M").dt.to_timestamp()
        rows = []
        for store_id, group in data.groupby("store_id"):
            monthly = group.groupby("month")["amount"].sum().sort_index()
            full_index = pd.date_range(monthly.index.min(), monthly.index.max(), freq="MS")
            y = monthly.reindex(full_index, fill_value=0.0).to_numpy(dtype=float)
            trend, seasonal, residual = self._stl(y, self.stl_period)
            rows.append({
                "store_id": store_id,
                "trend": float(trend[-1]),
                "seasonal": float(seasonal[-1]),
                "residual": float(residual[-1]),
            })
        return pd.DataFrame(rows, columns=columns)

    # ------------------------------------------------------------------
    # Value tags
    # ------------------------------------------------------------------
    def generate_value_tags(self, rfm_df, decomp_df):
        columns = ["store_id", "value_tag"]
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=columns)

        merged = rfm_df[["store_id", "monetary"]].merge(
            decomp_df[["store_id", "trend"]], on="store_id", how="left")
        monetary = merged["monetary"].astype(float)
        trend = merged["trend"].astype(float)
        positive = monetary.where(monetary > 0)
        ratio = (trend / positive).replace([np.inf, -np.inf], np.nan).fillna(1.0)

        upper = 1.0 + self.trend_band
        lower = 1.0 - self.trend_band
        tags = np.where(
            ratio >= upper, "Growth High Value",
            np.where(ratio >= lower, "Stable High Value", "Potential High Value"))

        return pd.DataFrame({"store_id": merged["store_id"].values,
                             "value_tag": tags}).reset_index(drop=True)

    # ------------------------------------------------------------------
    # RFM segmentation
    # ------------------------------------------------------------------
    @staticmethod
    def _tier(values, hi, mid, lower_better=False):
        v = pd.to_numeric(pd.Series(values), errors="coerce").to_numpy(dtype=float)
        if lower_better:
            conditions = [v <= hi, v <= mid]
        else:
            conditions = [v >= hi, v >= mid]
        return np.select(conditions, [3, 2], default=1).astype(int)

    def rfm_segmentation(self, rfm_df):
        out = rfm_df.copy().reset_index(drop=True)
        t = self.thresholds

        r_hi, r_mid = t["recency"]
        f_hi, f_mid = t["frequency"]
        m_hi, m_mid = t["monetary"]

        out["R_score"] = self._tier(out["recency"], r_hi, r_mid, lower_better=True)
        out["F_score"] = self._tier(out["frequency"], f_hi, f_mid)
        out["M_score"] = self._tier(out["monetary"], m_hi, m_mid)

        segments = [
            SEGMENT_MAP[(int(r) == 3, int(f) == 3, int(m) == 3)]
            for r, f, m in zip(out["R_score"], out["F_score"], out["M_score"])
        ]
        out["segment"] = segments
        return out

    def segment_statistics(self, df):
        """Store count and transaction amount proportions per segment."""
        columns = ["segment", "store_count", "store_ratio", "amount_sum", "amount_ratio"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        store_counts = df.groupby("segment")["store_id"].nunique()
        amount_sums = df.groupby("segment")["amount"].sum()
        total_stores = store_counts.sum()
        total_amount = amount_sums.sum()

        stat = pd.DataFrame({
            "segment": store_counts.index,
            "store_count": store_counts.values,
            "store_ratio": (store_counts / total_stores).round(4).values,
            "amount_sum": amount_sums.round(2).values,
            "amount_ratio": ((amount_sums / total_amount) if total_amount else amount_sums * 0)
            .round(4).values,
        })
        return stat.sort_values("store_count", ascending=False).reset_index(drop=True)

    # ------------------------------------------------------------------
    # Whole pipeline
    # ------------------------------------------------------------------
    @staticmethod
    def _build_link(row_store_key, store_id, biz_id, trans_date):
        """Copyable detail link with every identifying parameter filled in."""
        date_text = pd.Timestamp(trans_date).strftime("%Y-%m-%d")
        return ("https://retail-analytics.local/high-value-stores/sales-detail"
                f"?store_key={quote(str(row_store_key), safe='')}"
                f"&store_id={quote(str(store_id), safe='')}"
                f"&biz_id={quote(str(biz_id), safe='')}"
                f"&trans_date={date_text}")

    def process_all(self):
        self._check_loaded()
        joined = self.data_integration()
        base_columns = list(joined.columns)
        result_columns = base_columns + PROCESSED_EXTRA_COLUMNS

        if joined.empty:
            return pd.DataFrame(columns=result_columns)

        clean = self._cleanse(joined)
        if clean.empty:
            return pd.DataFrame(columns=result_columns)

        rfm = self.calculate_rfm_metrics(clean)
        decomp = self.time_series_decomposition(clean)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)[["store_id", "recency", "frequency",
                                          "monetary", "segment"]]

        result = clean.merge(seg, on="store_id", how="left")
        result = result.merge(tags, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        result["detail_link"] = [
            self._build_link(k, s, b, d)
            for k, s, b, d in zip(result["store_key"], result["store_id"],
                                  result["biz_id"], result["trans_date"])
        ]
        return result[result_columns].reset_index(drop=True)
