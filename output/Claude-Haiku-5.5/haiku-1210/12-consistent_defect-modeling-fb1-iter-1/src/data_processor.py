"""Data cleansing, feature engineering, RFM segmentation and pipeline logic."""

from datetime import datetime

import numpy as np
import pandas as pd


HIGH_VALUE_TYPES = ("High", "High Value")
ALLOWED_DOMAIN_TYPES = ("Headquarters Direct", "Regional Focus")
DEFAULT_BRAND = "Unknown Brand"
STL_PERIOD = 12

# Configurable industry thresholds used for RFM tiering (score 3 = high tier).
RFM_THRESHOLDS = {
    "recency_weeks": {"high": 4.0, "medium": 12.0},   # weeks since last transaction; lower is better
    "frequency": {"high": 1.0, "medium": 0.5},        # average monthly transactions; higher is better
    "monetary": {"high": 1500.0, "medium": 500.0},    # average monthly transaction amount; higher is better
}

# Keys are (recency_high, frequency_high, monetary_high); score 3 counts as high.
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
SEGMENT_STAT_COLUMNS = [
    "segment_type",
    "store_count",
    "store_count_proportion",
    "amount_total",
    "amount_contribution_proportion",
]


class DataProcessor:
    """Runs cleansing, integration, metrics, segmentation and the full pipeline."""

    def __init__(self):
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None
        self.high_value_types = HIGH_VALUE_TYPES
        self.allowed_domain_types = ALLOWED_DOMAIN_TYPES
        self.rfm_thresholds = {k: dict(v) for k, v in RFM_THRESHOLDS.items()}
        self.stl_period = STL_PERIOD
        self._integrated = None
        self._processed = None

    # ------------------------------------------------------------------ loading
    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy() if store_df is not None else pd.DataFrame()
        self.sales_df = sales_df.copy() if sales_df is not None else pd.DataFrame()
        self.warehouse_df = warehouse_df.copy() if warehouse_df is not None else pd.DataFrame()
        self._integrated = None
        self._processed = None

    def _require_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise ValueError("Data has not been loaded. Call load_data() first.")

    # ------------------------------------------------- integration & cleansing
    def data_integration(self):
        """Cleanse, filter and join the loaded tables; returns one row per valid transaction."""
        self._require_loaded()

        # Store dimension: fill missing brand, parse opening date, keep high-value stores.
        stores = self.store_df.copy()
        if "brand_name" not in stores.columns:
            stores["brand_name"] = DEFAULT_BRAND
        brand_missing = stores["brand_name"].isna() | (
            stores["brand_name"].astype(str).str.strip() == ""
        )
        stores.loc[brand_missing, "brand_name"] = DEFAULT_BRAND
        stores["opening_date"] = pd.to_datetime(stores["opening_date"], errors="coerce")
        stores = stores[
            stores["a_value_type"].isin(self.high_value_types)
            & stores["private_domain_type"].isin(self.allowed_domain_types)
        ]
        stores = stores.drop_duplicates(subset=["store_key"])
        stores_for_join = stores.drop(columns=["store_id"], errors="ignore")

        # Sales detail: remove NULL / non-positive amounts and invalid dates.
        sales = self.sales_df.copy()
        sales = sales[sales["amount"].notna()].copy()
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales[sales["amount"].notna() & (sales["amount"] > 0)].copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales = sales[sales["trans_date"].notna()].copy()

        # Link sales with store dimension via store_key.
        joined = sales.merge(stores_for_join, on="store_key", how="inner")

        # Outlier rule: transactions before store opening date are invalid.
        opening_ok = joined["opening_date"].isna() | (joined["trans_date"] >= joined["opening_date"])
        joined = joined[opening_ok].copy()

        # Deduplicate on composite key, keeping the latest record (descending trans_date, first row).
        joined = joined.sort_values("trans_date", ascending=False, kind="mergesort")
        joined = joined.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")

        # Link with warehouse information via biz_id.
        warehouse = self.warehouse_df[["biz_id", "git_repo"]].drop_duplicates(subset=["biz_id"])
        joined = joined.merge(warehouse, on="biz_id", how="inner")

        joined = joined.sort_values(["biz_id", "trans_date"], kind="mergesort")
        joined = joined.reset_index(drop=True)
        self._integrated = joined
        return joined

    # ------------------------------------------------------------ RFM metrics
    def calculate_rfm_metrics(self, df):
        """Return one row per store with recency (days), frequency and monetary (monthly averages)."""
        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce").fillna(0.0)
        data = data[data["trans_date"].notna()]

        if data.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        grouped = (
            data.groupby("store_id")
            .agg(
                first_date=("trans_date", "min"),
                last_date=("trans_date", "max"),
                txn_count=("amount", "size"),
                total_amount=("amount", "sum"),
            )
            .reset_index()
        )
        now = datetime.now()
        recency = (now - grouped["last_date"]).dt.days.clip(lower=0)
        months = ((grouped["last_date"] - grouped["first_date"]).dt.days / 30.0).clip(lower=1.0)

        result = pd.DataFrame(
            {
                "store_id": grouped["store_id"],
                "recency": recency.astype(int),
                "frequency": (grouped["txn_count"] / months).astype(float),
                "monetary": (grouped["total_amount"] / months).astype(float),
            }
        )
        return result.reset_index(drop=True)

    # ------------------------------------------------- time-series decomposition
    def time_series_decomposition(self, df):
        """Decompose each store's monthly transaction amount into trend, seasonal and residual.

        Uses a classical additive decomposition (centered moving average trend, periodic
        seasonal means) on the monthly series, which is a self-contained stand-in for STL
        because only pandas and numpy are available.
        """
        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce").fillna(0.0)
        data = data[data["trans_date"].notna()].copy()
        data["month"] = data["trans_date"].dt.to_period("M").dt.to_timestamp()

        rows = []
        for store_id, grp in data.groupby("store_id"):
            monthly = grp.groupby("month")["amount"].sum().sort_index()
            full_idx = pd.date_range(monthly.index.min(), monthly.index.max(), freq="MS")
            series = monthly.reindex(full_idx, fill_value=0.0).astype(float)
            comps = self._decompose_series(series.to_numpy())
            rows.append({"store_id": store_id, **comps})

        return pd.DataFrame(rows, columns=["store_id", "trend", "seasonal", "residual"])

    def _decompose_series(self, values):
        values = np.asarray(values, dtype=float)
        n = len(values)
        period = self.stl_period
        if n == 0:
            return {"trend": 0.0, "seasonal": 0.0, "residual": 0.0}

        if n < 2 * period:
            # Not enough history for a seasonal cycle: use linear trend fit, no seasonality.
            if n >= 2:
                x = np.arange(n, dtype=float)
                slope, intercept = np.polyfit(x, values, 1)
                fitted_last = float(slope * (n - 1) + intercept)
            else:
                fitted_last = float(values[-1])
            return {
                "trend": fitted_last,
                "seasonal": 0.0,
                "residual": float(values[-1] - fitted_last),
            }

        s = pd.Series(values)
        ma = s.rolling(window=period, center=True).mean()
        if period % 2 == 0:
            ma = ma.rolling(window=2).mean().shift(-1)
        ma_v = ma.to_numpy(dtype=float)

        pos = np.arange(n) % period
        detrended = values - ma_v
        pattern = np.zeros(period, dtype=float)
        for k in range(period):
            vals = detrended[(pos == k) & ~np.isnan(detrended)]
            pattern[k] = float(vals.mean()) if vals.size else 0.0
        pattern -= pattern.mean()

        seasonal_all = pattern[pos]
        residual_all = values - ma_v - seasonal_all

        valid = np.where(~np.isnan(ma_v))[0]
        if valid.size == 0:
            mean_val = float(values.mean())
            return {"trend": mean_val, "seasonal": 0.0, "residual": float(values[-1] - mean_val)}

        last = valid[-1]
        return {
            "trend": float(ma_v[last]),
            "seasonal": float(seasonal_all[last]),
            "residual": float(residual_all[last]),
        }

    # ------------------------------------------------------------- value tags
    def generate_value_tags(self, rfm_df, decomp_df):
        """Create value_tag per store from RFM monetary level and STL trend component."""
        rfm = rfm_df.reindex(columns=["store_id", "monetary"]).copy()
        decomp = decomp_df.reindex(columns=["store_id", "trend"]).copy()
        merged = rfm.merge(decomp, on="store_id", how="left")
        monetary = pd.to_numeric(merged["monetary"], errors="coerce").astype(float)
        trend = pd.to_numeric(merged["trend"], errors="coerce").astype(float)
        trend = trend.fillna(monetary)

        safe_monetary = monetary.where(monetary > 0)
        ratio = (trend / safe_monetary).fillna(1.0)

        value_tag = np.select(
            [ratio >= 1.05, ratio >= 0.95],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return pd.DataFrame(
            {"store_id": merged["store_id"].to_numpy(), "value_tag": value_tag}
        ).reset_index(drop=True)

    # ------------------------------------------------------------- segmentation
    def rfm_segmentation(self, rfm_df):
        """Add R_score, F_score, M_score (1-3) and the 8-type segment label."""
        result = rfm_df.copy()
        if result.empty:
            for col in ["R_score", "F_score", "M_score"]:
                result[col] = pd.Series(dtype=int)
            result["segment"] = pd.Series(dtype=object)
            return result

        t = self.rfm_thresholds
        weeks = result["recency"].astype(float) / 7.0
        freq = result["frequency"].astype(float)
        mon = result["monetary"].astype(float)

        r_score = np.select(
            [weeks <= t["recency_weeks"]["high"], weeks <= t["recency_weeks"]["medium"]],
            [3, 2],
            default=1,
        )
        f_score = np.select(
            [freq >= t["frequency"]["high"], freq >= t["frequency"]["medium"]],
            [3, 2],
            default=1,
        )
        m_score = np.select(
            [mon >= t["monetary"]["high"], mon >= t["monetary"]["medium"]],
            [3, 2],
            default=1,
        )
        result["R_score"] = r_score.astype(int)
        result["F_score"] = f_score.astype(int)
        result["M_score"] = m_score.astype(int)

        keys = zip(
            (result["R_score"] == 3).tolist(),
            (result["F_score"] == 3).tolist(),
            (result["M_score"] == 3).tolist(),
        )
        result["segment"] = [SEGMENT_MAP[k] for k in keys]
        return result.reset_index(drop=True)

    def segment_statistics(self, df=None):
        """Store count proportion and amount contribution proportion per segment type."""
        data = self._processed if df is None else df
        if data is None or data.empty or "segment" not in data.columns:
            return pd.DataFrame(columns=SEGMENT_STAT_COLUMNS)

        stores = data[["store_id", "segment"]].drop_duplicates(subset=["store_id"])
        total_stores = stores["store_id"].nunique()
        store_counts = stores.groupby("segment")["store_id"].nunique()

        amounts = pd.to_numeric(data["amount"], errors="coerce").fillna(0.0)
        amount_by_segment = amounts.groupby(data["segment"]).sum()
        total_amount = float(amounts.sum())

        stats = pd.DataFrame(
            {
                "segment_type": store_counts.index,
                "store_count": store_counts.values.astype(int),
            }
        )
        stats["store_count_proportion"] = stats["store_count"] / total_stores if total_stores else 0.0
        stats["amount_total"] = [float(amount_by_segment.get(s, 0.0)) for s in stats["segment_type"]]
        stats["amount_contribution_proportion"] = (
            stats["amount_total"] / total_amount if total_amount else 0.0
        )
        return stats.sort_values("store_count", ascending=False).reset_index(drop=True)[
            SEGMENT_STAT_COLUMNS
        ]

    # --------------------------------------------------------------- pipeline
    def process_all(self):
        """Run the whole pipeline; returns one row per transaction with analytics columns."""
        self._require_loaded()
        joined = self.data_integration()
        metrics_input = joined[["store_id", "trans_date", "amount"]]

        rfm = self.calculate_rfm_metrics(metrics_input)
        decomp = self.time_series_decomposition(metrics_input)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        result = joined.merge(rfm, on="store_id", how="left")
        result = result.merge(seg[["store_id", "segment"]], on="store_id", how="left")
        result = result.merge(tags, on="store_id", how="left")

        date_str = pd.to_datetime(result["trans_date"]).dt.strftime("%Y-%m-%d")
        result["detail_link"] = (
            "repo://"
            + result["git_repo"].astype(str)
            + "/detail?store_id="
            + result["store_id"].astype(str)
            + "&date="
            + date_str.astype(str)
        )
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        result = result.reset_index(drop=True)
        self._processed = result
        return result
