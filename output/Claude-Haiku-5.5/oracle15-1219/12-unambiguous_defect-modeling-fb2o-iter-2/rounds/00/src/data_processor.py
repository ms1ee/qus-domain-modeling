"""Data integration, cleansing, feature engineering and RFM segmentation."""

import numpy as np
import pandas as pd
from datetime import datetime

HIGH_VALUE_TYPE = "High Value"
RELEVANT_PRIVATE_DOMAIN_TYPES = ["Community Group", "Mini Program", "Official Account", "App Member"]
DEFAULT_BRAND = "Unknown Brand"
DEFAULT_REPO = "unknown-repo"
STL_PERIOD = 12

# Configurable RFM thresholds (industry-style tiering).
# recency: days since last transaction, smaller is better.
# frequency: average monthly transactions, larger is better.
# monetary: average monthly transaction amount, larger is better.
RFM_THRESHOLDS = {
    "recency": {"high": 90, "medium": 180},
    "frequency": {"high": 1.0, "medium": 0.5},
    "monetary": {"high": 800.0, "medium": 300.0},
}

# Keys: (R is high, F is high, M is high)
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

RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
DECOMP_COLUMNS = ["store_id", "trend", "seasonal", "residual"]
TAG_COLUMNS = ["store_id", "value_tag"]
STAT_COLUMNS = [
    "segment",
    "store_count",
    "store_count_proportion",
    "amount",
    "amount_contribution_proportion",
]
PROCESSED_EXTRA_COLUMNS = ["recency", "frequency", "monetary", "segment", "value_tag", "detail_link"]


