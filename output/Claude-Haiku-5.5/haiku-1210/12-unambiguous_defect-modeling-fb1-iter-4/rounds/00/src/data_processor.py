"""Data cleansing, feature engineering, RFM segmentation and STL-style decomposition."""

from datetime import datetime

import numpy as np
import pandas as pd

import config

STORE_COLUMNS = [
    "store_key",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "a_value_type",
    "opening_date",
]
SALES_COLUMNS = ["trans_date", "store_key", "amount", "biz_id"]
WAREHOUSE_COLUMNS = ["biz_id", "git_repo"]
RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
DECOMP_COLUMNS = ["store_id", "trend", "seasonal", "residual"]
TAG_COLUMNS = ["store_id", "value_tag"]
OUTPUT_COLUMNS = [
    "biz_id",
    "store_key",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "a_value_type",
    "opening_date",
    "trans_date",
    "amount",
    "git_repo",
    "recency",
    "frequency",
    "monetary",
    "segment",
    "value_tag",
    "detail_link",
]


def _fill_missing_text(series):
    """Replace NULL or blank text with the default brand name."""
    text = series.astype("object")
    missing = text.isna() | text.map(lambda v: str(v).strip() == "")
    return text.mask(missing, config.DEFAULT_BRAND_NAME)


def _stl_decompose(values, phase, period):
    """STL-style decomposition returning the latest (trend, seasonal, residual).

    trend: centered moving average (2 x period MA when enough data).
    seasonal: mean detrended value per calendar phase, centered to zero mean.
              Only estimated when at least two full periods are available.
    residual: value - trend - seasonal.
    """
    y = np.asarray(values, dtype=float)
    n = len(y)
    if n == 0:
        return 0.0, 0.0, 0.0
    if n == 1:
        return float(y[0]), 0.0, 0.0

    has_season = n >= 2 * period
    window = period if has_season else min(3, n)

    series = pd.Series(y)
    trend_series = series.rolling(window=window, center=True, min_periods=1).mean()
    if has_season and period % 2 == 0:
        trend_series = trend_series.rolling(window=2, center=True, min_periods=1).mean()
    trend = trend_series.to_numpy(dtype=float)

    seasonal = np.zeros(n)
    if has_season:
        detrended = y - trend
        idx = np.asarray(phase, dtype=int) % period
        counts = np.bincount(idx, minlength=period).astype(float)
        sums = np.bincount(idx, weights=detrended, minlength=period)
        seas = np.zeros(period)
        np.divide(sums, counts, out=seas, where=counts > 0)
        seas = seas - seas.mean()
        seasonal = seas[idx]

    residual = y - trend - seasonal
    return float(trend[-1]), float(seasonal[-1]), float(residual[-1])


def _score(values, high, low, higher_is_better):
    """Score 1-3 where 3 is the best tier."""
    if higher_is_better:
        scores = np.where(values >= high, 3, np.where(values < low, 1, 2))
    else:
        scores = np.where(values <= high, 3, np.where(values > low, 1, 2))
    return scores.astype(int)


