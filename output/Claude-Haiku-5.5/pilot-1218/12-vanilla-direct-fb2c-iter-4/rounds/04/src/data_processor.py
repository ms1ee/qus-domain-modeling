"""Data integration, cleansing, feature engineering and RFM segmentation."""

from datetime import datetime

import numpy as np
import pandas as pd

HIGH_VALUE_LABEL = "High Value"
ALLOWED_PRIVATE_DOMAIN_TYPES = ("Headquarters Direct", "Regional Focus")
DEFAULT_BRAND = "Unknown Brand"
DEFAULT_REPO = "UNKNOWN"
DEDUP_KEYS = ["biz_id", "trans_date", "store_id"]
SEASON_PERIOD = 12  # months

# Configurable RFM thresholds.
# recency: days; (high_bound, medium_bound): <= high_bound -> 3, <= medium_bound -> 2, else 1
# frequency / monetary: monthly averages; >= high_bound -> 3, >= medium_bound -> 2, else 1
RFM_THRESHOLDS = {
    "recency": (30, 90),
    "frequency": (1.0, 0.5),
    "monetary": (1000.0, 300.0),
}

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
SEGMENT_NAMES = list(SEGMENT_MAP.values())

RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
DECOMP_COLUMNS = ["store_id", "trend", "seasonal", "residual"]
TAG_COLUMNS = ["store_id", "value_tag"]
PROCESSED_EXTRA_COLUMNS = ["recency", "frequency", "monetary", "segment", "value_tag", "detail_link"]


def _simple_stl(values, period=SEASON_PERIOD, n_iter=2):
    """Simplified STL-style decomposition using moving averages and seasonal profiles.

    Returns (trend, seasonal, residual) numpy arrays of the same length as values.
    """
    y = np.asarray(values, dtype=float)
    n = len(y)
    if n == 0:
        return np.zeros(0), np.zeros(0), np.zeros(0)

    if n < 2 * period:
        trend = pd.Series(y).rolling(window=min(3, n), center=True, min_periods=1).mean().to_numpy()
        seasonal = np.zeros(n)
    else:
        seasonal = np.zeros(n)
        pos = np.arange(n) % period
        trend = np.zeros(n)
        for _ in range(n_iter):
            deseasonalized = y - seasonal
            trend = (
                pd.Series(deseasonalized)
                .rolling(window=period, center=True, min_periods=1)
                .mean()
                .to_numpy()
            )
            detrended = y - trend
            profile = np.array([detrended[pos == k].mean() for k in range(period)])
            profile = profile - profile.mean()
            seasonal = profile[pos]
        trend = (
            pd.Series(y - seasonal)
            .rolling(window=period, center=True, min_periods=1)
            .mean()
            .to_numpy()
        )

    residual = y - trend - seasonal
    return trend, seasonal, residual


