"""Data integration, cleansing, RFM analytics, STL-style decomposition and segmentation."""

from datetime import datetime

import numpy as np
import pandas as pd


# Configurable industry thresholds.
# recency: days since last transaction; score 3 if <= first value, 2 if <= second, else 1 (lower is better)
# frequency: average transactions per month; score 3 if >= first value, 2 if >= second, else 1
# monetary: average monthly transaction amount; score 3 if >= first value, 2 if >= second, else 1
RFM_THRESHOLDS = {
    "recency": (30, 90),
    "frequency": (4, 2),
    "monetary": (5000, 2000),
}

# value_tag thresholds: ratio = STL trend level / monetary (average monthly amount)
TREND_GROWTH_RATIO = 1.05
TREND_STABLE_RATIO = 0.95

# Base URL template for copyable data detail links.
# Parameters: store_id, biz_id, trans_date (YYYY-MM-DD)
DETAIL_LINK_TEMPLATE = (
    "https://ops.example.com/high-value-stores/{store_id}/detail"
    "?biz_id={biz_id}&trans_date={trans_date}"
)

# (R high, F high, M high) -> segment name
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

PROCESSED_COLUMNS = [
    "store_key", "store_id", "brand_name", "org_path", "private_domain_type",
    "opening_date", "a_value_type", "trans_date", "amount", "biz_id", "git_repo",
    "recency", "frequency", "monetary", "segment", "value_tag", "detail_link",
]


