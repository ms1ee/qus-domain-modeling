"""Data cleansing, feature engineering, RFM segmentation and time-series decomposition."""

from datetime import datetime

import numpy as np
import pandas as pd


class DataProcessor:
    """Runs the analytics pipeline on the loaded store, sales and warehouse tables."""

    TARGET_VALUE_TYPE = "High Value"
    TARGET_PRIVATE_DOMAIN_TYPES = ("Headquarters Direct", "Regional Focus")
    DEFAULT_BRAND = "Unknown Brand"
    DEFAULT_GIT_REPO = "UNKNOWN"

    # Configurable RFM thresholds (industry-style tiers).
    RECENCY_HIGH_DAYS = 30      # recency <= 30 days   -> score 3
    RECENCY_MID_DAYS = 90       # recency <= 90 days   -> score 2
    FREQUENCY_HIGH = 1.0        # >= 1 transaction/month -> score 3
    FREQUENCY_MID = 0.5         # >= 0.5 transaction/month -> score 2
    MONETARY_HIGH = 2000.0      # >= 2000 average monthly amount -> score 3
    MONETARY_MID = 500.0        # >= 500 average monthly amount -> score 2

    # Time-series decomposition and value tags.
    STL_PERIOD = 12
    GROWTH_RATIO = 1.05
    STABLE_RATIO = 0.95

    SEGMENTS = (
        "High-Value Customer",
        "Important Retention Customer",
        "Important Development Customer",
        "Important Recovery Customer",
        "General Value Customer",
        "General Retained Customer",
        "General Development Customer",
        "General New Customer",
    )

    # Key: (recency_high, frequency_high, monetary_high), 1 = score 3.
    SEGMENT_MAP = {
        (1, 1, 1): "High-Value Customer",
        (0, 1, 1): "Important Retention Customer",
        (1, 0, 1): "Important Development Customer",
        (0, 0, 1): "Important Recovery Customer",
        (1, 1, 0): "General Value Customer",
        (0, 1, 0): "General Retained Customer",
        (1, 0, 0): "General Development Customer",
        (0, 0, 0): "General New Customer",
    }

    PROCESSED_COLUMNS = [
        "store_key", "store_id", "brand_name", "org_path", "private_domain_type",
        "a_value_type", "opening_date", "biz_id", "trans_date", "amount", "git_repo",
        "recency", "frequency", "monetary", "segment", "value_tag", "detail_link",
    ]

    def __init__(self):
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None
        self.integrated_df = None
        self.rfm_df = None
        self.decomp_df = None
        self.tags_df = None
        self.segment_df = None
        self.processed_df = None

    # ------------------------------------------------------------------ loading
    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy() if store_df is not None else pd.DataFrame()
        self.sales_df = sales_df.copy() if sales_df is not None else pd.DataFrame()
        self.warehouse_df = warehouse_df.copy() if warehouse_df is not None else pd.DataFrame()
        self.integrated_df = None
        self.processed_df = None

    def _check_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise RuntimeError("No data loaded. Call load_data() first.")

    # ------------------------------------------------------- integration/cleaning
    def data_integration(self):
        """Filter, cleanse, join and deduplicate the loaded tables."""
        self._check_loaded()

        # Store dimension: fill missing brand, keep High Value stores in target domains.
        stores = self.store_df.copy()
        stores["brand_name"] = stores["brand_name"].replace("", np.nan).fillna(self.DEFAULT_BRAND)
        mask = (
            (stores["a_value_type"] == self.TARGET_VALUE_TYPE)
            & (stores["private_domain_type"].isin(self.TARGET_PRIVATE_DOMAIN_TYPES))
        )
        stores = stores.loc[mask].copy()
        stores["opening_date"] = pd.to_datetime(stores["opening_date"], errors="coerce")

        # Sales detail: remove NULL amounts, non-positive amounts and invalid dates.
        sales = self.sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales.dropna(subset=["amount", "trans_date"])
        sales = sales.loc[sales["amount"] > 0].copy()

        # Link sales with stores via store_key.
        merged = sales.merge(stores, on="store_key", how="inner")
        # Outlier filter: transactions before store opening date.
        merged = merged.loc[merged["trans_date"] >= merged["opening_date"]].copy()

        # Link sales with warehouses via biz_id.
        warehouses = self.warehouse_df.drop_duplicates(subset=["biz_id"])
        merged = merged.merge(warehouses, on="biz_id", how="left")
        merged["git_repo"] = merged["git_repo"].fillna(self.DEFAULT_GIT_REPO)

        # Deduplicate on biz_id + trans_date + store_id, keeping latest (desc sort, first row).
        merged = merged.sort_values("trans_date", ascending=False, kind="mergesort")
        merged = merged.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")
        merged = merged.sort_values(["biz_id", "trans_date", "store_id"]).reset_index(drop=True)

        self.integrated_df = merged
        return merged.copy()

    @staticmethod
    def _prepare_sales(df):
        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce").fillna(0.0)
        return data.dropna(subset=["trans_date"])

    # ------------------------------------------------------------------- RFM
    def calculate_rfm_metrics(self, df):
        """One row per store: store_id, recency (days), frequency and monetary (monthly averages)."""
        columns = ["store_id", "recency", "frequency", "monetary"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)
        data = self._prepare_sales(df)
        if data.empty:
            return pd.DataFrame(columns=columns)

        now = datetime.now()
        grouped = data.groupby("store_id").agg(
            first_date=("trans_date", "min"),
            last_date=("trans_date", "max"),
            txn_count=("amount", "size"),
            total_amount=("amount", "sum"),
        ).reset_index()

        span_days = (grouped["last_date"] - grouped["first_date"]).dt.days.to_numpy(dtype=float)
        months = np.maximum(span_days / 30.0, 1.0)
        recency = (now - grouped["last_date"]).dt.days.to_numpy()

        result = pd.DataFrame(
            {
                "store_id": grouped["store_id"].to_numpy(),
                "recency": recency.astype(int),
                "frequency": grouped["txn_count"].to_numpy(dtype=float) / months,
                "monetary": grouped["total_amount"].to_numpy(dtype=float) / months,
            }
        )
        self.rfm_df = result
        return result

    # ------------------------------------------------------ time-series decomposition
    def time_series_decomposition(self, df):
        """One row per store with trend, seasonal and residual of the monthly amount series.

        Implements an STL-style additive decomposition (iterative seasonal subseries
        means and moving-average trend smoothing) using only numpy and pandas.
        """
        columns = ["store_id", "trend", "seasonal", "residual"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)
        data = self._prepare_sales(df)
        if data.empty:
            return pd.DataFrame(columns=columns)

        data["month"] = data["trans_date"].dt.to_period("M")
        monthly = data.groupby(["store_id", "month"])["amount"].sum().reset_index()

        rows = []
        for store_id, grp in monthly.groupby("store_id"):
            grp = grp.sort_values("month")
            full = pd.period_range(grp["month"].min(), grp["month"].max(), freq="M")
            series = pd.Series(
                grp["amount"].to_numpy(dtype=float),
                index=pd.PeriodIndex(grp["month"]),
            ).reindex(full)
            series = series.interpolate(method="linear").bfill().ffill()
            values = series.to_numpy(dtype=float)
            moy = np.asarray(full.month) - 1

            trend, seasonal, residual = self._decompose(values, moy)
            rows.append(
                {
                    "store_id": store_id,
                    "trend": float(trend[-1]),
                    "seasonal": float(seasonal[-1]),
                    "residual": float(residual[-1]),
                }
            )

        result = pd.DataFrame(rows, columns=columns)
        self.decomp_df = result
        return result

    def _decompose(self, y, moy):
        n = len(y)
        period = self.STL_PERIOD
        window = 3 if n < 2 * period else 5
        seasonal = np.zeros(n)
        trend = self._moving_average(y, window)

        if n >= 2 * period:
            for _ in range(2):
                detrended = y - trend
                sums = np.bincount(moy, weights=detrended, minlength=period)
                counts = np.bincount(moy, minlength=period)
                means = np.divide(
                    sums, counts, out=np.zeros(period, dtype=float), where=counts > 0
                )
                means = means - means.mean()
                seasonal = means[moy]
                trend = self._moving_average(y - seasonal, window)

        residual = y - trend - seasonal
        return trend, seasonal, residual

    @staticmethod
    def _moving_average(values, window):
        w = max(1, min(window, len(values)))
        return (
            pd.Series(values)
            .rolling(window=w, center=True, min_periods=1)
            .mean()
            .to_numpy(dtype=float)
        )

    # ------------------------------------------------------------- value tags
    def generate_value_tags(self, rfm_df, decomp_df):
        """One row per store with value_tag based on trend-to-monetary ratio."""
        columns = ["store_id", "value_tag"]
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=columns)

        monetary = rfm_df["monetary"].astype(float).to_numpy()
        if decomp_df is not None and not decomp_df.empty:
            trend_map = decomp_df.set_index("store_id")["trend"].astype(float)
        else:
            trend_map = pd.Series(dtype=float)
        trend = rfm_df["store_id"].map(trend_map).astype(float).fillna(
            pd.Series(monetary, index=rfm_df.index)
        ).to_numpy()

        ratio = np.zeros(len(monetary), dtype=float)
        np.divide(trend, monetary, out=ratio, where=monetary > 0)

        tags = np.select(
            [ratio >= self.GROWTH_RATIO, ratio >= self.STABLE_RATIO],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return pd.DataFrame(
            {"store_id": rfm_df["store_id"].to_numpy(), "value_tag": tags}
        )

    # ------------------------------------------------------------ segmentation
    def rfm_segmentation(self, rfm_df):
        """Adds R_score, F_score, M_score (1-3) and segment to the RFM table."""
        columns = list(rfm_df.columns) if rfm_df is not None else []
        columns = columns + [c for c in ["R_score", "F_score", "M_score", "segment"] if c not in columns]
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=columns)

        out = rfm_df.copy().reset_index(drop=True)
        rec = out["recency"].astype(float).to_numpy()
        freq = out["frequency"].astype(float).to_numpy()
        mon = out["monetary"].astype(float).to_numpy()

        r = np.select(
            [rec <= self.RECENCY_HIGH_DAYS, rec <= self.RECENCY_MID_DAYS], [3, 2], default=1
        )
        f = np.select(
            [freq >= self.FREQUENCY_HIGH, freq >= self.FREQUENCY_MID], [3, 2], default=1
        )
        m = np.select(
            [mon >= self.MONETARY_HIGH, mon >= self.MONETARY_MID], [3, 2], default=1
        )

        keys = [(int(a == 3), int(b == 3), int(c == 3)) for a, b, c in zip(r, f, m)]
        out["R_score"] = r.astype(int)
        out["F_score"] = f.astype(int)
        out["M_score"] = m.astype(int)
        out["segment"] = [self.SEGMENT_MAP[k] for k in keys]
        self.segment_df = out
        return out

    @staticmethod
    def segment_statistics(processed_df):
        """Store-count and amount-contribution proportions for each segment type."""
        columns = ["segment", "store_count", "store_ratio", "amount_total", "amount_ratio"]
        if processed_df is None or processed_df.empty:
            return pd.DataFrame(
                [[s, 0, 0.0, 0.0, 0.0] for s in DataProcessor.SEGMENTS], columns=columns
            )

        stores = processed_df.drop_duplicates(subset=["store_id"])
        store_counts = stores["segment"].value_counts()
        amounts = processed_df.groupby("segment")["amount"].sum()
        total_stores = max(len(stores), 1)
        total_amount = float(processed_df["amount"].sum())
        total_amount = total_amount if total_amount != 0 else 1.0

        rows = []
        for seg in DataProcessor.SEGMENTS:
            sc = int(store_counts.get(seg, 0))
            amt = float(amounts.get(seg, 0.0))
            rows.append(
                [seg, sc, sc / total_stores, amt, amt / total_amount]
            )
        return pd.DataFrame(rows, columns=columns)

    # ---------------------------------------------------------------- pipeline
    def process_all(self):
        """Run the whole pipeline; returns one row per transaction."""
        integrated = self.data_integration()
        if integrated.empty:
            return pd.DataFrame(columns=self.PROCESSED_COLUMNS)

        metrics_src = integrated[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(metrics_src)
        decomp = self.time_series_decomposition(metrics_src)
        tags = self.generate_value_tags(rfm, decomp)
        segmented = self.rfm_segmentation(rfm)

        rfm_cols = segmented[["store_id", "recency", "frequency", "monetary", "segment"]]
        result = integrated.merge(rfm_cols, on="store_id", how="left")
        result = result.merge(tags, on="store_id", how="left")

        result["trans_date"] = pd.to_datetime(result["trans_date"])
        result["detail_link"] = (
            "repo://" + result["git_repo"].astype(str)
            + "/detail?store_id=" + result["store_id"].astype(str)
            + "&date=" + result["trans_date"].dt.strftime("%Y-%m-%d")
        )
        result = result.reset_index(drop=True)
        self.processed_df = result
        return result.copy()
