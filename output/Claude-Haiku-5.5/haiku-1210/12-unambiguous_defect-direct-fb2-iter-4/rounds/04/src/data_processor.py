"""Data loading, cleansing, feature engineering, RFM segmentation and the
end-to-end processing pipeline for high-value store analytics."""

import numpy as np
import pandas as pd
from datetime import datetime


# Private domain types considered relevant are those not listed here.
NON_RELEVANT_PRIVATE_DOMAIN_TYPES = [
    "Public Domain",
    "Partner Channel",
]
HIGH_VALUE_TYPE = "High Value"
DEFAULT_BRAND_NAME = "Unknown Brand"
DEFAULT_WAREHOUSE = "unknown-warehouse"
STL_SEASONAL_PERIOD = 12
DETAIL_LINK_PREFIX = "repo://"

# Ratio of trend level to average monthly amount used for value tags
GROWTH_RATIO = 1.05
POTENTIAL_RATIO = 0.95

RESULT_COLUMNS = [
    "store_key", "store_id", "brand_name", "org_path", "private_domain_type",
    "a_value_type", "opening_date", "trans_date", "amount", "biz_id", "git_repo",
    "recency", "frequency", "monetary", "segment", "value_tag", "detail_link",
]

_JOIN_KEY = "_join_key"


