"""Command-line tabular display and interactive query of processed store data."""

import pandas as pd


class DataDisplay:
    """Displays processed analytics results and supports interactive filtering."""

    HEADERS = {
        "biz_id": "Biz ID",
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
    DISPLAY_ORDER = list(HEADERS.keys())
    REQUIRED_COLUMNS = ["biz_id", "trans_date", "store_id", "segment", "monetary", "detail_link"]

    def __init__(self):
        self._data = None

    # ------------------------------------------------------------------ #
    def load_processed_data(self, df):
        """Load the output of DataProcessor.process_all()."""
        missing = [c for c in self.REQUIRED_COLUMNS if c not in df.columns]
        if missing:
            raise ValueError(f"Processed data is missing columns: {missing}")
        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data = data.sort_values(["biz_id", "trans_date"], kind="mergesort").reset_index(drop=True)
        self._data = data

    def _require_data(self):
        if self._data is None:
            raise RuntimeError("No processed data loaded. Call load_processed_data() first.")

    # ------------------------------------------------------------------ #
    def get_segment_types(self):
        self._require_data()
        return sorted(self._data["segment"].dropna().unique().tolist())

    def filter_by_segment(self, segment):
        self._require_data()
        target = str(segment).strip().lower()
        seg_series = self._data["segment"].astype(str).str.strip().str.lower()
        return self._data[seg_series == target].reset_index(drop=True)

    def filter_by_date_range(self, start=None, end=None):
        self._require_data()
        data = self._data
        mask = pd.Series(True, index=data.index)
        if start is not None:
            mask &= data["trans_date"] >= pd.to_datetime(start)
        if end is not None:
            mask &= data["trans_date"] <= pd.to_datetime(end)
        return data[mask].reset_index(drop=True)

    def segment_statistics(self):
        """Store count proportion and transaction amount contribution per segment."""
        self._require_data()
        data = self._data
        total_stores = data["store_id"].nunique()
        total_amount = data["amount"].sum() if "amount" in data.columns else 0.0

        rows = []
        for segment, grp in data.groupby("segment"):
            store_count = grp["store_id"].nunique()
            seg_amount = grp["amount"].sum() if "amount" in grp.columns else 0.0
            rows.append(
                {
                    "segment": segment,
                    "store_count": store_count,
                    "store_ratio": store_count / total_stores if total_stores else 0.0,
                    "amount_contribution": seg_amount / total_amount if total_amount else 0.0,
                }
            )
        stats = pd.DataFrame(
            rows,
            columns=["segment", "store_count", "store_ratio", "amount_contribution"],
        )
        if not stats.empty:
            stats = stats.sort_values("store_count", ascending=False).reset_index(drop=True)
        return stats

    # ------------------------------------------------------------------ #
    def format_table(self, df=None):
        """Return the display table: rows ordered by biz_id and trans_date."""
        self._require_data()
        data = self._data if df is None else df
        cols = [c for c in self.DISPLAY_ORDER if c in data.columns]
        table = data[cols].copy()
        if "trans_date" in table.columns:
            table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d")
        if "monetary" in table.columns:
            table["monetary"] = table["monetary"].astype(float).round(2)
        table = table.rename(columns=self.HEADERS)
        return table

    def show(self, df=None):
        table = self.format_table(df)
        if table.empty:
            print("No records to display.")
            return
        print(table.to_string(index=False))
        print(f"\nTotal rows: {len(table)}")

    def _show_statistics(self):
        stats = self.segment_statistics()
        if stats.empty:
            print("No segment statistics available.")
            return
        stats = stats.copy()
        stats["store_ratio"] = (stats["store_ratio"] * 100).round(2).astype(str) + "%"
        stats["amount_contribution"] = (stats["amount_contribution"] * 100).round(2).astype(str) + "%"
        stats = stats.rename(
            columns={
                "segment": "RFM Segment",
                "store_count": "Store Count",
                "store_ratio": "Store Proportion",
                "amount_contribution": "Amount Contribution",
            }
        )
        print(stats.to_string(index=False))

    # ------------------------------------------------------------------ #
    def run_interactive(self):
        """Simple interactive command-line query loop."""
        self._require_data()
        menu = (
            "\n=== High-Value Store Operations Analytics ===\n"
            "1. Show all records\n"
            "2. Filter by RFM segment type\n"
            "3. Filter by date range\n"
            "4. Show segment statistics\n"
            "5. Exit\n"
        )
        while True:
            print(menu)
            choice = input("Select an option: ").strip()
            if choice == "1":
                self.show()
            elif choice == "2":
                types = self.get_segment_types()
                print("Available segment types:")
                for idx, name in enumerate(types, start=1):
                    print(f"  {idx}. {name}")
                value = input("Enter segment name or number: ").strip()
                if value.isdigit() and 1 <= int(value) <= len(types):
                    value = types[int(value) - 1]
                self.show(self.filter_by_segment(value))
            elif choice == "3":
                start = input("Start date (YYYY-MM-DD, blank for none): ").strip()
                end = input("End date (YYYY-MM-DD, blank for none): ").strip()
                try:
                    start_v = pd.to_datetime(start) if start else None
                    end_v = pd.to_datetime(end) if end else None
                except (ValueError, TypeError):
                    print("Invalid date format. Please use YYYY-MM-DD.")
                    continue
                self.show(self.filter_by_date_range(start_v, end_v))
            elif choice == "4":
                self._show_statistics()
            elif choice == "5":
                print("Exiting.")
                break
            else:
                print("Unknown option, please try again.")
