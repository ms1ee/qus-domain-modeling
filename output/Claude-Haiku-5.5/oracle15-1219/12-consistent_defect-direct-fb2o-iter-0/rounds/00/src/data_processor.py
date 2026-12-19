"""Data integration, cleansing, RFM analysis, time-series decomposition and value tagging."""

from datetime import datetime

import numpy as np
import pandas as pd


class DataProcessor:
    """Runs the end-to-end analytics pipeline on the loaded store, sales and warehouse tables."""

    HIGH_VALUE_TYPES = ("High Value", "High")
    PRIVATE_DOMAIN_TYPES = ("Headquarters Direct", "Regional Focus")
    UNKNOWN_BRAND = "Unknown Brand"
    DEDUP_KEYS = ["biz_id", "trans_date", "store_id"]

    # Industry-style configurable thresholds.
    # Recency: weeks since last transaction; <= first value -> score 3, <= second -> 2, else 1.
    RECENCY_WEEK_THRESHOLDS = (4, 12)
    # Frequency: average monthly transactions; >= first -> 3, >= second -> 2, else 1.
    FREQUENCY_THRESHOLDS = (4.0, 2.0)
    # Monetary: average monthly transaction amount; >= first -> 3, >= second -> 2, else 1.
    MONETARY_THRESHOLDS = (5000.0, 1000.0)

    STL_PERIOD = 12
    GROWTH_RATIO = 0.05
    STABLE_RECENCY_DAYS = 90

    # Keys are (R is high, F is high, M is high), where high means score 3.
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

    RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
    SEGMENT_COLUMNS = ["store_id", "recency", "frequency", "monetary", "R_score", "F_score", "M_score", "segment"]
    DECOMP_COLUMNS = ["store_id", "trend", "seasonal", "residual"]
    TAG_COLUMNS = ["store_id", "value_tag"]
    PROCESSED_EXTRA_COLUMNS = ["recency", "frequency", "monetary", "segment", "value_tag", "detail_link"]

    def __init__(self):
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None

    def load_data(self, store_df, sales_df, warehouse_df):
        """Store copies of the source tables."""
        self.store_df = store_df.copy() if store_df is not None else None
        self.sales_df = sales_df.copy() if sales_df is not None else None
        self.warehouse_df = warehouse_df.copy() if warehouse_df is not None else None

    def _require_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise RuntimeError("Data not loaded; call load_data() first")

    def data_integration(self):
        """Join, filter, cleanse and deduplicate the loaded tables."""
        self._require_loaded()

        # Store dimension: fill missing brand names, keep high-value domain stores.
        stores = self.store_df.drop_duplicates(subset=["store_key"]).copy()
        brand = stores["brand_name"]
        is_empty = brand.isna() | brand.astype(str).str.strip().eq("")
        stores["brand_name"] = brand.where(~is_empty, self.UNKNOWN_BRAND)
        stores = stores[
            stores["a_value_type"].isin(self.HIGH_VALUE_TYPES)
            & stores["private_domain_type"].isin(self.PRIVATE_DOMAIN_TYPES)
        ].copy()
        stores["opening_date"] = pd.to_datetime(stores["opening_date"])

        # Sales detail: remove NULL amounts and non-positive amounts.
        sales = self.sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales.dropna(subset=["amount", "trans_date", "store_key", "biz_id"])
        sales = sales[sales["amount"] > 0]

        # Warehouse information.
        warehouse = self.warehouse_df.drop_duplicates(subset=["biz_id"])[["biz_id", "git_repo"]]

        # Multi-table join.
        merged = sales.merge(stores, on="store_key", how="inner")
        # Remove transactions earlier than store opening date.
        merged = merged[merged["trans_date"] >= merged["opening_date"]]
        merged = merged.merge(warehouse, on="biz_id", how="inner")

        # Deduplicate on composite key, keeping the latest transaction (first after descending sort).
        merged = merged.sort_values("trans_date", ascending=False, kind="mergesort")
        merged = merged.drop_duplicates(subset=self.DEDUP_KEYS, keep="first")
        merged = merged.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort")
        return merged.reset_index(drop=True)

    def calculate_rfm_metrics(self, df):
        """Return one row per store: store_id, recency (days), frequency (avg monthly count), monetary (avg monthly amount)."""
        if df is None or df.empty:
            return pd.DataFrame(columns=self.RFM_COLUMNS)

        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"])
        d["amount"] = pd.to_numeric(d["amount"])

        grouped = (
            d.groupby("store_id")
            .agg(
                first_date=("trans_date", "min"),
                last_date=("trans_date", "max"),
                tx_count=("amount", "size"),
                total_amount=("amount", "sum"),
            )
            .reset_index()
        )

        now = pd.Timestamp(datetime.now())
        recency = (now - grouped["last_date"]).dt.days.clip(lower=0)
        span_days = (grouped["last_date"] - grouped["first_date"]).dt.days
        months = (span_days / 30.0).clip(lower=1.0)

        result = pd.DataFrame(
            {
                "store_id": grouped["store_id"].values,
                "recency": recency.astype(int).values,
                "frequency": (grouped["tx_count"] / months).astype(float).values,
                "monetary": (grouped["total_amount"] / months).astype(float).values,
            }
        )
        return result.reset_index(drop=True)

    def time_series_decomposition(self, df):
        """Decompose each store's monthly average transaction amount.

        Returns one row per store: store_id, trend (slope of trend component per month),
        seasonal (latest seasonal value), residual (latest residual value).
        """
        if df is None or df.empty:
            return pd.DataFrame(columns=self.DECOMP_COLUMNS)

        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"])
        d["amount"] = pd.to_numeric(d["amount"]).astype(float)

        rows = []
        for store_id, grp in d.groupby("store_id"):
            series = grp.set_index("trans_date")["amount"].sort_index()
            monthly = series.resample("MS").mean()
            monthly = monthly.interpolate(limit_direction="both").fillna(0.0)
            y = monthly.to_numpy(dtype=float)
            n = len(y)

            trend, seasonal, residual = self._decompose(y)
            slope = float(np.polyfit(np.arange(n), trend, 1)[0]) if n >= 2 else 0.0
            rows.append(
                {
                    "store_id": store_id,
                    "trend": slope,
                    "seasonal": float(seasonal[-1]),
                    "residual": float(residual[-1]),
                }
            )
        return pd.DataFrame(rows, columns=self.DECOMP_COLUMNS)

    def _decompose(self, y):
        """Simplified additive STL-style decomposition using numpy and pandas only.

        Trend: centered moving average over one seasonal period.
        Seasonal: mean detrended value per position in the period (only when at least two periods exist).
        Residual: y - trend - seasonal.
        """
        n = len(y)
        period = self.STL_PERIOD
        window = max(1, min(period, n))
        trend = pd.Series(y).rolling(window=window, center=True, min_periods=1).mean().to_numpy(dtype=float)
        detrended = y - trend

        seasonal = np.zeros(n, dtype=float)
        if n >= 2 * period:
            phase = np.arange(n) % period
            pattern = np.array([detrended[phase == k].mean() for k in range(period)], dtype=float)
            pattern -= pattern.mean()
            seasonal = pattern[phase]

        residual = y - trend - seasonal
        return trend, seasonal, residual

    def generate_value_tags(self, rfm_df, decomp_df):
        """Return one row per store with value_tag combining RFM metrics and STL trend."""
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=self.TAG_COLUMNS)

        base = rfm_df[["store_id", "recency", "monetary"]].copy()
        if decomp_df is not None and not decomp_df.empty:
            base = base.merge(decomp_df[["store_id", "trend"]], on="store_id", how="left")
        else:
            base["trend"] = 0.0
        base["trend"] = base["trend"].fillna(0.0).astype(float)

        denom = base["monetary"].where(base["monetary"] > 0, 1.0)
        ratio = (base["trend"] / denom).to_numpy(dtype=float)
        recency = base["recency"].to_numpy()

        conditions = [
            ratio > self.GROWTH_RATIO,
            (ratio >= -self.GROWTH_RATIO) & (recency <= self.STABLE_RECENCY_DAYS),
        ]
        tags = np.select(
            conditions,
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return pd.DataFrame({"store_id": base["store_id"].values, "value_tag": tags})

    def rfm_segmentation(self, rfm_df):
        """Score R/F/M into 1-3 tiers and assign one of 8 segment types."""
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=self.SEGMENT_COLUMNS)

        out = rfm_df.copy().reset_index(drop=True)
        weeks = out["recency"].astype(float).to_numpy() / 7.0
        frequency = out["frequency"].astype(float).to_numpy()
        monetary = out["monetary"].astype(float).to_numpy()

        r1, r2 = self.RECENCY_WEEK_THRESHOLDS
        f1, f2 = self.FREQUENCY_THRESHOLDS
        m1, m2 = self.MONETARY_THRESHOLDS

        out["R_score"] = np.select([weeks <= r1, weeks <= r2], [3, 2], default=1).astype(int)
        out["F_score"] = np.select([frequency >= f1, frequency >= f2], [3, 2], default=1).astype(int)
        out["M_score"] = np.select([monetary >= m1, monetary >= m2], [3, 2], default=1).astype(int)

        segments = []
        for r, f, m in zip(out["R_score"], out["F_score"], out["M_score"]):
            key = (bool(r == 3), bool(f == 3), bool(m == 3))
            segments.append(self.SEGMENT_MAP[key])
        out["segment"] = segments
        return out

    def process_all(self):
        """Run the whole pipeline; returns one row per transaction."""
        data = self.data_integration()
        columns = list(data.columns) + self.PROCESSED_EXTRA_COLUMNS
        if data.empty:
            return pd.DataFrame(columns=columns)

        rfm = self.calculate_rfm_metrics(data[["store_id", "trans_date", "amount"]])
        decomp = self.time_series_decomposition(data[["store_id", "trans_date", "amount"]])
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        result = data.merge(
            seg[["store_id", "recency", "frequency", "monetary", "segment"]],
            on="store_id",
            how="left",
        )
        result = result.merge(tags, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])

        dates = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = [
            "repo://{}/detail?store_id={}&date={}".format(repo, sid, dt)
            for repo, sid, dt in zip(result["git_repo"], result["store_id"], dates)
        ]
        return result[columns].reset_index(drop=True)
