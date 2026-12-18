"""Command-line display, tabular output and interactive querying."""

import pandas as pd

DETAIL_LINK_HEADER = "Data Detail Link"


class DataDisplay:
    """Presents processed store analytics as tables with interactive filters."""

    TABLE_COLUMNS = [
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

    def __init__(self):
        self.data = None
        self.filters = {"segment": None, "start_date": None, "end_date": None}

    def load_processed_data(self, df):
        if df is None:
            raise ValueError("Processed data cannot be None.")
        data = df.copy()
        if "trans_date" in data.columns:
            data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        self.data = data

    def _require_data(self):
        if self.data is None:
            raise ValueError("No processed data loaded; call load_processed_data() first.")

    def get_filtered_data(self):
        self._require_data()
        df = self.data
        segment = self.filters["segment"]
        start = self.filters["start_date"]
        end = self.filters["end_date"]
        if segment:
            df = df[df["segment"] == segment]
        if start is not None:
            df = df[df["trans_date"] >= start]
        if end is not None:
            df = df[df["trans_date"] < end + pd.Timedelta(days=1)]
        return df

    def build_table(self, df=None):
        if df is None:
            df = self.get_filtered_data()
        columns = [c for c in self.TABLE_COLUMNS if c in df.columns]
        table = df[columns].copy()
        sort_cols = [c for c in ["biz_id", "trans_date"] if c in table.columns]
        if sort_cols:
            table = table.sort_values(sort_cols, kind="mergesort")
        if "trans_date" in table.columns:
            table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d")
        if "monetary" in table.columns:
            table = table.rename(columns={"monetary": "avg_monthly_amount"})
            table["avg_monthly_amount"] = table["avg_monthly_amount"].round(2)
        if "detail_link" in table.columns:
            # Data Detail Link column is always placed at the table's end.
            table = table.rename(columns={"detail_link": DETAIL_LINK_HEADER})
            others = [c for c in table.columns if c != DETAIL_LINK_HEADER]
            table = table[others + [DETAIL_LINK_HEADER]]
        return table.reset_index(drop=True)

    def print_table(self):
        table = self.build_table()
        print(self._filter_description())
        if table.empty:
            print("No records match the current filters.")
        else:
            print(table.to_string(index=False))
        print(f"Rows: {len(table)}")

    def filter_by_segment(self, segment):
        self.filters["segment"] = segment if segment else None
        return self.get_filtered_data()

    def filter_by_date_range(self, start=None, end=None):
        self.filters["start_date"] = pd.to_datetime(start) if start else None
        self.filters["end_date"] = pd.to_datetime(end) if end else None
        return self.get_filtered_data()

    def clear_filters(self):
        self.filters = {"segment": None, "start_date": None, "end_date": None}

    def segment_statistics(self, df=None):
        self._require_data()
        if df is None:
            df = self.data
        columns = ["segment", "store_count", "store_ratio", "amount_sum", "amount_ratio"]
        if df.empty:
            return pd.DataFrame(columns=columns)
        total_stores = df["store_id"].nunique()
        total_amount = df["amount"].sum()
        grouped = (
            df.groupby("segment")
            .agg(store_count=("store_id", "nunique"), amount_sum=("amount", "sum"))
            .reset_index()
        )
        grouped["store_ratio"] = grouped["store_count"] / total_stores if total_stores else 0.0
        grouped["amount_ratio"] = grouped["amount_sum"] / total_amount if total_amount else 0.0
        grouped["store_ratio"] = grouped["store_ratio"].round(4)
        grouped["amount_ratio"] = grouped["amount_ratio"].round(4)
        grouped["amount_sum"] = grouped["amount_sum"].round(2)
        return grouped[columns]

    def print_segment_statistics(self):
        stats = self.segment_statistics()
        if stats.empty:
            print("No segment statistics available.")
        else:
            print(stats.to_string(index=False))

    def _filter_description(self):
        parts = []
        if self.filters["segment"]:
            parts.append(f"segment={self.filters['segment']}")
        if self.filters["start_date"] is not None:
            parts.append(f"start={self.filters['start_date']:%Y-%m-%d}")
        if self.filters["end_date"] is not None:
            parts.append(f"end={self.filters['end_date']:%Y-%m-%d}")
        return "Filters: " + (", ".join(parts) if parts else "none")

    def _available_segments(self):
        if self.data is None or "segment" not in self.data.columns:
            return []
        return sorted(self.data["segment"].dropna().unique().tolist())

    def run_interactive(self):
        self._require_data()
        menu = (
            "\n=== High-Value Store Operations Analytics ===\n"
            "1. Show table (with current filters)\n"
            "2. Filter by segment type\n"
            "3. Filter by date range (YYYY-MM-DD)\n"
            "4. Clear all filters\n"
            "5. Show segment statistics\n"
            "0. Exit\n"
        )
        while True:
            print(menu)
            try:
                choice = input("Select option: ").strip()
            except EOFError:
                break

            if choice == "1":
                self.print_table()
            elif choice == "2":
                print("Available segments:")
                for seg in self._available_segments():
                    print(f"  - {seg}")
                try:
                    seg = input("Segment name (blank to clear): ").strip()
                except EOFError:
                    break
                if seg and seg not in self._available_segments():
                    print("Unknown segment type; filter not changed.")
                else:
                    self.filters["segment"] = seg or None
                    self.print_table()
            elif choice == "3":
                try:
                    start = input("Start date (blank for none): ").strip()
                    end = input("End date (blank for none): ").strip()
                except EOFError:
                    break
                try:
                    self.filter_by_date_range(start or None, end or None)
                    self.print_table()
                except (ValueError, TypeError):
                    print("Invalid date format; use YYYY-MM-DD.")
                    self.filters["start_date"] = None
                    self.filters["end_date"] = None
            elif choice == "4":
                self.clear_filters()
                self.print_table()
            elif choice == "5":
                self.print_segment_statistics()
            elif choice == "0":
                break
            else:
                print("Invalid option, please try again.")
