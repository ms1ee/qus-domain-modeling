"""Data extraction, cleansing, feature engineering and analytics pipeline."""
from datetime import datetime

import numpy as np
import pandas as pd

RELEVANT_PRIVATE_DOMAIN_TYPES = ["Enterprise WeChat", "Mini Program", "Official Account"]
# Private domain types that are NOT considered relevant when no explicit list is configured.
EXCLUDED_PRIVATE_DOMAIN_TYPES = ["Offline Only", "Offline", "None", "No Private Domain", "Not Applicable", "N/A"]
HIGH_VALUE_TYPE = "High Value"
UNKNOWN_BRAND = "Unknown Brand"
DEDUP_KEYS = ["biz_id", "trans_date", "store_id"]
STL_PERIOD = 12
TREND_UPPER_RATIO = 1.1
TREND_LOWER_RATIO = 0.9

# (is_R_high, is_F_high, is_M_high) -> segment name
SEGMENT_MAP = [
    ((True, True, True), "High-Value Customer"),
    ((False, True, True), "Important Retention Customer"),
    ((True, False, True), "Important Development Customer"),
    ((False, False, True), "Important Recovery Customer"),
    ((True, True, False), "General Value Customer"),
    ((False, True, False), "General Retained Customer"),
    ((True, False, False), "General New Customer"),
    ((False, False, False), "General Development Customer"),
]
SEGMENT_NAMES = [name for _, name in SEGMENT_MAP]

STORE_ATTRIBUTE_COLUMNS = [
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "opening_date",
    "a_value_type",
]
INTEGRATED_COLUMNS = [
    "store_key",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "opening_date",
    "a_value_type",
    "trans_date",
    "amount",
    "biz_id",
    "git_repo",
]
PROCESSED_COLUMNS = INTEGRATED_COLUMNS + [
    "recency",
    "frequency",
    "monetary",
    "segment",
    "value_tag",
    "detail_link",
]
RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
DECOMP_COLUMNS = ["store_id", "trend", "seasonal", "residual"]


