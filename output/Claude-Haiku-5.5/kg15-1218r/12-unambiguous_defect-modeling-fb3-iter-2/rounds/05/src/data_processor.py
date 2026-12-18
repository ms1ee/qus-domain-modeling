"""Data integration, cleansing, RFM and STL feature engineering, and segmentation.

Pipeline overview:
    load_data -> data_integration (multi-table join and relevance filter)
              -> cleanse (missing values, outliers, deduplication)
              -> calculate_rfm_metrics / time_series_decomposition
              -> generate_value_tags / rfm_segmentation
              -> process_all (one row per transaction with all results)
"""

from datetime import datetime

import numpy as np
import pandas as pd


HIGH_VALUE_TYPE = "High Value"
RELEVANT_PRIVATE_DOMAIN_TYPES = ("Membership", "Private Domain")
DEFAULT_BRAND = "Unknown Brand"
DETAIL_LINK_SCHEME = "repo"

JOINED_COLUMNS = [
    "store_key",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "a_value_type",
    "opening_date",
    "trans_date",
    "biz_id",
    "amount",
    "git_repo",
]

PROCESSED_COLUMNS = JOINED_COLUMNS + [
    "recency",
    "frequency",
    "monetary",
    "segment",
    "value_tag",
    "detail_link",
]

RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
DECOMP_COLUMNS = ["store_id", "trend", "seasonal", "residual"]
TAG_COLUMNS = ["store_id", "value_tag", "avg_monthly_amount"]
STATS_COLUMNS = [
    "segment",
    "store_count",
    "store_count_proportion",
    "total_amount",
    "amount_contribution_proportion",
]

# Eight RFM segment types. Keys are (R is high, F is high, M is high).
SEGMENT_NAMES = (
    "High-Value Customer",                # R high, F high, M high
    "Important Retention Customer",       # R low,  F high, M high
    "Important Development Customer",     # R high, F low,  M high
    "Important Recovery Customer",        # R low,  F low,  M high
    "General Value Customer",             # R high, F high, M low
    "General Retained Customer",          # R low,  F high, M low
    "General New Customer",               # R high, F low,  M low
    "General Development Customer",       # R low,  F low,  M low
)

SEGMENT_BY_PATTERN = {
    (True, True, True): SEGMENT_NAMES[0],
    (False, True, True): SEGMENT_NAMES[1],
    (True, False, True): SEGMENT_NAMES[2],
    (False, False, True): SEGMENT_NAMES[3],
    (True, True, False): SEGMENT_NAMES[4],
    (False, True, False): SEGMENT_NAMES[5],
    (True, False, False): SEGMENT_NAMES[6],
    (False, False, False): SEGMENT_NAMES[7],
}


