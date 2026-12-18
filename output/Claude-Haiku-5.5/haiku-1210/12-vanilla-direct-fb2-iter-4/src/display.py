"""Command-line display and interactive querying of processed store data."""

from datetime import datetime

import pandas as pd


class DataDisplay:
    """Presents processed results as tables and supports interactive filtering."""

    REQUIRED_COLUMNS = [
        "biz_id",
        "trans_date",
        "store_id",
        "brand_name",
        "org_path",
        "private_domain_type",
        "segment",
        "monetary",
        "amount",
        "value_tag",
        "detail_link",
    ]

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

    COLUMN_LABELS = {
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

    MENU = (
        "\n=== Store Operations Analytics ===\n"
        "1. Show all records (clear filters)\n"
        "2. Filter by RFM segment\n"
        "3. Filter by date range\n"
        "4. Show segment statistics\n"
        "q. Quit\n"
    )

    def __init__(self):
        self.data = None
        self.segment_filter = None
        self.start_date = None
        self.end_date = None

    def load_processed_data(self, df):
        if df is None:
            raise ValueError("Processed data is None")
        missing = [c for c in self.REQUIRED_COLUMNS if c not in df.columns]
        if missing:
            raise ValueError(f"Processed data is missing columns: {missing}")
        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        self.data = data.sort_values(["biz_id", "trans_date"], kind="mergesort").reset_index(drop=True)
        self.segment_filter = None
        self.start_date = None
        self.end_date = None

    def _base(self, df=None):
        if df is not None:
            return df
        if self.data is None:
            raise RuntimeError("No processed data loaded.")
        return self.data

    def filter_by_segment(self, segment, df=None):
        base = self._base(df)
        if not segment:
            return base
        mask = base["segment"].astype(str).str.lower() == str(segment).strip().lower()
        return base[mask]

    def filter_by_date_range(self, start=None, end=None, df=None):
        base = self._base(df)
        result = base
        if start:
            start_ts = pd.Timestamp(start)
            result = result[result["trans_date"] >= start_ts]
        if end:
            end_ts = pd.Timestamp(end) + pd.Timedelta(days=1)
            result = result[result["trans_date"] < end_ts]
        return result

    def build_table(self, df):
        table = df[self.TABLE_COLUMNS].copy()
        table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d")
        table["monetary"] = table["monetary"].astype(float).round(2)
        return table.rename(columns=self.COLUMN_LABELS).reset_index(drop=True)

    def render_table(self, df):
        if df is None or df.empty:
            return "No records match the current filters."
        return self.build_table(df).to_string(index=False)

    def segment_statistics(self, df=None):
        base = self._base(df)
        if base.empty:
            return pd.DataFrame(
                columns=["segment", "store_count", "store_ratio", "amount_total", "amount_ratio"]
            )
        total_stores = base["store_id"].nunique()
        total_amount = float(base["amount"].sum())

        store_counts = base.groupby("segment")["store_id"].nunique()
        amount_totals = base.groupby("segment")["amount"].sum()

        stats = pd.DataFrame(
            {
                "store_count": store_counts,
                "store_ratio": store_counts / total_stores if total_stores else 0.0,
                "amount_total": amount_totals,
                "amount_ratio": amount_totals / total_amount if total_amount else 0.0,
            }
        ).reset_index()
        stats["store_ratio"] = stats["store_ratio"].astype(float).round(4)
        stats["amount_ratio"] = stats["amount_ratio"].astype(float).round(4)
        stats["amount_total"] = stats["amount_total"].astype(float).round(2)
        return stats.sort_values("store_count", ascending=False).reset_index(drop=True)

    def current_view(self):
        view = self.filter_by_segment(self.segment_filter) if self.segment_filter else self._base()
        view = self.filter_by_date_range(self.start_date, self.end_date, df=view)
        return view

    def _describe_filters(self):
        parts = []
        parts.append(f"segment={self.segment_filter or 'ALL'}")
        parts.append(f"start={self.start_date or '-'}")
        parts.append(f"end={self.end_date or '-'}")
        return ", ".join(parts)

    def refresh(self):
        view = self.current_view()
        print(f"\nFilters: {self._describe_filters()}  |  Rows: {len(view)}")
        print(self.render_table(view))

    def _print_statistics(self):
        stats = self.segment_statistics()
        if stats.empty:
            print("No statistics available.")
            return
        print("\nSegment statistics:")
        print(stats.to_string(index=False))

    def _prompt_segment(self):
        segments = sorted(self.data["segment"].dropna().astype(str).unique())
        print("\nAvailable segments:")
        for i, seg in enumerate(segments, start=1):
            print(f"  {i}. {seg}")
        answer = input("Enter segment number or name (blank = all): ").strip()
        if not answer:
            self.segment_filter = None
        elif answer.isdigit() and 1 <= int(answer) <= len(segments):
            self.segment_filter = segments[int(answer) - 1]
        else:
            matches = [s for s in segments if s.lower() == answer.lower()]
            if not matches:
                print("Unknown segment.")
                return
            self.segment_filter = matches[0]
        self.refresh()

    @staticmethod
    def _parse_date(text):
        return datetime.strptime(text, "%Y-%m-%d").strftime("%Y-%m-%d")

    def _prompt_date_range(self):
        try:
            start_text = input("Start date YYYY-MM-DD (blank = no lower bound): ").strip()
            end_text = input("End date YYYY-MM-DD (blank = no upper bound): ").strip()
            start = self._parse_date(start_text) if start_text else None
            end = self._parse_date(end_text) if end_text else None
        except ValueError:
            print("Invalid date format. Use YYYY-MM-DD.")
            return
        if start and end and start > end:
            print("Start date must not be later than end date.")
            return
        self.start_date = start
        self.end_date = end
        self.refresh()

    def run_interactive(self):
        if self.data is None:
            raise RuntimeError("No processed data loaded.")
        self.refresh()
        while True:
            print(self.MENU)
            try:
                choice = input("Select option: ").strip().lower()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if choice == "1":
                self.segment_filter = None
                self.start_date = None
                self.end_date = None
                self.refresh()
            elif choice == "2":
                self._prompt_segment()
            elif choice == "3":
                self._prompt_date_range()
            elif choice == "4":
                self._print_statistics()
            elif choice in ("q", "quit", "exit"):
                break
            else:
                print("Unknown option, please try again.")