class DataProcessor:
    """Loads simulated tables, cleanses them and computes store analytics."""

    def __init__(
        self,
        relevant_private_domain_types=None,
        recency_thresholds=(30, 90),
        frequency_thresholds=(1.0, 0.5),
        monetary_thresholds=(3000.0, 1000.0),
    ):
        # None means: every non-empty private domain type except the excluded ones is relevant.
        self.relevant_types = (
            list(relevant_private_domain_types) if relevant_private_domain_types is not None else None
        )
        # Recency (days): score 3 if <= first value, score 2 if <= second value, else 1
        self.recency_thresholds = tuple(recency_thresholds)
        # Frequency (avg monthly transactions): score 3 if >= first, 2 if >= second, else 1
        self.frequency_thresholds = tuple(frequency_thresholds)
        # Monetary (avg monthly amount): score 3 if >= first, 2 if >= second, else 1
        self.monetary_thresholds = tuple(monetary_thresholds)
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None

    # ------------------------------------------------------------------ loading
    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy() if store_df is not None else pd.DataFrame()
        self.sales_df = sales_df.copy() if sales_df is not None else pd.DataFrame()
        self.warehouse_df = warehouse_df.copy() if warehouse_df is not None else pd.DataFrame()

    def _require_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise ValueError("No data loaded; call load_data() first.")

    # ------------------------------------------------------- cleansing / joins
    @staticmethod
    def _fill_brand_name(store):
        store = store.copy()
        if "brand_name" not in store.columns:
            store["brand_name"] = None
        brand = store["brand_name"].astype("object")
        blank = brand.isna() | brand.astype(str).str.strip().eq("")
        store["brand_name"] = brand.mask(blank, UNKNOWN_BRAND)
        return store

    def _relevant_private_domain_mask(self, pdt):
        pdt = pdt.astype("object")
        if self.relevant_types is not None:
            return pdt.isin(self.relevant_types)
        text = pdt.astype(str).str.strip()
        excluded = [e.lower() for e in EXCLUDED_PRIVATE_DOMAIN_TYPES]
        return pdt.notna() & text.ne("") & ~text.str.lower().isin(excluded)

    def _clean_store(self):
        store = self._fill_brand_name(self.store_df)
        store["store_key"] = store["store_key"].astype(str)
        store["store_id"] = store["store_id"].astype(str)
        store["opening_date"] = pd.to_datetime(store["opening_date"], errors="coerce")
        mask = (store["a_value_type"] == HIGH_VALUE_TYPE) & self._relevant_private_domain_mask(
            store["private_domain_type"]
        )
        store = store[mask].drop_duplicates(subset=["store_key"])
        return store.reset_index(drop=True)

    def _clean_sales(self, store):
        sales = self.sales_df.copy()
        # Store attributes come from the store dimension table; drop any duplicates
        # carried by the sales frame so the merge does not create _x/_y suffixes.
        sales = sales.drop(columns=[c for c in STORE_ATTRIBUTE_COLUMNS if c in sales.columns])
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales["store_key"] = sales["store_key"].astype(str)
        sales["biz_id"] = sales["biz_id"].astype(str)
        # Remove NULL amounts (and unparseable dates)
        sales = sales.dropna(subset=["amount", "trans_date"])

        # Normalize the store dimension used for the join (brand default, typed keys/dates).
        store = self._fill_brand_name(store)
        store["store_key"] = store["store_key"].astype(str)
        store["store_id"] = store["store_id"].astype(str)
        store["opening_date"] = pd.to_datetime(store["opening_date"], errors="coerce")
        store_cols = ["store_key"] + STORE_ATTRIBUTE_COLUMNS
        store_part = store[[c for c in store_cols if c in store.columns]].drop_duplicates(
            subset=["store_key"]
        )
        merged = sales.merge(store_part, on="store_key", how="inner")

        # Outlier filtering: amount <= 0 or trans_date before store opening date
        merged = merged[(merged["amount"] > 0) & (merged["trans_date"] >= merged["opening_date"])]

        # Deduplication on composite key, keep latest transaction (trans_date desc, first row)
        merged = merged.sort_values("trans_date", ascending=False, kind="mergesort")
        merged = merged.drop_duplicates(subset=DEDUP_KEYS, keep="first")
        return merged

    def data_integration(self):
        """Return joined and filtered rows of the loaded tables with all their columns."""
        self._require_loaded()
        store = self._clean_store()
        merged = self._clean_sales(store)

        warehouse = self.warehouse_df.copy()
        warehouse["biz_id"] = warehouse["biz_id"].astype(str)
        warehouse = warehouse.drop_duplicates(subset=["biz_id"])
        merged = merged.drop(columns=[c for c in ["git_repo"] if c in merged.columns])
        result = merged.merge(warehouse[["biz_id", "git_repo"]], on="biz_id", how="inner")

        if result.empty:
            return pd.DataFrame(columns=INTEGRATED_COLUMNS)
        return result[INTEGRATED_COLUMNS].reset_index(drop=True)

    # ----------------------------------------------------------- RFM metrics
    def calculate_rfm_metrics(self, df):
        """One row per store: store_id, recency (days), frequency (monthly), monetary (monthly)."""
        if df is None or df.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)
        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"])
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce").astype(float)

        agg = (
            d.groupby("store_id")
            .agg(
                first=("trans_date", "min"),
                last=("trans_date", "max"),
                cnt=("amount", "size"),
                total=("amount", "sum"),
            )
            .reset_index()
        )
        now = pd.Timestamp(datetime.now())
        agg["recency"] = (now - agg["last"]).dt.days.clip(lower=0).astype(int)
        months = ((agg["last"] - agg["first"]).dt.days / 30.0).clip(lower=1.0)
        agg["frequency"] = agg["cnt"] / months
        agg["monetary"] = agg["total"] / months
        return agg[RFM_COLUMNS].reset_index(drop=True)

    # ------------------------------------------------- time series decomposition
    @staticmethod
    def _stl_like_decompose(values, index, period=STL_PERIOD):
        """Lightweight STL-style decomposition (moving-average trend, calendar-month seasonality)."""
        n = len(values)
        y = pd.Series(np.asarray(values, dtype=float))
        if n >= 2 * period:
            trend = y.rolling(period, center=True, min_periods=1).mean()
            detrended = y - trend
            months = np.asarray(index.month)
            month_means = detrended.groupby(months).mean()
            seasonal = (
                pd.Series(months).map(month_means).astype(float).fillna(0.0).to_numpy()
            )
            seasonal = seasonal - seasonal.mean()
            trend_arr = trend.to_numpy()
        else:
            window = max(1, min(3, n))
            trend_arr = y.rolling(window, center=True, min_periods=1).mean().to_numpy()
            seasonal = np.zeros(n)
        residual = y.to_numpy() - trend_arr - seasonal
        return trend_arr, seasonal, residual

    def time_series_decomposition(self, df):
        """One row per store with the latest trend, seasonal and residual components."""
        if df is None or df.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)
        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"])
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce").astype(float)

        rows = []
        for store_id, g in d.groupby("store_id"):
            monthly = g.set_index("trans_date")["amount"].resample("MS").sum()
            if monthly.empty:
                continue
            full_index = pd.date_range(monthly.index.min(), monthly.index.max(), freq="MS")
            values = monthly.reindex(full_index, fill_value=0.0).to_numpy(dtype=float)
            trend, seasonal, residual = self._stl_like_decompose(values, full_index)
            rows.append(
                {
                    "store_id": store_id,
                    "trend": float(trend[-1]),
                    "seasonal": float(seasonal[-1]),
                    "residual": float(residual[-1]),
                }
            )
        return pd.DataFrame(rows, columns=DECOMP_COLUMNS)

    # ------------------------------------------------------------ value tags
    def generate_value_tags(self, rfm_df, decomp_df):
        """One row per store: store_id, value_tag."""
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=["store_id", "value_tag"])
        base = rfm_df[["store_id", "monetary"]].copy()
        if decomp_df is not None and not decomp_df.empty:
            base = base.merge(decomp_df[["store_id", "trend"]], on="store_id", how="left")
        else:
            base["trend"] = np.nan
        monetary = base["monetary"].astype(float)
        trend = base["trend"].astype(float).fillna(monetary)
        conditions = [
            trend >= monetary * TREND_UPPER_RATIO,
            trend <= monetary * TREND_LOWER_RATIO,
        ]
        choices = ["Growth High Value", "Potential High Value"]
        tags = np.select(conditions, choices, default="Stable High Value")
        return pd.DataFrame({"store_id": base["store_id"].values, "value_tag": tags})

    # ---------------------------------------------------------- RFM segmentation
    def rfm_segmentation(self, rfm_df):
        """Adds R_score, F_score, M_score (1-3) and segment columns."""
        out = rfm_df.copy()
        if out.empty:
            for col in ["R_score", "F_score", "M_score", "segment"]:
                out[col] = pd.Series(dtype=object)
            return out

        rec = out["recency"].astype(float)
        freq = out["frequency"].astype(float)
        mon = out["monetary"].astype(float)

        r_hi, r_mid = self.recency_thresholds
        f_hi, f_mid = self.frequency_thresholds
        m_hi, m_mid = self.monetary_thresholds

        out["R_score"] = np.where(rec <= r_hi, 3, np.where(rec <= r_mid, 2, 1)).astype(int)
        out["F_score"] = np.where(freq >= f_hi, 3, np.where(freq >= f_mid, 2, 1)).astype(int)
        out["M_score"] = np.where(mon >= m_hi, 3, np.where(mon >= m_mid, 2, 1)).astype(int)

        r_high = out["R_score"] == 3
        f_high = out["F_score"] == 3
        m_high = out["M_score"] == 3

        conditions = []
        choices = []
        for (r, f, m), name in SEGMENT_MAP:
            conditions.append((r_high == r) & (f_high == f) & (m_high == m))
            choices.append(name)
        out["segment"] = np.select(conditions, choices, default="General Development Customer")
        return out

    # --------------------------------------------------------------- pipeline
    def process_all(self):
        """Whole pipeline on loaded data; one row per transaction."""
        integrated = self.data_integration()
        if integrated.empty:
            return pd.DataFrame(columns=PROCESSED_COLUMNS)

        metric_src = integrated[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(metric_src)
        decomp = self.time_series_decomposition(metric_src)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        result = integrated.merge(rfm, on="store_id", how="left")
        result = result.merge(seg[["store_id", "segment"]], on="store_id", how="left")
        result = result.merge(tags, on="store_id", how="left")

        result["trans_date"] = pd.to_datetime(result["trans_date"])
        date_strs = result["trans_date"].dt.strftime("%Y-%m-%d")
        # Repository URI referring to the warehouse (git_repo), the store (store_id)
        # and the transaction date (YYYY-MM-DD).
        result["detail_link"] = [
            f"git://{repo}/{sid}/{d}"
            for repo, sid, d in zip(result["git_repo"], result["store_id"], date_strs)
        ]

        result = result.sort_values(["biz_id", "trans_date"], kind="mergesort").reset_index(drop=True)
        return result[PROCESSED_COLUMNS]
