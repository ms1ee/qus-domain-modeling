"""Command-line display and interactive query of processed store analytics."""

import pandas as pd

from data_processor import DataProcessor


class DataDisplay:
    """Presents processed data as a table and supports interactive filtering."""

    DISPLAY_COLUMNS = [
        "biz_id", "trans_date", "store_id", "brand_name", "org_path",
        "private_domain_type", "segment", "monetary", "value_tag", "detail_link",
    ]

    HEADERS = {
        "biz_id": "Business Group",
        "trans_date": "Transaction Date",
        "store_id": "Store ID",
        "brand_name": "Brand",
        "org_path": "Org Structure",
        "private_domain_type": "Private Domain Type",
        "segment": "RFM Segment",
        "monetary": "Avg Monthly Amount",
        "value_tag": "Value Tag",
        "detail_link": "Data Detail Link",
    }

    MENU = (
        "\n=== High-Value Store Operations Analytics ===\n"
        "1. Show table (current filters)\n"
        "2. Filter by RFM segment type\n"
        "3. Filter by transaction date range\n"
        "4. Show segment statistics\n"
        "5. Clear filters\n"
        "0. Exit\n"
    )

    def __init__(self):
        self._data = None
        self._segment_filter = None
        self._start_date = None
        self._end_date = None

    # ------------------------------------------------------------------
    def load_processed_data(self, df):
        if df is None:
            raise ValueError("processed data must not be None")
        missing = [c for c in self.DISPLAY_COLUMNS if c not in df.columns]
        if missing:
            raise ValueError(f"processed data is missing columns: {missing}")
        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        self._data = data.sort_values(["biz_id", "trans_date"], kind="mergesort").reset_index(drop=True)
        self.clear_filters()

    def clear_filters(self):
        self._segment_filter = None
        self._start_date = None
        self._end_date = None

    def filter_by_segment(self, segment):
        self._segment_filter = segment if segment else None

    def filter_by_date_range(self, start=None, end=None):
        self._start_date = pd.to_datetime(start) if start else None
        self._end_date = pd.to_datetime(end) if end else None

    def available_segments(self):
        if self._data is None or self._data.empty:
            return []
        return sorted(self._data["segment"].dropna().unique().tolist())

    def get_filtered_data(self):
        if self._data is None:
            return pd.DataFrame(columns=self.DISPLAY_COLUMNS)
        df = self._data
        if self._segment_filter:
            df = df[df["segment"] == self._segment_filter]
        if self._start_date is not None:
            df = df[df["trans_date"] >= self._start_date]
        if self._end_date is not None:
            df = df[df["trans_date"] <= self._end_date]
        return df.copy()

    # ------------------------------------------------------------------
    def render_table(self, df=None):
        if df is None:
            df = self.get_filtered_data()
        if df.empty:
            return "No records match the current filters."
        view = df[self.DISPLAY_COLUMNS].copy()
        view["trans_date"] = pd.to_datetime(view["trans_date"]).dt.strftime("%Y-%m-%d")
        view["monetary"] = pd.to_numeric(view["monetary"], errors="coerce").round(2)
        view = view.rename(columns=self.HEADERS)
        return view.to_string(index=False)

    def render_segment_statistics(self):
        if self._data is None or self._data.empty:
            return "No data loaded."
        stats = DataProcessor().segment_statistics(self._data)
        return stats.to_string(index=False)

    def show(self, output_func=print):
        output_func(self.render_table(self.get_filtered_data()))

    # ------------------------------------------------------------------
    def run_interactive(self, input_func=input, output_func=print):
        if self._data is None:
            raise ValueError("No processed data loaded")
        while True:
            output_func(self.MENU)
            output_func(self._status_line())
            try:
                choice = input_func("Select an option: ").strip()
            except EOFError:
                break

            if choice == "0":
                break
            elif choice == "1":
                self.show(output_func)
            elif choice == "2":
                output_func("Available segments:")
                for seg in self.available_segments():
                    output_func(f"  - {seg}")
                try:
                    seg = input_func("Segment name (blank for all): ").strip()
                except EOFError:
                    break
                if seg and seg not in self.available_segments():
                    output_func(f"Unknown segment: {seg}")
                else:
                    self.filter_by_segment(seg)
                    self.show(output_func)
            elif choice == "3":
                try:
                    start = input_func("Start date (YYYY-MM-DD, blank for none): ").strip()
                    end = input_func("End date (YYYY-MM-DD, blank for none): ").strip()
                except EOFError:
                    break
                try:
                    self.filter_by_date_range(start or None, end or None)
                    self.show(output_func)
                except (ValueError, TypeError):
                    output_func("Invalid date format. Use YYYY-MM-DD.")
                    self._start_date = None
                    self._end_date = None
            elif choice == "4":
                output_func(self.render_segment_statistics())
            elif choice == "5":
                self.clear_filters()
                self.show(output_func)
            else:
                output_func("Unknown option, please try again.")
        output_func("Goodbye.")

    def _status_line(self):
        seg = self._segment_filter or "all"
        start = self._start_date.strftime("%Y-%m-%d") if self._start_date is not None else "any"
        end = self._end_date.strftime("%Y-%m-%d") if self._end_date is not None else "any"
        return f"[Filters] segment={seg}, from={start}, to={end}"
