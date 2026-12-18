"""Data extraction, cleansing, feature engineering and RFM segmentation.

Pipeline (see process_all):
  1. data_integration  - fill missing brand names, keep High Value stores,
                         drop NULL / non-positive amounts, drop transactions
                         before the store opening date, join warehouse info,
                         deduplicate on (biz_id, trans_date, store_id).
  2. calculate_rfm_metrics - recency / frequency / monetary per store.
  3. time_series_decomposition - STL-style trend / seasonal / residual
                         features of the monthly transaction amount.
  4. rfm_segmentation  - R/F/M tiers and 8 customer segments.
  5. generate_value_tags - growth / stable / potential high-value tags.
"""

from datetime import datetime

import numpy as np
import pandas as pd


class DataProcessor:
    """Runs the cleansing, feature engineering and segmentation pipeline."""

    # Thresholds: recency (days) is lower-is-better, (<=t[0] -> 3, <=t[1] -> 2, else 1).
    # frequency / monetary are higher-is-better, (>=t[1] -> 3, >=t[0] -> 2, else 1).
    DEFAULT_RFM_THRESHOLDS = {
        "recency_days": (90, 180),
        "frequency": (1.0, 3.0),
        "monetary": (500.0, 2000.0),
    }

    # Key: (R is high, F is high, M is high). A dimension is "high" only at score 3.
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

    UNKNOWN_BRAND = "Unknown Brand"
    UNKNOWN_WAREHOUSE = "Unknown Warehouse"
    DEDUP_KEYS = ["biz_id", "trans_date", "store_id"]
    DETAIL_BASE_URL = "http://localhost:8080/detail"

    RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
    DECOMP_COLUMNS = ["store_id", "trend", "seasonal", "residual"]
    TAG_COLUMNS = ["store_id", "value_tag"]

    def __init__(self, rfm_thresholds=None, trend_threshold=0.02, stl_period=12):
        self.rfm_thresholds = dict(self.DEFAULT_RFM_THRESHOLDS)
        if rfm_thresholds:
            self.rfm_thresholds.update(rfm_thresholds)
        self.trend_threshold = float(trend_threshold)
        self.stl_period = int(stl_period)
        self._store_df = None
        self._sales_df = None
        self._warehouse_df = None

    # ------------------------------------------------------------------
    # Loading
    # ------------------------------------------------------------------
    def load_data(self, store_df, sales_df, warehouse_df):
        """Store copies of the three source tables."""
        if store_df is None or sales_df is None or warehouse_df is None:
            raise ValueError("store_df, sales_df and warehouse_df must be provided")
        self._store_df = store_df.copy()
        self._sales_df = sales_df.copy()
        self._warehouse_df = warehouse_df.copy()

    def _require_loaded(self):
        if self._store_df is None or self._sales_df is None or self._warehouse_df is None:
            raise ValueError("No data loaded. Call load_data() first.")

    # ------------------------------------------------------------------
    # Cleansing and integration
    # ------------------------------------------------------------------
    def _clean_store(self):
        """Fill missing brand names and keep only High Value stores."""
        store = self._store_df.copy()
        store = store.drop_duplicates(subset=["store_key"], keep="first")

        if "brand_name" not in store.columns:
            store["brand_name"] = self.UNKNOWN_BRAND
        brand = store["brand_name"].astype("object")
        empty = brand.isna() | brand.astype(str).str.strip().eq("")
        store["brand_name"] = brand.where(~empty, self.UNKNOWN_BRAND)

        if "opening_date" not in store.columns:
            store["opening_date"] = pd.NaT
        store["opening_date"] = pd.to_datetime(store["opening_date"], errors="coerce")

        store = store[store["a_value_type"].astype(str).str.strip() == "High Value"]
        return store.reset_index(drop=True)

    def data_integration(self):
        """Join, filter, cleanse and deduplicate the loaded tables."""
        self._require_loaded()

        store = self._clean_store()

        sales = self._sales_df.copy()
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales = sales[sales["amount"].notna() & sales["trans_date"].notna()]
        sales = sales[sales["amount"] > 0]

        # Link store dimension and sales detail via store_key (inner join keeps
        # only High Value stores).
        merged = sales.merge(store, on="store_key", how="inner")

        # Remove transactions earlier than the store opening date.
        keep = merged["opening_date"].isna() | (
            merged["trans_date"] >= merged["opening_date"]
        )
        merged = merged[keep]

        # Link sales detail with warehouse information via biz_id.
        warehouse = self._warehouse_df.drop_duplicates(subset=["biz_id"], keep="first")
        merged = merged.merge(warehouse, on="biz_id", how="left")
        if "git_repo" not in merged.columns:
            merged["git_repo"] = self.UNKNOWN_WAREHOUSE
        merged["git_repo"] = merged["git_repo"].fillna(self.UNKNOWN_WAREHOUSE)

        # Deduplicate on composite key, keeping the latest record
        # (first row after sorting trans_date in descending order).
        merged = merged.sort_values("trans_date", ascending=False, kind="mergesort")
        merged = merged.drop_duplicates(subset=self.DEDUP_KEYS, keep="first")
        merged = merged.sort_values(
            ["biz_id", "trans_date", "store_id"], kind="mergesort"
        ).reset_index(drop=True)
        return merged

    # ------------------------------------------------------------------
    # Feature engineering
    # ------------------------------------------------------------------
    @staticmethod
    def _prepare_sales(df):
        d = df.loc[:, ["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"], errors="coerce")
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")
        d = d.dropna(subset=["store_id", "trans_date", "amount"])
        return d

    def calculate_rfm_metrics(self, df):
        """Compute recency, frequency and monetary per store.

        recency   : days from the store's last transaction to now.
        frequency : average number of transactions per month.
        monetary  : average transaction amount per month.
        months    : (last - first).days / 30, at least 1.
        """
        d = self._prepare_sales(df)
        if d.empty:
            return pd.DataFrame(columns=self.RFM_COLUMNS)

        grouped = d.groupby("store_id").agg(
            first_date=("trans_date", "min"),
            last_date=("trans_date", "max"),
            txn_count=("amount", "size"),
            amount_total=("amount", "sum"),
        ).reset_index()

        months = ((grouped["last_date"] - grouped["first_date"]).dt.days / 30.0).clip(
            lower=1.0
        )
        now = pd.Timestamp(datetime.now())
        recency = (now - grouped["last_date"]).dt.days.clip(lower=0)

        result = pd.DataFrame(
            {
                "store_id": grouped["store_id"].to_numpy(),
                "recency": recency.astype(float).to_numpy(),
                "frequency": (grouped["txn_count"] / months).to_numpy(),
                "monetary": (grouped["amount_total"] / months).to_numpy(),
            }
        )
        return result[self.RFM_COLUMNS]

    def _decompose_values(self, values):
        """STL-style decomposition of a monthly series.

        Trend is a centered moving average, seasonal is the periodic mean of
        the detrended series, residual is what remains. Returns normalized
        features: (trend slope per month / mean level,
                   std(seasonal) / mean level,
                   std(residual) / mean level).
        """
        y = np.asarray(values, dtype=float)
        n = y.size
        if n < 2:
            return 0.0, 0.0, 0.0

        period = max(2, min(self.stl_period, n))
        trend = (
            pd.Series(y)
            .rolling(window=period, center=True, min_periods=1)
            .mean()
            .to_numpy()
        )
        detrended = y - trend
        pos = np.arange(n) % period
        pattern = np.zeros(period)
        for k in range(period):
            mask = pos == k
            if mask.any():
                pattern[k] = detrended[mask].mean()
        pattern = pattern - pattern.mean()
        seasonal = pattern[pos]
        residual = y - trend - seasonal

        scale = float(np.mean(np.abs(y)))
        if scale <= 0:
            scale = 1.0
        slope = float(np.polyfit(np.arange(n), trend, 1)[0])
        return (
            slope / scale,
            float(np.std(seasonal)) / scale,
            float(np.std(residual)) / scale,
        )

    def time_series_decomposition(self, df):
        """Decompose each store's monthly transaction amount."""
        d = self._prepare_sales(df)
        rows = []
        if not d.empty:
            for store_id, g in d.groupby("store_id"):
                monthly = (
                    g.set_index("trans_date")["amount"]
                    .sort_index()
                    .resample("MS")
                    .sum()
                )
                t, s, r = self._decompose_values(monthly.to_numpy())
                rows.append(
                    {"store_id": store_id, "trend": t, "seasonal": s, "residual": r}
                )
        return pd.DataFrame(rows, columns=self.DECOMP_COLUMNS)

    def generate_value_tags(self, rfm_df, decomp_df):
        """Create value_tag per store from the STL trend feature."""
        store_ids = rfm_df["store_id"].to_numpy()
        if decomp_df is not None and not decomp_df.empty:
            trend_map = dict(zip(decomp_df["store_id"], decomp_df["trend"]))
        else:
            trend_map = {}
        trend = np.array(
            [float(trend_map.get(s, 0.0)) for s in store_ids], dtype=float
        )
        thr = self.trend_threshold
        tags = np.select(
            [trend > thr, trend < -thr],
            ["Growth High Value", "Potential High Value"],
            default="Stable High Value",
        )
        return pd.DataFrame({"store_id": store_ids, "value_tag": tags})[
            self.TAG_COLUMNS
        ]

    # ------------------------------------------------------------------
    # RFM segmentation
    # ------------------------------------------------------------------
    def rfm_segmentation(self, rfm_df):
        """Add R/F/M scores (1-3, 3 = best tier) and the segment label."""
        out = rfm_df.copy()
        th = self.rfm_thresholds

        rec = out["recency"].astype(float).to_numpy()
        freq = out["frequency"].astype(float).to_numpy()
        mon = out["monetary"].astype(float).to_numpy()

        r_lo, r_hi = th["recency_days"]
        f_lo, f_hi = th["frequency"]
        m_lo, m_hi = th["monetary"]

        out["R_score"] = np.where(rec <= r_lo, 3, np.where(rec <= r_hi, 2, 1)).astype(int)
        out["F_score"] = np.where(freq >= f_hi, 3, np.where(freq >= f_lo, 2, 1)).astype(int)
        out["M_score"] = np.where(mon >= m_hi, 3, np.where(mon >= m_lo, 2, 1)).astype(int)

        segments = [
            self.SEGMENT_MAP[(bool(r == 3), bool(f == 3), bool(m == 3))]
            for r, f, m in zip(out["R_score"], out["F_score"], out["M_score"])
        ]
        out["segment"] = segments
        return out

    def segment_statistics(self, processed_df):
        """Store count and amount contribution per segment type."""
        columns = [
            "segment",
            "store_count",
            "store_ratio",
            "amount_total",
            "amount_ratio",
        ]
        if processed_df is None or processed_df.empty or "segment" not in processed_df:
            return pd.DataFrame(columns=columns)

        total_stores = processed_df["store_id"].nunique()
        total_amount = float(processed_df["amount"].sum())
        grouped = (
            processed_df.groupby("segment")
            .agg(
                store_count=("store_id", "nunique"),
                amount_total=("amount", "sum"),
            )
            .reset_index()
        )
        grouped["store_ratio"] = grouped["store_count"] / max(total_stores, 1)
        grouped["amount_ratio"] = (
            grouped["amount_total"] / total_amount if total_amount else 0.0
        )
        grouped = grouped.sort_values("store_count", ascending=False).reset_index(
            drop=True
        )
        return grouped[columns]

    @staticmethod
    def filter_by_segment(processed_df, segment):
        """Return only rows whose segment equals the given segment type."""
        if processed_df is None or processed_df.empty:
            return pd.DataFrame() if processed_df is None else processed_df.copy()
        return processed_df[processed_df["segment"] == segment].reset_index(drop=True)

    # ------------------------------------------------------------------
    # Whole pipeline
    # ------------------------------------------------------------------
    def process_all(self):
        """Run the full pipeline; one output row per transaction."""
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

        sales_part = integrated.loc[:, ["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(sales_part)
        decomp = self.time_series_decomposition(sales_part)
        seg = self.rfm_segmentation(rfm)
        tags = self.generate_value_tags(rfm, decomp)

        metrics = seg[["store_id", "recency", "frequency", "monetary", "segment"]].merge(
            tags, on="store_id", how="left"
        )
        result = integrated.merge(metrics, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])

        dates = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = (
            self.DETAIL_BASE_URL
            + "?store_id="
            + result["store_id"].astype(str)
            + "&biz_id="
            + result["biz_id"].astype(str)
            + "&trans_date="
            + dates.fillna("")
        )
        return result.reset_index(drop=True)
