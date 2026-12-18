"""Data integration, cleansing, RFM analysis, STL-style decomposition and labelling."""

from datetime import datetime

import numpy as np
import pandas as pd


HIGH_VALUE_TYPES = ("High Value", "High")
PRIVATE_DOMAIN_KEEP = ("Headquarters Direct", "Regional Focus")
DEFAULT_BRAND = "Unknown Brand"

# Configurable industry thresholds for RFM tiers (score 3 = best tier)
RECENCY_WEEKS_HIGH = 4      # weeks since last transaction <= 4  -> R score 3
RECENCY_WEEKS_MID = 12      # weeks since last transaction <= 12 -> R score 2
FREQUENCY_HIGH = 1.0        # average monthly transactions >= 1.0 -> F score 3
FREQUENCY_MID = 0.5         # average monthly transactions >= 0.5 -> F score 2
MONETARY_HIGH = 1500.0      # average monthly amount >= 1500 -> M score 3
MONETARY_MID = 800.0        # average monthly amount >= 800 -> M score 2

# value_tag thresholds
GROWTH_RATIO = 0.05
STABLE_BAND = 0.05
ACTIVE_RECENCY_DAYS = 90

SEGMENT_MAP = {
    # (R high, F high, M high)
    (True, True, True): "High-Value Customer",
    (False, True, True): "Important Retention Customer",
    (True, False, True): "Important Development Customer",
    (False, False, True): "Important Recovery Customer",
    (True, True, False): "General Value Customer",
    (False, True, False): "General Retained Customer",
    (True, False, False): "General New Customer",
    (False, False, False): "General Development Customer",
}
SEGMENT_NAMES = list(SEGMENT_MAP.values())

RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
DECOMP_COLUMNS = ["store_id", "trend", "seasonal", "residual"]


def _stl_decompose(y: np.ndarray, period: int = 12, n_iter: int = 2):
    """STL-style additive decomposition (loess-like centred moving average trend,
    cycle-subseries mean seasonal). Implemented with numpy/pandas only."""
    n = len(y)
    if n == 0:
        return np.zeros(0), np.zeros(0), np.zeros(0)
    if n == 1:
        return y.copy(), np.zeros(1), np.zeros(1)

    window = min(period, n)
    seasonal = np.zeros(n)
    trend = np.zeros(n)
    for _ in range(n_iter):
        deseason = y - seasonal
        trend = (
            pd.Series(deseason)
            .rolling(window=window, center=True, min_periods=1)
            .mean()
            .to_numpy()
        )
        if n >= 2 * period:
            detrended = y - trend
            pattern = np.zeros(period)
            for p in range(period):
                vals = detrended[p::period]
                pattern[p] = np.nanmean(vals)
            pattern = pattern - np.nanmean(pattern)
            seasonal = pattern[np.arange(n) % period]
        else:
            seasonal = np.zeros(n)
    residual = y - trend - seasonal
    return trend, seasonal, residual


