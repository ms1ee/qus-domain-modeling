"""Command-line display, filtering, statistics and interaction."""

import pandas as pd

TABLE_COLUMNS = {
    "biz_id": "Business Group",
    "trans_date": "Trans Date",
    "store_id": "Store ID",
    "brand_name": "Brand",
    "org_path": "Org Path",
    "private_domain_type": "Private Domain",
    "segment": "RFM Segment",
    "monetary": "Avg Monthly Amount",
    "value_tag": "Value Tag",
    "detail_link": "Data Detail Link",
}


class DataDisplay:
    """Presents processed data as tables and supports interactive queries."""

    def __init__(self):
        self.data = pd.DataFrame()

    def load_processed_data(self, df):
        if df is None:
            self.data = pd.DataFrame()
            return
        self.data = df.copy()
        if "trans_date" in self.data.columns:
            self.data["trans_date"] = pd.to_datetime(self.data["trans_date"], errors="coerce")

    def get_table(self, df=None):
        """Return display table: rows by biz_id and trans_date, detail link at the end."""
        source = self.data if df is None else df
        headers = list(TABLE_COLUMNS.values())
        if source is None or source.empty:
            return pd.DataFrame(columns=headers)

        table = source[list(TABLE_COLUMNS.keys())].copy()
        table["trans_date"] = pd.to_datetime(table["trans_date"], errors="coerce")
        table = table.sort_values(["biz_id", "trans_date"], kind="mergesort")
        table["trans_date"] = table["trans_date"].dt.strftime("%Y-%m-%d")
        table["monetary"] = table["monetary"].astype(float).round(2)
        return table.rename(columns=TABLE_COLUMNS).reset_index(drop=True)

    @staticmethod
    def render(table):
        if table is None or table.empty:
            return "No records."
        with pd.option_context("display.max_colwidth", None, "display.width", 300):
            return table.to_string(index=False)

    def available_segments(self):
        if self.data.empty or "segment" not in self.data.columns:
            return []
        return sorted(self.data["segment"].dropna().unique().tolist())

    def filter_by_segment(self, segment, df=None):
        source = self.data if df is None else df
        if source.empty:
            return source.copy()
        target = str(segment).strip().lower()
        mask = source["segment"].astype(str).str.strip().str.lower() == target
        return source[mask].copy()

    def filter_by_date_range(self, start=None, end=None, df=None):
        source = self.data if df is None else df
        if source.empty:
            return source.copy()
        dates = pd.to_datetime(source["trans_date"], errors="coerce")
        mask = pd.Series(True, index=source.index)
        if start:
            mask &= dates >= pd.to_datetime(start)
        if end:
            mask &= dates <= pd.to_datetime(end)
        return source[mask].copy()

    def segment_statistics(self, df=None):
        """Store-count and transaction-amount proportions per segment type."""
        columns = ["segment", "store_count", "store_ratio", "amount_total", "amount_ratio"]
        source = self.data if df is None else df
        if source.empty:
            return pd.DataFrame(columns=columns)

        store_segment = source.groupby("store_id")["segment"].first()
        total_stores = len(store_segment)
        store_counts = store_segment.value_counts()

        amounts = source.groupby("segment")["amount"].sum()
        total_amount = float(source["amount"].sum())

        stats = pd.DataFrame({"store_count": store_counts, "amount_total": amounts}).fillna(0)
        stats["store_ratio"] = stats["store_count"] / total_stores if total_stores else 0.0
        stats["amount_ratio"] = stats["amount_total"] / total_amount if total_amount else 0.0
        stats["store_count"] = stats["store_count"].astype(int)
        stats["store_ratio"] = stats["store_ratio"].astype(float).round(4)
        stats["amount_ratio"] = stats["amount_ratio"].astype(float).round(4)
        stats.index.name = "segment"
        stats = stats.reset_index().sort_values("store_count", ascending=False)
        return stats[columns].reset_index(drop=True)

    def run_interactive(self, input_func=input):
        """Simple interactive loop for filtering and viewing results."""
        menu = (
            "\n=== High-Value Store Operations ===\n"
            "1. Show all records\n"
            "2. Filter by RFM segment type\n"
            "3. Filter by transaction date range\n"
            "4. Segment statistics\n"
            "0. Quit\n"
        )
        while True:
            print(menu)
            choice = str(input_func("Select option: ")).strip()
            if choice == "1":
                print(self.render(self.get_table()))
            elif choice == "2":
                segments = self.available_segments()
                print("Available segments:")
                for seg in segments:
                    print(f"  - {seg}")
                segment = input_func("Segment name: ")
                filtered = self.filter_by_segment(segment)
                print(self.render(self.get_table(filtered)))
            elif choice == "3":
                start = str(input_func("Start date (YYYY-MM-DD, blank for none): ")).strip()
                end = str(input_func("End date (YYYY-MM-DD, blank for none): ")).strip()
                filtered = self.filter_by_date_range(start or None, end or None)
                print(self.render(self.get_table(filtered)))
            elif choice == "4":
                print(self.render(self.segment_statistics()))
            elif choice in ("0", "q", "Q"):
                break
            else:
                print("Invalid option, please try again.")