class DataProcessor:
    """Runs the integration, cleansing, feature engineering and segmentation pipeline."""

    # Configurable industry thresholds: (high-tier threshold, medium-tier threshold).
    # Recency is in days since the last transaction (smaller is better).
    # Frequency is average monthly transactions (larger is better).
    # Monetary is average monthly transaction amount (larger is better).
    RFM_THRESHOLDS = {
        "recency_days": (30, 90),
        "frequency": (1.0, 0.5),
        "monetary": (800.0, 300.0),
    }

    STL_PERIOD = 12
    STL_SEASONAL_WINDOW = 7
    STL_INNER_ITERATIONS = 2

    GROWTH_RATIO = 1.05
    STABLE_RATIO = 0.95

    def __init__(self):
        self._store_df = None
        self._sales_df = None
        self._warehouse_df = None

    # ------------------------------------------------------------------
    # Loading and integration
    # ------------------------------------------------------------------
    def load_data(self, store_df, sales_df, warehouse_df):
        if store_df is None or sales_df is None or warehouse_df is None:
            raise ValueError("store_df, sales_df and warehouse_df must not be None")
        self._store_df = store_df.copy()
        self._sales_df = sales_df.copy()
        self._warehouse_df = warehouse_df.copy()

    def _check_loaded(self):
        if self._store_df is None or self._sales_df is None or self._warehouse_df is None:
            raise RuntimeError("No data loaded. Call load_data first.")

    def data_integration(self):
        """Multi-table join and relevance filter of the loaded tables.

        Links the store dimension table and the sales detail table via store_key,
        links the sales detail table with the warehouse table via biz_id, and keeps
        only high-value stores whose private domain type is relevant.
        Returns the joined and filtered rows with all their columns.
        """
        self._check_loaded()

        stores = self._store_df.copy()
        stores["opening_date"] = pd.to_datetime(stores["opening_date"], errors="coerce")
        store_mask = (stores["a_value_type"] == HIGH_VALUE_TYPE) & stores[
            "private_domain_type"
        ].isin(RELEVANT_PRIVATE_DOMAIN_TYPES)
        stores = stores[store_mask]

        sales = self._sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")

        warehouse = self._warehouse_df.drop_duplicates(subset=["biz_id"])

        df = sales.merge(stores, on="store_key", how="inner")
        df = df.merge(warehouse, on="biz_id", how="inner")
        return df.sort_values(
            ["biz_id", "trans_date", "store_id"], kind="mergesort"
        ).reset_index(drop=True)

    def _cleanse(self, df):
        """Missing value handling, outlier filtering and deduplication on joined rows."""
        if df is None or len(df) == 0:
            return df.copy() if df is not None else pd.DataFrame(columns=JOINED_COLUMNS)

        out = df.copy()

        # Missing values: default brand and drop NULL amounts.
        brand = out["brand_name"].astype(object)
        empty_brand = brand.isna() | (brand.astype(str).str.strip() == "")
        out["brand_name"] = brand.mask(empty_brand, DEFAULT_BRAND)
        out = out.dropna(subset=["amount", "trans_date"])

        # Outlier filtering: non-positive amounts and transactions before opening.
        out["opening_date"] = pd.to_datetime(out["opening_date"], errors="coerce")
        out = out[(out["amount"] > 0) & (out["trans_date"] >= out["opening_date"])]

        # Deduplication on (biz_id, trans_date, store_id), keeping the latest
        # record (first row after sorting by trans_date descending).
        out = out.sort_values("trans_date", ascending=False, kind="mergesort")
        out = out.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")
        out = out.sort_values(
            ["biz_id", "trans_date", "store_id"], kind="mergesort"
        ).reset_index(drop=True)
        return out

    # ------------------------------------------------------------------
    # RFM metrics
    # ------------------------------------------------------------------
    def calculate_rfm_metrics(self, df):
        """Compute recency (days), frequency and monetary per store.

        frequency: average monthly transactions.
        monetary:  average monthly transaction amount.
        Month count per store: (last trans_date - first trans_date).days / 30, at least 1.
        """
        if df is None or len(df) == 0:
            return pd.DataFrame(columns=RFM_COLUMNS)

        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"], errors="coerce")
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")
        d = d.dropna(subset=["store_id", "trans_date", "amount"])
        if d.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        grouped = (
            d.groupby("store_id")
            .agg(
                first_date=("trans_date", "min"),
                last_date=("trans_date", "max"),
                txn_count=("amount", "size"),
                total_amount=("amount", "sum"),
            )
            .reset_index()
        )

        span_days = (grouped["last_date"] - grouped["first_date"]).dt.days.to_numpy(float)
        months = np.maximum(span_days / 30.0, 1.0)

        now = pd.Timestamp(datetime.now())
        recency_days = (now - grouped["last_date"]).dt.days.to_numpy()
        recency = np.maximum(recency_days, 0).astype(int)

        frequency = grouped["txn_count"].to_numpy(float) / months
        monetary = grouped["total_amount"].to_numpy(float) / months

        return pd.DataFrame(
            {
                "store_id": grouped["store_id"].to_numpy(),
                "recency": recency,
                "frequency": np.round(frequency, 4),
                "monetary": np.round(monetary, 2),
            },
            columns=RFM_COLUMNS,
        )

    # ------------------------------------------------------------------
    # STL time-series decomposition
    # ------------------------------------------------------------------
    def time_series_decomposition(self, df):
        """Apply STL decomposition to each store's monthly transaction amount.

        Returns one row per store with the latest trend, seasonal and residual values.
        """
        if df is None or len(df) == 0:
            return pd.DataFrame(columns=DECOMP_COLUMNS)

        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"], errors="coerce")
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")
        d = d.dropna(subset=["store_id", "trans_date", "amount"])

        rows = []
        for store_id, g in d.groupby("store_id"):
            monthly = (
                g.groupby(g["trans_date"].dt.to_period("M"))["amount"].sum().sort_index()
            )
            full_range = pd.period_range(monthly.index.min(), monthly.index.max(), freq="M")
            series = monthly.reindex(full_range, fill_value=0.0).to_numpy(dtype=float)
            comp = self._stl_decompose(series)
            rows.append(
                {
                    "store_id": store_id,
                    "trend": round(float(comp["trend"][-1]), 4),
                    "seasonal": round(float(comp["seasonal"][-1]), 4),
                    "residual": round(float(comp["residual"][-1]), 4),
                }
            )
        return pd.DataFrame(rows, columns=DECOMP_COLUMNS)

    def _stl_decompose(self, y):
        """Simplified STL (Loess-based seasonal-trend decomposition) using numpy/pandas."""
        y = np.asarray(y, dtype=float)
        n = y.size
        period = self.STL_PERIOD

        if n < 2 * period:
            trend = self._loess(y, min(n, 5))
            seasonal = np.zeros(n)
            residual = y - trend - seasonal
            return {"trend": trend, "seasonal": seasonal, "residual": residual}

        sw = self.STL_SEASONAL_WINDOW
        tw = int(np.ceil(1.5 * period / (1.0 - 1.5 / sw)))
        if tw % 2 == 0:
            tw += 1

        trend = np.zeros(n)
        seasonal = np.zeros(n)
        for _ in range(self.STL_INNER_ITERATIONS):
            detrended = y - trend
            cycle = np.zeros(n)
            for k in range(period):
                idx = np.arange(k, n, period)
                if idx.size == 0:
                    continue
                cycle[idx] = self._loess(detrended[idx], min(sw, idx.size))
            low = self._centered_ma(self._centered_ma(self._centered_ma(cycle, period), period), 3)
            seasonal = cycle - low
            deseasonalised = y - seasonal
            trend = self._loess(deseasonalised, min(tw, n))

        residual = y - trend - seasonal
        return {"trend": trend, "seasonal": seasonal, "residual": residual}

    @staticmethod
    def _centered_ma(x, window):
        window = max(int(window), 1)
        return pd.Series(np.asarray(x, dtype=float)).rolling(
            window=window, center=True, min_periods=1
        ).mean().to_numpy()

    @staticmethod
    def _loess(y, window):
        """Local linear regression with tricube weights evaluated at every point."""
        y = np.asarray(y, dtype=float)
        n = y.size
        if n <= 1:
            return y.copy()
        k = int(min(max(int(window), 1), n))
        half = k // 2
        fitted = np.empty(n)
        for i in range(n):
            lo = min(max(i - half, 0), n - k)
            hi = lo + k
            idx = np.arange(lo, hi)
            x = (idx - i).astype(float)
            h = max(i - lo, hi - 1 - i) + 1.0
            u = np.abs(x) / h
            w = np.clip(1.0 - u ** 3, 0.0, None) ** 3
            ys = y[lo:hi]
            sw = float(w.sum())
            if sw <= 0.0:
                fitted[i] = ys.mean()
                continue
            if k <= 2:
                fitted[i] = float(np.sum(w * ys) / sw)
                continue
            sx = float(np.sum(w * x))
            sxx = float(np.sum(w * x * x))
            sy = float(np.sum(w * ys))
            sxy = float(np.sum(w * x * ys))
            den = sw * sxx - sx * sx
            if abs(den) < 1e-12:
                fitted[i] = sy / sw
            else:
                fitted[i] = (sxx * sy - sx * sxy) / den
        return fitted

    # ------------------------------------------------------------------
    # High-value attribute tags
    # ------------------------------------------------------------------
    def generate_value_tags(self, rfm_df, decomp_df):
        """Generate value_tag per store from RFM monetary metric and STL trend level.

        The STL trend level is compared with the average monthly amount:
        ratio >= 1.05 -> "Growth High Value"; ratio >= 0.95 -> "Stable High Value";
        otherwise "Potential High Value".
        """
        if rfm_df is None or len(rfm_df) == 0:
            return pd.DataFrame(columns=TAG_COLUMNS)

        base = rfm_df[["store_id", "monetary"]].rename(
            columns={"monetary": "avg_monthly_amount"}
        )
        if decomp_df is not None and len(decomp_df) > 0:
            merged = base.merge(decomp_df[["store_id", "trend"]], on="store_id", how="left")
        else:
            merged = base.assign(trend=np.nan)
        merged["trend"] = merged["trend"].fillna(merged["avg_monthly_amount"])

        amount = merged["avg_monthly_amount"].to_numpy(dtype=float)
        trend = merged["trend"].to_numpy(dtype=float)
        safe_amount = np.where(amount > 0, amount, 1.0)
        ratio = np.where(amount > 0, trend / safe_amount, 0.0)

        tags = np.select(
            [ratio >= self.GROWTH_RATIO, ratio >= self.STABLE_RATIO],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return pd.DataFrame(
            {
                "store_id": merged["store_id"].to_numpy(),
                "value_tag": tags,
                "avg_monthly_amount": np.round(amount, 2),
            },
            columns=TAG_COLUMNS,
        )

    # ------------------------------------------------------------------
    # RFM segmentation
    # ------------------------------------------------------------------
    def rfm_segmentation(self, rfm_df):
        """Add R_score, F_score, M_score (1-3) and the 8-type segment label."""
        out_columns = RFM_COLUMNS + ["R_score", "F_score", "M_score", "segment"]
        if rfm_df is None or len(rfm_df) == 0:
            return pd.DataFrame(columns=out_columns)

        out = rfm_df.copy().reset_index(drop=True)
        rec = out["recency"].to_numpy(dtype=float)
        freq = out["frequency"].to_numpy(dtype=float)
        mon = out["monetary"].to_numpy(dtype=float)

        r_hi, r_mid = self.RFM_THRESHOLDS["recency_days"]
        f_hi, f_mid = self.RFM_THRESHOLDS["frequency"]
        m_hi, m_mid = self.RFM_THRESHOLDS["monetary"]

        r_score = np.select([rec <= r_hi, rec <= r_mid], [3, 2], default=1).astype(int)
        f_score = np.select([freq >= f_hi, freq >= f_mid], [3, 2], default=1).astype(int)
        m_score = np.select([mon >= m_hi, mon >= m_mid], [3, 2], default=1).astype(int)

        out["R_score"] = r_score
        out["F_score"] = f_score
        out["M_score"] = m_score
        out["segment"] = [
            SEGMENT_BY_PATTERN[(bool(r == 3), bool(f == 3), bool(m == 3))]
            for r, f, m in zip(r_score, f_score, m_score)
        ]
        return out[out_columns]

    def calculate_segment_statistics(self, processed_df):
        """Store count proportion and transaction amount contribution per segment."""
        if processed_df is None or len(processed_df) == 0:
            return pd.DataFrame(columns=STATS_COLUMNS)

        stores = processed_df[["store_id", "segment"]].drop_duplicates(subset=["store_id"])
        total_stores = len(stores)
        store_counts = stores.groupby("segment").size()
        amounts = processed_df.groupby("segment")["amount"].sum()
        total_amount = float(processed_df["amount"].sum())

        out = pd.DataFrame({"store_count": store_counts, "total_amount": amounts}).fillna(0)
        out.index.name = "segment"
        out["store_count"] = out["store_count"].astype(int)
        out["store_count_proportion"] = out["store_count"] / max(total_stores, 1)
        if total_amount > 0:
            out["amount_contribution_proportion"] = out["total_amount"] / total_amount
        else:
            out["amount_contribution_proportion"] = 0.0
        out = out.reset_index().sort_values("store_count", ascending=False)
        out["store_count_proportion"] = out["store_count_proportion"].round(4)
        out["amount_contribution_proportion"] = out["amount_contribution_proportion"].round(4)
        out["total_amount"] = out["total_amount"].round(2)
        return out[STATS_COLUMNS].reset_index(drop=True)

    # ------------------------------------------------------------------
    # Whole pipeline
    # ------------------------------------------------------------------
    @staticmethod
    def _build_detail_link(git_repo, store_key, store_id, trans_date):
        """Repository URI referring to the warehouse, the store and the transaction date."""
        date_str = pd.Timestamp(trans_date).strftime("%Y-%m-%d")
        return (
            f"{DETAIL_LINK_SCHEME}://{git_repo}/stores/{store_key}/{store_id}"
            f"/transactions/{date_str}"
        )

    def process_all(self):
        """Run the whole pipeline; returns one row per transaction."""
        joined = self.data_integration()
        df = self._cleanse(joined)
        if df is None or df.empty:
            return pd.DataFrame(columns=PROCESSED_COLUMNS)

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
        result = result.merge(tags[["store_id", "value_tag"]], on="store_id", how="left")
        result["detail_link"] = [
            self._build_detail_link(repo, skey, sid, dt)
            for repo, skey, sid, dt in zip(
                result["git_repo"],
                result["store_key"],
                result["store_id"],
                result["trans_date"],
            )
        ]
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        result["frequency"] = result["frequency"].astype(float)
        result["monetary"] = result["monetary"].astype(float)
        return result[PROCESSED_COLUMNS].reset_index(drop=True)