def _decompose_last(values):
    """STL-like decomposition of a monthly series.

    Returns (trend, seasonal, residual) evaluated at the latest month.
    Trend uses a centered moving average; seasonal is the mean detrended
    value per cycle position (centered); residual is what remains.
    """
    y = np.asarray(values, dtype=float)
    n = len(y)
    if n == 0:
        return 0.0, 0.0, 0.0
    if n < 4:
        trend = float(np.mean(y))
        return trend, 0.0, float(y[-1] - trend)

    period = 12 if n >= 24 else max(2, min(n // 2, 12))
    ys = pd.Series(y)
    trend = ys.rolling(period, center=True, min_periods=1).mean()
    detrended = (ys - trend).to_numpy()

    positions = np.arange(n) % period
    pattern = np.array([np.nanmean(detrended[positions == k]) for k in range(period)])
    pattern = np.nan_to_num(pattern, nan=0.0)
    pattern = pattern - pattern.mean()
    seasonal = pattern[positions]

    residual = y - trend.to_numpy() - seasonal
    last_trend = float(trend.iloc[-1])
    last_seasonal = float(seasonal[-1])
    last_residual = float(residual[-1])
    return (
        0.0 if np.isnan(last_trend) else last_trend,
        0.0 if np.isnan(last_seasonal) else last_seasonal,
        0.0 if np.isnan(last_residual) else last_residual,
    )


def _normalize_key(series):
    """Normalize join keys so that equal identifiers match regardless of dtype."""
    numeric = pd.to_numeric(series, errors="coerce")
    if numeric.notna().all():
        return numeric.astype("int64")
    return series.astype(str).str.strip()


def build_detail_link(store_id, biz_id, trans_date):
    """Fill the detail link template with store_id, biz_id and trans_date (YYYY-MM-DD)."""
    date_str = pd.Timestamp(trans_date).strftime("%Y-%m-%d")
    return DETAIL_LINK_TEMPLATE.format(
        store_id=str(store_id), biz_id=str(biz_id), trans_date=date_str
    )


class DataProcessor:
    """Processes the simulated high-value store data end to end."""

    def __init__(self):
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None

    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy() if store_df is not None else None
        self.sales_df = sales_df.copy() if sales_df is not None else None
        self.warehouse_df = warehouse_df.copy() if warehouse_df is not None else None

    def _require_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise ValueError("Data must be loaded with load_data() before processing.")

    def data_integration(self):
        """Join, filter (High Value), cleanse and deduplicate the loaded tables."""
        self._require_loaded()

        store = self.store_df.copy()
        sales = self.sales_df.copy()
        warehouse = self.warehouse_df.copy()

        # Normalize join keys
        store["store_key"] = _normalize_key(store["store_key"])
        sales["store_key"] = _normalize_key(sales["store_key"])
        sales["biz_id"] = sales["biz_id"].astype(str).str.strip()
        warehouse["biz_id"] = warehouse["biz_id"].astype(str).str.strip()

        # Missing value handling for store dimension
        store["brand_name"] = store["brand_name"].replace("", np.nan)
        store["brand_name"] = store["brand_name"].fillna("Unknown Brand")
        store["opening_date"] = pd.to_datetime(store["opening_date"], errors="coerce")

        # Conditional filter: high-value stores only
        a_type = store["a_value_type"].astype(str).str.strip().str.lower()
        store = store[a_type == "high value"]

        # Sales cleansing: NULL amounts and unparseable dates removed
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales.dropna(subset=["amount", "trans_date"])

        # Join store dimension and sales detail via store_key
        merged = sales.merge(store, on="store_key", how="inner")

        # Outlier filtering: non-positive amounts and transactions before opening
        merged = merged[merged["amount"] > 0]
        merged = merged[
            merged["opening_date"].isna() | (merged["trans_date"] >= merged["opening_date"])
        ]

        # Join warehouse information via biz_id
        warehouse = warehouse.drop_duplicates(subset=["biz_id"])
        merged = merged.merge(warehouse, on="biz_id", how="left")

        # Deduplication on biz_id + trans_date + store_id, keeping latest trans_date
        merged = merged.sort_values("trans_date", ascending=False, kind="mergesort")
        merged = merged.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")
        merged = merged.sort_values(["store_id", "trans_date"]).reset_index(drop=True)
        return merged

    def calculate_rfm_metrics(self, df):
        """Return one row per store: store_id, recency, frequency, monetary."""
        columns = ["store_id", "recency", "frequency", "monetary"]
        if df is None or len(df) == 0:
            return pd.DataFrame(columns=columns)

        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        now = pd.Timestamp(datetime.now())

        grouped = data.groupby("store_id")
        last = grouped["trans_date"].max()
        first = grouped["trans_date"].min()
        count = grouped["amount"].size()
        total = grouped["amount"].sum()

        months = ((last - first).dt.days / 30.0).clip(lower=1.0)
        recency = (now - last).dt.days.clip(lower=0)

        result = pd.DataFrame({
            "store_id": last.index,
            "recency": recency.values.astype(int),
            "frequency": (count / months).values.astype(float),
            "monetary": (total / months).values.astype(float),
        })
        return result.reset_index(drop=True)

    def time_series_decomposition(self, df):
        """Return one row per store: store_id, trend, seasonal, residual."""
        columns = ["store_id", "trend", "seasonal", "residual"]
        if df is None or len(df) == 0:
            return pd.DataFrame(columns=columns)

        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")

        rows = []
        for store_id, sub in data.groupby("store_id"):
            monthly = (
                sub.set_index("trans_date")["amount"]
                .astype(float)
                .sort_index()
                .resample("MS")
                .sum()
            )
            trend, seasonal, residual = _decompose_last(monthly.values)
            rows.append({
                "store_id": store_id,
                "trend": trend,
                "seasonal": seasonal,
                "residual": residual,
            })
        return pd.DataFrame(rows, columns=columns)

    def generate_value_tags(self, rfm_df, decomp_df):
        """Return one row per store: store_id, value_tag.

        Growth High Value: trend >= 1.05 * monetary
        Stable High Value: 0.95 * monetary <= trend < 1.05 * monetary
        Potential High Value: trend < 0.95 * monetary
        """
        columns = ["store_id", "value_tag"]
        if rfm_df is None or decomp_df is None or len(rfm_df) == 0 or len(decomp_df) == 0:
            return pd.DataFrame(columns=columns)

        merged = rfm_df[["store_id", "monetary"]].merge(
            decomp_df[["store_id", "trend"]], on="store_id", how="inner"
        )
        if merged.empty:
            return pd.DataFrame(columns=columns)

        monetary = merged["monetary"].to_numpy(dtype=float)
        trend = merged["trend"].to_numpy(dtype=float)
        safe_monetary = np.where(monetary > 0, monetary, 1.0)
        ratio = np.where(monetary > 0, trend / safe_monetary, 0.0)

        tags = np.select(
            [ratio >= TREND_GROWTH_RATIO, ratio >= TREND_STABLE_RATIO],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return pd.DataFrame({"store_id": merged["store_id"].values, "value_tag": tags})

    def rfm_segmentation(self, rfm_df):
        """Add R_score, F_score, M_score (1-3) and segment columns."""
        result = rfm_df.copy()
        if len(result) == 0:
            for col in ["R_score", "F_score", "M_score", "segment"]:
                result[col] = pd.Series(dtype=object)
            return result

        r_hi, r_mid = RFM_THRESHOLDS["recency"]
        f_hi, f_mid = RFM_THRESHOLDS["frequency"]
        m_hi, m_mid = RFM_THRESHOLDS["monetary"]

        recency = result["recency"].to_numpy(dtype=float)
        frequency = result["frequency"].to_numpy(dtype=float)
        monetary = result["monetary"].to_numpy(dtype=float)

        result["R_score"] = np.select([recency <= r_hi, recency <= r_mid], [3, 2], default=1)
        result["F_score"] = np.select([frequency >= f_hi, frequency >= f_mid], [3, 2], default=1)
        result["M_score"] = np.select([monetary >= m_hi, monetary >= m_mid], [3, 2], default=1)

        segments = [
            SEGMENT_MAP[(int(r) == 3, int(f) == 3, int(m) == 3)]
            for r, f, m in zip(result["R_score"], result["F_score"], result["M_score"])
        ]
        result["segment"] = segments
        return result

    def process_all(self):
        """Run the whole pipeline; one row per transaction."""
        self._require_loaded()
        joined = self.data_integration()
        if joined.empty:
            return pd.DataFrame(columns=PROCESSED_COLUMNS)

        sales_part = joined[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(sales_part)
        decomp = self.time_series_decomposition(sales_part)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        out = joined.merge(
            seg[["store_id", "recency", "frequency", "monetary", "segment"]],
            on="store_id", how="left",
        )
        out = out.merge(tags, on="store_id", how="left")

        out["trans_date"] = pd.to_datetime(out["trans_date"])
        out["detail_link"] = [
            build_detail_link(s, b, d)
            for s, b, d in zip(out["store_id"], out["biz_id"], out["trans_date"])
        ]

        for col in PROCESSED_COLUMNS:
            if col not in out.columns:
                out[col] = np.nan
        return out[PROCESSED_COLUMNS].reset_index(drop=True)
