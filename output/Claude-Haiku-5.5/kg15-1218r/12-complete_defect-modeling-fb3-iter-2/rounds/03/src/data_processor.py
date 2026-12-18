"""Data cleansing, feature engineering, RFM segmentation and pipeline processing."""

from datetime import datetime

import numpy as np
import pandas as pd

HIGH_VALUE = "High Value"
UNKNOWN_BRAND = "Unknown Brand"
DETAIL_BASE_URL = "https://retail-ops.example.com/store-detail"

# Configurable industry thresholds.
RECENCY_HIGH_DAYS = 30        # recency <= this -> score 3
RECENCY_MEDIUM_DAYS = 90      # recency <= this -> score 2
FREQUENCY_HIGH = 3.0          # avg monthly transactions >= this -> score 3
FREQUENCY_MEDIUM = 1.5        # avg monthly transactions >= this -> score 2
MONETARY_HIGH = 1000.0        # avg monthly amount >= this -> score 3
MONETARY_MEDIUM = 300.0       # avg monthly amount >= this -> score 2

TREND_GROWTH_RATIO = 1.1
TREND_STABLE_RATIO = 0.9
STL_PERIOD = 12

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

INTEGRATED_COLUMNS = [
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
]
RESULT_COLUMNS = INTEGRATED_COLUMNS + [
    "recency",
    "frequency",
    "monetary",
    "segment",
    "value_tag",
    "detail_link",
]


