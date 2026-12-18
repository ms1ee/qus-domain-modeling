"""Command-line display, filtering, statistics and interaction for processed results."""

import pandas as pd


SEGMENTS = [
    "High-Value Customer",
    "Important Retention Customer",
    "Important Development Customer",
    "Important Recovery Customer",
    "General Value Customer",
    "General Retained Customer",
    "General Development Customer",
    "General New Customer",
]


class DataDisplay:
    """Presents processed store analytics as tables and supports interactive queries."""

    COLUMN_LABELS = {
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

    MENU = (
        "\n===== High-Value Store Operations Analytics =====\n"
        "1. Show all records\n"
        "2. Filter by RFM segment\n"
        "3. Filter by transaction date range\n"
        "4. Segment statistics\n"
        "5. Reset filters\n"
        "0. Exit\n"
    )

    def __init__(self):
        self.data = pd.DataFrame()

    def load_processed_data(self, df):
        data = df.copy()
        if "trans_date" in data.columns:
            data["trans_date"] = pd.to_datetime(data["trans_date"])
        if not data.empty and {"biz_id", "trans_date"}.issubset(data.columns):
            data = data.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort")
        self.data = data.reset_index(drop=True)

    # ------------------------------------------------------------- filtering
    def filter_by_segment(self, segment, df=None):
        base = self.data if df is None else df
        if base.empty:
            return base.copy()
        return base[base["segment"] == segment].reset_index(drop=True)

    def filter_by_date_range(self, start=None, end=None, df=None):
        base = self.data if df is None else df
        if base.empty:
            return base.copy()
        mask = pd.Series(True, index=base.index)
        if start is not None:
            mask &= base["trans_date"] >= pd.to_datetime(start)
        if end is not None:
            mask &= base["trans_date"] <= pd.to_datetime(end)
        return base[mask].reset_index(drop=True)

    # ------------------------------------------------------------- formatting
    def build_table(self, df=None):
        base = self.data if df is None else df
        columns = list(self.COLUMN_LABELS.keys())
        if base.empty:
            return pd.DataFrame(columns=[self.COLUMN_LABELS[c] for c in columns])
        table = base[columns].copy()
        table = table.sort_values(["biz_id", "trans_date"], kind="mergesort")
        table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d")
        table["monetary"] = pd.to_numeric(table["monetary"], errors="coerce").round(2)
        table = table.rename(columns=self.COLUMN_LABELS).reset_index(drop=True)
        return table

    def show_table(self, df=None, output_func=print):
        base = self.data if df is None else df
        table = self.build_table(base)
        output_func(f"Records: {len(table)}")
        if table.empty:
            output_func("No records to display.")
        else:
            output_func(table.to_string(index=False))

    # -------------------------------------------------------------- statistics
    def segment_statistics(self, df=None):
        base = self.data if df is None else df
        columns = ["store_count", "store_ratio", "amount_sum", "amount_ratio"]
        if base.empty:
            return pd.DataFrame(columns=columns, index=pd.Index(SEGMENTS, name="segment"))

        stores = base.drop_duplicates("store_id")[["store_id", "segment"]]
        total_stores = stores["store_id"].nunique()
        store_count = stores.groupby("segment")["store_id"].nunique()

        amount_sum = base.groupby("segment")["amount"].sum()
        total_amount = base["amount"].sum()

        stats = pd.DataFrame(
            {
                "store_count": store_count,
                "store_ratio": store_count / total_stores if total_stores else 0.0,
                "amount_sum": amount_sum,
                "amount_ratio": amount_sum / total_amount if total_amount else 0.0,
            }
        )
        stats = stats.reindex(SEGMENTS).fillna(0)
        stats["store_count"] = stats["store_count"].astype(int)
        stats["store_ratio"] = (stats["store_ratio"] * 100).round(2).astype(str) + "%"
        stats["amount_sum"] = stats["amount_sum"].round(2)
        stats["amount_ratio"] = (stats["amount_ratio"] * 100).round(2).astype(str) + "%"
        stats.index.name = "segment"
        return stats

    def show_segment_statistics(self, df=None, output_func=print):
        stats = self.segment_statistics(df)
        output_func("Segment statistics (store count / transaction amount contribution):")
        output_func(stats.to_string())

    # ------------------------------------------------------------- interaction
    def run_interactive(self, input_func=input, output_func=print):
        if self.data.empty:
            output_func("No processed data to display.")
            return

        current = self.data
        output_func("Data Detail Link values can be copied and opened in the detail page.")
        self.show_table(current, output_func)

        while True:
            output_func(self.MENU)
            try:
                choice = input_func("Select an option: ").strip()
            except (EOFError, KeyboardInterrupt):
                output_func("\nExiting.")
                break

            if choice == "0":
                output_func("Exiting.")
                break
            elif choice == "1":
                current = self.data
                self.show_table(current, output_func)
            elif choice == "2":
                current = self._interactive_segment_filter(current, input_func, output_func)
            elif choice == "3":
                current = self._interactive_date_filter(current, input_func, output_func)
            elif choice == "4":
                self.show_segment_statistics(current, output_func)
            elif choice == "5":
                current = self.data
                output_func("Filters reset.")
                self.show_table(current, output_func)
            else:
                output_func("Invalid option, please try again.")

    def _interactive_segment_filter(self, current, input_func, output_func):
        output_func("Available segments:")
        for i, seg in enumerate(SEGMENTS, start=1):
            output_func(f"  {i}. {seg}")
        try:
            raw = input_func("Enter segment number or name: ").strip()
        except (EOFError, KeyboardInterrupt):
            return current

        segment = None
        if raw.isdigit() and 1 <= int(raw) <= len(SEGMENTS):
            segment = SEGMENTS[int(raw) - 1]
        else:
            lookup = {s.lower(): s for s in SEGMENTS}
            segment = lookup.get(raw.lower())

        if segment is None:
            output_func("Unknown segment.")
            return current

        filtered = self.filter_by_segment(segment, self.data)
        output_func(f"Filter applied: segment = {segment}")
        self.show_table(filtered, output_func)
        return filtered

    def _interactive_date_filter(self, current, input_func, output_func):
        try:
            start_raw = input_func("Start date (YYYY-MM-DD, blank for none): ").strip()
            end_raw = input_func("End date (YYYY-MM-DD, blank for none): ").strip()
        except (EOFError, KeyboardInterrupt):
            return current

        try:
            start = pd.to_datetime(start_raw) if start_raw else None
            end = pd.to_datetime(end_raw) if end_raw else None
        except (ValueError, TypeError):
            output_func("Invalid date format.")
            return current

        filtered = self.filter_by_date_range(start, end, self.data)
        output_func(f"Filter applied: date range = [{start_raw or 'any'}, {end_raw or 'any'}]")
        self.show_table(filtered, output_func)
        return filtered