class DataProcessor:
    """Runs the analytics pipeline over the loaded store, sales and warehouse tables."""

    def __init__(self):
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None
        self.processed_df = None

    # ------------------------------------------------------------------ loading
    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()

    # ------------------------------------------------------- integration/cleanse
    def data_integration(self) -> pd.DataFrame:
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise ValueError("No data loaded. Call load_data() first.")

        # Store dimension: fill missing brand, filter high-value stores
        stores = self.store_df.copy()
        brand = stores["brand_name"]
        stores["brand_name"] = brand.where(brand.notna() & (brand.astype(str).str.strip() != ""), DEFAULT_BRAND)
        stores["opening_date"] = pd.to_datetime(stores["opening_date"], errors="coerce")
        type_mask = stores["a_value_type"].astype(str).str.strip().isin(HIGH_VALUE_TYPES)
        pd_mask = stores["private_domain_type"].astype(str).str.strip().isin(PRIVATE_DOMAIN_KEEP)
        stores = stores[type_mask & pd_mask]

        # Sales detail: type conversion and missing values
        sales = self.sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales.dropna(subset=["amount", "trans_date"])

        # Join store dimension and sales on store_key
        df = sales.merge(stores, on="store_key", how="inner")

        # Outlier filtering
        df = df[df["amount"] > 0]
        df = df[df["trans_date"] >= df["opening_date"]]

        # Deduplication on biz_id + trans_date + store_id, keep latest (desc sort, first row)
        df = df.sort_values("trans_date", ascending=False, kind="mergesort")
        df = df.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")

        # Join warehouse information on biz_id
        warehouse = self.warehouse_df.drop_duplicates(subset=["biz_id"])
        df = df.merge(warehouse, on="biz_id", how="inner")

        df = df.sort_values(["biz_id", "trans_date", "store_id"]).reset_index(drop=True)
        return df

    # ---------------------------------------------------------------- RFM
    def calculate_rfm_metrics(self, df: pd.DataFrame) -> pd.DataFrame:
        if df is None or df.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        agg = (
            data.groupby("store_id")
            .agg(
                first_date=("trans_date", "min"),
                last_date=("trans_date", "max"),
                tx_count=("trans_date", "size"),
                total_amount=("amount", "sum"),
            )
            .reset_index()
        )
        months = ((agg["last_date"] - agg["first_date"]).dt.days / 30.0).clip(lower=1.0)
        now = pd.Timestamp(datetime.now())
        recency = (now - agg["last_date"]).dt.days.clip(lower=0)

        out = pd.DataFrame({
            "store_id": agg["store_id"],
            "recency": recency.astype(int),
            "frequency": (agg["tx_count"] / months).round(4),
            "monetary": (agg["total_amount"] / months).round(4),
        })
        return out.reset_index(drop=True)

    # ------------------------------------------------------- decomposition
    def time_series_decomposition(self, df: pd.DataFrame) -> pd.DataFrame:
        if df is None or df.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["month"] = data["trans_date"].dt.to_period("M")

        rows = []
        for store_id, group in data.groupby("store_id"):
            monthly = group.groupby("month")["amount"].mean()
            idx = pd.period_range(monthly.index.min(), monthly.index.max(), freq="M")
            series = monthly.reindex(idx).interpolate(limit_direction="both")
            values = series.to_numpy(dtype=float)
            trend, seasonal, residual = _stl_decompose(values, period=12)
            rows.append({
                "store_id": store_id,
                "trend": float(trend[-1]),
                "seasonal": float(seasonal[-1]),
                "residual": float(residual[-1]),
            })
        return pd.DataFrame(rows, columns=DECOMP_COLUMNS)

    # ------------------------------------------------------------ value tags
    def generate_value_tags(self, rfm_df: pd.DataFrame, decomp_df: pd.DataFrame) -> pd.DataFrame:
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=["store_id", "value_tag"])

        merged = rfm_df[["store_id", "recency", "frequency", "monetary"]].merge(
            decomp_df[["store_id", "trend"]] if decomp_df is not None and not decomp_df.empty
            else pd.DataFrame({"store_id": [], "trend": []}),
            on="store_id",
            how="left",
        )
        merged["trend"] = merged["trend"].fillna(0.0)
        base = merged["monetary"].replace(0, np.nan)
        ratio = (merged["trend"] / base).fillna(0.0)

        growth = ratio >= GROWTH_RATIO
        stable = (ratio.abs() < STABLE_BAND) & (merged["recency"] <= ACTIVE_RECENCY_DAYS)
        tags = np.select(
            [growth, stable],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return pd.DataFrame({"store_id": merged["store_id"], "value_tag": tags})

    # ---------------------------------------------------------- segmentation
    def rfm_segmentation(self, rfm_df: pd.DataFrame) -> pd.DataFrame:
        out = rfm_df.copy()
        if out.empty:
            for col in ["R_score", "F_score", "M_score", "segment"]:
                out[col] = pd.Series(dtype=object)
            return out

        weeks = out["recency"].astype(float) / 7.0
        freq = out["frequency"].astype(float)
        mon = out["monetary"].astype(float)

        out["R_score"] = np.select(
            [weeks <= RECENCY_WEEKS_HIGH, weeks <= RECENCY_WEEKS_MID], [3, 2], default=1
        ).astype(int)
        out["F_score"] = np.select(
            [freq >= FREQUENCY_HIGH, freq >= FREQUENCY_MID], [3, 2], default=1
        ).astype(int)
        out["M_score"] = np.select(
            [mon >= MONETARY_HIGH, mon >= MONETARY_MID], [3, 2], default=1
        ).astype(int)

        segments = []
        for r, f, m in zip(out["R_score"], out["F_score"], out["M_score"]):
            key = (r == 3, f == 3, m == 3)
            segments.append(SEGMENT_MAP[key])
        out["segment"] = segments
        return out.reset_index(drop=True)

    # ------------------------------------------------------------ pipeline
    def process_all(self) -> pd.DataFrame:
        data = self.data_integration()
        columns = list(data.columns) + [
            "recency", "frequency", "monetary", "segment", "value_tag", "detail_link"
        ]
        if data.empty:
            self.processed_df = pd.DataFrame(columns=columns)
            return self.processed_df

        source = data[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(source)
        decomp = self.time_series_decomposition(source)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        result = data.merge(
            seg[["store_id", "recency", "frequency", "monetary", "segment"]],
            on="store_id", how="left",
        ).merge(tags, on="store_id", how="left")

        dates = pd.to_datetime(result["trans_date"]).dt.strftime("%Y-%m-%d")
        result["detail_link"] = (
            "repo://" + result["git_repo"].astype(str)
            + "/detail?store_id=" + result["store_id"].astype(str)
            + "&date=" + dates
        )
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        self.processed_df = result.reset_index(drop=True)
        return self.processed_df

    def segment_statistics(self, df: pd.DataFrame = None) -> pd.DataFrame:
        src = self.processed_df if df is None else df
        cols = ["segment", "store_count", "store_ratio", "amount", "amount_ratio"]
        if src is None or src.empty:
            return pd.DataFrame(columns=cols)

        total_stores = src["store_id"].nunique()
        total_amount = float(src["amount"].sum())
        rows = []
        for seg in SEGMENT_NAMES:
            sub = src[src["segment"] == seg]
            stores = sub["store_id"].nunique()
            amount = float(sub["amount"].sum())
            rows.append({
                "segment": seg,
                "store_count": int(stores),
                "store_ratio": round(stores / total_stores, 4) if total_stores else 0.0,
                "amount": round(amount, 2),
                "amount_ratio": round(amount / total_amount, 4) if total_amount else 0.0,
            })
        return pd.DataFrame(rows, columns=cols)
