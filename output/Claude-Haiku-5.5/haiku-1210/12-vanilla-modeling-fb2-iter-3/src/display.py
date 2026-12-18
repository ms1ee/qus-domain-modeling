"""Command-line display and interactive querying of processed store analytics."""

import numpy as np
import pandas as pd

SEGMENT_NAMES = [
    "High-Value Customer",
    "Important Retention Customer",
    "Important Development Customer",
    "Important Recovery Customer",
    "General Value Customer",
    "General Retained Customer",
    "General New Customer",
    "General Development Customer",
]

REQUIRED_COLUMNS = [
    "biz_id", "trans_date", "store_id", "brand_name", "org_path",
    "private_domain_type", "segment", "monetary", "value_tag", "detail_link", "amount",
]

TABLE_COLUMNS = {
    "biz_id": "Business Group",
    "trans_date": "Transaction Date",
    "store_id": "Store ID",
    "brand_name": "Brand",
    "org_path": "Org Structure",
    "private_domain_type": "Private Domain Type",
    "segment": "RFM Segment",
    "monetary": "Avg Monthly Amount",
    "value_tag": "Value Tag",
    "detail_link": "Data Detail Link",
}


class DataDisplay:
    """Displays processed analytics as tables and supports interactive filtering."""

    def __init__(self):
        self._df = None

    def load_processed_data(self, df):
        missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
        if missing:
            raise ValueError(f"Processed data is missing columns: {missing}")
        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        self._df = data.reset_index(drop=True)

    def _base(self, df=None):
        if df is not None:
            return df
        if self._df is None:
            raise ValueError("No processed data loaded. Call load_processed_data() first.")
        return self._df

    def filter_by_segment(self, segment, df=None):
        base = self._base(df)
        return base[base["segment"] == segment]

    def filter_by_date_range(self, start=None, end=None, df=None):
        base = self._base(df)
        mask = pd.Series(True, index=base.index)
        if start is not None:
            mask &= base["trans_date"] >= pd.Timestamp(start)
        if end is not None:
            mask &= base["trans_date"] <= pd.Timestamp(end)
        return base[mask]

    def format_table(self, df=None):
        base = self._base(df)
        if base.empty:
            return "No records match the current filters."
        view = base.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort")
        out = view[list(TABLE_COLUMNS.keys())].copy()
        out["trans_date"] = out["trans_date"].dt.strftime("%Y-%m-%d")
        out["monetary"] = out["monetary"].astype(float).round(2)
        out = out.rename(columns=TABLE_COLUMNS)
        return out.to_string(index=False)

    def segment_statistics(self, df=None):
        base = self._base(df)
        columns = ["segment", "store_count", "amount", "store_count_proportion",
                   "amount_contribution_proportion"]
        if base.empty:
            return pd.DataFrame(columns=columns)

        total_stores = base["store_id"].nunique()
        total_amount = float(base["amount"].sum())
        grouped = base.groupby("segment").agg(
            store_count=("store_id", "nunique"),
            amount=("amount", "sum"),
        ).reset_index()
        grouped["store_count_proportion"] = grouped["store_count"] / total_stores
        if total_amount > 0:
            grouped["amount_contribution_proportion"] = grouped["amount"] / total_amount
        else:
            grouped["amount_contribution_proportion"] = 0.0
        grouped["amount"] = grouped["amount"].round(2)
        grouped["store_count_proportion"] = grouped["store_count_proportion"].round(4)
        grouped["amount_contribution_proportion"] = grouped["amount_contribution_proportion"].round(4)
        return grouped[columns]

    # ------------------------------------------------------------ interaction
    @staticmethod
    def _parse_date(text):
        text = text.strip()
        if not text:
            return None
        return pd.Timestamp(text)

    def _apply_filters(self, segment, start, end):
        result = self._base()
        if segment is not None:
            result = self.filter_by_segment(segment, result)
        if start is not None or end is not None:
            result = self.filter_by_date_range(start, end, result)
        return result

    def run_interactive(self, input_func=input, output_func=print):
        """Interactive loop: filter by segment or date range and show updated tables."""
        self._base()
        segment = None
        start = None
        end = None

        def describe():
            seg_text = segment if segment else "All"
            start_text = start.strftime("%Y-%m-%d") if start is not None else "-"
            end_text = end.strftime("%Y-%m-%d") if end is not None else "-"
            return f"Filters -> segment: {seg_text} | start: {start_text} | end: {end_text}"

        def show():
            output_func(describe())
            output_func(self.format_table(self._apply_filters(segment, start, end)))

        menu = (
            "\n=== High-Value Store Operations Analytics ===\n"
            "1. Filter by RFM segment\n"
            "2. Filter by transaction date range\n"
            "3. Clear filters\n"
            "4. Show segment statistics\n"
            "5. Show table with current filters\n"
            "0. Exit"
        )

        try:
            show()
            while True:
                output_func(menu)
                choice = input_func("Select option: ").strip()
                if choice == "1":
                    output_func("Segments:")
                    for idx, name in enumerate(SEGMENT_NAMES, start=1):
                        output_func(f"  {idx}. {name}")
                    sel = input_func("Enter segment number or name (blank for all): ").strip()
                    if not sel:
                        segment = None
                    elif sel.isdigit() and 1 <= int(sel) <= len(SEGMENT_NAMES):
                        segment = SEGMENT_NAMES[int(sel) - 1]
                    else:
                        matches = [n for n in SEGMENT_NAMES if n.lower() == sel.lower()]
                        if not matches:
                            output_func("Unknown segment. Filter unchanged.")
                            continue
                        segment = matches[0]
                    show()
                elif choice == "2":
                    try:
                        start = self._parse_date(input_func("Start date (YYYY-MM-DD, blank for none): "))
                        end = self._parse_date(input_func("End date (YYYY-MM-DD, blank for none): "))
                    except (ValueError, TypeError):
                        output_func("Invalid date format. Use YYYY-MM-DD. Filter unchanged.")
                        continue
                    show()
                elif choice == "3":
                    segment = None
                    start = None
                    end = None
                    show()
                elif choice == "4":
                    stats = self.segment_statistics(self._apply_filters(segment, start, end))
                    if stats.empty:
                        output_func("No statistics available for current filters.")
                    else:
                        output_func(stats.to_string(index=False))
                elif choice == "5":
                    show()
                elif choice in ("0", "q", "Q"):
                    break
                else:
                    output_func("Invalid option.")
        except (EOFError, KeyboardInterrupt):
            output_func("\nExiting.")
