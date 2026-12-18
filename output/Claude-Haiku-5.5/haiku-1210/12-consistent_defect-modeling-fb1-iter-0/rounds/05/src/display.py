"""Command-line tabular display and interactive query of processed store data."""

import pandas as pd


class DataDisplay:
    """Displays processed data in table form and supports interactive filtering."""

    DISPLAY_COLUMNS = [
        "biz_id", "trans_date", "store_id", "brand_name", "org_path",
        "private_domain_type", "segment", "monetary", "value_tag", "detail_link",
    ]

    HEADER_NAMES = {
        "biz_id": "Business Group",
        "trans_date": "Transaction Date",
        "store_id": "Store ID",
        "brand_name": "Brand",
        "org_path": "Organization Structure",
        "private_domain_type": "Private Domain Type",
        "segment": "RFM Segment",
        "monetary": "Avg Monthly Transaction Amount",
        "value_tag": "Value Tag",
        "detail_link": "Data Detail Link",
    }

    def __init__(self):
        self._data = pd.DataFrame()
        self._segment = None
        self._start = None
        self._end = None

    def load_processed_data(self, df):
        """Load processed data and print the table with current filters.

        Missing display columns are tolerated: only available columns are shown.
        """
        if df is None:
            df = pd.DataFrame()
        data = df.copy()
        if "trans_date" in data.columns and not data.empty:
            data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        self._data = data
        self._print_table()

    def _filtered(self):
        data = self._data
        if data.empty:
            return data
        mask = pd.Series(True, index=data.index)
        if self._segment and "segment" in data.columns:
            mask &= data["segment"].astype(str).str.lower() == self._segment.lower()
        if self._start is not None and "trans_date" in data.columns:
            mask &= data["trans_date"] >= self._start
        if self._end is not None and "trans_date" in data.columns:
            mask &= data["trans_date"] <= self._end
        return data[mask]

    def _build_table(self, data):
        table = data.copy()
        sort_cols = [c for c in ["biz_id", "trans_date", "store_id"] if c in table.columns]
        if sort_cols:
            table = table.sort_values(sort_cols, kind="mergesort")
        if "trans_date" in table.columns:
            table["trans_date"] = pd.to_datetime(table["trans_date"], errors="coerce").dt.strftime("%Y-%m-%d")
        if "monetary" in table.columns:
            table["monetary"] = pd.to_numeric(table["monetary"], errors="coerce").round(2)
        cols = [c for c in self.DISPLAY_COLUMNS if c in table.columns]
        table = table[cols]
        return table.rename(columns={c: self.HEADER_NAMES[c] for c in cols})

    def _print_table(self):
        filtered = self._filtered()
        print()
        print("=" * 100)
        seg_text = self._segment if self._segment else "ALL"
        start_text = self._start.strftime("%Y-%m-%d") if self._start is not None else "-"
        end_text = self._end.strftime("%Y-%m-%d") if self._end is not None else "-"
        print(f"Segment filter: {seg_text} | Date range: {start_text} to {end_text} | Rows: {len(filtered)}")
        print("=" * 100)
        if filtered.empty:
            print("No records match the current filters.")
        else:
            table = self._build_table(filtered)
            print(table.to_string(index=False))
        print()

    def show_segments(self):
        if self._data.empty or "segment" not in self._data.columns:
            print("No segments available.")
            return []
        segments = sorted(self._data["segment"].dropna().unique().tolist())
        print("Available segment types:")
        for i, seg in enumerate(segments, 1):
            print(f"  {i}. {seg}")
        return segments

    def filter_by_segment(self, segment):
        self._segment = segment if segment else None
        self._print_table()

    def filter_by_date_range(self, start, end):
        self._start = pd.to_datetime(start) if start else None
        self._end = pd.to_datetime(end) if end else None
        self._print_table()

    def clear_filters(self):
        self._segment = None
        self._start = None
        self._end = None
        self._print_table()

    def interactive_query(self):
        """Interactive loop for filtering by segment or date range."""
        help_text = (
            "Commands: [s] filter by segment | [d] filter by date range | "
            "[c] clear filters | [r] refresh | [q] quit"
        )
        print(help_text)
        while True:
            try:
                cmd = input("query> ").strip().lower()
            except (EOFError, KeyboardInterrupt):
                print()
                break

            if cmd in ("q", "quit", "exit"):
                break
            elif cmd == "s":
                segments = self.show_segments()
                if not segments:
                    continue
                try:
                    choice = input("Enter segment number or name (blank = all): ").strip()
                except (EOFError, KeyboardInterrupt):
                    print()
                    break
                if not choice:
                    self.filter_by_segment(None)
                elif choice.isdigit() and 1 <= int(choice) <= len(segments):
                    self.filter_by_segment(segments[int(choice) - 1])
                else:
                    match = [s for s in segments if s.lower() == choice.lower()]
                    if match:
                        self.filter_by_segment(match[0])
                    else:
                        print(f"Unknown segment: {choice}")
            elif cmd == "d":
                try:
                    start = input("Start date (YYYY-MM-DD, blank = none): ").strip()
                    end = input("End date (YYYY-MM-DD, blank = none): ").strip()
                except (EOFError, KeyboardInterrupt):
                    print()
                    break
                try:
                    self.filter_by_date_range(start, end)
                except (ValueError, TypeError):
                    print("Invalid date format. Use YYYY-MM-DD.")
            elif cmd == "c":
                self.clear_filters()
            elif cmd == "r":
                self._print_table()
            elif cmd == "":
                continue
            else:
                print(help_text)
