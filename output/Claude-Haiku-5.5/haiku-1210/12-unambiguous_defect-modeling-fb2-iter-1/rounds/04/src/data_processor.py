"""Data integration, cleansing, feature engineering and RFM segmentation."""

from datetime import datetime

import numpy as np
import pandas as pd


class DataProcessor:
    """Runs the full analytics pipeline on the loaded store, sales and warehouse tables."""

    HIGH_VALUE_TYPE = "High Value"
    # Relevant private domain types for conditional filtering of high-value stores.
    # None means every private domain type is considered relevant.
    RELEVANT_PRIVATE_DOMAIN_TYPES = None
    DEFAULT_BRAND = "Unknown Brand"
    DEDUP_KEYS = ["biz_id", "trans_date", "store_id"]

    # Configurable industry-style thresholds.
    # Recency (days since last transaction): <= first -> 3, <= second -> 2, else 1 (lower is better).
    RECENCY_THRESHOLDS = (30, 90)
    # Frequency (avg transactions per month): >= second -> 3, >= first -> 2, else 1.
    FREQUENCY_THRESHOLDS = (2, 4)
    # Monetary (avg monthly transaction amount): >= second -> 3, >= first -> 2, else 1.
    MONETARY_THRESHOLDS = (100, 500)

    # Relative trend threshold for value tags (trend slope / average monthly amount).
    TREND_THRESHOLD = 0.02
    STL_MAX_PERIOD = 12

    RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
    PROCESSED_COLUMNS = [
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

    # Keys are (R_high, F_high, M_high) where high means score == 3.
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

    def __init__(self):
        self._store_df = None
        self._sales_df = None
        self._warehouse_df = None
        self._integrated = None
        self._processed = None

    # ----------------------------------------------------------------- loading
    def load_data(self, store_df, sales_df, warehouse_df):
        self._store_df = store_df.copy()
        self._sales_df = sales_df.copy()
        self._warehouse_df = warehouse_df.copy()
        self._integrated = None
        self._processed = None

    def _check_loaded(self):
        if self._store_df is None or self._sales_df is None or self._warehouse_df is None:
            raise ValueError("No data loaded. Call load_data() first.")

    @staticmethod
    def _clean_text(series):
        """Trim whitespace and convert to string, keeping missing values as NaN."""
        text = series.astype(str).str.strip()
        return text.where(series.notna(), np.nan)

    # ------------------------------------------------- extraction & cleansing
    def data_integration(self):
        """Join, cleanse, filter and deduplicate the loaded tables."""
        self._check_loaded()

        # Store dimension: normalise keys/text, fill missing brand names,
        # keep high-value stores (optionally restricted to relevant private domain types).
        stores = self._store_df.copy()
        stores["store_key"] = pd.to_numeric(stores["store_key"], errors="coerce")
        stores = stores[stores["store_key"].notna()].copy()
        stores["store_key"] = stores["store_key"].astype("int64")
        stores["store_id"] = self._clean_text(stores["store_id"])
        stores["org_path"] = self._clean_text(stores["org_path"])
        stores["private_domain_type"] = self._clean_text(stores["private_domain_type"])
        stores["a_value_type"] = self._clean_text(stores["a_value_type"])

        brand = stores["brand_name"]
        invalid_brand = brand.isna() | brand.astype(str).str.strip().eq("")
        stores["brand_name"] = brand.astype(object).where(~invalid_brand, self.DEFAULT_BRAND)
        stores["opening_date"] = pd.to_datetime(stores["opening_date"], errors="coerce")

        high_value_mask = (
            stores["a_value_type"].str.lower() == self.HIGH_VALUE_TYPE.lower()
        )
        stores = stores[high_value_mask]
        if self.RELEVANT_PRIVATE_DOMAIN_TYPES is not None:
            relevant = {t.strip().lower() for t in self.RELEVANT_PRIVATE_DOMAIN_TYPES}
            stores = stores[stores["private_domain_type"].str.lower().isin(relevant)]

        # Sales detail: normalise keys, remove NULL amounts, non-positive amounts and invalid dates.
        sales = self._sales_df.copy()
        sales = sales.assign(
            store_key=pd.to_numeric(sales["store_key"], errors="coerce"),
            amount=pd.to_numeric(sales["amount"], errors="coerce"),
            trans_date=pd.to_datetime(sales["trans_date"], errors="coerce"),
            biz_id=self._clean_text(sales["biz_id"]),
        )
        sales = sales[
            sales["store_key"].notna()
            & sales["amount"].notna()
            & sales["trans_date"].notna()
            & sales["biz_id"].notna()
        ].copy()
        sales["store_key"] = sales["store_key"].astype("int64")
        sales = sales[sales["amount"] > 0]

        warehouse = self._warehouse_df[["biz_id", "git_repo"]].copy()
        warehouse["biz_id"] = self._clean_text(warehouse["biz_id"])
        warehouse["git_repo"] = self._clean_text(warehouse["git_repo"])
        warehouse = warehouse.drop_duplicates("biz_id")

        # Join store dimension and sales detail via store_key.
        merged = sales.merge(stores, on="store_key", how="inner")
        # Remove transactions earlier than the store opening date.
        merged = merged[merged["trans_date"] >= merged["opening_date"]]
        # Join warehouse information via biz_id.
        merged = merged.merge(warehouse, on="biz_id", how="inner")

        # Deduplicate on composite key, keeping the first row after sorting by trans_date desc.
        merged = merged.sort_values("trans_date", ascending=False, kind="mergesort")
        merged = merged.drop_duplicates(subset=self.DEDUP_KEYS, keep="first")

        merged = merged.sort_values(["biz_id", "trans_date", "store_id"]).reset_index(drop=True)
        self._integrated = merged
        return merged.copy()

    # ------------------------------------------------------------- RFM metrics
    def calculate_rfm_metrics(self, df):
        if df is None or df.empty:
            return pd.DataFrame(columns=self.RFM_COLUMNS)

        work = df[["store_id", "trans_date", "amount"]].copy()
        work["trans_date"] = pd.to_datetime(work["trans_date"])
        now = pd.Timestamp(datetime.now())

        grouped = (
            work.groupby("store_id")
            .agg(
                first_date=("trans_date", "min"),
                last_date=("trans_date", "max"),
                txn_count=("amount", "size"),
                total_amount=("amount", "sum"),
            )
            .reset_index()
        )

        recency = (now - grouped["last_date"]).dt.days.clip(lower=0).astype(int)
        months = ((grouped["last_date"] - grouped["first_date"]).dt.days / 30).clip(lower=1)
        frequency = grouped["txn_count"] / months
        monetary = grouped["total_amount"] / months

        return pd.DataFrame(
            {
                "store_id": grouped["store_id"],
                "recency": recency.values,
                "frequency": frequency.astype(float).values,
                "monetary": monetary.astype(float).values,
            }
        )

    # ------------------------------------------------------ STL decomposition
    @staticmethod
    def _decompose(values, max_period):
        """Simplified STL-style decomposition.

        Returns (trend_slope, latest_seasonal, latest_residual).
        trend_slope is the per-month change of the trend component.
        """
        y = np.asarray(values, dtype=float)
        n = len(y)
        if n == 0:
            return 0.0, 0.0, 0.0

        if n < 4:
            trend = np.full(n, y.mean())
            seasonal = np.zeros(n)
        else:
            period = min(max_period, n // 2)
            window = period if period >= 2 else 3
            trend = pd.Series(y).rolling(window=window, center=True, min_periods=1).mean().to_numpy()
            seasonal = np.zeros(n)
            if period >= 2:
                detrended = y - trend
                idx = np.arange(n) % period
                phase_means = np.array([detrended[idx == p].mean() for p in range(period)])
                phase_means = phase_means - phase_means.mean()
                seasonal = phase_means[idx]

        residual = y - trend - seasonal
        slope = float(np.polyfit(np.arange(n), trend, 1)[0]) if n >= 2 else 0.0
        return slope, float(seasonal[-1]), float(residual[-1])

    def time_series_decomposition(self, df):
        cols = ["store_id", "trend", "seasonal", "residual"]
        if df is None or df.empty:
            return pd.DataFrame(columns=cols)

        work = df[["store_id", "trans_date", "amount"]].copy()
        work["trans_date"] = pd.to_datetime(work["trans_date"])
        work["month"] = work["trans_date"].dt.to_period("M").dt.to_timestamp()
        monthly = work.groupby(["store_id", "month"])["amount"].mean()

        rows = []
        for store_id, series in monthly.groupby(level=0):
            s = series.droplevel(0)
            full_index = pd.date_range(s.index.min(), s.index.max(), freq="MS")
            s = s.reindex(full_index, fill_value=0.0).astype(float)
            trend, seasonal, residual = self._decompose(s.to_numpy(), self.STL_MAX_PERIOD)
            rows.append(
                {"store_id": store_id, "trend": trend, "seasonal": seasonal, "residual": residual}
            )
        return pd.DataFrame(rows, columns=cols)

    # ------------------------------------------------------------ value tags
    def generate_value_tags(self, rfm_df, decomp_df):
        cols = ["store_id", "value_tag"]
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=cols)

        base = rfm_df[["store_id", "monetary"]].copy()
        if decomp_df is not None and not decomp_df.empty:
            base = base.merge(decomp_df[["store_id", "trend"]], on="store_id", how="left")
        else:
            base["trend"] = 0.0
        base["trend"] = base["trend"].fillna(0.0)

        denom = base["monetary"].abs().replace(0, np.nan)
        relative_trend = (base["trend"] / denom).fillna(0.0)

        tags = np.select(
            [relative_trend > self.TREND_THRESHOLD, relative_trend < -self.TREND_THRESHOLD],
            ["Growth High Value", "Potential High Value"],
            default="Stable High Value",
        )
        return pd.DataFrame({"store_id": base["store_id"].values, "value_tag": tags})

    # ------------------------------------------------------ RFM segmentation
    def rfm_segmentation(self, rfm_df):
        out = rfm_df.copy()
        r1, r2 = self.RECENCY_THRESHOLDS
        f1, f2 = self.FREQUENCY_THRESHOLDS
        m1, m2 = self.MONETARY_THRESHOLDS

        recency = out["recency"].astype(float)
        frequency = out["frequency"].astype(float)
        monetary = out["monetary"].astype(float)

        out["R_score"] = np.select([recency <= r1, recency <= r2], [3, 2], default=1).astype(int)
        out["F_score"] = np.select([frequency >= f2, frequency >= f1], [3, 2], default=1).astype(int)
        out["M_score"] = np.select([monetary >= m2, monetary >= m1], [3, 2], default=1).astype(int)

        out["segment"] = [
            self.SEGMENT_MAP[(r == 3, f == 3, m == 3)]
            for r, f, m in zip(out["R_score"], out["F_score"], out["M_score"])
        ]
        return out

    # ------------------------------------------------------------ statistics
    def segment_statistics(self, df):
        """Store-count and transaction-amount proportions per segment type."""
        cols = ["segment", "store_count", "store_ratio", "amount_total", "amount_ratio"]
        if df is None or df.empty:
            return pd.DataFrame(columns=cols)

        store_counts = df.groupby("segment")["store_id"].nunique()
        amount_totals = df.groupby("segment")["amount"].sum()
        total_stores = df["store_id"].nunique()
        total_amount = df["amount"].sum()

        result = pd.DataFrame(
            {
                "store_count": store_counts,
                "store_ratio": store_counts / total_stores if total_stores else 0.0,
                "amount_total": amount_totals,
                "amount_ratio": amount_totals / total_amount if total_amount else 0.0,
            }
        ).reset_index()
        return result.sort_values("store_count", ascending=False).reset_index(drop=True)

    # --------------------------------------------------------- full pipeline
    def process_all(self):
        self._check_loaded()
        base = self.data_integration()
        if base.empty:
            return pd.DataFrame(columns=self.PROCESSED_COLUMNS)

        metric_input = base[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(metric_input)
        decomp = self.time_series_decomposition(metric_input)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        result = base.merge(
            seg[["store_id", "recency", "frequency", "monetary", "segment"]],
            on="store_id",
            how="left",
        ).merge(tags, on="store_id", how="left")

        result["trans_date"] = pd.to_datetime(result["trans_date"])
        date_str = result["trans_date"].dt.strftime("%Y-%m-%d")
        # Repository URI referring to the warehouse, the store (key and ID) and the transaction date.
        result["detail_link"] = (
            "git://"
            + result["git_repo"].astype(str)
            + "/stores/"
            + result["store_key"].astype(str)
            + "-"
            + result["store_id"].astype(str)
            + "/transactions/"
            + date_str
        )

        result = result.sort_values(["biz_id", "trans_date", "store_id"]).reset_index(drop=True)
        self._processed = result
        return result[self.PROCESSED_COLUMNS].copy()
