"""Multi-source integration, cleansing, RFM and STL-style feature engineering."""

from datetime import datetime

import numpy as np
import pandas as pd

import config

REQUIRED_STORE_COLS = [
    "store_key",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "a_value_type",
    "opening_date",
]
REQUIRED_SALES_COLS = ["trans_date", "store_key", "amount", "biz_id"]
REQUIRED_WAREHOUSE_COLS = ["biz_id", "git_repo"]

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
    "store_key",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "a_value_type",
    "opening_date",
    "trans_date",
    "amount",
    "biz_id",
    "git_repo",
    "recency",
    "frequency",
    "monetary",
    "segment",
    "value_tag",
    "detail_link",
]


def _check_columns(df, required, name):
    if df is None:
        raise ValueError(f"{name} table is None")
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise ValueError(f"{name} table is missing columns: {missing}")


class DataProcessor:
    def __init__(self, thresholds=None):
        self.thresholds = dict(config.RFM_THRESHOLDS)
        if thresholds:
            self.thresholds.update(thresholds)
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None

    # ----------------------------------------------------------- loading
    def load_data(self, store_df, sales_df, warehouse_df):
        _check_columns(store_df, REQUIRED_STORE_COLS, "store")
        _check_columns(sales_df, REQUIRED_SALES_COLS, "sales")
        _check_columns(warehouse_df, REQUIRED_WAREHOUSE_COLS, "warehouse")

        store = store_df.copy()
        store["opening_date"] = pd.to_datetime(store["opening_date"])

        sales = sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"])
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")

        warehouse = warehouse_df.copy()

        self.store_df = store
        self.sales_df = sales
        self.warehouse_df = warehouse

    def _ensure_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise RuntimeError("No data loaded. Call load_data() first.")

    # ------------------------------------------------------- integration
    def data_integration(self):
        self._ensure_loaded()
        # Link sales detail with store dimension via store_key.
        merged = self.sales_df.merge(self.store_df, on="store_key", how="inner")
        # Link sales detail with warehouse information via biz_id.
        wh = self.warehouse_df[["biz_id", "git_repo"]].drop_duplicates(subset=["biz_id"])
        merged = merged.merge(wh, on="biz_id", how="inner")
        # Conditional filtering.
        mask = (merged["a_value_type"] == config.HIGH_VALUE_TYPE) & merged[
            "private_domain_type"
        ].isin(config.VALID_PRIVATE_DOMAIN_TYPES)
        return merged.loc[mask].reset_index(drop=True)

    # --------------------------------------------------------- cleansing
    def _cleanse(self, df):
        if df.empty:
            return df.copy()
        out = df.copy()

        # Missing brand names -> default value.
        brand = out["brand_name"]
        blank = brand.isna() | (brand.astype(str).str.strip() == "")
        out["brand_name"] = brand.where(~blank, config.DEFAULT_BRAND)

        # Remove NULL amounts.
        out = out[out["amount"].notna()]

        # Outlier removal: non-positive amounts or transactions before opening.
        out = out[(out["amount"] > 0) & (out["trans_date"] >= out["opening_date"])]

        # Deduplication on composite key, keeping latest trans_date.
        out = out.sort_values("trans_date", ascending=False, kind="mergesort")
        out = out.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")
        return out.reset_index(drop=True)

    # ----------------------------------------------------------- RFM
    def calculate_rfm_metrics(self, df):
        columns = ["store_id", "recency", "frequency", "monetary"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")

        now = pd.Timestamp(datetime.now())
        agg = (
            data.groupby("store_id")
            .agg(
                first=("trans_date", "min"),
                last=("trans_date", "max"),
                n=("amount", "size"),
                total=("amount", "sum"),
            )
            .reset_index()
        )
        months = ((agg["last"] - agg["first"]).dt.days / 30.0).clip(lower=1.0)
        agg["recency"] = (now - agg["last"]).dt.days.clip(lower=0).astype(int)
        agg["frequency"] = agg["n"] / months
        agg["monetary"] = agg["total"] / months
        return agg[columns].reset_index(drop=True)

    # ------------------------------------------------------ STL-style
    @staticmethod
    def _decompose(y, period_cfg):
        """Simplified STL-style decomposition (moving-average trend,
        cycle-subseries seasonal means, remainder). Returns the latest
        trend, seasonal and residual values."""
        n = len(y)
        period = max(1, min(period_cfg, n // 2))
        window = period if period % 2 == 1 else period + 1
        trend = pd.Series(y).rolling(window=window, center=True, min_periods=1).mean().to_numpy()
        detrended = y - trend
        phase = np.arange(n) % period
        phase_means = np.array([detrended[phase == k].mean() for k in range(period)])
        phase_means = phase_means - phase_means.mean()
        seasonal = phase_means[phase]
        residual = y - trend - seasonal
        return float(trend[-1]), float(seasonal[-1]), float(residual[-1])

    def time_series_decomposition(self, df):
        columns = ["store_id", "trend", "seasonal", "residual"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        rows = []
        for store_id, g in df.groupby("store_id"):
            series = (
                g.assign(trans_date=pd.to_datetime(g["trans_date"]))
                .set_index("trans_date")["amount"]
                .astype(float)
                .sort_index()
            )
            monthly = series.resample("MS").sum()  # monthly transaction amount
            y = monthly.to_numpy(dtype=float)
            trend, seasonal, residual = self._decompose(y, config.STL_PERIOD)
            rows.append(
                {
                    "store_id": store_id,
                    "trend": trend,
                    "seasonal": seasonal,
                    "residual": residual,
                }
            )
        return pd.DataFrame(rows, columns=columns)

    # ------------------------------------------------------ value tags
    def generate_value_tags(self, rfm_df, decomp_df):
        columns = ["store_id", "value_tag"]
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=columns)

        decomp = decomp_df if decomp_df is not None else pd.DataFrame(columns=["store_id", "trend"])
        merged = rfm_df[["store_id", "monetary"]].merge(
            decomp[["store_id", "trend"]], on="store_id", how="left"
        )
        trend = merged["trend"].astype(float).fillna(0.0)
        monetary = merged["monetary"].astype(float)
        safe_monetary = monetary.where(monetary > 0, np.nan)
        ratio = (trend / safe_monetary).fillna(0.0).to_numpy()

        tags = np.select(
            [ratio >= config.VALUE_GROWTH_RATIO, ratio >= config.VALUE_STABLE_RATIO],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return pd.DataFrame({"store_id": merged["store_id"].to_numpy(), "value_tag": tags})

    # ------------------------------------------------------- segmentation
    def rfm_segmentation(self, rfm_df):
        out = rfm_df.copy()
        recency = out["recency"].astype(float).to_numpy()
        frequency = out["frequency"].astype(float).to_numpy()
        monetary = out["monetary"].astype(float).to_numpy()

        r1, r2 = self.thresholds["recency_days"]
        f1, f2 = self.thresholds["frequency"]
        m1, m2 = self.thresholds["monetary"]

        out["R_score"] = np.where(recency <= r1, 3, np.where(recency <= r2, 2, 1)).astype(int)
        out["F_score"] = np.where(frequency >= f2, 3, np.where(frequency >= f1, 2, 1)).astype(int)
        out["M_score"] = np.where(monetary >= m2, 3, np.where(monetary >= m1, 2, 1)).astype(int)

        keys = [
            (int(r) == 3, int(f) == 3, int(m) == 3)
            for r, f, m in zip(out["R_score"], out["F_score"], out["M_score"])
        ]
        out["segment"] = pd.Series([SEGMENT_MAP[k] for k in keys], index=out.index, dtype=object)
        return out

    # ------------------------------------------------------- pipeline
    def process_all(self):
        self._ensure_loaded()
        joined = self.data_integration()
        cleaned = self._cleanse(joined)
        if cleaned.empty:
            return pd.DataFrame(columns=PROCESSED_COLUMNS)

        rfm_input = cleaned[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(rfm_input)
        decomp = self.time_series_decomposition(rfm_input)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        result = cleaned.merge(
            rfm[["store_id", "recency", "frequency", "monetary"]], on="store_id", how="left"
        )
        result = result.merge(seg[["store_id", "segment"]], on="store_id", how="left")
        result = result.merge(tags, on="store_id", how="left")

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
        return result[PROCESSED_COLUMNS].reset_index(drop=True)
