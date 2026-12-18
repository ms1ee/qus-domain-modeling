"""Command-line display and interactive querying of processed store analytics."""
from datetime import datetime

import pandas as pd


class DataDisplay:
    """Renders processed results as a table and supports interactive filtering."""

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
    DISPLAY_HEADERS = {
        "biz_id": "Business Group",
        "trans_date": "Trans Date",
        "store_id": "Store ID",
        "brand_name": "Brand",
        "org_path": "Org Path",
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
        """Load processed data and print the table (non-interactive)."""
        if df is None:
            raise ValueError("df must not be None")
        self.data = df.copy().reset_index(drop=True)
        if "trans_date" in self.data.columns:
            self.data["trans_date"] = pd.to_datetime(self.data["trans_date"], errors="coerce")
        self.segment_filter = None
        self.start_date = None
        self.end_date = None

        if self.data.empty:
            print("No processed data to display.")
            return
        self._print_table()

    def run_interactive(self):
        """Start the interactive query loop on the loaded data."""
        if self.data.empty:
            print("No processed data to display.")
            return
        self._interactive_loop()

    # ------------------------------------------------------------------ #
    # Filtering and rendering
    # ------------------------------------------------------------------ #
    def _apply_filters(self):
        df = self.data
        if self.segment_filter is not None and "segment" in df.columns:
            df = df[df["segment"] == self.segment_filter]
        if self.start_date is not None and "trans_date" in df.columns:
            df = df[df["trans_date"] >= self.start_date]
        if self.end_date is not None and "trans_date" in df.columns:
            df = df[df["trans_date"] < self.end_date + pd.Timedelta(days=1)]
        return df

    def _build_table(self, df):
        columns = [c for c in self.DISPLAY_COLUMNS if c in df.columns]
        table = df[columns].copy()
        sort_keys = [c for c in ["biz_id", "trans_date"] if c in table.columns]
        if sort_keys:
            table = table.sort_values(sort_keys, kind="mergesort")
        if "trans_date" in table.columns:
            table["trans_date"] = table["trans_date"].dt.strftime("%Y-%m-%d")
        if "monetary" in table.columns:
            table["monetary"] = table["monetary"].astype(float).round(2)
        table = table.rename(columns={c: self.DISPLAY_HEADERS[c] for c in columns})
        return table.reset_index(drop=True)

    def _print_table(self):
        filtered = self._apply_filters()
        status = (
            f"Segment: {self.segment_filter or 'All'} | "
            f"Start: {self._fmt_date(self.start_date)} | "
            f"End: {self._fmt_date(self.end_date)} | "
            f"Rows: {len(filtered)}"
        )
        print()
        print(status)
        if filtered.empty:
            print("No rows match the current filters.")
            return
        print(self._build_table(filtered).to_string(index=False))

    @staticmethod
    def _fmt_date(value):
        return value.strftime("%Y-%m-%d") if value is not None else "None"

    # ------------------------------------------------------------------ #
    # Segment statistics
    # ------------------------------------------------------------------ #
    def compute_segment_statistics(self, df=None):
        """Store count proportion and amount contribution proportion per segment."""
        source = self.data if df is None else df
        columns = [
            "segment",
            "store_count",
            "store_count_proportion",
            "amount",
            "amount_contribution_proportion",
        ]
        if source is None or source.empty or "segment" not in source.columns:
            return pd.DataFrame(columns=columns)

        total_stores = source["store_id"].nunique()
        has_amount = "amount" in source.columns
        total_amount = float(source["amount"].sum()) if has_amount else 0.0

        rows = []
        for segment, group in source.groupby("segment"):
            store_count = int(group["store_id"].nunique())
            amount = float(group["amount"].sum()) if has_amount else 0.0
            rows.append(
                {
                    "segment": segment,
                    "store_count": store_count,
                    "store_count_proportion": round(store_count / total_stores, 4)
                    if total_stores
                    else 0.0,
                    "amount": round(amount, 2),
                    "amount_contribution_proportion": round(amount / total_amount, 4)
                    if total_amount
                    else 0.0,
                }
            )
        return pd.DataFrame(rows, columns=columns)

    def _print_segment_statistics(self):
        stats = self.compute_segment_statistics()
        print()
        if stats.empty:
            print("No segment statistics available.")
        else:
            print(stats.to_string(index=False))

    # ------------------------------------------------------------------ #
    # Interaction
    # ------------------------------------------------------------------ #
    def _segment_names(self):
        if "segment" not in self.data.columns:
            return []
        return list(pd.unique(self.data["segment"].dropna()))

    def _choose_segment(self):
        names = self._segment_names()
        if not names:
            print("No segments available.")
            return
        print("Available segments:")
        for idx, name in enumerate(names, start=1):
            print(f"  {idx}. {name}")
        raw = input("Enter segment number or name (blank to cancel): ").strip()
        if not raw:
            return
        if raw.isdigit():
            idx = int(raw) - 1
            if 0 <= idx < len(names):
                self.segment_filter = names[idx]
            else:
                print("Invalid segment number.")
            return
        for name in names:
            if name.lower() == raw.lower():
                self.segment_filter = name
                return
        print("Unknown segment name.")

    @staticmethod
    def _parse_date(text):
        try:
            return pd.Timestamp(datetime.strptime(text, "%Y-%m-%d"))
        except ValueError:
            return None

    def _choose_date_range(self):
        raw_start = input("Start date YYYY-MM-DD (blank = no lower bound): ").strip()
        raw_end = input("End date YYYY-MM-DD (blank = no upper bound): ").strip()

        start = None
        end = None
        if raw_start:
            start = self._parse_date(raw_start)
            if start is None:
                print("Invalid start date format.")
                return
        if raw_end:
            end = self._parse_date(raw_end)
            if end is None:
                print("Invalid end date format.")
                return
        if start is not None and end is not None and start > end:
            print("Start date must not be later than end date.")
            return
        self.start_date = start
        self.end_date = end

    def _interactive_loop(self):
        menu = (
            "Options: [1] filter by RFM segment  [2] filter by date range  "
            "[3] clear filters  [4] segment statistics  [q] quit"
        )
        while True:
            self._print_table()
            print()
            print(menu)
            try:
                choice = input("Select option: ").strip().lower()
            except (EOFError, KeyboardInterrupt, OSError):
                print()
                break

            if choice in ("q", "quit", "exit"):
                break
            elif choice == "1":
                self._choose_segment()
            elif choice == "2":
                self._choose_date_range()
            elif choice == "3":
                self.segment_filter = None
                self.start_date = None
                self.end_date = None
            elif choice == "4":
                self._print_segment_statistics()
            else:
                print("Unknown option.")
