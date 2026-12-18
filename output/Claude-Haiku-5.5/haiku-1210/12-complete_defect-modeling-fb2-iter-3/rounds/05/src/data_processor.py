"""Data extraction, cleansing, feature engineering, RFM segmentation and pipeline."""

from datetime import datetime

import numpy as np
import pandas as pd


class DataProcessor:
    """Processes the simulated high-value store tables end to end."""

    HIGH_VALUE = "High Value"
    DEFAULT_BRAND = "Unknown Brand"
    STL_PERIOD = 12
    # Detail page link template; every placeholder is filled from the transaction row
    DETAIL_LINK_TEMPLATE = (
        "https://retail-ops.local/details"
        "?store_key={store_key}&store_id={store_id}&biz_id={biz_id}&trans_date={trans_date}"
    )

    # Value tag thresholds on trend / average transaction amount ratio
    GROWTH_RATIO = 1.1
    STABLE_RATIO = 0.9

    # (R high, F high, M high) -> segment name
    SEGMENT_NAMES = {
        (1, 1, 1): "High-Value Customer",
        (0, 1, 1): "Important Retention Customer",
        (1, 0, 1): "Important Development Customer",
        (0, 0, 1): "Important Recovery Customer",
        (1, 1, 0): "General Value Customer",
        (0, 1, 0): "General Retained Customer",
        (1, 0, 0): "General Development Customer",
        (0, 0, 0): "General New Customer",
    }

    STORE_REQUIRED = ["store_key", "store_id", "brand_name", "a_value_type", "opening_date"]
    SALES_REQUIRED = ["trans_date", "store_key", "amount", "biz_id"]
    WAREHOUSE_REQUIRED = ["biz_id", "git_repo"]

    RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
    DECOMP_COLUMNS = ["store_id", "trend", "seasonal", "residual"]

    def __init__(self):
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None

    # ------------------------------------------------------------------
    # Loading and integration
    # ------------------------------------------------------------------
    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy() if store_df is not None else pd.DataFrame(columns=self.STORE_REQUIRED)
        self.sales_df = sales_df.copy() if sales_df is not None else pd.DataFrame(columns=self.SALES_REQUIRED)
        self.warehouse_df = (
            warehouse_df.copy() if warehouse_df is not None else pd.DataFrame(columns=self.WAREHOUSE_REQUIRED)
        )

    @staticmethod
    def _join_key(series):
        """Normalised string join key (used only for matching, never written to output)."""
        return series.astype(str).str.strip()

    def data_integration(self):
        """Join and cleanse (filter) the loaded tables. Deduplication is applied in process_all()."""
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise ValueError("No data loaded. Call load_data() first.")

        self._check_columns(self.store_df, self.STORE_REQUIRED, "store")
        self._check_columns(self.sales_df, self.SALES_REQUIRED, "sales")
        self._check_columns(self.warehouse_df, self.WAREHOUSE_REQUIRED, "warehouse")

        # Store dimension: fill missing brand names, keep high-value stores only
        store = self.store_df.copy()
        brand = store["brand_name"]
        empty_brand = brand.isna() | (brand.astype(str).str.strip() == "")
        store["brand_name"] = brand.where(~empty_brand, self.DEFAULT_BRAND).astype(object)
        store["opening_date"] = pd.to_datetime(store["opening_date"], errors="coerce")
        store = store[store["a_value_type"].astype(str).str.strip() == self.HIGH_VALUE]
        store = store.drop_duplicates(subset=["store_key"])
        store["_sk"] = self._join_key(store["store_key"])

        # Sales detail: remove NULL amounts, invalid dates, non-positive amounts
        sales = self.sales_df.copy()
        if "store_id" in sales.columns:
            sales = sales.rename(columns={"store_id": "sales_store_id"})
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales.dropna(subset=["amount", "trans_date"])
        sales = sales[sales["amount"] > 0]
        sales["_sk"] = self._join_key(sales["store_key"])
        sales["_biz"] = self._join_key(sales["biz_id"])

        # Link sales with high-value stores via store_key
        store_cols = [c for c in store.columns if c not in ("_sk", "store_key")]
        joined = sales.merge(store[["_sk"] + store_cols], on="_sk", how="inner")
        joined["store_key"] = joined["_sk"].map(dict(zip(store["_sk"], store["store_key"])))
        joined = joined.drop(columns=["_sk"])

        # Remove transactions earlier than the store opening date
        joined = joined[joined["trans_date"] >= joined["opening_date"]]

        # Link sales with warehouse information via biz_id (sales rows are preserved)
        warehouse = self.warehouse_df.copy()
        warehouse["_biz"] = self._join_key(warehouse["biz_id"])
        warehouse = warehouse.drop_duplicates(subset=["_biz"])
        wh_cols = [c for c in warehouse.columns if c not in ("_biz", "biz_id")]
        joined = joined.merge(warehouse[["_biz"] + wh_cols], on="_biz", how="left")
        joined["biz_id"] = joined["_biz"]
        joined = joined.drop(columns=["_biz"])

        return joined.sort_values(["biz_id", "trans_date"], kind="mergesort").reset_index(drop=True)

    @staticmethod
    def _deduplicate(df):
        """Deduplicate on biz_id + trans_date + store_id, keeping the latest record (sorted by trans_date desc)."""
        if df is None or df.empty:
            return df
        out = df.sort_values("trans_date", ascending=False, kind="mergesort")
        out = out.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")
        return out.sort_values(["biz_id", "trans_date"], kind="mergesort").reset_index(drop=True)

    @staticmethod
    def _check_columns(df, required, name):
        missing = [c for c in required if c not in df.columns]
        if missing:
            raise ValueError(f"{name} table is missing columns: {missing}")

    # ------------------------------------------------------------------
    # RFM metrics
    # ------------------------------------------------------------------
    def calculate_rfm_metrics(self, df):
        """Return one row per store: store_id, recency, frequency, monetary."""
        if df is None or df.empty:
            return pd.DataFrame(columns=self.RFM_COLUMNS)

        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"], errors="coerce")
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")
        d = d.dropna(subset=["store_id", "trans_date", "amount"])
        if d.empty:
            return pd.DataFrame(columns=self.RFM_COLUMNS)

        now = datetime.now()
        agg = d.groupby("store_id").agg(
            first_date=("trans_date", "min"),
            last_date=("trans_date", "max"),
            tx_count=("amount", "size"),
            total_amount=("amount", "sum"),
        ).reset_index()

        rows = []
        for rec in agg.itertuples(index=False):
            recency = max(int((now - rec.last_date).days), 0)
            months = max((rec.last_date - rec.first_date).days / 30.0, 1.0)
            rows.append(
                {
                    "store_id": rec.store_id,
                    "recency": recency,
                    "frequency": float(rec.tx_count) / months,
                    "monetary": float(rec.total_amount) / months,
                }
            )
        return pd.DataFrame(rows, columns=self.RFM_COLUMNS)

    # ------------------------------------------------------------------
    # Time series decomposition
    # ------------------------------------------------------------------
    def time_series_decomposition(self, df):
        """Return one row per store with the latest trend, seasonal and residual values."""
        if df is None or df.empty:
            return pd.DataFrame(columns=self.DECOMP_COLUMNS)

        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"], errors="coerce")
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")
        d = d.dropna(subset=["store_id", "trans_date", "amount"])

        rows = []
        for store_id, g in d.groupby("store_id"):
            monthly = (
                g.set_index("trans_date")["amount"]
                .sort_index()
                .resample("MS")
                .mean()
                .interpolate(limit_direction="both")
            )
            values = monthly.to_numpy(dtype=float)
            trend, seasonal, residual = self._stl_decompose(values, self.STL_PERIOD)
            rows.append(
                {
                    "store_id": store_id,
                    "trend": float(trend[-1]),
                    "seasonal": float(seasonal[-1]),
                    "residual": float(residual[-1]),
                }
            )
        return pd.DataFrame(rows, columns=self.DECOMP_COLUMNS)

    @staticmethod
    def _stl_decompose(y, period):
        """
        Lightweight STL-style decomposition (statsmodels is not available).
        Trend: centered moving average; seasonal: mean detrended value per
        period position (only when at least two full cycles exist);
        residual: remainder.
        """
        y = np.asarray(y, dtype=float)
        n = len(y)
        if n == 0:
            return np.zeros(0), np.zeros(0), np.zeros(0)

        window = min(period, n)
        if window % 2 == 0:
            window -= 1
        window = max(window, 1)
        trend = pd.Series(y).rolling(window, center=True, min_periods=1).mean().to_numpy()

        seasonal = np.zeros(n)
        if n >= 2 * period:
            detrended = y - trend
            idx = np.arange(n) % period
            pattern = np.array([detrended[idx == k].mean() for k in range(period)])
            pattern = pattern - pattern.mean()
            seasonal = pattern[idx]

        residual = y - trend - seasonal
        return trend, seasonal, residual

    # ------------------------------------------------------------------
    # Value tags
    # ------------------------------------------------------------------
    def generate_value_tags(self, rfm_df, decomp_df):
        """Return one row per store with value_tag."""
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=["store_id", "value_tag"])

        base = rfm_df[["store_id", "frequency", "monetary"]].copy()
        if decomp_df is not None and not decomp_df.empty:
            trend_df = decomp_df.reindex(columns=["store_id", "trend"])
        else:
            trend_df = pd.DataFrame(columns=["store_id", "trend"])
        merged = base.merge(trend_df, on="store_id", how="left")

        # Average amount per transaction = monetary / frequency (both monthly-normalised),
        # comparable with the trend level of the average monthly transaction amount.
        avg_amount = merged["monetary"] / merged["frequency"].where(merged["frequency"] > 0)
        ratio = merged["trend"] / avg_amount.where(avg_amount > 0)

        tags = np.select(
            [ratio >= self.GROWTH_RATIO, ratio >= self.STABLE_RATIO],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return pd.DataFrame({"store_id": merged["store_id"].values, "value_tag": tags})

    # ------------------------------------------------------------------
    # RFM segmentation
    # ------------------------------------------------------------------
    @staticmethod
    def _tier_scores(values, higher_is_better=True):
        """
        Classify each value into tiers 1 (low), 2 (medium), 3 (high) by its
        relative rank across stores (top third -> 3, middle third -> 2, bottom third -> 1).
        """
        s = pd.Series(np.asarray(values, dtype=float))
        if not higher_is_better:
            s = -s
        pct = s.rank(method="average", pct=True).to_numpy()
        eps = 1e-9
        return np.where(pct > 2.0 / 3.0 + eps, 3, np.where(pct > 1.0 / 3.0 + eps, 2, 1))

    def rfm_segmentation(self, rfm_df):
        """Add R_score, F_score, M_score (1-3) and segment columns."""
        out = rfm_df.copy()
        if out.empty:
            for col in ["R_score", "F_score", "M_score", "segment"]:
                out[col] = pd.Series(dtype=object)
            return out

        rec = pd.to_numeric(out["recency"], errors="coerce").to_numpy(dtype=float)
        freq = pd.to_numeric(out["frequency"], errors="coerce").to_numpy(dtype=float)
        money = pd.to_numeric(out["monetary"], errors="coerce").to_numpy(dtype=float)

        r_score = self._tier_scores(rec, higher_is_better=False)  # smaller recency is better
        f_score = self._tier_scores(freq, higher_is_better=True)
        m_score = self._tier_scores(money, higher_is_better=True)

        out["R_score"] = r_score.astype(int)
        out["F_score"] = f_score.astype(int)
        out["M_score"] = m_score.astype(int)

        segments = []
        for r, f, m in zip(r_score, f_score, m_score):
            key = (int(r == 3), int(f == 3), int(m == 3))
            segments.append(self.SEGMENT_NAMES[key])
        out["segment"] = segments
        return out

    # ------------------------------------------------------------------
    # Full pipeline
    # ------------------------------------------------------------------
    def process_all(self):
        """Run the whole pipeline; returns one row per transaction."""
        joined = self.data_integration()
        result_columns = list(joined.columns) + [
            "recency",
            "frequency",
            "monetary",
            "segment",
            "value_tag",
            "detail_link",
        ]
        if joined.empty:
            return pd.DataFrame(columns=result_columns)

        # Deduplicate transactions before computing features (one row per transaction)
        deduped = self._deduplicate(joined)

        metric_src = deduped[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(metric_src)
        decomp = self.time_series_decomposition(metric_src)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        result = deduped.merge(rfm, on="store_id", how="left")
        result = result.merge(seg[["store_id", "segment"]], on="store_id", how="left")
        result = result.merge(tags, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])

        date_str = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = [
            self.DETAIL_LINK_TEMPLATE.format(
                store_key=sk, store_id=sid, biz_id=bid, trans_date=d
            )
            for sk, sid, bid, d in zip(
                result["store_key"], result["store_id"], result["biz_id"], date_str
            )
        ]

        final_columns = [c for c in result_columns if c in result.columns]
        return result[final_columns].reset_index(drop=True)
