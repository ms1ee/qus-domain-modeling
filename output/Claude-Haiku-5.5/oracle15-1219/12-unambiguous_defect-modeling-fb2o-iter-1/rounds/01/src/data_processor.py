"""Data integration, cleansing, RFM analysis, STL-style decomposition and labelling."""

from datetime import datetime
from urllib.parse import quote

import numpy as np
import pandas as pd

DEFAULT_BRAND_NAME = "Unknown Brand"
HIGH_VALUE_TYPE = "High Value"
# None means every private domain type is relevant except the explicitly non-private ones.
RELEVANT_PRIVATE_DOMAIN_TYPES = None
NON_RELEVANT_PRIVATE_DOMAIN_TYPES = ["Offline Only"]
DEDUP_KEYS = ["biz_id", "trans_date", "store_id"]
STL_PERIOD = 12
GROWTH_RATIO = 1.05   # trend / average monthly amount >= this -> Growth
STABLE_RATIO = 0.95   # trend / average monthly amount >= this -> Stable, otherwise Potential

# Configurable RFM thresholds. Each entry is either None (quantile terciles are
# computed from the data) or a tuple (t1, t2):
#   recency:   days; score 3 if value <= t1, 2 if <= t2, else 1
#   frequency: avg monthly transactions; score 3 if value >= t2, 2 if >= t1, else 1
#   monetary:  avg monthly amount; score 3 if value >= t2, 2 if >= t1, else 1
RFM_THRESHOLDS = {"recency": None, "frequency": None, "monetary": None}

# Keys are (R_high, F_high, M_high) where 1 means score 3.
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
SEGMENT_ORDER = [
    "High-Value Customer",
    "Important Retention Customer",
    "Important Development Customer",
    "Important Recovery Customer",
    "General Value Customer",
    "General Retained Customer",
    "General Development Customer",
    "General New Customer",
]

RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
DECOMP_COLUMNS = ["store_id", "trend", "seasonal", "residual"]
TAG_COLUMNS = ["store_id", "value_tag"]
PROCESSED_EXTRA_COLUMNS = [
    "recency",
    "frequency",
    "monetary",
    "segment",
    "value_tag",
    "detail_link",
]


