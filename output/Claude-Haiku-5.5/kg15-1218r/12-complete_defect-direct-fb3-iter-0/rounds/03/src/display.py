"""Command-line display and interactive query of processed store analytics."""

import pandas as pd


SEGMENT_ORDER = [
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
    """Displays processed data as tables and supports interactive queries."""

    REQUIRED_COLUMNS = [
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
        "amount",
    ]

    COLUMN_LABELS = {
        "biz_id": "Biz ID",
        "trans_date": "Trans Date",
        "store_id": "Store ID",
        "brand_name": "Brand",
        "org_path": "Org Path",
        "private_domain_type": "Private Domain Type",
        "segment": "RFM Segment",
        "avg_monthly_amount": "Avg Monthly Amount",
        "value_tag": "Value Tag",
        "detail_link": "Data Detail Link",
    }

    def __init__(self):
        self._data = None
        self._segment_filter = None
        self._start_date = None
        self._end_date = None

    # ------------------------------------------------------------------
    # Loading
    # ------------------------------------------------------------------
    def load_processed_data(self, df):
        if not isinstance(df, pd.DataFrame):
            raise TypeError("df must be a pandas DataFrame")
        data = df.copy()
        if "avg_monthly_amount" not in data.columns and "monetary" in data.columns:
            data["avg_monthly_amount"] = data["monetary"]
        missing = [c for c in self.REQUIRED_COLUMNS if c not in data.columns]
        if missing:
            raise ValueError(f"Processed data is missing columns: {missing}")
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data = data.dropna(subset=["trans_date"])
        data = data.sort_values(["biz_id", "trans_date"], kind="mergesort")
        self._data = data.reset_index(drop=True)
        self.reset_filters()

    def _require_data(self):
        if self._data is None:
            raise RuntimeError("No processed data loaded. Call load_processed_data() first.")
        return self._data

    # ------------------------------------------------------------------
    # Filtering
    # ------------------------------------------------------------------
    def set_segment_filter(self, segment):
        """Filter by segment type; pass None or empty string to clear."""
        self._require_data()
        if segment is None or str(segment).strip() == "":
            self._segment_filter = None
        else:
            self._segment_filter = str(segment).strip()

    def set_date_range(self, start=None, end=None):
        """Filter by trans_date range (inclusive). Accepts strings or None."""
        self._require_data()
        start_ts = pd.to_datetime(start) if start not in (None, "") else None
        end_ts = pd.to_datetime(end) if end not in (None, "") else None
        if start_ts is not None and end_ts is not None and start_ts > end_ts:
            raise ValueError("Start date must not be later than end date")
        self._start_date = start_ts
        self._end_date = end_ts

    def reset_filters(self):
        self._segment_filter = None
        self._start_date = None
        self._end_date = None

    def get_segment_types(self):
        data = self._require_data()
        present = set(data["segment"].dropna().unique())
        ordered = [s for s in SEGMENT_ORDER if s in present]
        ordered += sorted(present - set(SEGMENT_ORDER))
        return ordered

    def get_filtered_data(self):
        df = self._require_data()
        if self._segment_filter:
            df = df[df["segment"] == self._segment_filter]
        if self._start_date is not None:
            df = df[df["trans_date"] >= self._start_date]
        if self._end_date is not None:
            df = df[df["trans_date"] <= self._end_date]
        return df

    # ------------------------------------------------------------------
    # Statistics
    # ------------------------------------------------------------------
    def segment_statistics(self):
        """Store count and transaction amount proportions per segment type."""
        data = self._require_data()
        total_stores = data["store_id"].nunique()
        total_amount = float(data["amount"].sum())
        rows = []
        for seg in self.get_segment_types():
            sub = data[data["segment"] == seg]
            store_count = int(sub["store_id"].nunique())
            seg_amount = float(sub["amount"].sum())
            rows.append(
                {
                    "segment": seg,
                    "store_count": store_count,
                    "store_ratio": store_count / total_stores if total_stores else 0.0,
                    "total_amount": round(seg_amount, 2),
                    "amount_ratio": seg_amount / total_amount if total_amount else 0.0,
                }
            )
        return pd.DataFrame(
            rows,
            columns=["segment", "store_count", "store_ratio", "total_amount", "amount_ratio"],
        )

    # ------------------------------------------------------------------
    # Display
    # ------------------------------------------------------------------
    def format_table(self, df):
        if df.empty:
            return "(no records)"
        view = df[list(self.COLUMN_LABELS.keys())].copy()
        view["trans_date"] = pd.to_datetime(view["trans_date"]).dt.strftime("%Y-%m-%d")
        view["avg_monthly_amount"] = view["avg_monthly_amount"].astype(float).round(2)
        view = view.rename(columns=self.COLUMN_LABELS)
        with pd.option_context("display.max_colwidth", None, "display.width", 250):
            return view.to_string(index=False)

    def show_table(self):
        df = self.get_filtered_data()
        filters = []
        filters.append(f"segment={self._segment_filter or 'ALL'}")
        if self._start_date is not None:
            filters.append(f"start={self._start_date.strftime('%Y-%m-%d')}")
        if self._end_date is not None:
            filters.append(f"end={self._end_date.strftime('%Y-%m-%d')}")
        print(f"\nFilters: {', '.join(filters)} | Rows: {len(df)}")
        print(self.format_table(df))
        print()

    def show_statistics(self):
        stats = self.segment_statistics()
        view = stats.copy()
        view["store_ratio"] = (view["store_ratio"] * 100).round(2).astype(str) + "%"
        view["amount_ratio"] = (view["amount_ratio"] * 100).round(2).astype(str) + "%"
        print()
        with pd.option_context("display.width", 250):
            print(view.to_string(index=False))
        print()

    # ------------------------------------------------------------------
    # Interactive query
    # ------------------------------------------------------------------
    def run_interactive(self, input_func=input, output_func=print):
        self._require_data()
        menu = (
            "\n===== Store Operations Analytics =====\n"
            "1. Show table (current filters)\n"
            "2. Filter by RFM segment type\n"
            "3. Filter by date range\n"
            "4. Segment statistics\n"
            "5. Reset all filters\n"
            "0. Quit"
        )
        self.show_table()
        while True:
            output_func(menu)
            try:
                choice = input_func("Select option: ").strip()
            except (EOFError, KeyboardInterrupt):
                output_func("")
                break

            if choice == "1":
                self.show_table()
            elif choice == "2":
                self._interactive_segment_filter(input_func, output_func)
            elif choice == "3":
                self._interactive_date_filter(input_func, output_func)
            elif choice == "4":
                self.show_statistics()
            elif choice == "5":
                self.reset_filters()
                self.show_table()
            elif choice in ("0", "q", "Q", "quit", "exit"):
                break
            else:
                output_func("Invalid option, please try again.")

    def _interactive_segment_filter(self, input_func, output_func):
        segments = self.get_segment_types()
        output_func("Segment types:")
        for i, seg in enumerate(segments, start=1):
            output_func(f"  {i}. {seg}")
        try:
            raw = input_func("Enter number or name (blank = all): ").strip()
        except (EOFError, KeyboardInterrupt):
            return
        if raw == "":
            self.set_segment_filter(None)
        elif raw.isdigit() and 1 <= int(raw) <= len(segments):
            self.set_segment_filter(segments[int(raw) - 1])
        else:
            match = [s for s in segments if s.lower() == raw.lower()]
            if not match:
                output_func(f"Unknown segment type: {raw}")
                return
            self.set_segment_filter(match[0])
        self.show_table()

    def _interactive_date_filter(self, input_func, output_func):
        try:
            start = input_func("Start date YYYY-MM-DD (blank = no limit): ").strip()
            end = input_func("End date YYYY-MM-DD (blank = no limit): ").strip()
        except (EOFError, KeyboardInterrupt):
            return
        try:
            self.set_date_range(start or None, end or None)
        except (ValueError, TypeError) as exc:
            output_func(f"Invalid date range: {exc}")
            return
        self.show_table()
