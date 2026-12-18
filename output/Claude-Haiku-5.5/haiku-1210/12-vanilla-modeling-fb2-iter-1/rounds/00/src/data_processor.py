"""Data integration, cleansing, feature engineering, RFM segmentation and pipeline."""

from datetime import datetime

import numpy as np
import pandas as pd


HIGH_VALUE_TYPE = "High Value"
ALLOWED_PRIVATE_DOMAIN_TYPES = ("Headquarters Direct", "Regional Focus")
DEFAULT_BRAND = "Unknown Brand"
DEDUP_KEYS = ["biz_id", "trans_date", "store_id"]
RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
DECOMP_COLUMNS = ["store_id", "trend", "seasonal", "residual"]
TAG_COLUMNS = ["store_id", "value_tag"]
SEGMENT_COLUMNS = RFM_COLUMNS + ["R_score", "F_score", "M_score", "segment"]

# Keys: (R is high, F is high, M is high) where "high" means score 3.
SEGMENT_MAP = {
    (True, True, True): "High-Value Customer",
    (False, True, True): "Important Retention Customer",
    (True, False, True): "Important Development Customer",
    (False, False, True): "Important Recovery Customer",
    (True, True, False): "General Value Customer",
    (False, True, False): "General Retained Customer",
    (True, False, False): "General New Customer",
    (False, False, False): "General Development Customer",
}