class DataProcessor:
    """Runs the full cleansing, feature engineering and segmentation pipeline."""

    def __init__(self):
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None

    def load_data(self, store_df, sales_df, warehouse_df):
        for name, df in (("store_df", store_df), ("sales_df", sales_df), ("warehouse_df", warehouse_df)):
            if not isinstance(df, pd.DataFrame):
                raise TypeError(f"{name} must be a pandas DataFrame")
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()

    def _require_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise RuntimeError("Data has not been loaded; call load_data first")

    # ------------------------------------------------------------------ #
    # 2.1 / 2.2 Integration and cleansing
    # ------------------------------------------------------------------ #
    def data_integration(self):
        """Join, cleanse, filter and deduplicate the loaded tables."""
        self._require_loaded()

        # Store dimension: fill missing brand names.
        store = self.store_df.copy()
        brand = store["brand_name"].astype(object)
        brand = brand.where(brand.notna() & (brand.astype(str).str.strip() != ""), DEFAULT_BRAND)
        store["brand_name"] = brand
        store["opening_date"] = pd.to_datetime(store["opening_date"])

        # Sales detail: drop NULL amounts, normalise types.
        sales = self.sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"])
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales.dropna(subset=["amount"])

        # Join store <-> sales via store_key.
        joined = store.merge(sales, on="store_key", how="inner", suffixes=("", "_sales"))
        if "store_id_sales" in joined.columns:
            joined = joined.drop(columns=["store_id_sales"])

        # Join sales <-> warehouse via biz_id.
        warehouse = self.warehouse_df.drop_duplicates(subset=["biz_id"])
        joined = joined.merge(warehouse, on="biz_id", how="left")
        joined["git_repo"] = joined["git_repo"].fillna(DEFAULT_REPO)

        # Conditional filtering: high-value stores of relevant private domain types.
        mask = (
            (joined["a_value_type"].astype(str).str.strip() == HIGH_VALUE_TYPE)
            & (joined["private_domain_type"].isin(RELEVANT_PRIVATE_DOMAIN_TYPES))
        )
        joined = joined[mask]

        # Outlier removal: non-positive amounts or transactions before opening.
        joined = joined[(joined["amount"] > 0) & (joined["trans_date"] >= joined["opening_date"])]

        # Deduplication on biz_id + trans_date + store_id, keeping the latest by trans_date.
        joined = joined.sort_values("trans_date", ascending=False, kind="mergesort")
        joined = joined.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")

        joined = joined.sort_values(["store_id", "trans_date"], kind="mergesort").reset_index(drop=True)
        return joined

    # ------------------------------------------------------------------ #
    # 2.3 Feature engineering
    # ------------------------------------------------------------------ #
    def calculate_rfm_metrics(self, df):
        """Compute per-store recency (days), frequency and monetary (monthly averages)."""
        if df is None or df.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"])
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")

        agg = (
            d.groupby("store_id")
            .agg(
                first_date=("trans_date", "min"),
                last_date=("trans_date", "max"),
                tx_count=("amount", "size"),
                total_amount=("amount", "sum"),
            )
            .reset_index()
        )

        now = pd.Timestamp(datetime.now().date())
        span_months = ((agg["last_date"] - agg["first_date"]).dt.days / 30.0).clip(lower=1.0)
        recency = (now - agg["last_date"]).dt.days.clip(lower=0).astype(int)

        return pd.DataFrame(
            {
                "store_id": agg["store_id"].astype(str),
                "recency": recency.to_numpy(),
                "frequency": (agg["tx_count"] / span_months).astype(float).to_numpy(),
                "monetary": (agg["total_amount"] / span_months).astype(float).to_numpy(),
            },
            columns=RFM_COLUMNS,
        )

    @staticmethod
    def _stl_like(values):
        """Simplified STL-style decomposition (moving-average inner loop).

        Returns the last-point (trend, seasonal, residual) values.
        Seasonality (period 12) is only estimated when at least two full periods exist.
        """
        y = np.asarray(values, dtype=float)
        n = len(y)
        if n == 0:
            return 0.0, 0.0, 0.0
        if n == 1:
            return float(y[0]), 0.0, 0.0

        use_seasonal = n >= 2 * STL_PERIOD
        window = STL_PERIOD if use_seasonal else 3
        seasonal = np.zeros(n)
        trend = pd.Series(y).rolling(window, center=True, min_periods=1).mean().to_numpy()

        if use_seasonal:
            positions = np.arange(n) % STL_PERIOD
            for _ in range(2):
                detrended = y - trend
                profile = np.array(
                    [detrended[positions == p].mean() for p in range(STL_PERIOD)]
                )
                profile = profile - profile.mean()
                seasonal = profile[positions]
                deseasonal = y - seasonal
                trend = pd.Series(deseasonal).rolling(window, center=True, min_periods=1).mean().to_numpy()

        residual = y - trend - seasonal
        return float(trend[-1]), float(seasonal[-1]), float(residual[-1])

    def time_series_decomposition(self, df):
        """Decompose each store's monthly transaction amount series."""
        if df is None or df.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)

        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"])
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")
        d["month"] = d["trans_date"].dt.to_period("M")
        monthly = d.groupby(["store_id", "month"])["amount"].sum()

        rows = []
        for store_id, series in monthly.groupby(level=0):
            s = series.droplevel(0)
            full_index = pd.period_range(s.index.min(), s.index.max(), freq="M")
            s = s.reindex(full_index, fill_value=0.0)
            trend, seasonal, residual = self._stl_like(s.to_numpy())
            rows.append(
                {
                    "store_id": str(store_id),
                    "trend": trend,
                    "seasonal": seasonal,
                    "residual": residual,
                }
            )
        return pd.DataFrame(rows, columns=DECOMP_COLUMNS)

    def generate_value_tags(self, rfm_df, decomp_df):
        """Label each store with a high-value attribute tag from RFM and STL trend."""
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=TAG_COLUMNS)

        base = rfm_df[["store_id", "monetary"]].copy()
        if decomp_df is not None and not decomp_df.empty:
            base = base.merge(decomp_df[["store_id", "trend"]], on="store_id", how="left")
        else:
            base["trend"] = np.nan

        monetary = base["monetary"].astype(float)
        trend = base["trend"].astype(float).fillna(monetary)
        safe_monetary = monetary.where(monetary > 0, np.nan)
        ratio = (trend / safe_monetary).fillna(1.0).to_numpy()

        tags = np.select(
            [ratio > 1.05, ratio >= 0.95],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return pd.DataFrame({"store_id": base["store_id"].astype(str).to_numpy(), "value_tag": tags}, columns=TAG_COLUMNS)

    # ------------------------------------------------------------------ #
    # 2.4 RFM segmentation
    # ------------------------------------------------------------------ #
    def rfm_segmentation(self, rfm_df):
        """Score R/F/M in tiers (1-3) and assign one of 8 segment types."""
        out = rfm_df.copy()
        if out.empty:
            for col in ["R_score", "F_score", "M_score"]:
                out[col] = pd.Series(dtype=int)
            out["segment"] = pd.Series(dtype=object)
            return out

        r = out["recency"].to_numpy(dtype=float)
        f = out["frequency"].to_numpy(dtype=float)
        m = out["monetary"].to_numpy(dtype=float)
        t = RFM_THRESHOLDS

        out["R_score"] = np.select(
            [r <= t["recency"]["high"], r <= t["recency"]["medium"]], [3, 2], default=1
        ).astype(int)
        out["F_score"] = np.select(
            [f >= t["frequency"]["high"], f >= t["frequency"]["medium"]], [3, 2], default=1
        ).astype(int)
        out["M_score"] = np.select(
            [m >= t["monetary"]["high"], m >= t["monetary"]["medium"]], [3, 2], default=1
        ).astype(int)

        keys = zip(
            (out["R_score"] == 3).tolist(),
            (out["F_score"] == 3).tolist(),
            (out["M_score"] == 3).tolist(),
        )
        out["segment"] = [SEGMENT_NAMES[k] for k in keys]
        return out

    def segment_statistics(self, df):
        """Store count and amount contribution proportions per segment type."""
        if df is None or df.empty:
            return pd.DataFrame(columns=STAT_COLUMNS)

        stores = df.drop_duplicates(subset=["store_id"])[["store_id", "segment"]]
        store_counts = stores.groupby("segment")["store_id"].size()
        amounts = df.groupby("segment")["amount"].sum()

        total_stores = store_counts.sum()
        total_amount = amounts.sum()
        amount_prop = amounts / total_amount if total_amount else amounts * 0.0

        out = pd.DataFrame(
            {
                "store_count": store_counts,
                "store_count_proportion": store_counts / total_stores,
                "amount": amounts,
                "amount_contribution_proportion": amount_prop,
            }
        ).reset_index()
        return out[STAT_COLUMNS]

    # ------------------------------------------------------------------ #
    # Whole pipeline
    # ------------------------------------------------------------------ #
    def process_all(self):
        """Run the full pipeline; returns one row per transaction."""
        integrated = self.data_integration()
        output_columns = list(integrated.columns) + [
            c for c in PROCESSED_EXTRA_COLUMNS if c not in integrated.columns
        ]
        if integrated.empty:
            return pd.DataFrame(columns=output_columns)

        rfm_input = integrated[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(rfm_input)
        decomp = self.time_series_decomposition(rfm_input)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        result = integrated.merge(
            seg[["store_id", "recency", "frequency", "monetary", "segment"]],
            on="store_id",
            how="left",
        )
        result = result.merge(tags, on="store_id", how="left")

        result["trans_date"] = pd.to_datetime(result["trans_date"])
        date_str = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = (
            "git://"
            + result["git_repo"].astype(str)
            + "/"
            + result["store_id"].astype(str)
            + "/"
            + date_str
        )

        result = result.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort")
        return result.reset_index(drop=True)
