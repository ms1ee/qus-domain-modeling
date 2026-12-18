"""Data integration, cleansing, feature engineering, RFM segmentation and pipeline."""

from datetime import datetime

import numpy as np
import pandas as pd


class DataProcessor:
    """Loads the simulated tables and runs the analytics pipeline."""

    VALID_A_VALUE_TYPES = ("High", "High Value")
    VALID_PRIVATE_DOMAIN_TYPES = ("Headquarters Direct", "Regional Focus")
    DEFAULT_BRAND_NAME = "Unknown Brand"

    STORE_COLUMNS = ["store_key", "store_id", "brand_name", "org_path",
                     "private_domain_type", "a_value_type", "opening_date"]
    SALES_COLUMNS = ["trans_date", "store_key", "amount", "biz_id"]
    WAREHOUSE_COLUMNS = ["biz_id", "git_repo"]

    # Configurable industry thresholds.
    # Recency is in weeks (lower is better); frequency is average monthly
    # transactions and monetary is average monthly transaction amount (higher is better).
    RFM_THRESHOLDS = {
        "recency_weeks": {"high": 4, "medium": 12},
        "frequency": {"high": 2, "medium": 1},
        "monetary": {"high": 1500.0, "medium": 500.0},
    }

    SEASONAL_PERIOD = 12
    TREND_WINDOW = 13
    STL_INNER_ITERATIONS = 2
    GROWTH_RATIO = 1.05
    STABLE_RATIO = 0.95

    # Key: (R is high, F is high, M is high) -> segment name
    SEGMENT_NAMES = {
        (True, True, True): "High-Value Customer",
        (False, True, True): "Important Retention Customer",
        (True, False, True): "Important Development Customer",
        (False, False, True): "Important Recovery Customer",
        (True, True, False): "General Value Customer",
        (False, True, False): "General Retained Customer",
        (True, False, False): "General New Customer",
        (False, False, False): "General Development Customer",
    }

    def __init__(self):
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None

    # ------------------------------------------------------------ loading
    def load_data(self, store_df, sales_df, warehouse_df):
        tables = [
            ("store_df", store_df, self.STORE_COLUMNS),
            ("sales_df", sales_df, self.SALES_COLUMNS),
            ("warehouse_df", warehouse_df, self.WAREHOUSE_COLUMNS),
        ]
        for name, df, required in tables:
            if df is None:
                raise ValueError(f"{name} must not be None")
            if not isinstance(df, pd.DataFrame):
                raise TypeError(f"{name} must be a pandas DataFrame")
            missing = [c for c in required if c not in df.columns]
            if missing:
                raise ValueError(f"{name} is missing columns: {missing}")
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()

    def _check_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise RuntimeError("No data loaded. Call load_data() first.")

    # ------------------------------------------------------- integration
    def data_integration(self):
        """Join store, sales and warehouse tables and filter high-value stores."""
        self._check_loaded()

        store = self.store_df.copy()
        brand = store["brand_name"].astype(object)
        brand = brand.where(brand.notna() & (brand.astype(str).str.strip() != ""), self.DEFAULT_BRAND_NAME)
        store["brand_name"] = brand

        mask = (
            store["a_value_type"].isin(self.VALID_A_VALUE_TYPES)
            & store["private_domain_type"].isin(self.VALID_PRIVATE_DOMAIN_TYPES)
        )
        store = store.loc[mask]

        warehouse = self.warehouse_df[["biz_id", "git_repo"]].drop_duplicates(subset=["biz_id"])

        joined = self.sales_df.merge(store, on="store_key", how="inner")
        joined = joined.merge(warehouse, on="biz_id", how="inner")
        return joined.reset_index(drop=True)

    # ---------------------------------------------------------- cleansing
    def _cleanse(self, df):
        """Remove NULL/invalid amounts, pre-opening transactions and duplicates."""
        if df.empty:
            return df.copy()
        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["opening_date"] = pd.to_datetime(data["opening_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")

        data = data[data["amount"].notna()]
        data = data[data["amount"] > 0]
        data = data[data["trans_date"].notna()]
        data = data[data["trans_date"] >= data["opening_date"]]

        # Keep the latest record for each (biz_id, trans_date, store_id) key.
        data = data.sort_values("trans_date", ascending=False, kind="mergesort")
        data = data.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")
        data = data.sort_values(["store_id", "trans_date"], kind="mergesort")
        return data.reset_index(drop=True)

    # ------------------------------------------------------------- helpers
    @staticmethod
    def _prepare_transactions(df):
        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        return data.dropna(subset=["store_id", "trans_date", "amount"])

    # ----------------------------------------------------------------- RFM
    def calculate_rfm_metrics(self, df):
        """One row per store: store_id, recency (days), frequency, monetary."""
        columns = ["store_id", "recency", "frequency", "monetary"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)
        data = self._prepare_transactions(df)
        if data.empty:
            return pd.DataFrame(columns=columns)

        now = pd.Timestamp(datetime.now())
        grouped = data.groupby("store_id").agg(
            first_date=("trans_date", "min"),
            last_date=("trans_date", "max"),
            tx_count=("amount", "size"),
            total_amount=("amount", "sum"),
        ).reset_index()

        span_days = (grouped["last_date"] - grouped["first_date"]).dt.days.to_numpy(dtype=float)
        months = np.maximum(span_days / 30.0, 1.0)
        recency = (now - grouped["last_date"]).dt.days.clip(lower=0).to_numpy()

        result = pd.DataFrame({
            "store_id": grouped["store_id"].to_numpy(),
            "recency": recency.astype(int),
            "frequency": grouped["tx_count"].to_numpy(dtype=float) / months,
            "monetary": grouped["total_amount"].to_numpy(dtype=float) / months,
        })
        return result.reset_index(drop=True)

    # ------------------------------------------------- STL decomposition
    @staticmethod
    def _loess_smooth(values, window):
        """Local linear (LOESS-style) smoother with tricube weights."""
        values = np.asarray(values, dtype=float)
        n = len(values)
        if n < 3:
            return values.copy()
        half = window // 2
        x = np.arange(n, dtype=float)
        out = np.empty(n)
        for i in range(n):
            lo = max(0, i - half)
            hi = min(n, i + half + 1)
            xs = x[lo:hi]
            ys = values[lo:hi]
            dist = np.abs(xs - i)
            maxd = max(dist.max(), 1.0)
            w = (1.0 - (dist / maxd) ** 3) ** 3
            w_sum = w.sum()
            if w_sum <= 0:
                out[i] = values[i]
                continue
            mx = (w * xs).sum() / w_sum
            my = (w * ys).sum() / w_sum
            var = (w * (xs - mx) ** 2).sum()
            if var < 1e-12:
                out[i] = my
            else:
                slope = (w * (xs - mx) * (ys - my)).sum() / var
                out[i] = my + slope * (i - mx)
        return out

    def _stl_components(self, y):
        """Simplified STL (additive): returns latest (trend, seasonal, residual)."""
        y = np.asarray(y, dtype=float)
        n = len(y)
        if n == 0:
            return 0.0, 0.0, 0.0
        if n == 1:
            return float(y[0]), 0.0, 0.0

        period = self.SEASONAL_PERIOD
        idx = np.arange(n)
        if n < 2 * period:
            # Not enough history for a seasonal cycle: linear trend only.
            slope, intercept = np.polyfit(idx.astype(float), y, 1)
            trend = slope * idx + intercept
            seasonal = np.zeros(n)
        else:
            trend = self._loess_smooth(y, self.TREND_WINDOW)
            seasonal = np.zeros(n)
            for _ in range(self.STL_INNER_ITERATIONS):
                detrended = y - trend
                pos_means = np.array([detrended[idx % period == k].mean() for k in range(period)])
                pos_means = pos_means - pos_means.mean()
                seasonal = pos_means[idx % period]
                deseasoned = y - seasonal
                trend = self._loess_smooth(deseasoned, self.TREND_WINDOW)
        residual = y - trend - seasonal
        return float(trend[-1]), float(seasonal[-1]), float(residual[-1])

    def time_series_decomposition(self, df):
        """One row per store: store_id, trend, seasonal, residual of monthly amounts."""
        columns = ["store_id", "trend", "seasonal", "residual"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)
        data = self._prepare_transactions(df)
        if data.empty:
            return pd.DataFrame(columns=columns)

        data["month"] = data["trans_date"].dt.to_period("M")
        rows = []
        for store_id, group in data.groupby("store_id"):
            monthly = group.groupby("month")["amount"].sum()
            full_range = pd.period_range(monthly.index.min(), monthly.index.max(), freq="M")
            series = monthly.reindex(full_range, fill_value=0.0).astype(float).to_numpy()
            trend, seasonal, residual = self._stl_components(series)
            rows.append({
                "store_id": store_id,
                "trend": trend,
                "seasonal": seasonal,
                "residual": residual,
            })
        return pd.DataFrame(rows, columns=columns)

    # ------------------------------------------------------------- tagging
    def generate_value_tags(self, rfm_df, decomp_df):
        """One row per store with value_tag derived from trend vs. monetary level."""
        columns = ["store_id", "value_tag"]
        if rfm_df is None or decomp_df is None or rfm_df.empty or decomp_df.empty:
            return pd.DataFrame(columns=columns)

        merged = rfm_df[["store_id", "monetary"]].merge(
            decomp_df[["store_id", "trend"]], on="store_id", how="inner"
        )
        if merged.empty:
            return pd.DataFrame(columns=columns)

        base = merged["monetary"].astype(float).where(merged["monetary"].astype(float) > 0)
        ratio = (merged["trend"].astype(float) / base).replace([np.inf, -np.inf], np.nan).fillna(1.0)
        tags = np.select(
            [ratio >= self.GROWTH_RATIO, ratio >= self.STABLE_RATIO],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return pd.DataFrame({"store_id": merged["store_id"].to_numpy(), "value_tag": tags})

    # --------------------------------------------------------- segmentation
    def rfm_segmentation(self, rfm_df):
        """Adds R_score, F_score, M_score (1-3) and segment to the RFM table."""
        columns = ["store_id", "recency", "frequency", "monetary",
                   "R_score", "F_score", "M_score", "segment"]
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=columns)

        df = rfm_df.copy().reset_index(drop=True)
        t = self.RFM_THRESHOLDS
        weeks = df["recency"].astype(float).to_numpy() / 7.0
        freq = df["frequency"].astype(float).to_numpy()
        mon = df["monetary"].astype(float).to_numpy()

        r_score = np.where(weeks <= t["recency_weeks"]["high"], 3,
                           np.where(weeks <= t["recency_weeks"]["medium"], 2, 1))
        f_score = np.where(freq >= t["frequency"]["high"], 3,
                           np.where(freq >= t["frequency"]["medium"], 2, 1))
        m_score = np.where(mon >= t["monetary"]["high"], 3,
                           np.where(mon >= t["monetary"]["medium"], 2, 1))

        segments = [
            self.SEGMENT_NAMES[(bool(r == 3), bool(f == 3), bool(m == 3))]
            for r, f, m in zip(r_score, f_score, m_score)
        ]
        df["R_score"] = r_score.astype(int)
        df["F_score"] = f_score.astype(int)
        df["M_score"] = m_score.astype(int)
        df["segment"] = segments
        return df[columns]

    @staticmethod
    def segment_statistics(df):
        """Store count and transaction amount proportions per segment type."""
        columns = ["segment", "store_count", "store_ratio", "amount_total", "amount_ratio"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)
        total_stores = df["store_id"].nunique()
        total_amount = float(pd.to_numeric(df["amount"], errors="coerce").sum())
        stats = df.groupby("segment").agg(
            store_count=("store_id", "nunique"),
            amount_total=("amount", "sum"),
        ).reset_index()
        stats["store_ratio"] = stats["store_count"] / total_stores if total_stores else 0.0
        stats["amount_ratio"] = stats["amount_total"] / total_amount if total_amount else 0.0
        return stats[columns].sort_values("store_count", ascending=False).reset_index(drop=True)

    # ---------------------------------------------------------- pipeline
    def process_all(self):
        """Run the full pipeline; one row per cleansed transaction."""
        self._check_loaded()
        columns = [
            "store_key", "store_id", "brand_name", "org_path", "private_domain_type",
            "a_value_type", "opening_date", "trans_date", "amount", "biz_id", "git_repo",
            "recency", "frequency", "monetary", "segment", "value_tag", "detail_link",
        ]

        cleaned = self._cleanse(self.data_integration())
        if cleaned.empty:
            return pd.DataFrame(columns=columns)

        rfm_source = cleaned[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(rfm_source)
        decomp = self.time_series_decomposition(rfm_source)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)[["store_id", "recency", "frequency", "monetary", "segment"]]

        result = cleaned.merge(seg, on="store_id", how="left")
        result = result.merge(tags, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        result["detail_link"] = (
            "repo://" + result["git_repo"].astype(str)
            + "/detail?store_id=" + result["store_id"].astype(str)
            + "&date=" + result["trans_date"].dt.strftime("%Y-%m-%d")
        )
        return result[columns].reset_index(drop=True)