def _decompose_series(values, period=STL_PERIOD):
    """STL-style decomposition (centered moving-average trend, periodic seasonal
    component, residual). Returns the latest (trend, seasonal, residual) values."""
    values = np.asarray(values, dtype=float)
    n = len(values)
    if n == 0:
        return 0.0, 0.0, 0.0
    if n < 4:
        level = float(np.mean(values))
        return level, 0.0, float(values[-1] - level)

    p = min(period, n // 2)
    if p < 2:
        trend = np.full(n, float(np.mean(values)))
        seasonal = np.zeros(n)
    else:
        trend = (
            pd.Series(values)
            .rolling(window=p, center=True, min_periods=1)
            .mean()
            .to_numpy()
        )
        detrended = values - trend
        pos = np.arange(n) % p
        pattern = np.array([detrended[pos == k].mean() for k in range(p)])
        pattern = pattern - pattern.mean()
        seasonal = pattern[pos]

    residual = values - trend - seasonal
    return float(trend[-1]), float(seasonal[-1]), float(residual[-1])


def _clean_key(series):
    """Strip surrounding whitespace from string keys so joins match exactly."""
    return series.map(lambda v: v.strip() if isinstance(v, str) else v)


class DataProcessor:
    """Runs integration, cleansing, RFM metrics, STL decomposition and segmentation."""

    def __init__(self):
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None

    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy() if store_df is not None else None
        self.sales_df = sales_df.copy() if sales_df is not None else None
        self.warehouse_df = warehouse_df.copy() if warehouse_df is not None else None

    # ------------------------------------------------------------------
    # Extraction, integration and cleansing
    # ------------------------------------------------------------------
    def data_integration(self):
        """Join, cleanse, filter (High Value only) and deduplicate the loaded tables.
        Returns the joined rows with all their columns."""
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise RuntimeError("No data loaded; call load_data() first.")

        stores = self.store_df.copy()
        stores["store_key"] = _clean_key(stores["store_key"])
        stores["store_id"] = _clean_key(stores["store_id"])
        stores["brand_name"] = (
            stores["brand_name"].replace("", np.nan).fillna(UNKNOWN_BRAND)
        )
        stores["a_value_type"] = stores["a_value_type"].astype(str).str.strip()
        stores["opening_date"] = pd.to_datetime(
            stores["opening_date"], errors="coerce"
        ).dt.normalize()
        stores = stores[stores["a_value_type"] == HIGH_VALUE]
        stores = stores.drop_duplicates(subset=["store_key"], keep="first")

        sales = self.sales_df.copy()
        sales["store_key"] = _clean_key(sales["store_key"])
        sales["biz_id"] = _clean_key(sales["biz_id"])
        sales["trans_date"] = pd.to_datetime(
            sales["trans_date"], errors="coerce"
        ).dt.normalize()
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales.dropna(subset=["trans_date", "amount"])  # NULL amounts
        sales = sales[sales["amount"] > 0]  # outlier: non-positive amounts

        # Join sales detail with store dimension via store_key (inner join).
        merged = sales.merge(stores, on="store_key", how="inner")
        # outlier: transactions before store opening date
        merged = merged[merged["trans_date"] >= merged["opening_date"]]

        # Join sales detail with warehouse information via biz_id (inner join).
        warehouse = self.warehouse_df.copy()
        warehouse["biz_id"] = _clean_key(warehouse["biz_id"])
        warehouse = warehouse[["biz_id", "git_repo"]].drop_duplicates(
            subset=["biz_id"], keep="first"
        )
        merged = merged.merge(warehouse, on="biz_id", how="inner")

        # Deduplication: composite key, keep latest trans_date (sorted descending).
        merged = merged.sort_values("trans_date", ascending=False, kind="mergesort")
        merged = merged.drop_duplicates(
            subset=["biz_id", "trans_date", "store_id"], keep="first"
        )
        merged = merged.sort_values(["biz_id", "trans_date", "store_id"]).reset_index(
            drop=True
        )
        return merged.copy()

    # ------------------------------------------------------------------
    # Feature engineering
    # ------------------------------------------------------------------
    def calculate_rfm_metrics(self, df):
        """One row per store: store_id, recency, frequency, monetary."""
        if df is None or df.empty:
            return pd.DataFrame(columns=["store_id", "recency", "frequency", "monetary"])

        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"])
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")

        grouped = (
            d.groupby("store_id")
            .agg(
                first_date=("trans_date", "min"),
                last_date=("trans_date", "max"),
                txn_count=("amount", "size"),
                total_amount=("amount", "sum"),
            )
            .reset_index()
        )

        now = pd.Timestamp(datetime.now())
        span_days = (grouped["last_date"] - grouped["first_date"]).dt.days
        months = (span_days / 30.0).clip(lower=1.0)
        recency = (now - grouped["last_date"]).dt.days.clip(lower=0)

        result = pd.DataFrame(
            {
                "store_id": grouped["store_id"],
                "recency": recency.astype(int),
                "frequency": (grouped["txn_count"] / months).astype(float),
                "monetary": (grouped["total_amount"] / months).astype(float),
            }
        )
        return result.reset_index(drop=True)

    def time_series_decomposition(self, df):
        """One row per store: store_id, trend, seasonal, residual (latest values of
        the decomposition of the store's monthly transaction amount series)."""
        columns = ["store_id", "trend", "seasonal", "residual"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"])
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")
        d["month"] = d["trans_date"].dt.to_period("M").dt.to_timestamp()
        monthly = d.groupby(["store_id", "month"])["amount"].sum()

        rows = []
        for store_id, series in monthly.groupby(level=0):
            series = series.droplevel(0)
            full_range = pd.date_range(series.index.min(), series.index.max(), freq="MS")
            values = series.reindex(full_range, fill_value=0.0).to_numpy(dtype=float)
            trend, seasonal, residual = _decompose_series(values)
            rows.append(
                {
                    "store_id": store_id,
                    "trend": trend,
                    "seasonal": seasonal,
                    "residual": residual,
                }
            )
        return pd.DataFrame(rows, columns=columns)

    def generate_value_tags(self, rfm_df, decomp_df):
        """One row per store: store_id, value_tag."""
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=["store_id", "value_tag"])

        decomp = decomp_df.reindex(columns=["store_id", "trend"]) if decomp_df is not None else None
        base = rfm_df[["store_id", "monetary"]].copy()
        if decomp is not None and not decomp.empty:
            base = base.merge(decomp, on="store_id", how="left")
        else:
            base["trend"] = np.nan
        base["trend"] = base["trend"].fillna(base["monetary"])

        monetary = base["monetary"].astype(float)
        safe_monetary = monetary.where(monetary > 0)
        ratio = (base["trend"].astype(float) / safe_monetary).fillna(1.0)

        tags = np.select(
            [ratio >= TREND_GROWTH_RATIO, ratio >= TREND_STABLE_RATIO],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return pd.DataFrame({"store_id": base["store_id"].values, "value_tag": tags})

    # ------------------------------------------------------------------
    # RFM segmentation
    # ------------------------------------------------------------------
    def rfm_segmentation(self, rfm_df):
        """Adds R_score, F_score, M_score (1-3) and segment to the RFM table."""
        out = rfm_df.copy()
        if out.empty:
            for col in ["R_score", "F_score", "M_score"]:
                out[col] = pd.Series(dtype=int)
            out["segment"] = pd.Series(dtype=object)
            return out

        rec = out["recency"].to_numpy(dtype=float)
        freq = out["frequency"].to_numpy(dtype=float)
        mon = out["monetary"].to_numpy(dtype=float)

        r_score = np.where(rec <= RECENCY_HIGH_DAYS, 3,
                           np.where(rec <= RECENCY_MEDIUM_DAYS, 2, 1))
        f_score = np.where(freq >= FREQUENCY_HIGH, 3,
                           np.where(freq >= FREQUENCY_MEDIUM, 2, 1))
        m_score = np.where(mon >= MONETARY_HIGH, 3,
                           np.where(mon >= MONETARY_MEDIUM, 2, 1))

        out["R_score"] = r_score.astype(int)
        out["F_score"] = f_score.astype(int)
        out["M_score"] = m_score.astype(int)
        out["segment"] = [
            SEGMENT_MAP[(bool(r == 3), bool(f == 3), bool(m == 3))]
            for r, f, m in zip(r_score, f_score, m_score)
        ]
        return out

    # ------------------------------------------------------------------
    # Whole pipeline
    # ------------------------------------------------------------------
    def process_all(self):
        """Run the full pipeline; one row per transaction."""
        integrated = self.data_integration()
        if integrated.empty:
            return pd.DataFrame(columns=RESULT_COLUMNS)

        rfm = self.calculate_rfm_metrics(integrated)
        decomp = self.time_series_decomposition(integrated)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)[
            ["store_id", "recency", "frequency", "monetary", "segment"]
        ]

        result = integrated.merge(seg, on="store_id", how="left")
        result = result.merge(tags, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])

        date_strs = result["trans_date"].dt.strftime("%Y-%m-%d").tolist()
        result["detail_link"] = [
            (
                f"{DETAIL_BASE_URL}?store_key={key}&store_id={sid}"
                f"&biz_id={biz}&trans_date={day}"
            )
            for key, sid, biz, day in zip(
                result["store_key"], result["store_id"], result["biz_id"], date_strs
            )
        ]
        return result.reset_index(drop=True)
