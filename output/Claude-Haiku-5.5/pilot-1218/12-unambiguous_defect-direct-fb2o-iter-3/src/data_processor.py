"""Data cleansing, feature engineering, RFM segmentation and pipeline logic."""

from datetime import datetime

import numpy as np
import pandas as pd


class DataProcessor:
    # None means the PRD does not enumerate relevant types, so any non-empty
    # private domain type of a high-value store is retained.
    RELEVANT_PRIVATE_DOMAIN_TYPES = None
    HIGH_VALUE_LABEL = "High Value"
    DEFAULT_BRAND = "Unknown Brand"
    DEFAULT_WAREHOUSE = "UNKNOWN"
    STL_PERIOD = 12
    DETAIL_LINK_SCHEME = "git://"

    # Industry-style configurable thresholds.
    # Recency is in days since last transaction (lower is better).
    # Frequency is average monthly transactions (higher is better).
    # Monetary is average monthly transaction amount (higher is better).
    RFM_THRESHOLDS = {
        "recency": {"high": 90, "mid": 180},
        "frequency": {"high": 1.0, "mid": 0.5},
        "monetary": {"high": 2000.0, "mid": 800.0},
    }

    # Key: (R is high, F is high, M is high) -> segment name
    SEGMENT_MAP = {
        (1, 1, 1): "High-Value Customer",
        (0, 1, 1): "Important Retention Customer",
        (1, 0, 1): "Important Development Customer",
        (0, 0, 1): "Important Recovery Customer",
        (1, 1, 0): "General Value Customer",
        (0, 1, 0): "General Retained Customer",
        (1, 0, 0): "General New Customer",
        (0, 0, 0): "General Development Customer",
    }

    RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
    DECOMP_COLUMNS = ["store_id", "trend", "seasonal", "residual"]
    PROCESSED_COLUMNS = [
        "store_key",
        "store_id",
        "brand_name",
        "org_path",
        "private_domain_type",
        "a_value_type",
        "opening_date",
        "biz_id",
        "trans_date",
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
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None

    # ------------------------------------------------------------------
    # Loading and integration
    # ------------------------------------------------------------------
    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy() if store_df is not None else None
        self.sales_df = sales_df.copy() if sales_df is not None else None
        self.warehouse_df = warehouse_df.copy() if warehouse_df is not None else None

    def _domain_type_mask(self, series):
        if self.RELEVANT_PRIVATE_DOMAIN_TYPES is None:
            s = series.astype("object")
            return s.notna() & (s.astype(str).str.strip() != "")
        return series.isin(self.RELEVANT_PRIVATE_DOMAIN_TYPES)

    def data_integration(self):
        """Join the loaded tables and keep only high-value stores.

        * store table: brand_name empty values filled with 'Unknown Brand';
          rows kept only when a_value_type == 'High Value' and the private
          domain type is relevant.
        * sales table joined to store table on store_key (inner).
        * joined table joined to warehouse table on biz_id (left; missing
          warehouse code is filled with 'UNKNOWN').
        All columns of the loaded tables are kept.
        """
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise ValueError("No data loaded. Call load_data() first.")

        stores = self.store_df.copy()
        brand = stores["brand_name"].astype("object")
        empty_brand = brand.isna() | (brand.astype(str).str.strip() == "")
        stores["brand_name"] = brand.where(~empty_brand, self.DEFAULT_BRAND)
        stores["opening_date"] = pd.to_datetime(stores["opening_date"], errors="coerce")

        stores = stores[
            (stores["a_value_type"] == self.HIGH_VALUE_LABEL)
            & self._domain_type_mask(stores["private_domain_type"])
        ]

        sales = self.sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")

        merged = sales.merge(stores, on="store_key", how="inner")

        warehouse = self.warehouse_df[["biz_id", "git_repo"]].drop_duplicates(subset=["biz_id"])
        merged = merged.merge(warehouse, on="biz_id", how="left")
        merged["git_repo"] = merged["git_repo"].astype("object")
        merged["git_repo"] = merged["git_repo"].where(
            merged["git_repo"].notna(), self.DEFAULT_WAREHOUSE
        )
        return merged.reset_index(drop=True)

    def _cleanse(self, df):
        """Data cleansing applied to the joined table.

        * remove records with NULL amount or NULL trans_date
        * remove records with amount <= 0
        * remove records with trans_date earlier than opening_date
        * deduplicate on (biz_id, trans_date, store_id), keeping the latest
          record (sorted by trans_date descending, first row kept)
        """
        if df is None or df.empty:
            return df.copy() if df is not None else pd.DataFrame()
        d = df.dropna(subset=["amount", "trans_date"])
        d = d[d["amount"] > 0]
        d = d[d["trans_date"] >= d["opening_date"]]

        d = d.sort_values("trans_date", ascending=False, kind="mergesort")
        d = d.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")
        d = d.sort_values("trans_date", ascending=True, kind="mergesort")
        return d.reset_index(drop=True)

    # ------------------------------------------------------------------
    # Feature engineering
    # ------------------------------------------------------------------
    @staticmethod
    def _prepare_transactions(df):
        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"], errors="coerce")
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")
        d = d.dropna(subset=["trans_date", "amount"])
        return d

    def calculate_rfm_metrics(self, df):
        """One row per store: store_id, recency, frequency, monetary."""
        if df is None or df.empty:
            return pd.DataFrame(columns=self.RFM_COLUMNS)
        d = self._prepare_transactions(df)
        if d.empty:
            return pd.DataFrame(columns=self.RFM_COLUMNS)

        now = datetime.now()
        g = (
            d.groupby("store_id")
            .agg(
                first_date=("trans_date", "min"),
                last_date=("trans_date", "max"),
                txn_count=("amount", "size"),
                total_amount=("amount", "sum"),
            )
            .reset_index()
        )

        span_days = (g["last_date"] - g["first_date"]).dt.days
        months = (span_days / 30.0).clip(lower=1.0)
        recency = (now - g["last_date"]).dt.days.clip(lower=0)

        out = pd.DataFrame(
            {
                "store_id": g["store_id"].values,
                "recency": recency.astype(int).values,
                "frequency": (g["txn_count"] / months).astype(float).values,
                "monetary": (g["total_amount"] / months).astype(float).values,
            }
        )
        return out[self.RFM_COLUMNS]

    @staticmethod
    def _stl_components(values, period):
        """Simplified STL-style decomposition.

        Trend: centred moving average (LOESS approximated by a moving average).
        Seasonal: mean of detrended values per position in the cycle, centred
                  to zero mean (only when at least two full periods exist).
        Residual: what remains after trend and seasonal removal.
        Returns the latest (last observation) trend, seasonal and residual.
        """
        y = np.asarray(values, dtype=float)
        n = y.size
        if n == 0:
            return 0.0, 0.0, 0.0

        w = min(period, n)
        if w > 1 and w % 2 == 0:
            w -= 1
        if w < 1:
            w = 1
        trend = pd.Series(y).rolling(window=w, center=True, min_periods=1).mean().to_numpy()

        detrended = y - trend
        seasonal = np.zeros(n)
        if period >= 2 and n >= 2 * period:
            pos = np.arange(n) % period
            pattern = np.array([detrended[pos == k].mean() for k in range(period)])
            pattern = pattern - pattern.mean()
            seasonal = pattern[pos]

        residual = y - trend - seasonal
        return float(trend[-1]), float(seasonal[-1]), float(residual[-1])

    def time_series_decomposition(self, df):
        """One row per store: store_id, trend, seasonal, residual.

        The store's monthly transaction amount series (continuous months, gaps
        filled with 0) is decomposed; the latest component values are returned.
        """
        if df is None or df.empty:
            return pd.DataFrame(columns=self.DECOMP_COLUMNS)
        d = self._prepare_transactions(df)
        if d.empty:
            return pd.DataFrame(columns=self.DECOMP_COLUMNS)

        rows = []
        for store_id, grp in d.sort_values("trans_date").groupby("store_id"):
            monthly = grp.set_index("trans_date")["amount"].resample("MS").sum()
            trend, seasonal, residual = self._stl_components(
                monthly.to_numpy(dtype=float), self.STL_PERIOD
            )
            rows.append(
                {
                    "store_id": store_id,
                    "trend": trend,
                    "seasonal": seasonal,
                    "residual": residual,
                }
            )
        return pd.DataFrame(rows, columns=self.DECOMP_COLUMNS)

    def generate_value_tags(self, rfm_df, decomp_df):
        """One row per store: store_id, value_tag.

        Compares the STL trend level with the store's average monthly amount:
          * trend > 1.1 x monetary -> "Growth High Value"
          * trend >= 0.8 x monetary -> "Stable High Value"
          * otherwise -> "Potential High Value"
        """
        if rfm_df is None or rfm_df.empty or decomp_df is None or decomp_df.empty:
            return pd.DataFrame(columns=["store_id", "value_tag"])

        merged = rfm_df[["store_id", "monetary"]].merge(
            decomp_df[["store_id", "trend"]], on="store_id", how="inner"
        )
        trend = merged["trend"].to_numpy(dtype=float)
        monetary = merged["monetary"].to_numpy(dtype=float)
        tags = np.where(
            trend > monetary * 1.1,
            "Growth High Value",
            np.where(trend >= monetary * 0.8, "Stable High Value", "Potential High Value"),
        )
        return pd.DataFrame({"store_id": merged["store_id"].values, "value_tag": tags})

    # ------------------------------------------------------------------
    # RFM segmentation
    # ------------------------------------------------------------------
    def rfm_segmentation(self, rfm_df):
        """Adds R_score, F_score, M_score (1-3) and segment to the RFM table."""
        cols = list(rfm_df.columns) + ["R_score", "F_score", "M_score", "segment"]
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=cols)

        d = rfm_df.copy().reset_index(drop=True)
        rec = d["recency"].astype(float).to_numpy()
        freq = d["frequency"].astype(float).to_numpy()
        mon = d["monetary"].astype(float).to_numpy()

        t = self.RFM_THRESHOLDS
        r_score = np.select(
            [rec <= t["recency"]["high"], rec <= t["recency"]["mid"]], [3, 2], default=1
        )
        f_score = np.select(
            [freq >= t["frequency"]["high"], freq >= t["frequency"]["mid"]], [3, 2], default=1
        )
        m_score = np.select(
            [mon >= t["monetary"]["high"], mon >= t["monetary"]["mid"]], [3, 2], default=1
        )

        d["R_score"] = r_score.astype(int)
        d["F_score"] = f_score.astype(int)
        d["M_score"] = m_score.astype(int)

        segments = []
        for r, f, m in zip(d["R_score"], d["F_score"], d["M_score"]):
            key = (int(r == 3), int(f == 3), int(m == 3))
            segments.append(self.SEGMENT_MAP[key])
        d["segment"] = segments
        return d

    # ------------------------------------------------------------------
    # Whole pipeline
    # ------------------------------------------------------------------
    def _build_detail_link(self, git_repo, store_key, trans_date):
        """Repository URI referring to warehouse (git_repo), store (store_key)
        and transaction date (YYYY-MM-DD)."""
        return (
            f"{self.DETAIL_LINK_SCHEME}{git_repo}/{store_key}/"
            f"{pd.Timestamp(trans_date).strftime('%Y-%m-%d')}"
        )

    def process_all(self):
        """Run the full pipeline; returns one row per transaction."""
        df = self._cleanse(self.data_integration())
        if df.empty:
            return pd.DataFrame(columns=self.PROCESSED_COLUMNS)

        base = df[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(base)
        rfm_seg = self.rfm_segmentation(rfm)
        decomp = self.time_series_decomposition(base)
        tags = self.generate_value_tags(rfm_seg, decomp)

        out = df.merge(
            rfm_seg[["store_id", "recency", "frequency", "monetary", "segment"]],
            on="store_id",
            how="left",
        )
        out = out.merge(tags[["store_id", "value_tag"]], on="store_id", how="left")

        out["trans_date"] = pd.to_datetime(out["trans_date"])
        out["detail_link"] = [
            self._build_detail_link(repo, sk, dt)
            for repo, sk, dt in zip(out["git_repo"], out["store_key"], out["trans_date"])
        ]
        out = out.sort_values(["biz_id", "trans_date"], kind="mergesort").reset_index(drop=True)

        for col in self.PROCESSED_COLUMNS:
            if col not in out.columns:
                out[col] = np.nan
        extra = [c for c in out.columns if c not in self.PROCESSED_COLUMNS]
        return out[self.PROCESSED_COLUMNS + extra]
