"""Command-line display and interactive query of processed store data."""

import builtins

import pandas as pd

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
TABLE_COLUMNS = list(COLUMN_LABELS.keys())

MENU = """
========== High-Value Store Analytics ==========
 1. Filter by RFM segment type
 2. Filter by transaction date range
 3. Clear all filters
 4. Show segment statistics
 q. Quit
================================================"""


class DataDisplay:
    """Renders processed data as a table and supports interactive filtering."""

    def __init__(self, input_func=None, output_func=None):
        # None means "resolve at call time" so patched builtins are honoured.
        self._input_func = input_func
        self._output_func = output_func
        self._data = pd.DataFrame()
        self._view = pd.DataFrame()
        self._segment_filter = None
        self._date_range = None

    def load_processed_data(self, df):
        """Load processed data, show the table and start the interactive query loop."""
        data = df.copy() if df is not None else pd.DataFrame()
        if not data.empty and "trans_date" in data.columns:
            data["trans_date"] = pd.to_datetime(data["trans_date"])
        if not data.empty and {"biz_id", "trans_date"}.issubset(data.columns):
            data = data.sort_values(["biz_id", "trans_date"], kind="mergesort")
        self._data = data.reset_index(drop=True)
        self._segment_filter = None
        self._date_range = None
        self._refresh()
        self._run_menu()

    # ------------------------------------------------------------------ #
    # Internal helpers
    # ------------------------------------------------------------------ #
    def _out(self, text):
        if self._output_func is not None:
            self._output_func(text)
        else:
            builtins.print(text)

    def _read(self, prompt):
        """Read a line; any input failure is reported as None (no input)."""
        try:
            if self._input_func is not None:
                return self._input_func(prompt)
            return builtins.input(prompt)
        except Exception:
            return None

    def _refresh(self):
        view = self._data
        if self._segment_filter is not None and not view.empty and "segment" in view.columns:
            view = view[view["segment"] == self._segment_filter]
        if self._date_range is not None and not view.empty and "trans_date" in view.columns:
            start, end = self._date_range
            mask = pd.Series(True, index=view.index)
            if start is not None:
                mask &= view["trans_date"] >= start
            if end is not None:
                mask &= view["trans_date"] <= end
            view = view[mask]
        self._view = view
        self._render(view)

    def _render(self, df):
        header = []
        if self._segment_filter is not None:
            header.append(f"Segment filter: {self._segment_filter}")
        if self._date_range is not None:
            start, end = self._date_range
            header.append(
                "Date filter: "
                f"{start.strftime('%Y-%m-%d') if start is not None else 'open'} ~ "
                f"{end.strftime('%Y-%m-%d') if end is not None else 'open'}"
            )
        if header:
            self._out(" | ".join(header))

        if df is None or df.empty:
            self._out("No records match the current filters.")
            return

        table = df.reindex(columns=TABLE_COLUMNS).copy()
        table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d")
        if "monetary" in table.columns:
            table["monetary"] = pd.to_numeric(table["monetary"]).round(2)
        table = table.rename(columns=COLUMN_LABELS)
        self._out(f"Records shown: {len(table)}")
        self._out(table.to_string(index=False))

    def _run_menu(self):
        while True:
            self._out(MENU)
            raw = self._read("Select option: ")
            if raw is None:
                self._out("")
                break
            choice = str(raw).strip().lower()
            if choice in ("q", "quit", "exit"):
                break
            if choice == "1":
                self._filter_segment()
            elif choice == "2":
                self._filter_dates()
            elif choice == "3":
                self._segment_filter = None
                self._date_range = None
                self._refresh()
            elif choice == "4":
                self._show_statistics()
            else:
                self._out("Unknown option, please try again.")

    def _filter_segment(self):
        if self._data.empty or "segment" not in self._data.columns:
            self._out("No data available.")
            return
        segments = sorted(self._data["segment"].dropna().unique().tolist())
        self._out("Available segment types:")
        for idx, seg in enumerate(segments, start=1):
            self._out(f"  {idx}. {seg}")
        raw = self._read("Enter segment number or name (blank = clear): ")
        if raw is None:
            return
        raw = str(raw).strip()
        if raw == "":
            self._segment_filter = None
        elif raw.isdigit() and 1 <= int(raw) <= len(segments):
            self._segment_filter = segments[int(raw) - 1]
        else:
            matches = [s for s in segments if s.lower() == raw.lower()]
            if not matches:
                self._out("Invalid segment type.")
                return
            self._segment_filter = matches[0]
        self._refresh()

    def _filter_dates(self):
        raw_start = self._read("Start date YYYY-MM-DD (blank = open): ")
        if raw_start is None:
            return
        raw_end = self._read("End date YYYY-MM-DD (blank = open): ")
        if raw_end is None:
            return
        raw_start = str(raw_start).strip()
        raw_end = str(raw_end).strip()
        try:
            start = pd.to_datetime(raw_start) if raw_start else None
            end = pd.to_datetime(raw_end) if raw_end else None
        except (ValueError, TypeError):
            self._out("Invalid date format, expected YYYY-MM-DD.")
            return
        if start is not None and end is not None and start > end:
            self._out("Start date is later than end date.")
            return
        self._date_range = None if (start is None and end is None) else (start, end)
        self._refresh()

    def _show_statistics(self):
        data = self._data
        if data.empty or "segment" not in data.columns:
            self._out("No data available.")
            return
        total_stores = data["store_id"].nunique()
        total_amount = float(data["amount"].sum())
        rows = []
        for segment, group in data.groupby("segment"):
            store_count = group["store_id"].nunique()
            amount = float(group["amount"].sum())
            store_prop = store_count / total_stores if total_stores else 0.0
            amount_prop = amount / total_amount if total_amount else 0.0
            rows.append(
                {
                    "RFM Segment": segment,
                    "Store Count": store_count,
                    "Store Proportion": f"{store_prop:.2%}",
                    "Transaction Amount": round(amount, 2),
                    "Amount Contribution": f"{amount_prop:.2%}",
                }
            )
        stats = pd.DataFrame(rows)
        self._out("Segment statistics:")
        self._out(stats.to_string(index=False))
