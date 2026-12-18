"""Data integration, cleansing, RFM analysis, STL-style decomposition and value tagging."""

from datetime import datetime
from urllib.parse import urlencode

import numpy as np
import pandas as pd

HIGH_VALUE_TYPE = "High Value"
DEFAULT_BRAND = "Unknown Brand"
DEFAULT_WAREHOUSE = "Unknown Warehouse"
DETAIL_LINK_BASE = "https://retail-analytics.local/store-detail"

# Key: "<R high><F high><M high>" where 1 means score == 3
SEGMENT_MAP = {
    "111": "High-Value Customer",
    "011": "Important Retention Customer",
    "101": "Important Development Customer",
    "001": "Important Recovery Customer",
    "110": "General Value Customer",
    "010": "General Retained Customer",
    "100": "General New Customer",
    "000": "General Development Customer",
}

SEGMENT_NAMES = list(SEGMENT_MAP.values())

PROCESSED_EXTRA_COLUMNS = [
    "recency",
    "frequency",
    "monetary",
    "segment",
    "value_tag",
    "detail_link",
]


class DataProcessor:
    """Runs the full analytics pipeline on loaded store, sales and warehouse tables."""

    # Configurable industry thresholds
    RFM_THRESHOLDS = {
        "recency": {"high": 30, "medium": 90},            # days since last transaction (lower is better)
        "frequency": {"high": 6, "medium": 3},            # average monthly transactions
        "monetary": {"high": 2000.0, "medium": 800.0},    # average monthly transaction amount
    }
    VALUE_TAG_GROWTH_RATIO = 1.05
    VALUE_TAG_STABLE_RATIO = 0.95
    STL_PERIOD = 12
    MIN_MONTHS_FOR_SEASONAL = 24

    def __init__(self):
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None

    # ----------------------------------------------------------- loading
    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()

        if "opening_date" in self.store_df.columns:
            self.store_df["opening_date"] = pd.to_datetime(self.store_df["opening_date"], errors="coerce")
        if "trans_date" in self.sales_df.columns:
            self.sales_df["trans_date"] = pd.to_datetime(self.sales_df["trans_date"], errors="coerce")
        if "amount" in self.sales_df.columns:
            self.sales_df["amount"] = pd.to_numeric(self.sales_df["amount"], errors="coerce")

    def _check_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise RuntimeError("No data loaded. Call load_data() first.")

    # ------------------------------------------------------- integration
    @staticmethod
    def _join_keys(sales_keys, store_keys):
        """Return comparable join keys for both sides, keeping original key values untouched."""
        s_num = pd.to_numeric(sales_keys, errors="coerce")
        t_num = pd.to_numeric(store_keys, errors="coerce")
        numeric_ok = (
            s_num.notna().sum() == sales_keys.notna().sum()
            and t_num.notna().sum() == store_keys.notna().sum()
        )
        if numeric_ok:
            return s_num, t_num
        return sales_keys.astype(str).str.strip(), store_keys.astype(str).str.strip()

    def data_integration(self):
        """Join sales to store dimension on store_key, then to warehouse on biz_id."""
        self._check_loaded()
        stores = self.store_df.copy()

        sales = self.sales_df.copy()
        sales_key, store_key = self._join_keys(sales["store_key"], stores["store_key"])

        sales = sales.drop(columns=["store_key"]).assign(_join_key=sales_key.to_numpy())
        stores = stores.assign(_join_key=store_key.to_numpy())
        stores = stores[stores["_join_key"].notna()]
        sales = sales[sales["_join_key"].notna()]

        joined = sales.merge(stores, on="_join_key", how="inner").drop(columns=["_join_key"])
        joined = joined.merge(self.warehouse_df, on="biz_id", how="inner")
        return joined.reset_index(drop=True)

    def _filter_high_value(self, joined):
        """Conditional filtering: retain only stores with a_value_type='High Value'."""
        if joined.empty:
            return joined
        is_high = joined["a_value_type"].astype(str).str.strip().str.lower() == HIGH_VALUE_TYPE.lower()
        return joined[is_high].reset_index(drop=True)

    # ---------------------------------------------------------- cleansing
    def _cleanse(self, joined):
        df = joined.copy()

        # Missing value handling
        df["brand_name"] = df["brand_name"].fillna(DEFAULT_BRAND).replace("", DEFAULT_BRAND)
        df["git_repo"] = df["git_repo"].fillna(DEFAULT_WAREHOUSE)
        df["amount"] = pd.to_numeric(df["amount"], errors="coerce")
        df = df[df["amount"].notna()]

        # Outlier filtering
        df = df[df["amount"] > 0]
        df = df[df["trans_date"].notna()]
        before_open = df["opening_date"].notna() & (df["trans_date"] < df["opening_date"])
        df = df[~before_open]

        # Deduplication: composite key, keep latest (first after descending sort)
        df = df.sort_values("trans_date", ascending=False, kind="mergesort")
        df = df.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")
        return df.reset_index(drop=True)

    # ------------------------------------------------------------- RFM
    def calculate_rfm_metrics(self, df):
        columns = ["store_id", "recency", "frequency", "monetary"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["trans_date", "amount"])
        if data.empty:
            return pd.DataFrame(columns=columns)

        grouped = data.groupby("store_id")
        stats = pd.DataFrame(
            {
                "last_date": grouped["trans_date"].max(),
                "first_date": grouped["trans_date"].min(),
                "tx_count": grouped["amount"].size(),
                "total_amount": grouped["amount"].sum(),
            }
        )

        now = pd.Timestamp(datetime.now())
        span_months = (stats["last_date"] - stats["first_date"]).dt.days / 30.0
        months = span_months.clip(lower=1.0)
        recency = (now - stats["last_date"]).dt.days.clip(lower=0)

        result = pd.DataFrame(
            {
                "store_id": stats.index.to_numpy(),
                "recency": recency.to_numpy(),
                "frequency": (stats["tx_count"] / months).to_numpy(),
                "monetary": (stats["total_amount"] / months).to_numpy(),
            },
            columns=columns,
        )
        return result.reset_index(drop=True)

    # ------------------------------------------------- STL decomposition
    @staticmethod
    def _local_linear_smooth(x, y, span):
        """LOESS-style local linear smoother with tricube weights."""
        n = len(y)
        k = int(min(max(span, 2), n))
        out = np.empty(n, dtype=float)
        ones = np.ones(n)
        for i in range(n):
            dist = np.abs(x - x[i])
            h = np.partition(dist, k - 1)[k - 1] + 1e-9
            u = np.clip(dist / h, 0.0, 1.0)
            w = (1.0 - u ** 3) ** 3
            sw = np.sqrt(w)
            if sw.sum() <= 0:
                out[i] = y[i]
                continue
            design = np.column_stack([ones, x - x[i]])
            beta, *_ = np.linalg.lstsq(design * sw[:, None], y * sw, rcond=None)
            out[i] = beta[0]
        return out

    def _decompose(self, y):
        """Simplified STL: LOESS trend + periodic seasonal averaging + residual."""
        n = len(y)
        if n < 3:
            trend = y.astype(float).copy()
            seasonal = np.zeros(n)
            residual = y - trend - seasonal
            return trend, seasonal, residual

        x = np.arange(n, dtype=float)
        period = self.STL_PERIOD if n >= self.MIN_MONTHS_FOR_SEASONAL else 0
        span = 13 if period else 5
        seasonal = np.zeros(n)

        trend = self._local_linear_smooth(x, y, span)
        for _ in range(2):
            if period:
                idx = np.arange(n) % period
                detrended = y - trend
                means = np.zeros(period)
                for p in range(period):
                    sel = detrended[idx == p]
                    means[p] = sel.mean() if sel.size else 0.0
                means -= means.mean()
                seasonal = means[idx]
            trend = self._local_linear_smooth(x, y - seasonal, span)

        residual = y - trend - seasonal
        return trend, seasonal, residual

    def time_series_decomposition(self, df):
        columns = ["store_id", "trend", "seasonal", "residual"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["trans_date", "amount"])
        if data.empty:
            return pd.DataFrame(columns=columns)

        data["month"] = data["trans_date"].dt.to_period("M")
        monthly = data.groupby(["store_id", "month"])["amount"].sum()

        rows = []
        for store_id, series in monthly.groupby(level=0):
            s = series.droplevel(0)
            full_index = pd.period_range(s.index.min(), s.index.max(), freq="M")
            y = s.reindex(full_index, fill_value=0.0).to_numpy(dtype=float)
            trend, seasonal, residual = self._decompose(y)
            rows.append(
                {
                    "store_id": store_id,
                    "trend": float(trend[-1]),
                    "seasonal": float(seasonal[-1]),
                    "residual": float(residual[-1]),
                }
            )
        return pd.DataFrame(rows, columns=columns)

    # ------------------------------------------------------ value tags
    def generate_value_tags(self, rfm_df, decomp_df):
        columns = ["store_id", "value_tag"]
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=columns)

        base = rfm_df[["store_id", "monetary"]].copy()
        if decomp_df is not None and not decomp_df.empty:
            trend_df = decomp_df[["store_id", "trend"]]
        else:
            trend_df = pd.DataFrame(columns=["store_id", "trend"])

        merged = base.merge(trend_df, on="store_id", how="left")
        monetary = merged["monetary"].astype(float).to_numpy()
        trend = merged["trend"].astype(float).fillna(merged["monetary"]).to_numpy()

        positive = monetary > 0
        denom = np.where(positive, monetary, 1.0)
        ratio = np.where(positive, trend / denom, 1.0)

        tags = np.select(
            [
                ratio >= self.VALUE_TAG_GROWTH_RATIO,
                ratio >= self.VALUE_TAG_STABLE_RATIO,
            ],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return pd.DataFrame({"store_id": merged["store_id"].to_numpy(), "value_tag": tags}, columns=columns)

    # ---------------------------------------------------- segmentation
    def rfm_segmentation(self, rfm_df):
        columns = list(rfm_df.columns) if rfm_df is not None else []
        extra = ["R_score", "F_score", "M_score", "segment"]
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=columns + [c for c in extra if c not in columns])

        df = rfm_df.copy()
        t = self.RFM_THRESHOLDS
        r = df["recency"].astype(float)
        f = df["frequency"].astype(float)
        m = df["monetary"].astype(float)

        df["R_score"] = np.where(r <= t["recency"]["high"], 3,
                                 np.where(r <= t["recency"]["medium"], 2, 1))
        df["F_score"] = np.where(f >= t["frequency"]["high"], 3,
                                 np.where(f >= t["frequency"]["medium"], 2, 1))
        df["M_score"] = np.where(m >= t["monetary"]["high"], 3,
                                 np.where(m >= t["monetary"]["medium"], 2, 1))

        key = (
            (df["R_score"] == 3).astype(int).astype(str)
            + (df["F_score"] == 3).astype(int).astype(str)
            + (df["M_score"] == 3).astype(int).astype(str)
        )
        df["segment"] = key.map(SEGMENT_MAP)
        return df.reset_index(drop=True)

    # ---------------------------------------------------------- pipeline
    @staticmethod
    def _build_detail_link(row_store_id, row_store_key, row_biz_id, row_date):
        query = urlencode(
            {
                "store_id": str(row_store_id),
                "store_key": str(row_store_key),
                "biz_id": str(row_biz_id),
                "trans_date": row_date,
            }
        )
        return f"{DETAIL_LINK_BASE}?{query}"

    def process_all(self):
        joined = self.data_integration()
        base_columns = list(joined.columns)
        output_columns = base_columns + PROCESSED_EXTRA_COLUMNS

        high = self._filter_high_value(joined)
        cleaned = self._cleanse(high)
        if cleaned.empty:
            return pd.DataFrame(columns=output_columns)

        rfm_input = cleaned[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(rfm_input)
        decomp = self.time_series_decomposition(rfm_input)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)[["store_id", "recency", "frequency", "monetary", "segment"]]

        result = cleaned.merge(seg, on="store_id", how="left")
        result = result.merge(tags, on="store_id", how="left")

        result["trans_date"] = pd.to_datetime(result["trans_date"])
        date_text = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = [
            self._build_detail_link(sid, skey, biz, dt)
            for sid, skey, biz, dt in zip(
                result["store_id"], result["store_key"], result["biz_id"], date_text
            )
        ]

        result = result.sort_values(["biz_id", "trans_date"], kind="mergesort")
        result = result[output_columns].reset_index(drop=True)
        return result
