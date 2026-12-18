from datetime import datetime

import numpy as np
import pandas as pd


DEFAULT_BRAND = "Unknown Brand"
# PRD §2.1 names 'High', while the PRD introduction defines high-value stores
# as 'High Value'. Both labels are accepted as high-value (case-insensitive).
HIGH_VALUE_TYPES = ["high", "high value"]
VALID_DOMAIN_TYPES = ["headquarters direct", "regional focus"]
DEDUP_KEYS = ["biz_id", "trans_date", "store_id"]

# Configurable RFM tier cut-offs: (lower quantile, upper quantile).
RFM_QUANTILES = (0.33, 0.67)
# Maximum STL seasonal period (months).
STL_MAX_PERIOD = 12
# Recency (days) under which a store is considered active for value tags.
ACTIVE_RECENCY_DAYS = 90

# Key: (R is high, F is high, M is high)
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
SEGMENT_NAMES = list(SEGMENT_MAP.values())

RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
DECOMP_COLUMNS = ["store_id", "trend", "seasonal", "residual"]
TAG_COLUMNS = ["store_id", "value_tag"]
SEG_COLUMNS = RFM_COLUMNS + ["R_score", "F_score", "M_score", "segment"]
PROCESS_COLUMNS = [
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
    "recency",
    "frequency",
    "monetary",
    "segment",
    "value_tag",
    "detail_link",
]


def _normalize_key(series):
    """Normalize join key values so that equal keys match across tables
    regardless of numeric/string representation or surrounding whitespace."""
    def _norm(v):
        if v is None or (not isinstance(v, str) and pd.isna(v)):
            return None
        if isinstance(v, (float, np.floating)) and float(v).is_integer():
            return str(int(v))
        return str(v).strip()
    return series.map(_norm)