def _stl_last_components(values, period=STL_PERIOD):
    """Simplified STL decomposition (inner loop with loess-like moving averages).

    Returns the trend, seasonal and residual components at the latest time point.
    """
    y = np.asarray(values, dtype=float)
    n = y.size
    if n == 0:
        return 0.0, 0.0, 0.0
    if n < 4:
        trend = np.full(n, y.mean())
        seasonal = np.zeros(n)
    else:
        period = max(2, min(period, n // 2))
        positions = np.arange(n) % period
        trend = np.full(n, y.mean())
        seasonal = np.zeros(n)
        for _ in range(3):
            deseasonalised = y - seasonal
            level = pd.Series(deseasonalised).rolling(
                window=period, center=True, min_periods=1
            ).mean()
            trend = level.rolling(window=3, center=True, min_periods=1).mean().to_numpy()
            detrended = y - trend
            cycle = np.array(
                [detrended[positions == p].mean() for p in range(period)]
            )
            cycle = cycle - cycle.mean()
            seasonal = cycle[positions]
    residual = y - trend - seasonal
    return float(trend[-1]), float(seasonal[-1]), float(residual[-1])


def _score_recency(values, t1, t2):
    return np.where(values <= t1, 3, np.where(values <= t2, 2, 1))


def _score_higher_is_better(values, t1, t2):
    return np.where(values >= t2, 3, np.where(values >= t1, 2, 1))


def build_detail_link(git_repo, store_id, store_key, trans_date):
    """Build a repository-style URI referring to warehouse, store and transaction date."""
    date_text = pd.Timestamp(trans_date).strftime("%Y-%m-%d")
    return (
        f"git://{quote(str(git_repo), safe='')}/stores/{quote(str(store_id), safe='')}"
        f"/transactions/{date_text}?store_key={quote(str(store_key), safe='')}"
    )


class DataProcessor:
    """Runs the cleansing, feature engineering and segmentation pipeline."""

    def __init__(self, relevant_private_domain_types=None, rfm_thresholds=None):
        if relevant_private_domain_types is None:
            self.relevant_private_domain_types = None
        else:
            self.relevant_private_domain_types = list(relevant_private_domain_types)
        self.rfm_thresholds = dict(RFM_THRESHOLDS)
        if rfm_thresholds:
            self.rfm_thresholds.update(rfm_thresholds)
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None

    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy() if store_df is not None else pd.DataFrame()
        self.sales_df = sales_df.copy() if sales_df is not None else pd.DataFrame()
        self.warehouse_df = (
            warehouse_df.copy() if warehouse_df is not None else pd.DataFrame()
        )

    def _ensure_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise RuntimeError("No data loaded. Call load_data() first.")

    def _private_domain_mask(self, private_domain):
        if self.relevant_private_domain_types is not None:
            return private_domain.isin(self.relevant_private_domain_types)
        return private_domain.notna() & ~private_domain.isin(NON_RELEVANT_PRIVATE_DOMAIN_TYPES)

    def data_integration(self):
        """Clean, filter, join and deduplicate the loaded tables."""
        self._ensure_loaded()

        # Store dimension: fill missing brand names, keep relevant high-value stores.
        stores = self.store_df.copy()
        brand = stores["brand_name"]
        blank = brand.isna() | brand.astype(str).str.strip().eq("")
        stores["brand_name"] = brand.where(~blank, DEFAULT_BRAND_NAME)
        stores["opening_date"] = pd.to_datetime(stores["opening_date"], errors="coerce")
        stores = stores[
            (stores["a_value_type"] == HIGH_VALUE_TYPE)
            & self._private_domain_mask(stores["private_domain_type"])
        ]

        # Sales detail: remove NULL amounts and abnormal (<= 0) amounts.
        sales = self.sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales.dropna(subset=["amount", "trans_date"])
        sales = sales[sales["amount"] > 0]

        # Join store dimension via store_key.
        merged = sales.merge(stores, on="store_key", how="inner", suffixes=("", "_dim"))
        if "store_id_dim" in merged.columns:
            merged = merged.drop(columns=["store_id_dim"])

        # Remove transactions earlier than the store opening date.
        merged = merged[merged["trans_date"] >= merged["opening_date"]]

        # Deduplicate on biz_id + trans_date + store_id, keeping the latest record.
        merged = merged.sort_values("trans_date", ascending=False, kind="mergesort")
        merged = merged.drop_duplicates(subset=DEDUP_KEYS, keep="first")

        # Join warehouse information via biz_id.
        warehouses = self.warehouse_df[["biz_id", "git_repo"]].drop_duplicates(
            subset=["biz_id"]
        )
        merged = merged.merge(warehouses, on="biz_id", how="inner")
        merged = merged.sort_values(["biz_id", "trans_date"], kind="mergesort")
        return merged.reset_index(drop=True)

    def calculate_rfm_metrics(self, df):
        """Per-store recency (days), frequency and monetary (average monthly values)."""
        if df is None or df.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["trans_date", "amount"])
        if data.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        now = pd.Timestamp(datetime.now())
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
        span_days = (grouped["last_date"] - grouped["first_date"]).dt.days
        months = (span_days / 30.0).clip(lower=1.0).to_numpy()
        recency = (now - grouped["last_date"]).dt.days.clip(lower=0).astype(int)

        return pd.DataFrame(
            {
                "store_id": grouped["store_id"].values,
                "recency": recency.values,
                "frequency": grouped["txn_count"].to_numpy(dtype=float) / months,
                "monetary": grouped["total_amount"].to_numpy(dtype=float) / months,
            },
            columns=RFM_COLUMNS,
        )

    def time_series_decomposition(self, df):
        """STL-style decomposition of each store's monthly transaction amount."""
        if df is None or df.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["trans_date", "amount"])

        records = []
        for store_id, group in data.groupby("store_id"):
            monthly = (
                group.set_index("trans_date")["amount"]
                .sort_index()
                .resample("MS")
                .sum()
            )
            trend, seasonal, residual = _stl_last_components(monthly.to_numpy(dtype=float))
            records.append(
                {
                    "store_id": store_id,
                    "trend": trend,
                    "seasonal": seasonal,
                    "residual": residual,
                }
            )
        return pd.DataFrame(records, columns=DECOMP_COLUMNS)

    def generate_value_tags(self, rfm_df, decomp_df):
        """Combine RFM monetary level and STL trend into value_tag labels."""
        if rfm_df is None or decomp_df is None or rfm_df.empty or decomp_df.empty:
            return pd.DataFrame(columns=TAG_COLUMNS)

        merged = rfm_df[["store_id", "monetary"]].merge(
            decomp_df[["store_id", "trend"]], on="store_id", how="inner"
        )
        if merged.empty:
            return pd.DataFrame(columns=TAG_COLUMNS)

        monetary = merged["monetary"].to_numpy(dtype=float)
        trend = merged["trend"].to_numpy(dtype=float)
        safe_monetary = np.where(monetary > 0, monetary, 1.0)
        ratio = np.where(monetary > 0, trend / safe_monetary, 0.0)
        tags = np.where(
            ratio >= GROWTH_RATIO,
            "Growth High Value",
            np.where(ratio >= STABLE_RATIO, "Stable High Value", "Potential High Value"),
        )
        return pd.DataFrame(
            {"store_id": merged["store_id"].values, "value_tag": tags},
            columns=TAG_COLUMNS,
        )

    def _resolve_thresholds(self, name, values):
        configured = self.rfm_thresholds.get(name)
        if configured is None:
            q1, q2 = np.quantile(values, [1.0 / 3.0, 2.0 / 3.0])
            return float(q1), float(q2)
        return float(configured[0]), float(configured[1])

    def rfm_segmentation(self, rfm_df):
        """Assign R/F/M scores (1-3, 3 best) and one of 8 segment types."""
        score_columns = ["R_score", "F_score", "M_score", "segment"]
        if rfm_df is None or rfm_df.empty:
            result = pd.DataFrame(columns=list(RFM_COLUMNS) + score_columns)
            return result

        result = rfm_df.copy()
        recency = result["recency"].to_numpy(dtype=float)
        frequency = result["frequency"].to_numpy(dtype=float)
        monetary = result["monetary"].to_numpy(dtype=float)

        r_t1, r_t2 = self._resolve_thresholds("recency", recency)
        f_t1, f_t2 = self._resolve_thresholds("frequency", frequency)
        m_t1, m_t2 = self._resolve_thresholds("monetary", monetary)

        r_score = _score_recency(recency, r_t1, r_t2).astype(int)
        f_score = _score_higher_is_better(frequency, f_t1, f_t2).astype(int)
        m_score = _score_higher_is_better(monetary, m_t1, m_t2).astype(int)

        result["R_score"] = r_score
        result["F_score"] = f_score
        result["M_score"] = m_score
        result["segment"] = [
            SEGMENT_MAP[(int(r == 3), int(f == 3), int(m == 3))]
            for r, f, m in zip(r_score, f_score, m_score)
        ]
        return result

    def segment_statistics(self, df):
        """Store count and amount contribution proportions for each segment type."""
        columns = [
            "segment",
            "store_count",
            "store_count_proportion",
            "amount",
            "amount_contribution_proportion",
        ]
        if df is None or df.empty or "segment" not in df.columns:
            return pd.DataFrame(columns=columns)

        total_stores = df["store_id"].nunique()
        total_amount = float(pd.to_numeric(df["amount"], errors="coerce").sum())
        rows = []
        for segment in SEGMENT_ORDER:
            sub = df[df["segment"] == segment]
            store_count = int(sub["store_id"].nunique())
            amount = float(pd.to_numeric(sub["amount"], errors="coerce").sum())
            rows.append(
                {
                    "segment": segment,
                    "store_count": store_count,
                    "store_count_proportion": (
                        store_count / total_stores if total_stores else 0.0
                    ),
                    "amount": amount,
                    "amount_contribution_proportion": (
                        amount / total_amount if total_amount else 0.0
                    ),
                }
            )
        return pd.DataFrame(rows, columns=columns)

    def process_all(self):
        """Run the whole pipeline; returns one row per transaction."""
        integrated = self.data_integration()
        if integrated.empty:
            return pd.DataFrame(columns=list(integrated.columns) + PROCESSED_EXTRA_COLUMNS)

        rfm_input = integrated[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(rfm_input)
        decomp = self.time_series_decomposition(rfm_input)
        tags = self.generate_value_tags(rfm, decomp)
        segments = self.rfm_segmentation(rfm)

        result = integrated.merge(rfm, on="store_id", how="left")
        result = result.merge(segments[["store_id", "segment"]], on="store_id", how="left")
        result = result.merge(tags, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])

        dates = result["trans_date"].dt.strftime("%Y-%m-%d")
        repo = result["git_repo"].astype(str).map(lambda v: quote(v, safe=""))
        store = result["store_id"].astype(str).map(lambda v: quote(v, safe=""))
        key = result["store_key"].astype(str).map(lambda v: quote(v, safe=""))
        result["detail_link"] = (
            "git://" + repo + "/stores/" + store + "/transactions/" + dates
            + "?store_key=" + key
        )
        return result.reset_index(drop=True)
