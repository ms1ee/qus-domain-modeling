"""Command-line display, filtering and interaction for processed store data."""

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
    """Holds processed data and provides tabular display, filtering and
    interactive querying from the command line."""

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
    REQUIRED_COLUMNS = TABLE_COLUMNS + ["amount"]
    DISPLAY_NAMES = {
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
        self.data = pd.DataFrame(columns=self.REQUIRED_COLUMNS)
        self.view = pd.DataFrame(columns=self.REQUIRED_COLUMNS)
        self.segment_filter = None
        self.date_range = None

    def load_processed_data(self, df):
        if df is None:
            raise ValueError("No processed data provided.")
        data = df.copy()
        # Tolerate partial inputs: add any missing required columns as NaN.
        for col in self.REQUIRED_COLUMNS:
            if col not in data.columns:
                data[col] = pd.Series([None] * len(data), index=data.index, dtype="object")
        if "trans_date" in data.columns:
            data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        sort_keys = [c for c in ["biz_id", "trans_date"] if c in data.columns]
        if sort_keys and len(data) > 0:
            data = data.sort_values(sort_keys, kind="mergesort")
        self.data = data.reset_index(drop=True)
        self.reset_filters()

    # ------------------------------------------------------------------
    # Filtering
    # ------------------------------------------------------------------
    def _apply_filters(self):
        view = self.data
        if self.segment_filter:
            view = view[view["segment"] == self.segment_filter]
        if self.date_range:
            start, end = self.date_range
            view = view[
                (view["trans_date"] >= start)
                & (view["trans_date"] < end + pd.Timedelta(days=1))
            ]
        self.view = view.reset_index(drop=True)
        return self.view

    def reset_filters(self):
        self.segment_filter = None
        self.date_range = None
        return self._apply_filters()

    def _match_segment(self, text):
        t = str(text).strip().lower()
        if t.isdigit() and 1 <= int(t) <= len(SEGMENT_ORDER):
            return SEGMENT_ORDER[int(t) - 1]
        for name in SEGMENT_ORDER:
            if name.lower() == t:
                return name
        for name in self.data["segment"].dropna().unique():
            if str(name).lower() == t:
                return name
        return None

    def filter_by_segment(self, segment):
        if segment is None or str(segment).strip() == "":
            self.segment_filter = None
        else:
            name = self._match_segment(segment)
            if name is None:
                raise ValueError(f"Unknown segment type: {segment}")
            self.segment_filter = name
        return self._apply_filters()

    def filter_by_date_range(self, start=None, end=None):
        if start is None and end is None:
            self.date_range = None
            return self._apply_filters()
        start_ts = pd.Timestamp(start) if start is not None else self.data["trans_date"].min()
        end_ts = pd.Timestamp(end) if end is not None else self.data["trans_date"].max()
        if pd.isna(start_ts) or pd.isna(end_ts):
            raise ValueError("Invalid date range.")
        start_ts = start_ts.normalize()
        end_ts = end_ts.normalize()
        if start_ts > end_ts:
            raise ValueError("Start date must not be later than end date.")
        self.date_range = (start_ts, end_ts)
        return self._apply_filters()

    # ------------------------------------------------------------------
    # Presentation
    # ------------------------------------------------------------------
    def format_table(self, df=None):
        df = self.view if df is None else df
        if df.empty:
            return "(no rows)"
        out = df[self.TABLE_COLUMNS].copy()
        out["trans_date"] = pd.to_datetime(out["trans_date"], errors="coerce").dt.strftime("%Y-%m-%d")
        out["monetary"] = pd.to_numeric(out["monetary"], errors="coerce").round(2)
        out.columns = [self.DISPLAY_NAMES[c] for c in self.TABLE_COLUMNS]
        return out.to_string(index=False)

    def segment_statistics(self):
        cols = ["segment", "store_count", "store_ratio_pct", "amount_total", "amount_ratio_pct"]
        if self.data.empty:
            return pd.DataFrame(columns=cols)

        stores = self.data.drop_duplicates(subset=["store_id"])
        total_stores = len(stores)
        amounts = pd.to_numeric(self.data["amount"], errors="coerce")
        total_amount = float(amounts.sum())

        names = list(SEGMENT_ORDER)
        for extra in self.data["segment"].dropna().unique():
            if extra not in names:
                names.append(extra)

        rows = []
        for name in names:
            count = int((stores["segment"] == name).sum())
            amount = float(amounts[self.data["segment"] == name].sum())
            rows.append(
                {
                    "segment": name,
                    "store_count": count,
                    "store_ratio_pct": round(count / total_stores * 100, 2) if total_stores else 0.0,
                    "amount_total": round(amount, 2),
                    "amount_ratio_pct": round(amount / total_amount * 100, 2) if total_amount else 0.0,
                }
            )
        return pd.DataFrame(rows, columns=cols)

    # ------------------------------------------------------------------
    # Interaction
    # ------------------------------------------------------------------
    def _print_view(self, output_func):
        output_func(f"\nRows: {len(self.view)}")
        output_func(self.format_table(self.view))

    def _menu(self, output_func):
        output_func(
            "\nCommands:\n"
            "  1  show table (current filters)\n"
            "  2  filter by segment type\n"
            "  3  filter by date range (YYYY-MM-DD YYYY-MM-DD)\n"
            "  4  segment statistics\n"
            "  5  reset filters\n"
            "  6  show data detail link of a row (row number from the table)\n"
            "  0  quit"
        )

    def run_interactive(self, input_func=input, output_func=print):
        if self.data.empty:
            output_func("No processed data to display.")
            return

        self._print_view(output_func)
        self._menu(output_func)
        while True:
            try:
                choice = str(input_func("\nSelect: ")).strip()
            except EOFError:
                break

            if choice in ("0", "q", "quit", "exit"):
                break
            elif choice == "1":
                self._print_view(output_func)
            elif choice == "2":
                output_func("Segment types:")
                for i, name in enumerate(SEGMENT_ORDER, start=1):
                    output_func(f"  {i}. {name}")
                try:
                    text = input_func("Enter segment number or name (blank = all): ")
                    self.filter_by_segment(text)
                    self._print_view(output_func)
                except ValueError as exc:
                    output_func(f"Error: {exc}")
            elif choice == "3":
                try:
                    text = input_func("Enter start and end date (YYYY-MM-DD YYYY-MM-DD, blank = clear): ").strip()
                    if not text:
                        self.filter_by_date_range(None, None)
                    else:
                        parts = text.split()
                        if len(parts) != 2:
                            raise ValueError("Please enter two dates separated by a space.")
                        self.filter_by_date_range(parts[0], parts[1])
                    self._print_view(output_func)
                except ValueError as exc:
                    output_func(f"Error: {exc}")
            elif choice == "4":
                output_func(self.segment_statistics().to_string(index=False))
            elif choice == "5":
                self.reset_filters()
                self._print_view(output_func)
            elif choice == "6":
                try:
                    row_text = input_func("Row number: ").strip()
                    row = int(row_text)
                    if row < 1 or row > len(self.view):
                        raise ValueError("Row number out of range.")
                    output_func(str(self.view.iloc[row - 1]["detail_link"]))
                except ValueError as exc:
                    output_func(f"Error: {exc}")
            else:
                output_func("Unknown command.")
                self._menu(output_func)