class DataProcessor:
    """Processes the simulated store, sales and warehouse tables."""

    # Configurable industry thresholds.
    # recency (days since last transaction): score 3 if <= high, 2 if <= mid, else 1
    # frequency (avg monthly transactions): score 3 if >= high, 2 if >= mid, else 1
    # monetary (avg monthly transaction amount): score 3 if >= high, 2 if >= mid, else 1
    RFM_THRESHOLDS = {
        "recency": {"high": 30, "mid": 90},
        "frequency": {"high": 4, "mid": 2},
        "monetary": {"high": 3000, "mid": 1500},
    }

    # (R high, F high, M high) -> segment name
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

    def __init__(self):
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None

    # ------------------------------------------------------------------ #
    # Loading and integration
    # ------------------------------------------------------------------ #
    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy() if store_df is not None else None
        self.sales_df = sales_df.copy() if sales_df is not None else None
        self.warehouse_df = warehouse_df.copy() if warehouse_df is not None else None

    def _require_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise RuntimeError("No data loaded. Call load_data() first.")

    @staticmethod
    def _normalize_key(series):
        """Normalize join key values so that int/float/string representations
        of the same key compare equal."""
        def _norm(v):
            if v is None or (isinstance(v, float) and np.isnan(v)):
                return None
            if isinstance(v, (float, np.floating)) and float(v).is_integer():
                return str(int(v))
            return str(v).strip()
        return series.map(_norm)

    def data_integration(self):
        """Join store, sales and warehouse tables and keep only relevant high-value stores."""
        self._require_loaded()

        # Store dimension: keep high-value stores whose private domain type is relevant
        stores = self.store_df.copy()
        domain = stores["private_domain_type"]
        mask = (
            stores["a_value_type"].astype(str).str.strip().eq(HIGH_VALUE_TYPE)
            & domain.notna()
            & ~domain.astype(str).str.strip().isin(NON_RELEVANT_PRIVATE_DOMAIN_TYPES)
        )
        stores = stores[mask].copy()

        # Join sales detail with store dimension on store_key
        sales = self.sales_df.copy()
        sales[_JOIN_KEY] = self._normalize_key(sales["store_key"])
        stores_side = stores.copy()
        stores_side[_JOIN_KEY] = self._normalize_key(stores_side["store_key"])
        stores_side = stores_side.drop(columns=["store_key"])
        joined = sales.merge(stores_side, on=_JOIN_KEY, how="inner")
        joined = joined.drop(columns=[_JOIN_KEY])

        # Join with warehouse information on biz_id
        warehouse = self.warehouse_df.copy()
        warehouse[_JOIN_KEY] = self._normalize_key(warehouse["biz_id"])
        warehouse = warehouse.drop(columns=["biz_id"]).drop_duplicates(subset=[_JOIN_KEY])
        joined[_JOIN_KEY] = self._normalize_key(joined["biz_id"])
        joined = joined.merge(warehouse, on=_JOIN_KEY, how="left")
        joined = joined.drop(columns=[_JOIN_KEY])

        return joined.reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # Cleansing
    # ------------------------------------------------------------------ #
    def _cleanse(self, df):
        out = df.copy()

        # Missing brand names -> default value
        brand = out["brand_name"]
        missing = brand.isna() | brand.astype(str).str.strip().eq("")
        out["brand_name"] = brand.where(~missing, DEFAULT_BRAND_NAME)

        out["trans_date"] = pd.to_datetime(out["trans_date"])
        out["opening_date"] = pd.to_datetime(out["opening_date"])
        out["amount"] = pd.to_numeric(out["amount"], errors="coerce")

        # Missing amounts removed
        out = out[out["amount"].notna()]
        # Outliers: non-positive amounts or transactions before opening date
        out = out[out["amount"] > 0]
        out = out[out["trans_date"] >= out["opening_date"]]

        # Deduplication on composite key, keeping the first row after
        # sorting by trans_date descending (latest record)
        out = out.sort_values("trans_date", ascending=False, kind="mergesort")
        out = out.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")

        out["git_repo"] = out["git_repo"].fillna(DEFAULT_WAREHOUSE)
        return out.reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # Feature engineering
    # ------------------------------------------------------------------ #
    def calculate_rfm_metrics(self, df):
        """One row per store: store_id, recency, frequency, monetary."""
        columns = ["store_id", "recency", "frequency", "monetary"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = data["amount"].astype(float)

        agg = data.groupby("store_id").agg(
            first_date=("trans_date", "min"),
            last_date=("trans_date", "max"),
            txn_count=("amount", "size"),
            total_amount=("amount", "sum"),
        ).reset_index()

        now = pd.Timestamp(datetime.now())
        recency = (now - agg["last_date"]).dt.days.clip(lower=0)
        months = ((agg["last_date"] - agg["first_date"]).dt.days / 30.0).clip(lower=1.0)

        result = pd.DataFrame({
            "store_id": agg["store_id"].values,
            "recency": recency.astype(float).values,
            "frequency": (agg["txn_count"] / months).astype(float).values,
            "monetary": (agg["total_amount"] / months).astype(float).values,
        })
        return result.reset_index(drop=True)

    @staticmethod
    def _stl_like(y):
        """Simplified STL-style decomposition (moving-average trend,
        period-averaged seasonal component, remaining residual).
        Returns three arrays of the same length as y."""
        n = len(y)
        if n == 1:
            return y.copy(), np.zeros(1), np.zeros(1)

        if n >= 2 * STL_SEASONAL_PERIOD:
            period = STL_SEASONAL_PERIOD
            window = period + 1  # odd window for centred moving average
        else:
            period = 1
            window = 3 if n >= 3 else 1

        trend = pd.Series(y).rolling(window=window, center=True, min_periods=1).mean().to_numpy()
        detrended = y - trend

        if period > 1:
            idx = np.arange(n) % period
            means = np.array([detrended[idx == k].mean() for k in range(period)])
            means = means - means.mean()
            seasonal = means[idx]
        else:
            seasonal = np.zeros(n)

        residual = y - trend - seasonal
        return trend, seasonal, residual

    def time_series_decomposition(self, df):
        """One row per store: store_id, trend, seasonal, residual (latest values)
        computed on the store's monthly transaction amount totals."""
        columns = ["store_id", "trend", "seasonal", "residual"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = data["amount"].astype(float)
        data["month"] = data["trans_date"].dt.to_period("M").dt.to_timestamp()

        rows = []
        for store_id, group in data.groupby("store_id"):
            monthly = group.groupby("month")["amount"].sum().sort_index()
            full_index = pd.date_range(monthly.index.min(), monthly.index.max(), freq="MS")
            series = monthly.reindex(full_index).astype(float).interpolate(limit_direction="both")
            y = series.to_numpy(dtype=float)
            trend, seasonal, residual = self._stl_like(y)
            rows.append((store_id, float(trend[-1]), float(seasonal[-1]), float(residual[-1])))

        return pd.DataFrame(rows, columns=columns)

    def generate_value_tags(self, rfm_df, decomp_df):
        """One row per store with value_tag, derived from RFM monetary level
        and the STL trend component."""
        columns = ["store_id", "value_tag"]
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=columns)

        base = rfm_df[["store_id", "monetary"]].copy()
        if decomp_df is not None and not decomp_df.empty:
            base = base.merge(decomp_df[["store_id", "trend"]], on="store_id", how="left")
        else:
            base["trend"] = np.nan

        monetary = base["monetary"].astype(float)
        trend = base["trend"].astype(float).fillna(monetary)
        denominator = monetary.where(monetary > 0)
        ratio = (trend / denominator).replace([np.inf, -np.inf], np.nan).fillna(1.0)

        tags = np.select(
            [ratio.to_numpy() >= GROWTH_RATIO, ratio.to_numpy() <= POTENTIAL_RATIO],
            ["Growth High Value", "Potential High Value"],
            default="Stable High Value",
        )
        return pd.DataFrame({"store_id": base["store_id"].to_numpy(), "value_tag": tags})

    # ------------------------------------------------------------------ #
    # RFM segmentation
    # ------------------------------------------------------------------ #
    def rfm_segmentation(self, rfm_df):
        """Adds R_score, F_score, M_score (1-3) and segment columns."""
        df = rfm_df.copy()
        if df.empty:
            for col in ["R_score", "F_score", "M_score"]:
                df[col] = pd.Series(dtype=int)
            df["segment"] = pd.Series(dtype=object)
            return df

        t = self.RFM_THRESHOLDS
        rec = df["recency"].astype(float).to_numpy()
        freq = df["frequency"].astype(float).to_numpy()
        mon = df["monetary"].astype(float).to_numpy()

        r_score = np.where(rec <= t["recency"]["high"], 3,
                           np.where(rec <= t["recency"]["mid"], 2, 1))
        f_score = np.where(freq >= t["frequency"]["high"], 3,
                           np.where(freq >= t["frequency"]["mid"], 2, 1))
        m_score = np.where(mon >= t["monetary"]["high"], 3,
                           np.where(mon >= t["monetary"]["mid"], 2, 1))

        df["R_score"] = r_score.astype(int)
        df["F_score"] = f_score.astype(int)
        df["M_score"] = m_score.astype(int)
        df["segment"] = [
            self.SEGMENT_MAP[(bool(r == 3), bool(f == 3), bool(m == 3))]
            for r, f, m in zip(r_score, f_score, m_score)
        ]
        return df.reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # Pipeline
    # ------------------------------------------------------------------ #
    def process_all(self):
        """Run the whole pipeline; one row per transaction."""
        joined = self.data_integration()
        if joined.empty:
            return pd.DataFrame(columns=RESULT_COLUMNS)

        clean = self._cleanse(joined)
        if clean.empty:
            return pd.DataFrame(columns=RESULT_COLUMNS)

        rfm = self.calculate_rfm_metrics(clean)
        decomp = self.time_series_decomposition(clean)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        result = clean.merge(
            seg[["store_id", "recency", "frequency", "monetary", "segment"]],
            on="store_id", how="left",
        )
        result = result.merge(tags, on="store_id", how="left")

        # Detail link: repository URI referring to warehouse, store and transaction date.
        # Format: repo://{git_repo}/stores/{store_key}/{store_id}?trans_date={YYYY-MM-DD}
        date_str = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = (
            DETAIL_LINK_PREFIX
            + result["git_repo"].astype(str)
            + "/stores/"
            + result["store_key"].map(self._normalize_key_scalar)
            + "/"
            + result["store_id"].astype(str)
            + "?trans_date="
            + date_str
        )

        result = result.sort_values(["biz_id", "trans_date"], kind="mergesort")
        return result.reset_index(drop=True)

    @staticmethod
    def _normalize_key_scalar(v):
        if isinstance(v, (float, np.floating)) and float(v).is_integer():
            return str(int(v))
        return str(v).strip()