class DataProcessor:
    """Runs the cleansing, feature engineering and segmentation pipeline."""

    def __init__(self, rfm_thresholds=None, growth_threshold=0.05):
        self.rfm_thresholds = {k: tuple(v) for k, v in RFM_THRESHOLDS.items()}
        if rfm_thresholds:
            self.rfm_thresholds.update({k: tuple(v) for k, v in rfm_thresholds.items()})
        self.growth_threshold = growth_threshold
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None
        self._integrated = None

    # ------------------------------------------------------------------ #
    # Loading and integration
    # ------------------------------------------------------------------ #
    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()
        self._integrated = None

    def _require_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise ValueError("No data loaded. Call load_data() first.")

    def data_integration(self):
        """Join, filter and cleanse the loaded tables. Returns one row per valid transaction."""
        self._require_loaded()

        # Store dimension: fill missing brand names, keep High Value stores in allowed domains.
        store = self.store_df.copy()
        brand = store["brand_name"]
        valid_brand = brand.notna() & (brand.astype(str).str.strip() != "")
        store["brand_name"] = brand.where(valid_brand, DEFAULT_BRAND)
        store["opening_date"] = pd.to_datetime(store["opening_date"], errors="coerce")
        store = store[
            (store["a_value_type"] == HIGH_VALUE_LABEL)
            & (store["private_domain_type"].isin(ALLOWED_PRIVATE_DOMAIN_TYPES))
        ]

        # Sales detail: type conversion and removal of NULL amounts.
        sales = self.sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales.dropna(subset=["amount", "trans_date"])

        # Join sales with store dimension via store_key.
        merged = sales.merge(store, on="store_key", how="inner")

        # Join with warehouse information via biz_id.
        warehouse = self.warehouse_df.drop_duplicates(subset=["biz_id"])
        merged = merged.merge(warehouse, on="biz_id", how="left")
        merged["git_repo"] = merged["git_repo"].fillna(DEFAULT_REPO)

        # Outlier filtering: non-positive amounts and transactions before opening date.
        mask = (merged["amount"] > 0) & (merged["trans_date"] >= merged["opening_date"])
        merged = merged[mask]

        # Deduplication: keep latest transaction (first after trans_date descending).
        merged = merged.sort_values("trans_date", ascending=False, kind="mergesort")
        merged = merged.drop_duplicates(subset=DEDUP_KEYS, keep="first")

        result = merged.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort")
        result = result.reset_index(drop=True)

        self._integrated = result
        return result.copy()

    # ------------------------------------------------------------------ #
    # RFM metrics
    # ------------------------------------------------------------------ #
    def calculate_rfm_metrics(self, df):
        if df is None or df.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        now = pd.Timestamp(datetime.now())

        rows = []
        for store_id, group in data.groupby("store_id"):
            first = group["trans_date"].min()
            last = group["trans_date"].max()
            months = max((last - first).days / 30, 1.0)
            recency = int((now - last).days)
            frequency = len(group) / months
            monetary = float(group["amount"].sum()) / months
            rows.append((store_id, recency, float(frequency), float(monetary)))

        return pd.DataFrame(rows, columns=RFM_COLUMNS)

    # ------------------------------------------------------------------ #
    # Time series decomposition
    # ------------------------------------------------------------------ #
    def time_series_decomposition(self, df):
        if df is None or df.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data["month"] = data["trans_date"].dt.to_period("M").dt.to_timestamp()
        monthly = data.groupby(["store_id", "month"])["amount"].sum()

        rows = []
        for store_id, series in monthly.groupby(level=0):
            series = series.droplevel(0).sort_index()
            full_index = pd.date_range(series.index.min(), series.index.max(), freq="MS")
            values = series.reindex(full_index).fillna(0.0).to_numpy(dtype=float)
            trend, seasonal, residual = _simple_stl(values, period=SEASON_PERIOD)
            rows.append(
                (
                    store_id,
                    float(trend[-1]),
                    float(seasonal[-1]),
                    float(residual[-1]),
                )
            )

        return pd.DataFrame(rows, columns=DECOMP_COLUMNS)

    # ------------------------------------------------------------------ #
    # Value tags
    # ------------------------------------------------------------------ #
    def generate_value_tags(self, rfm_df, decomp_df):
        if rfm_df is None or rfm_df.empty or decomp_df is None or decomp_df.empty:
            return pd.DataFrame(columns=TAG_COLUMNS)

        merged = rfm_df[["store_id", "monetary"]].merge(
            decomp_df[["store_id", "trend"]], on="store_id", how="inner"
        )
        if merged.empty:
            return pd.DataFrame(columns=TAG_COLUMNS)

        # Trend relative to average monthly amount.
        ratio = merged["trend"] / merged["monetary"].where(merged["monetary"] > 0)
        t = self.growth_threshold
        value_tag = np.select(
            [ratio > t, ratio < -t],
            ["Growth High Value", "Potential High Value"],
            default="Stable High Value",
        )
        return pd.DataFrame({"store_id": merged["store_id"].values, "value_tag": value_tag})

    # ------------------------------------------------------------------ #
    # RFM segmentation
    # ------------------------------------------------------------------ #
    def rfm_segmentation(self, rfm_df):
        result = rfm_df.copy()
        if result.empty:
            for col in ["R_score", "F_score", "M_score"]:
                result[col] = pd.Series(dtype=int)
            result["segment"] = pd.Series(dtype=object)
            return result

        r_high, r_mid = self.rfm_thresholds["recency"]
        f_high, f_mid = self.rfm_thresholds["frequency"]
        m_high, m_mid = self.rfm_thresholds["monetary"]

        recency = result["recency"].astype(float).to_numpy()
        frequency = result["frequency"].astype(float).to_numpy()
        monetary = result["monetary"].astype(float).to_numpy()

        r_score = np.select([recency <= r_high, recency <= r_mid], [3, 2], default=1)
        f_score = np.select([frequency >= f_high, frequency >= f_mid], [3, 2], default=1)
        m_score = np.select([monetary >= m_high, monetary >= m_mid], [3, 2], default=1)

        result["R_score"] = r_score.astype(int)
        result["F_score"] = f_score.astype(int)
        result["M_score"] = m_score.astype(int)
        keys = zip(
            (r_score == 3).tolist(),
            (f_score == 3).tolist(),
            (m_score == 3).tolist(),
        )
        result["segment"] = [SEGMENT_MAP[k] for k in keys]
        return result

    # ------------------------------------------------------------------ #
    # Whole pipeline
    # ------------------------------------------------------------------ #
    def process_all(self):
        integrated = self.data_integration()
        output_columns = list(integrated.columns) + [
            c for c in PROCESSED_EXTRA_COLUMNS if c not in integrated.columns
        ]
        if integrated.empty:
            return pd.DataFrame(columns=output_columns)

        metric_input = integrated[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(metric_input)
        decomp = self.time_series_decomposition(metric_input)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        store_level = (
            seg[["store_id", "recency", "frequency", "monetary", "segment"]]
            .merge(tags, on="store_id", how="left")
        )
        store_level["value_tag"] = store_level["value_tag"].fillna("Stable High Value")

        result = integrated.merge(store_level, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        date_str = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = (
            "repo://"
            + result["git_repo"].astype(str)
            + "/detail?store_id="
            + result["store_id"].astype(str)
            + "&date="
            + date_str
        )
        result = result.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort")
        return result.reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # Segment statistics
    # ------------------------------------------------------------------ #
    def segment_statistics(self, processed_df):
        """Store count and transaction amount contribution per segment type."""
        columns = ["segment", "store_count", "store_ratio", "amount_total", "amount_ratio"]
        if processed_df is None or processed_df.empty:
            return pd.DataFrame(columns=columns)

        per_store = processed_df.drop_duplicates(subset=["store_id"])
        store_counts = per_store["segment"].value_counts()
        amount_totals = processed_df.groupby("segment")["amount"].sum()
        total_stores = max(len(per_store), 1)
        total_amount = float(processed_df["amount"].sum())
        total_amount = total_amount if total_amount != 0 else 1.0

        rows = []
        for seg in SEGMENT_NAMES:
            count = int(store_counts.get(seg, 0))
            amount = float(amount_totals.get(seg, 0.0))
            rows.append(
                {
                    "segment": seg,
                    "store_count": count,
                    "store_ratio": count / total_stores,
                    "amount_total": amount,
                    "amount_ratio": amount / total_amount,
                }
            )
        return pd.DataFrame(rows, columns=columns)