class DataProcessor:
    """Joining, filtering, cleansing, feature engineering, RFM segmentation and value tagging."""

    def __init__(self):
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None
        self.integrated_df = None

    # ------------------------------------------------------------------ loading
    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy() if store_df is not None else pd.DataFrame()
        self.sales_df = sales_df.copy() if sales_df is not None else pd.DataFrame()
        self.warehouse_df = warehouse_df.copy() if warehouse_df is not None else pd.DataFrame()
        self.integrated_df = None

    def _check_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise RuntimeError("No data loaded. Call load_data() first.")

    # ------------------------------------------------- extraction & integration
    def data_integration(self):
        """Join the store dimension table with the sales table on store_key,
        link the sales table with the warehouse table on biz_id, and retain
        only high-value stores (a_value_type High) whose private_domain_type
        is 'Headquarters Direct' or 'Regional Focus' (§2.1)."""
        self._check_loaded()

        stores = self.store_df.copy()
        if "brand_name" not in stores.columns:
            stores["brand_name"] = None
        stores["brand_name"] = (
            stores["brand_name"].replace("", np.nan).fillna(DEFAULT_BRAND)
        )
        stores["opening_date"] = pd.to_datetime(stores["opening_date"])

        value_type = stores["a_value_type"].astype(str).str.strip().str.lower()
        domain = stores["private_domain_type"].astype(str).str.strip().str.lower()
        stores = stores[value_type.isin(HIGH_VALUE_TYPES) & domain.isin(VALID_DOMAIN_TYPES)]
        stores = stores.copy()
        stores["_sk"] = _normalize_key(stores["store_key"])

        sales = self.sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"])
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales["_sk"] = _normalize_key(sales["store_key"])
        sales["_bk"] = _normalize_key(sales["biz_id"])

        warehouse = self.warehouse_df.copy()
        warehouse["_bk"] = _normalize_key(warehouse["biz_id"])
        warehouse = warehouse.dropna(subset=["_bk"]).drop_duplicates(subset=["_bk"])

        stores = stores.dropna(subset=["_sk"]).drop_duplicates(subset=["_sk"])

        merged = sales.merge(stores.drop(columns=["store_key"]), on="_sk", how="inner")
        merged = merged.merge(
            warehouse.drop(columns=["biz_id"]), on="_bk", how="inner"
        )
        merged = merged.drop(columns=["_sk", "_bk"])
        merged = merged.sort_values(["biz_id", "trans_date"], kind="mergesort")
        merged = merged.reset_index(drop=True)

        self.integrated_df = merged
        return merged.copy()

    # ------------------------------------------------------- cleansing (§2.2)
    def cleanse_data(self, df):
        if df is None or df.empty:
            return df.copy() if df is not None else pd.DataFrame()

        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data["opening_date"] = pd.to_datetime(data["opening_date"])

        # Missing values: remove NULL amounts.
        data = data[data["amount"].notna()]

        # Outlier filtering.
        data = data[(data["amount"] > 0) & (data["trans_date"] >= data["opening_date"])]

        # Deduplication: keep the latest record per composite key.
        data = data.sort_values("trans_date", ascending=False, kind="mergesort")
        data = data.drop_duplicates(subset=DEDUP_KEYS, keep="first")
        data = data.sort_values(["biz_id", "trans_date"], kind="mergesort")
        return data.reset_index(drop=True)

    # ------------------------------------------------------- feature engineering
    def calculate_rfm_metrics(self, df):
        if df is None or df.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"])
        now = pd.Timestamp(datetime.now())

        grouped = d.groupby("store_id").agg(
            last=("trans_date", "max"),
            first=("trans_date", "min"),
            count=("amount", "size"),
            total=("amount", "sum"),
        ).reset_index()

        recency = (now - grouped["last"]).dt.days.clip(lower=0)
        months = ((grouped["last"] - grouped["first"]).dt.days / 30).clip(lower=1)
        frequency = grouped["count"] / months
        monetary = grouped["total"] / months

        return pd.DataFrame(
            {
                "store_id": grouped["store_id"].values,
                "recency": recency.astype(int).values,
                "frequency": frequency.astype(float).values,
                "monetary": monetary.astype(float).values,
            },
            columns=RFM_COLUMNS,
        )

    @staticmethod
    def _stl_decompose(values):
        """Simplified STL-style decomposition using numpy and pandas only."""
        values = np.asarray(values, dtype=float)
        n = len(values)
        if n == 0:
            empty = np.zeros(0)
            return empty, empty, empty
        if n < 4:
            trend = np.full(n, values.mean())
            seasonal = np.zeros(n)
            residual = values - trend
            return trend, seasonal, residual

        period = min(STL_MAX_PERIOD, n // 2)
        period = max(period, 2)
        window = period if period % 2 == 1 else period + 1

        trend = (
            pd.Series(values)
            .rolling(window, center=True, min_periods=1)
            .mean()
            .to_numpy()
        )
        seasonal = np.zeros(n)
        idx = np.arange(n) % period
        for _ in range(2):
            detrended = values - trend
            means = np.array([detrended[idx == p].mean() for p in range(period)])
            means = means - means.mean()
            seasonal = means[idx]
            trend = (
                pd.Series(values - seasonal)
                .rolling(window, center=True, min_periods=1)
                .mean()
                .to_numpy()
            )
        residual = values - trend - seasonal
        return trend, seasonal, residual

    def time_series_decomposition(self, df):
        if df is None or df.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)

        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"])
        d["month"] = d["trans_date"].dt.to_period("M")

        rows = []
        for store_id, g in d.groupby("store_id"):
            monthly = g.groupby("month")["amount"].mean()
            full_range = pd.period_range(monthly.index.min(), monthly.index.max(), freq="M")
            series = monthly.reindex(full_range).fillna(0.0).to_numpy(dtype=float)
            trend, seasonal, residual = self._stl_decompose(series)
            rows.append(
                {
                    "store_id": store_id,
                    "trend": float(trend[-1]),
                    "seasonal": float(seasonal[-1]),
                    "residual": float(residual[-1]),
                }
            )
        return pd.DataFrame(rows, columns=DECOMP_COLUMNS)

    def generate_value_tags(self, rfm_df, decomp_df):
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=TAG_COLUMNS)

        base = rfm_df[["store_id", "recency", "monetary"]].copy()
        if decomp_df is not None and not decomp_df.empty:
            trend_df = decomp_df[["store_id", "trend"]]
            base = base.merge(trend_df, on="store_id", how="left")
        else:
            base["trend"] = np.nan
        base["trend"] = base["trend"].fillna(base["monetary"])

        recent = base["recency"] <= ACTIVE_RECENCY_DAYS
        growth = (base["trend"] > base["monetary"]) & recent
        stable = (base["trend"] >= 0.8 * base["monetary"]) & recent & ~growth
        base["value_tag"] = np.select(
            [growth, stable],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return base[TAG_COLUMNS].reset_index(drop=True)

    # ------------------------------------------------------------ RFM segments
    @staticmethod
    def _score_lower_better(values):
        lo, hi = values.quantile(RFM_QUANTILES[0]), values.quantile(RFM_QUANTILES[1])
        return np.where(values <= lo, 3, np.where(values <= hi, 2, 1)).astype(int)

    @staticmethod
    def _score_higher_better(values):
        lo, hi = values.quantile(RFM_QUANTILES[0]), values.quantile(RFM_QUANTILES[1])
        return np.where(values >= hi, 3, np.where(values >= lo, 2, 1)).astype(int)

    def rfm_segmentation(self, rfm_df):
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=SEG_COLUMNS)

        df = rfm_df.copy().reset_index(drop=True)
        df["R_score"] = self._score_lower_better(df["recency"].astype(float) / 7.0)
        df["F_score"] = self._score_higher_better(df["frequency"].astype(float))
        df["M_score"] = self._score_higher_better(df["monetary"].astype(float))

        segments = []
        for r, f, m in zip(df["R_score"], df["F_score"], df["M_score"]):
            key = (r == 3, f == 3, m == 3)
            segments.append(SEGMENT_MAP[key])
        df["segment"] = segments
        return df

    # --------------------------------------------------------------- pipeline
    def process_all(self):
        integrated = self.data_integration()
        cleansed = self.cleanse_data(integrated)
        if cleansed.empty:
            return pd.DataFrame(columns=PROCESS_COLUMNS)

        metric_input = cleansed[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(metric_input)
        decomp = self.time_series_decomposition(metric_input)
        seg = self.rfm_segmentation(rfm)
        tags = self.generate_value_tags(rfm, decomp)

        result = cleansed.merge(
            seg[["store_id", "recency", "frequency", "monetary", "segment"]],
            on="store_id",
            how="left",
        )
        result = result.merge(tags, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        result["detail_link"] = (
            "repo://"
            + result["git_repo"].astype(str)
            + "/detail?store_id="
            + result["store_id"].astype(str)
            + "&date="
            + result["trans_date"].dt.strftime("%Y-%m-%d")
        )
        return result.reset_index(drop=True)
