"""Command-line display and interactive query of processed store data."""

from typing import Callable, List, Optional

import pandas as pd

DISPLAY_COLUMNS = [
    "biz_id",
    "trans_date",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "segment",
    "monetary",
    "value_tag",
    "detail_link",
]

COLUMN_TITLES = {
    "biz_id": "Business Group",
    "trans_date": "Trans Date",
    "store_id": "Store ID",
    "brand_name": "Brand",
    "org_path": "Org Structure",
    "private_domain_type": "Private Domain Type",
    "segment": "RFM Segment",
    "monetary": "Avg Monthly Amount",
    "value_tag": "Value Tag",
    "detail_link": "Data Detail Link",
}

MENU_TEXT = (
    "Options:\n"
    "  1. Filter by RFM segment type\n"
    "  2. Filter by transaction date range (YYYY-MM-DD)\n"
    "  3. Clear all filters\n"
    "  4. Show segment statistics\n"
    "  0. Quit"
)


class DataDisplay:
    """Renders processed data as tables and supports interactive filtering."""

    def __init__(self) -> None:
        self._data = pd.DataFrame(columns=DISPLAY_COLUMNS + ["amount"])

    def load_processed_data(self, df: pd.DataFrame) -> None:
        if df is None:
            raise ValueError("processed data must not be None")
        missing = [c for c in DISPLAY_COLUMNS if c not in df.columns]
        if missing:
            raise ValueError(f"processed data is missing columns: {missing}")
        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data = data.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort")
        self._data = data.reset_index(drop=True)

    def get_segments(self) -> List[str]:
        if self._data.empty:
            return []
        return sorted(self._data["segment"].dropna().unique().tolist())

    def filter_by_segment(self, segment: str, df: Optional[pd.DataFrame] = None) -> pd.DataFrame:
        base = self._data if df is None else df
        return base[base["segment"] == segment].reset_index(drop=True)

    def filter_by_date_range(
        self,
        start: Optional[str] = None,
        end: Optional[str] = None,
        df: Optional[pd.DataFrame] = None,
    ) -> pd.DataFrame:
        base = self._data if df is None else df
        result = base
        if start:
            result = result[result["trans_date"] >= pd.to_datetime(start)]
        if end:
            result = result[result["trans_date"] <= pd.to_datetime(end)]
        return result.reset_index(drop=True)

    def build_table(self, df: Optional[pd.DataFrame] = None) -> pd.DataFrame:
        base = self._data if df is None else df
        table = base[DISPLAY_COLUMNS].copy()
        table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d")
        table["monetary"] = table["monetary"].astype(float).round(2)
        return table.rename(columns=COLUMN_TITLES).reset_index(drop=True)

    def render_table(self, df: Optional[pd.DataFrame] = None) -> str:
        table = self.build_table(df)
        if table.empty:
            return "No records match the current filters."
        return table.to_string(index=False, max_colwidth=None)

    def segment_statistics(self, df: Optional[pd.DataFrame] = None) -> pd.DataFrame:
        base = self._data if df is None else df
        columns = ["segment", "store_count", "store_ratio", "amount", "amount_ratio"]
        if base.empty:
            return pd.DataFrame(columns=columns)
        total_stores = base["store_id"].nunique()
        total_amount = float(base["amount"].sum())
        grouped = (
            base.groupby("segment")
            .agg(store_count=("store_id", "nunique"), amount=("amount", "sum"))
            .reset_index()
        )
        grouped["store_ratio"] = grouped["store_count"] / total_stores if total_stores else 0.0
        grouped["amount_ratio"] = grouped["amount"] / total_amount if total_amount else 0.0
        return grouped[columns]

    def render_statistics(self, df: Optional[pd.DataFrame] = None) -> str:
        stats = self.segment_statistics(df)
        if stats.empty:
            return "No segment statistics available."
        view = stats.copy()
        view["store_ratio"] = view["store_ratio"].map(lambda x: f"{x:.2%}")
        view["amount_ratio"] = view["amount_ratio"].map(lambda x: f"{x:.2%}")
        view["amount"] = view["amount"].map(lambda x: f"{x:,.2f}")
        view = view.rename(
            columns={
                "segment": "RFM Segment",
                "store_count": "Store Count",
                "store_ratio": "Store Share",
                "amount": "Transaction Amount",
                "amount_ratio": "Amount Share",
            }
        )
        return view.to_string(index=False)

    def _apply_filters(
        self,
        segment: Optional[str],
        start: Optional[str],
        end: Optional[str],
    ) -> pd.DataFrame:
        view = self._data
        if segment:
            view = self.filter_by_segment(segment, view)
        if start or end:
            view = self.filter_by_date_range(start, end, view)
        return view

    def run_interactive(
        self,
        input_func: Callable[[str], str] = input,
        output_func: Callable[[str], None] = print,
    ) -> None:
        segment: Optional[str] = None
        start: Optional[str] = None
        end: Optional[str] = None

        while True:
            view = self._apply_filters(segment, start, end)
            filter_text = (
                f"segment={segment or 'ALL'}, "
                f"date_range={start or '*'} ~ {end or '*'}, "
                f"rows={len(view)}"
            )
            output_func("")
            output_func(f"Current filters: {filter_text}")
            output_func(self.render_table(view))
            output_func("")
            output_func(MENU_TEXT)

            try:
                choice = input_func("Select option: ").strip()
            except EOFError:
                break

            if choice == "0":
                break
            elif choice == "1":
                segments = self.get_segments()
                for idx, name in enumerate(segments, start=1):
                    output_func(f"  {idx}. {name}")
                try:
                    raw = input_func("Enter segment number or name (blank = all): ").strip()
                except EOFError:
                    break
                if not raw:
                    segment = None
                elif raw.isdigit() and 1 <= int(raw) <= len(segments):
                    segment = segments[int(raw) - 1]
                else:
                    segment = raw
            elif choice == "2":
                try:
                    start = input_func("Start date (YYYY-MM-DD, blank = open): ").strip() or None
                    end = input_func("End date (YYYY-MM-DD, blank = open): ").strip() or None
                except EOFError:
                    break
                for value in (start, end):
                    if value:
                        try:
                            pd.to_datetime(value)
                        except (ValueError, TypeError):
                            output_func(f"Invalid date: {value}")
                            start, end = None, None
                            break
            elif choice == "3":
                segment, start, end = None, None, None
            elif choice == "4":
                output_func(self.render_statistics(view))
                try:
                    input_func("Press Enter to continue...")
                except EOFError:
                    break
            else:
                output_func("Unknown option, please try again.")