class DataProcessor:
    """Loads simulated tables and runs the cleansing and analytics pipeline."""

    def __init__(self):
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None

    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = (
            store_df.copy() if store_df is not None else pd.DataFrame(columns=STORE_COLUMNS)
        )
        self.sales_df = (
            sales_df.copy() if sales_df is not None else pd.DataFrame(columns=SALES_COLUMNS)
        )
        self.warehouse_df = (
            warehouse_df.copy()
            if warehouse_df is not None
            else pd.DataFrame(columns=WAREHOUSE_COLUMNS)
        )

    def _check_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise RuntimeError("No data loaded. Call load_data() first.")

    # ------------------------------------------------------------------
    # Extraction, integration, cleansing
    # ------------------------------------------------------------------
    def data_integration(self):
        """Join, cleanse, deduplicate and filter the loaded tables."""
        self._check_loaded()
        store = self.store_df.copy()
        sales = self.sales_df.copy()
        warehouse = self.warehouse_df.copy()

        # Missing value handling on store dimension.
        store["brand_name"] = _fill_missing_text(store["brand_name"])
        store["opening_date"] = pd.to_datetime(store["opening_date"], errors="coerce")

        # Conditional filtering: high-value stores with relevant private domain types.
        store = store[store["a_value_type"] == config.HIGH_VALUE_TYPE]
        store = store[store["private_domain_type"].isin(config.RELEVANT_PRIVATE_DOMAIN_TYPES)]
        store = store.drop_duplicates(subset=["store_key"], keep="first")

        # Missing value handling and outlier filtering on sales.
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales = sales.dropna(subset=["amount", "trans_date"])
        sales = sales[sales["amount"] > 0]
        # store_id comes from the store dimension to keep the join unambiguous.
        sales = sales.drop(columns=["store_id"], errors="ignore")

        # Join store dimension and sales via store_key.
        merged = store.merge(sales, on="store_key", how="inner")

        # Outlier filter: transactions before the store opening date.
        merged = merged[merged["trans_date"] >= merged["opening_date"]]

        # Deduplication on biz_id + trans_date + store_id, keep latest (desc sort first row).
        merged = merged.sort_values("trans_date", ascending=False, kind="mergesort")
        merged = merged.drop_duplicates(
            subset=["biz_id", "trans_date", "store_id"], keep="first"
        )

        # Join sales with warehouse information via biz_id.
        warehouse = warehouse.drop_duplicates(subset=["biz_id"], keep="first")
        merged = merged.merge(warehouse[["biz_id", "git_repo"]], on="biz_id", how="left")
        merged["git_repo"] = merged["git_repo"].fillna(config.UNKNOWN_REPO)

        merged = merged.sort_values(
            ["biz_id", "trans_date", "store_id"], kind="mergesort"
        ).reset_index(drop=True)
        return merged

    # ------------------------------------------------------------------
    # RFM metrics
    # ------------------------------------------------------------------
    def calculate_rfm_metrics(self, df):
        """Per-store recency (days), frequency and monetary (average monthly values)."""
        if df is None or df.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["trans_date", "amount"])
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

        months = ((grouped["last_date"] - grouped["first_date"]).dt.days / 30.0).clip(lower=1.0)
        now = pd.Timestamp(datetime.now())
        recency = (now - grouped["last_date"]).dt.days.clip(lower=0).astype(int)
        frequency = grouped["txn_count"].astype(float) / months
        monetary = grouped["total_amount"].astype(float) / months

        return pd.DataFrame(
            {
                "store_id": grouped["store_id"].to_numpy(),
                "recency": recency.to_numpy(),
                "frequency": frequency.to_numpy(dtype=float),
                "monetary": monetary.to_numpy(dtype=float),
            },
            columns=RFM_COLUMNS,
        )

    # ------------------------------------------------------------------
    # Time series decomposition
    # ------------------------------------------------------------------
    def time_series_decomposition(self, df):
        """STL-style decomposition of each store's monthly transaction amount."""
        if df is None or df.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["trans_date", "amount"])

        rows = []
        for store_id, group in data.groupby("store_id"):
            monthly = (
                group.set_index("trans_date")["amount"].sort_index().resample("MS").sum()
            )
            values = monthly.to_numpy(dtype=float)
            phase = monthly.index.month.to_numpy() - 1
            trend, seasonal, residual = _stl_decompose(values, phase, config.STL_PERIOD)
            rows.append(
                {
                    "store_id": store_id,
                    "trend": trend,
                    "seasonal": seasonal,
                    "residual": residual,
                }
            )
        return pd.DataFrame(rows, columns=DECOMP_COLUMNS)

    # ------------------------------------------------------------------
    # Value tags
    # ------------------------------------------------------------------
    def generate_value_tags(self, rfm_df, decomp_df):
        """value_tag from the ratio of STL trend level to average monthly amount."""
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=TAG_COLUMNS)

        if decomp_df is not None and not decomp_df.empty:
            trend_part = decomp_df[["store_id", "trend"]]
        else:
            trend_part = pd.DataFrame({"store_id": [], "trend": []})

        base = rfm_df[["store_id", "monetary"]].merge(trend_part, on="store_id", how="left")
        monetary = base["monetary"].astype(float).where(lambda s: s > 0, np.nan)
        trend = base["trend"].astype(float)
        ratio = (trend / monetary).fillna(1.0)

        tags = np.select(
            [ratio >= config.VALUE_TAG_GROWTH_RATIO, ratio <= config.VALUE_TAG_DECLINE_RATIO],
            [config.VALUE_TAG_GROWTH, config.VALUE_TAG_POTENTIAL],
            default=config.VALUE_TAG_STABLE,
        )
        return pd.DataFrame({"store_id": base["store_id"].to_numpy(), "value_tag": tags})

    # ------------------------------------------------------------------
    # RFM segmentation
    # ------------------------------------------------------------------
    def _score_dimension(self, values, dim):
        cfg = config.RFM_THRESHOLDS[dim]
        vals = values.to_numpy(dtype=float)
        high = cfg["high"]
        low = cfg["low"]
        if high is None:
            high = float(np.nanquantile(vals, cfg["high_quantile"]))
        if low is None:
            low = float(np.nanquantile(vals, cfg["low_quantile"]))
        return _score(vals, high, low, cfg["higher_is_better"])

    def rfm_segmentation(self, rfm_df):
        """Add R_score, F_score, M_score (1-3) and the 8-type segment label."""
        if rfm_df is None:
            df = pd.DataFrame(columns=RFM_COLUMNS)
        else:
            df = rfm_df.copy()
        for col in ["recency", "frequency", "monetary"]:
            df[col] = pd.to_numeric(df[col], errors="coerce")

        if df.empty:
            df["R_score"] = pd.Series(dtype=int)
            df["F_score"] = pd.Series(dtype=int)
            df["M_score"] = pd.Series(dtype=int)
            df["segment"] = pd.Series(dtype=object)
            return df

        df["R_score"] = self._score_dimension(df["recency"], "recency")
        df["F_score"] = self._score_dimension(df["frequency"], "frequency")
        df["M_score"] = self._score_dimension(df["monetary"], "monetary")
        df["segment"] = [
            config.SEGMENT_MAP[(bool(r == 3), bool(f == 3), bool(m == 3))]
            for r, f, m in zip(df["R_score"], df["F_score"], df["M_score"])
        ]
        return df

    # ------------------------------------------------------------------
    # Whole pipeline
    # ------------------------------------------------------------------
    def process_all(self):
        """Run the full pipeline; returns one row per transaction."""
        integrated = self.data_integration()
        if integrated.empty:
            return pd.DataFrame(columns=OUTPUT_COLUMNS)

        metric_input = integrated[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(metric_input)
        decomp = self.time_series_decomposition(metric_input)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)[["store_id", "segment"]]

        result = integrated.merge(rfm, on="store_id", how="left")
        result = result.merge(seg, on="store_id", how="left")
        result = result.merge(tags, on="store_id", how="left")

        result["trans_date"] = pd.to_datetime(result["trans_date"])
        result["detail_link"] = [
            config.DETAIL_LINK_TEMPLATE.format(
                repo=repo, store_id=store_id, trans_date=ts.strftime("%Y-%m-%d")
            )
            for repo, store_id, ts in zip(
                result["git_repo"], result["store_id"], result["trans_date"]
            )
        ]
        result = result.reset_index(drop=True)
        return result[OUTPUT_COLUMNS]
