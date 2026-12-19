"""Command-line display and interactive querying of processed store data."""

import pandas as pd

from data_processor import DataProcessor, SEGMENT_ORDER


class DataDisplay:
    """Presents processed transaction data as tables and supports filtering."""

    COLUMN_LABELS = {
        "biz_id": "biz_id",
        "trans_date": "trans_date",
        "store_id": "store_id",
        "brand_name": "brand",
        "org_path": "org_path",
        "private_domain_type": "private_domain_type",
        "segment": "rfm_segment",
        "monetary": "avg_monthly_amount",
        "value_tag": "value_tag",
        "detail_link": "Data Detail Link",
    }

    def __init__(self):
        self.data = None
        self.filtered = None

    def load_processed_data(self, df):
        if df is None:
            raise ValueError("processed data is None")
        data = df.copy()
        if "trans_date" in data.columns:
            data["trans_date"] = pd.to_datetime(data["trans_date"])
            data = data.sort_values(["biz_id", "trans_date"]).reset_index(drop=True)
        self.data = data
        self.filtered = self.data

    # ------------------------------------------------------------------
    # Table building and rendering
    # ------------------------------------------------------------------
    def build_table(self, df=None):
        source = self.filtered if df is None else df
        if source is None:
            return pd.DataFrame(columns=list(self.COLUMN_LABELS.values()))
        cols = [c for c in self.COLUMN_LABELS if c in source.columns]
        table = source[cols].copy()
        if "trans_date" in table.columns:
            table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d")
        if "monetary" in table.columns:
            table["monetary"] = table["monetary"].astype(float).round(2)
        if "detail_link" in table.columns:
            # Put the detail link last.
            cols_order = [c for c in cols if c != "detail_link"] + ["detail_link"]
            table = table[cols_order]
        table = table.rename(columns=self.COLUMN_LABELS)
        return table.reset_index(drop=True)

    def render(self, df=None):
        table = self.build_table(df)
        if table.empty:
            return "(no matching records)"
        return table.to_string(index=False, max_colwidth=None)

    def print_table(self, df=None):
        print(self.render(df))

    # ------------------------------------------------------------------
    # Filtering
    # ------------------------------------------------------------------
    def reset_filter(self):
        self.filtered = self.data
        return self.filtered

    def filter_by_segment(self, segment):
        self._check_loaded()
        target = str(segment).strip().lower()
        matches = [s for s in SEGMENT_ORDER if s.lower() == target]
        if not matches:
            raise ValueError(f"Unknown segment: {segment}")
        self.filtered = self.data[self.data["segment"] == matches[0]]
        return self.filtered

    def filter_by_date_range(self, start=None, end=None):
        self._check_loaded()
        result = self.data
        if start:
            result = result[result["trans_date"] >= pd.to_datetime(start)]
        if end:
            result = result[result["trans_date"] <= pd.to_datetime(end)]
        self.filtered = result
        return self.filtered

    def segment_statistics(self):
        self._check_loaded()
        return DataProcessor().segment_statistics(self.data)

    def _check_loaded(self):
        if self.data is None:
            raise ValueError("No processed data loaded. Call load_processed_data() first.")

    # ------------------------------------------------------------------
    # Interactive mode
    # ------------------------------------------------------------------
    def run_interactive(self):
        self._check_loaded()
        menu = (
            "\n=== High-Value Store Operations Query ===\n"
            "1. Show all records\n"
            "2. Filter by RFM segment\n"
            "3. Filter by date range (YYYY-MM-DD)\n"
            "4. Show segment statistics\n"
            "5. Reset filters\n"
            "0. Exit\n"
        )
        try:
            while True:
                print(menu)
                print(f"Current view: {len(self.filtered)} record(s)")
                choice = input("Select an option: ").strip()

                if choice == "1":
                    self.filtered = self.data
                    self.print_table()
                elif choice == "2":
                    for i, seg in enumerate(SEGMENT_ORDER, 1):
                        print(f"  {i}. {seg}")
                    raw = input("Enter segment number or name: ").strip()
                    try:
                        if raw.isdigit() and 1 <= int(raw) <= len(SEGMENT_ORDER):
                            seg_name = SEGMENT_ORDER[int(raw) - 1]
                        else:
                            seg_name = raw
                        self.filter_by_segment(seg_name)
                        self.print_table()
                    except ValueError as exc:
                        print(f"Error: {exc}")
                elif choice == "3":
                    start = input("Start date (blank for none): ").strip() or None
                    end = input("End date (blank for none): ").strip() or None
                    try:
                        self.filter_by_date_range(start, end)
                        self.print_table()
                    except (ValueError, TypeError) as exc:
                        print(f"Error: invalid date ({exc})")
                elif choice == "4":
                    print(self.segment_statistics().to_string(index=False))
                elif choice == "5":
                    self.reset_filter()
                    self.print_table()
                elif choice in ("0", "q", "Q", "exit"):
                    break
                else:
                    print("Unknown option, please try again.")
        except EOFError:
            pass
        print("Goodbye.")
