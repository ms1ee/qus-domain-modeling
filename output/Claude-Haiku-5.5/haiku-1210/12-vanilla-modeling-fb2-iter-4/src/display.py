"""Command-line display and interactive query of processed store analytics."""

import pandas as pd

from data_processor import DataProcessor, SEGMENT_MAP

TABLE_COLUMNS = [
    "biz_id",
    "trans_date",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "segment",
    "avg_monthly_amount",
    "value_tag",
    "detail_link",
]


class DataDisplay:
    """Renders processed data as a table and supports interactive filtering."""

    def __init__(self):
        self.data = None

    def load_processed_data(self, df):
        """Store processed data and print the full table."""
        if df is None:
            df = pd.DataFrame()
        self.data = df.copy()
        if "trans_date" in self.data.columns:
            self.data["trans_date"] = pd.to_datetime(self.data["trans_date"])
        self.print_table(self.data)

    def build_table(self, df):
        """Format processed rows into display rows ordered by biz_id and trans_date."""
        if df is None or df.empty:
            return pd.DataFrame(columns=TABLE_COLUMNS)
        table = df.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort").copy()
        table = table.assign(
            trans_date=pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d"),
            avg_monthly_amount=table["monetary"].astype(float).round(2),
        )
        return table[TABLE_COLUMNS].reset_index(drop=True)

    def print_table(self, df):
        table = self.build_table(df)
        print()
        if table.empty:
            print("No records to display.")
            return
        pd.set_option("display.max_colwidth", None)
        pd.set_option("display.width", 300)
        print(table.to_string(index=False))
        print(f"\nTotal rows: {len(table)}")

    @staticmethod
    def filter_by_segment(df, segment):
        if df is None or df.empty or not segment:
            return df
        return df[df["segment"] == segment]

    @staticmethod
    def filter_by_date(df, start=None, end=None):
        if df is None or df.empty:
            return df
        result = df
        if start is not None:
            result = result[result["trans_date"] >= pd.Timestamp(start)]
        if end is not None:
            result = result[result["trans_date"] <= pd.Timestamp(end)]
        return result

    def apply_filters(self, segment=None, start=None, end=None):
        filtered = self.filter_by_segment(self.data, segment)
        return self.filter_by_date(filtered, start, end)

    def print_segment_statistics(self, df):
        stats = DataProcessor.segment_statistics(df)
        print()
        if stats.empty:
            print("No segment statistics available.")
            return
        show = stats.copy()
        show["store_count_proportion"] = show["store_count_proportion"].round(4)
        show["amount_contribution_proportion"] = show["amount_contribution_proportion"].round(4)
        print(show.to_string(index=False))

    def _segment_options(self):
        return list(dict.fromkeys(SEGMENT_MAP.values()))

    def _prompt_segment(self):
        options = self._segment_options()
        print("\nSegment types:")
        for idx, name in enumerate(options, start=1):
            print(f"  {idx}. {name}")
        raw = input("Enter segment number or name (blank to clear): ").strip()
        if not raw:
            return None
        if raw.isdigit():
            idx = int(raw)
            if 1 <= idx <= len(options):
                return options[idx - 1]
            print("Invalid segment number.")
            return "__invalid__"
        if raw in options:
            return raw
        print("Unknown segment type.")
        return "__invalid__"

    def _prompt_dates(self):
        start_raw = input("Start date (YYYY-MM-DD, blank for none): ").strip()
        end_raw = input("End date (YYYY-MM-DD, blank for none): ").strip()
        try:
            start = pd.Timestamp(start_raw) if start_raw else None
            end = pd.Timestamp(end_raw) if end_raw else None
        except (ValueError, TypeError):
            print("Invalid date format.")
            return "__invalid__", None
        if start is not None and end is not None and start > end:
            print("Start date is after end date.")
            return "__invalid__", None
        return start, end

    def run_interactive(self):
        """Interactive query loop; the table updates after every filter change."""
        if self.data is None:
            print("No processed data loaded.")
            return

        segment = None
        start = None
        end = None
        menu = (
            "\nOptions:\n"
            "  1. Filter by segment type\n"
            "  2. Filter by date range\n"
            "  3. Reset filters\n"
            "  4. Show segment statistics\n"
            "  5. Quit"
        )
        while True:
            print(menu)
            try:
                choice = input("Select an option: ").strip().lower()
            except (EOFError, KeyboardInterrupt):
                print()
                break

            if choice == "1":
                seg = self._prompt_segment()
                if seg == "__invalid__":
                    continue
                segment = seg
            elif choice == "2":
                new_start, new_end = self._prompt_dates()
                if new_start == "__invalid__":
                    continue
                start, end = new_start, new_end
            elif choice == "3":
                segment = None
                start = None
                end = None
            elif choice == "4":
                self.print_segment_statistics(self.data)
                continue
            elif choice in ("5", "q", "quit", "exit"):
                break
            else:
                print("Invalid option.")
                continue

            print(
                f"\nActive filters -> segment: {segment or 'All'}, "
                f"start: {start.date() if start is not None else 'None'}, "
                f"end: {end.date() if end is not None else 'None'}"
            )
            self.print_table(self.apply_filters(segment, start, end))