class DataProcessor:
    """Runs the cleansing, feature engineering and segmentation pipeline."""

    DEFAULT_THRESHOLDS = {
        # recency in days: <= high -> score 3, <= low -> score 2, otherwise 1 (lower is better)
        "recency": {"high": 30.0, "low": 90.0},
        # average monthly transactions: >= high -> 3, >= low -> 2, otherwise 1
        "frequency": {"high": 4.0, "low": 2.0},
        # average monthly transaction amount: >= high -> 3, >= low -> 2, otherwise 1
        "monetary": {"high": 5000.0, "low": 1500.0},
    }

    def __init__(
        self,
        thresholds=None,
        stl_period=12,
        stl_iterations=2,
        growth_threshold=0.05,
        potential_recency_days=180,
    ):
        self.thresholds = {dim: dict(cfg) for dim, cfg in self.DEFAULT_THRESHOLDS.items()}
        if thresholds:
            for dim, cfg in thresholds.items():
                self.thresholds.setdefault(dim, {}).update(cfg)
        self.stl_period = int(stl_period)
        self.stl_iterations = int(stl_iterations)
        self.growth_threshold = float(growth_threshold)
        self.potential_recency_days = float(potential_recency_days)

        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None
        self.processed_df = None

    # ------------------------------------------------------------------ #
    # Loading
    # ------------------------------------------------------------------ #
    def load_data(self, store_df, sales_df, warehouse_df):
        if store_df is None or sales_df is None or warehouse_df is None:
            raise ValueError("store_df, sales_df and warehouse_df must all be provided")
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()
        self.processed_df = None

    def _check_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise RuntimeError("Data has not been loaded. Call load_data() first.")

    # ------------------------------------------------------------------ #
    # Integration and cleansing
    # ------------------------------------------------------------------ #
    @staticmethod
    def _fill_brand(series):
        text = series.astype(str).str.strip()
        mask = series.isna() | text.eq("") | text.eq("nan")
        return series.where(~mask, DEFAULT_BRAND)

    def data_integration(self):
        """Join, cleanse, filter and deduplicate the loaded tables."""
        self._check_loaded()

        # Store dimension: fill brand, keep High Value stores with allowed private domain types.
        stores = self.store_df.copy()
        stores["brand_name"] = self._fill_brand(stores["brand_name"])
        stores = stores[
            (stores["a_value_type"] == HIGH_VALUE_TYPE)
            & (stores["private_domain_type"].isin(ALLOWED_PRIVATE_DOMAIN_TYPES))
        ]
        stores = stores.drop_duplicates(subset=["store_key"])
        stores["opening_date"] = pd.to_datetime(stores["opening_date"])

        # Sales detail: remove NULL amounts and non-positive amounts.
        sales = self.sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"])
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales.dropna(subset=["amount"])
        sales = sales[sales["amount"] > 0]

        # Warehouse information: one row per business group.
        warehouse = self.warehouse_df[["biz_id", "git_repo"]].drop_duplicates(subset=["biz_id"])

        # Join store dimension and sales via store_key.
        df = sales.merge(stores, on="store_key", how="inner")
        # Remove transactions earlier than the store opening date.
        df = df[df["trans_date"] >= df["opening_date"]]
        # Join with warehouse information via biz_id.
        df = df.merge(warehouse, on="biz_id", how="inner")

        # Deduplicate on biz_id + trans_date + store_id, keeping the latest record.
        df = df.sort_values("trans_date", ascending=False, kind="mergesort")
        df = df.drop_duplicates(subset=DEDUP_KEYS, keep="first")
        df = df.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort")
        return df.reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # Feature engineering
    # ------------------------------------------------------------------ #
    @staticmethod
    def _prepare_amount_frame(df):
        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        return data.dropna(subset=["amount"])

    def calculate_rfm_metrics(self, df):
        """Return one row per store: store_id, recency, frequency, monetary."""
        if df is None or df.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        data = self._prepare_amount_frame(df)
        now = datetime.now()
        rows = []
        for store_id, group in data.groupby("store_id"):
            first = group["trans_date"].min()
            last = group["trans_date"].max()
            recency = max(int((now - last).days), 0)
            months = max((last - first).days / 30.0, 1.0)
            frequency = len(group) / months
            monetary = float(group["amount"].sum()) / months
            rows.append(
                {
                    "store_id": store_id,
                    "recency": recency,
                    "frequency": float(frequency),
                    "monetary": float(monetary),
                }
            )
        return pd.DataFrame(rows, columns=RFM_COLUMNS)

    def _stl_decompose(self, y):
        """
        Simplified STL-style decomposition (numpy/pandas only).
        Returns trend, seasonal and residual arrays of the same length as y.
        """
        y = np.asarray(y, dtype=float)
        n = len(y)
        seasonal = np.zeros(n)
        if n < 4:
            trend = np.full(n, y.mean())
            residual = y - trend - seasonal
            return trend, seasonal, residual

        period = max(2, min(self.stl_period, n // 2))
        trend = np.full(n, y.mean())
        for _ in range(max(1, self.stl_iterations)):
            deseasonal = y - seasonal
            trend = (
                pd.Series(deseasonal)
                .rolling(window=period, center=True, min_periods=1)
                .mean()
                .to_numpy()
            )
            detrended = y - trend
            pattern = np.array([detrended[p::period].mean() for p in range(period)])
            pattern = pattern - pattern.mean()
            seasonal = pattern[np.arange(n) % period]
        residual = y - trend - seasonal
        return trend, seasonal, residual

    def time_series_decomposition(self, df):
        """
        Decompose each store's monthly transaction amount series.
        Returns one row per store: store_id, trend, seasonal, residual.
        trend: relative growth rate of the trend component (last vs first months);
        seasonal / residual: most recent component values.
        """
        if df is None or df.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)

        data = self._prepare_amount_frame(df)
        rows = []
        for store_id, group in data.groupby("store_id"):
            monthly = (
                group.sort_values("trans_date")
                .set_index("trans_date")["amount"]
                .sort_index()
                .resample("MS")
                .sum()
            )
            values = monthly.to_numpy(dtype=float)
            if len(values) == 0:
                continue
            trend, seasonal, residual = self._stl_decompose(values)
            k = min(3, len(trend))
            first = float(trend[:k].mean())
            last = float(trend[-k:].mean())
            growth = (last - first) / abs(first) if abs(first) > 1e-9 else 0.0
            rows.append(
                {
                    "store_id": store_id,
                    "trend": float(growth),
                    "seasonal": float(seasonal[-1]),
                    "residual": float(residual[-1]),
                }
            )
        return pd.DataFrame(rows, columns=DECOMP_COLUMNS)

    def generate_value_tags(self, rfm_df, decomp_df):
        """Create value_tag per store from RFM recency and STL trend growth."""
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=TAG_COLUMNS)

        base = rfm_df[["store_id", "recency"]].copy()
        if decomp_df is not None and not decomp_df.empty:
            base = base.merge(decomp_df[["store_id", "trend"]], on="store_id", how="left")
        else:
            base["trend"] = 0.0
        trend = pd.to_numeric(base["trend"], errors="coerce").fillna(0.0).to_numpy()
        recency = pd.to_numeric(base["recency"], errors="coerce").fillna(0.0).to_numpy()

        thr = self.growth_threshold
        pot_days = self.potential_recency_days
        conditions = [
            (trend > thr) & (recency <= pot_days),
            (trend < -thr) | (recency > pot_days),
        ]
        choices = ["Growth High Value", "Potential High Value"]
        base["value_tag"] = np.select(conditions, choices, default="Stable High Value")
        return base[TAG_COLUMNS].reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # RFM segmentation
    # ------------------------------------------------------------------ #
    def _tier_score(self, values, dim, lower_is_better):
        cfg = self.thresholds[dim]
        v = np.asarray(values, dtype=float)
        if lower_is_better:
            high = v <= cfg["high"]
            mid = v <= cfg["low"]
        else:
            high = v >= cfg["high"]
            mid = v >= cfg["low"]
        return np.where(high, 3, np.where(mid, 2, 1)).astype(int)

    def rfm_segmentation(self, rfm_df):
        """Add R/F/M scores (1-3) and the 8-way segment label."""
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=SEGMENT_COLUMNS)

        df = rfm_df[RFM_COLUMNS].copy().reset_index(drop=True)
        df["R_score"] = self._tier_score(df["recency"], "recency", lower_is_better=True)
        df["F_score"] = self._tier_score(df["frequency"], "frequency", lower_is_better=False)
        df["M_score"] = self._tier_score(df["monetary"], "monetary", lower_is_better=False)
        df["segment"] = [
            SEGMENT_MAP[(bool(r == 3), bool(f == 3), bool(m == 3))]
            for r, f, m in zip(df["R_score"], df["F_score"], df["M_score"])
        ]
        return df[SEGMENT_COLUMNS]

    def segment_statistics(self, df=None):
        """Store count proportion and amount contribution proportion per segment."""
        columns = [
            "segment_type",
            "store_count",
            "store_count_proportion",
            "amount",
            "amount_contribution_proportion",
        ]
        source = self.processed_df if df is None else df
        if source is None or source.empty:
            return pd.DataFrame(columns=columns)

        total_stores = source["store_id"].nunique()
        total_amount = float(pd.to_numeric(source["amount"], errors="coerce").sum())
        stats = (
            source.groupby("segment")
            .agg(store_count=("store_id", "nunique"), amount=("amount", "sum"))
            .reset_index()
            .rename(columns={"segment": "segment_type"})
        )
        stats["store_count_proportion"] = stats["store_count"] / max(total_stores, 1)
        stats["amount_contribution_proportion"] = (
            stats["amount"] / total_amount if total_amount else 0.0
        )
        return stats[columns].sort_values("store_count", ascending=False).reset_index(drop=True)

    def filter_by_segment(self, segment, df=None):
        """Return rows of processed data whose segment matches (case-insensitive)."""
        source = self.processed_df if df is None else df
        if source is None or source.empty:
            return pd.DataFrame(columns=source.columns if source is not None else [])
        mask = source["segment"].astype(str).str.lower() == str(segment).strip().lower()
        return source[mask].reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # Pipeline
    # ------------------------------------------------------------------ #
    def process_all(self):
        """Run the whole pipeline; returns one row per transaction."""
        self._check_loaded()
        df = self.data_integration()

        result_columns = (
            list(df.columns)
            + ["recency", "frequency", "monetary", "segment", "value_tag",
               "trend", "seasonal", "residual", "detail_link"]
        )
        if df.empty:
            self.processed_df = pd.DataFrame(columns=result_columns)
            return self.processed_df

        base = df[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(base)
        decomp = self.time_series_decomposition(base)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        result = df.merge(
            seg[["store_id", "recency", "frequency", "monetary", "segment"]],
            on="store_id",
            how="left",
        )
        result = result.merge(tags, on="store_id", how="left")
        result = result.merge(decomp, on="store_id", how="left")

        result["trans_date"] = pd.to_datetime(result["trans_date"])
        result["detail_link"] = (
            "repo://"
            + result["git_repo"].astype(str)
            + "/detail?store_id="
            + result["store_id"].astype(str)
            + "&date="
            + result["trans_date"].dt.strftime("%Y-%m-%d")
        )
        result = result.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort")
        self.processed_df = result.reset_index(drop=True)
        return self.processed_df
