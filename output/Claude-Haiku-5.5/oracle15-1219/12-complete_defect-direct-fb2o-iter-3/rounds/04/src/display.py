"""Command-line display and interactive query of processed analytics results."""

import pandas as pd


class DataDisplay:
    """Shows processed store analytics as a table and supports interactive filtering."""

    REQUIRED_COLUMNS = [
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

    DISPLAY_COLUMNS = [
        ("biz_id", "Business Group"),
        ("trans_date", "Trans Date"),
        ("store_id", "Store ID"),
        ("brand_name", "Brand"),
        ("org_path", "Org Structure"),
        ("private_domain_type", "Private Domain Type"),
        ("segment", "RFM Segment"),
        ("monetary", "Avg Monthly Amount"),
        ("value_tag", "Value Tag"),
        ("detail_link", "Data Detail Link"),
    ]

    MENU = (
        "\n=== Store Operations Query ===\n"
        "1. Filter by RFM segment type\n"
        "2. Filter by transaction date range\n"
        "3. Reset filters and show all\n"
        "4. Show segment statistics\n"
        "5. Quit\n"
    )

    def __init__(self):
        self.data = None
        self.filtered = None

    def load_processed_data(self, df):
        """Load processed data and print the initial table."""
        if df is None:
            raise ValueError("Processed data is None")
        missing = [c for c in self.REQUIRED_COLUMNS if c not in df.columns]
        if missing:
            raise ValueError(f"Processed data is missing columns: {missing}")

        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        self.data = data
        self.filtered = data
        print(f"Loaded {len(data)} transaction rows.")
        print(self.render_table(self.filtered))

    def render_table(self, df=None):
        """Return the table as a formatted string."""
        df = self.filtered if df is None else df
        if df is None or len(df) == 0:
            return "No records to display."

        view = df.sort_values(["biz_id", "trans_date"], kind="mergesort")
        table = pd.DataFrame(index=view.index)
        for col, display_name in self.DISPLAY_COLUMNS:
            if col == "trans_date":
                table[display_name] = pd.to_datetime(view[col]).dt.strftime("%Y-%m-%d")
            elif col == "monetary":
                table[display_name] = view[col].astype(float).round(2)
            else:
                table[display_name] = view[col]
        return table.to_string(index=False)

    def filter_by_segment(self, segment):
        if self.data is None:
            raise ValueError("No data loaded")
        self.filtered = self.data[self.data["segment"] == segment]
        return self.filtered

    def filter_by_date_range(self, start, end):
        if self.data is None:
            raise ValueError("No data loaded")
        start_ts = pd.to_datetime(start) if start else None
        end_ts = pd.to_datetime(end) if end else None
        mask = pd.Series(True, index=self.data.index)
        if start_ts is not None:
            mask &= self.data["trans_date"] >= start_ts
        if end_ts is not None:
            mask &= self.data["trans_date"] <= end_ts
        self.filtered = self.data[mask]
        return self.filtered

    def reset_filter(self):
        self.filtered = self.data
        return self.filtered

    def interactive_query(self, input_func=input):
        """Interactive menu loop. input_func is injectable for testing."""
        if self.data is None:
            print("No data loaded.")
            return

        segments = sorted(self.data["segment"].dropna().unique().tolist())
        all_segments = self._segment_options()

        while True:
            print(self.MENU)
            try:
                choice = str(input_func("Select option: ")).strip()
            except (EOFError, KeyboardInterrupt):
                print()
                break

            if choice == "1":
                print("Segment types:")
                for i, seg in enumerate(all_segments, start=1):
                    print(f"  {i}. {seg}")
                try:
                    pick = str(input_func("Enter number or segment name: ")).strip()
                except (EOFError, KeyboardInterrupt):
                    print()
                    break
                segment = None
                if pick.isdigit() and 1 <= int(pick) <= len(all_segments):
                    segment = all_segments[int(pick) - 1]
                elif pick in all_segments:
                    segment = pick
                if segment is None:
                    print("Unknown segment type.")
                    continue
                self.filter_by_segment(segment)
                print(f"Showing segment '{segment}' ({len(self.filtered)} rows):")
                print(self.render_table(self.filtered))

            elif choice == "2":
                try:
                    start = str(input_func("Start date (YYYY-MM-DD, blank for none): ")).strip()
                    end = str(input_func("End date (YYYY-MM-DD, blank for none): ")).strip()
                except (EOFError, KeyboardInterrupt):
                    print()
                    break
                try:
                    self.filter_by_date_range(start or None, end or None)
                except (ValueError, TypeError):
                    print("Invalid date format.")
                    continue
                print(f"Showing date range ({len(self.filtered)} rows):")
                print(self.render_table(self.filtered))

            elif choice == "3":
                self.reset_filter()
                print(self.render_table(self.filtered))

            elif choice == "4":
                from data_processor import DataProcessor  # local import avoids cycles

                stats = DataProcessor().segment_statistics(self.data)
                print(stats.to_string(index=False))

            elif choice == "5":
                break
            else:
                print("Invalid option.")

    def _segment_options(self):
        try:
            from data_processor import DataProcessor

            return list(DataProcessor.SEGMENT_NAMES)
        except ImportError:
            return sorted(self.data["segment"].dropna().unique().tolist())
