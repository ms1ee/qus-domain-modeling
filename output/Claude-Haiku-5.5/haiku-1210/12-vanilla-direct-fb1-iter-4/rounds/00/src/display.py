"""Command-line display, filtering and interactive query of processed results."""

import pandas as pd

from data_processor import DataProcessor


class DataDisplay:
    """Presents processed store analytics as tables and supports interactive queries."""

    TABLE_COLUMNS = [
        "biz_id", "trans_date", "store_id", "brand_name", "org_path",
        "private_domain_type", "segment", "monetary", "value_tag", "detail_link",
    ]
    COLUMN_LABELS = {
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

    def __init__(self):
        self.data = pd.DataFrame()
        self.segment_filter = None
        self.start_date = None
        self.end_date = None

    def load_processed_data(self, df):
        """Load the per-transaction result of DataProcessor.process_all()."""
        data = df.copy() if df is not None else pd.DataFrame()
        if not data.empty:
            data["trans_date"] = pd.to_datetime(data["trans_date"])
            data = data.sort_values(["biz_id", "trans_date"]).reset_index(drop=True)
        self.data = data
        self.segment_filter = None
        self.start_date = None
        self.end_date = None

    # ---------------------------------------------------------------- filters
    def filter_by_segment(self, segment, df=None):
        base = self.data if df is None else df
        if segment is None or str(segment).strip() == "" or base.empty:
            return base.copy()
        target = str(segment).strip().lower()
        return base.loc[base["segment"].astype(str).str.lower() == target].copy()

    def filter_by_date_range(self, start=None, end=None, df=None):
        base = self.data if df is None else df
        if base.empty:
            return base.copy()
        mask = pd.Series(True, index=base.index)
        if start is not None and str(start).strip() != "":
            mask &= base["trans_date"] >= pd.to_datetime(start)
        if end is not None and str(end).strip() != "":
            mask &= base["trans_date"] <= pd.to_datetime(end)
        return base.loc[mask].copy()

    def current_result(self):
        result = self.filter_by_segment(self.segment_filter)
        return self.filter_by_date_range(self.start_date, self.end_date, df=result)

    # ---------------------------------------------------------------- rendering
    def build_table(self, df):
        labels = list(self.COLUMN_LABELS.values())
        if df is None or df.empty:
            return pd.DataFrame(columns=labels)
        table = df[self.TABLE_COLUMNS].copy()
        table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d")
        table["monetary"] = table["monetary"].astype(float).round(2)
        return table.rename(columns=self.COLUMN_LABELS)

    def render_table(self, df):
        table = self.build_table(df)
        if table.empty:
            return "No matching records."
        return table.to_string(index=False)

    def render_segment_statistics(self, df=None):
        base = self.data if df is None else df
        stats = DataProcessor.segment_statistics(base)
        display = stats.copy()
        display["store_ratio"] = (display["store_ratio"] * 100).round(2).astype(str) + "%"
        display["amount_ratio"] = (display["amount_ratio"] * 100).round(2).astype(str) + "%"
        display["amount_total"] = display["amount_total"].round(2)
        return display.to_string(index=False)

    def show(self):
        print(self.render_table(self.current_result()))

    # ---------------------------------------------------------------- interaction
    def run_interactive(self):
        if self.data.empty:
            print("No high-value store records available.")
            return
        menu = (
            "\n[1] Filter by RFM segment\n"
            "[2] Filter by transaction date range\n"
            "[3] Clear filters\n"
            "[4] Show segment statistics\n"
            "[5] Show current results\n"
            "[0] Quit"
        )
        self.show()
        while True:
            print(menu)
            choice = input("Select an option: ").strip()
            if choice == "0":
                print("Bye.")
                break
            elif choice == "1":
                print("Segments: " + ", ".join(DataProcessor.SEGMENTS))
                seg = input("Segment name (blank to clear): ").strip()
                if seg and seg.lower() not in [s.lower() for s in DataProcessor.SEGMENTS]:
                    print("Unknown segment type.")
                    continue
                self.segment_filter = seg or None
                self.show()
            elif choice == "2":
                start = input("Start date YYYY-MM-DD (blank for none): ").strip()
                end = input("End date YYYY-MM-DD (blank for none): ").strip()
                try:
                    if start:
                        pd.to_datetime(start)
                    if end:
                        pd.to_datetime(end)
                except (ValueError, TypeError):
                    print("Invalid date format.")
                    continue
                self.start_date = start or None
                self.end_date = end or None
                self.show()
            elif choice == "3":
                self.segment_filter = None
                self.start_date = None
                self.end_date = None
                self.show()
            elif choice == "4":
                print(self.render_segment_statistics())
            elif choice == "5":
                self.show()
            else:
                print("Invalid option.")
