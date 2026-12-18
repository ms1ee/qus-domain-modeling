"""Command-line tabular display, drill-down links and interactive filtering."""

import pandas as pd

from data_processor import DataProcessor

DISPLAY_COLUMNS = [
    "biz_id", "trans_date", "store_id", "brand_name", "org_path",
    "private_domain_type", "segment", "monetary", "value_tag", "detail_link",
]
COLUMN_LABELS = {
    "biz_id": "Business Group",
    "trans_date": "Trans Date",
    "store_id": "Store ID",
    "brand_name": "Brand",
    "org_path": "Org Structure",
    "private_domain_type": "Private Domain Type",
    "segment": "RFM Segment",
    "monetary": "Avg Monthly Amount",
    "value_tag": "Value Tag",
    "detail_link": "Data Detail Link",
}


class DataDisplay:
    """Presents processed store analytics and supports interactive queries."""

    def __init__(self):
        self.data = None
        self.segment_filter = None
        self.start_date = None
        self.end_date = None

    def load_processed_data(self, df):
        if df is None:
            self.data = pd.DataFrame()
        else:
            self.data = df.copy()
            if "trans_date" in self.data.columns:
                self.data["trans_date"] = pd.to_datetime(self.data["trans_date"], errors="coerce")
        self.segment_filter = None
        self.start_date = None
        self.end_date = None

    # ----------------------------------------------------------- filtering
    def _source(self, df=None):
        if df is not None:
            return df
        return self.data if self.data is not None else pd.DataFrame()

    def filter_by_segment(self, segment, df=None):
        base = self._source(df)
        if base.empty or not segment:
            return base
        return base[base["segment"] == segment]

    def filter_by_date_range(self, start=None, end=None, df=None):
        base = self._source(df)
        if base.empty:
            return base
        if start is not None:
            base = base[base["trans_date"] >= pd.Timestamp(start)]
        if end is not None:
            base = base[base["trans_date"] < pd.Timestamp(end) + pd.Timedelta(days=1)]
        return base

    def get_filtered(self):
        result = self._source()
        result = self.filter_by_segment(self.segment_filter, result)
        result = self.filter_by_date_range(self.start_date, self.end_date, result)
        return result

    # ----------------------------------------------------------- rendering
    def get_table(self, df=None):
        base = self._source(df)
        if base.empty:
            return pd.DataFrame(columns=[COLUMN_LABELS[c] for c in DISPLAY_COLUMNS])
        table = base.sort_values(["biz_id", "trans_date"], kind="mergesort").copy()
        table = table[DISPLAY_COLUMNS].copy()
        table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d")
        table["monetary"] = pd.to_numeric(table["monetary"], errors="coerce").round(2)
        return table.rename(columns=COLUMN_LABELS).reset_index(drop=True)

    def render(self, df=None):
        table = self.get_table(df)
        if table.empty:
            return "No records to display."
        return table.to_string(index=False)

    def render_segment_statistics(self):
        stats = DataProcessor.segment_statistics(self._source())
        if stats.empty:
            return "No segment statistics available."
        return stats.to_string(index=False)

    # ----------------------------------------------------------- interaction
    def _filter_status(self):
        seg = self.segment_filter or "All segments"
        start = self.start_date.strftime("%Y-%m-%d") if self.start_date is not None else "open"
        end = self.end_date.strftime("%Y-%m-%d") if self.end_date is not None else "open"
        return f"Current filters -> segment: {seg} | dates: {start} to {end}"

    @staticmethod
    def _parse_date(text):
        ts = pd.to_datetime(text, errors="coerce")
        if pd.isna(ts):
            raise ValueError(f"Invalid date '{text}'. Use YYYY-MM-DD.")
        return pd.Timestamp(ts).normalize()

    def _prompt_segment(self, input_func, output_func):
        segments = sorted(self._source()["segment"].dropna().unique().tolist())
        output_func("Available segment types:")
        for idx, name in enumerate(segments, start=1):
            output_func(f"  {idx}) {name}")
        text = input_func("Enter segment number or name (blank to clear): ").strip()
        if not text:
            self.segment_filter = None
        elif text.isdigit() and 1 <= int(text) <= len(segments):
            self.segment_filter = segments[int(text) - 1]
        else:
            self.segment_filter = text
        output_func(self._filter_status())
        output_func(self.render(self.get_filtered()))

    def _prompt_date_range(self, input_func, output_func):
        try:
            start_text = input_func("Start date YYYY-MM-DD (blank = open): ").strip()
            end_text = input_func("End date YYYY-MM-DD (blank = open): ").strip()
            self.start_date = self._parse_date(start_text) if start_text else None
            self.end_date = self._parse_date(end_text) if end_text else None
        except ValueError as exc:
            output_func(str(exc))
            return
        output_func(self._filter_status())
        output_func(self.render(self.get_filtered()))

    def run_interactive(self, input_func=input, output_func=print):
        if self.data is None or self.data.empty:
            output_func("No data loaded.")
            return

        output_func("Initial view:")
        output_func(self.render(self.get_filtered()))

        while True:
            output_func("\n=== High-Value Store Operations ===")
            output_func(self._filter_status())
            output_func("1) Show filtered results")
            output_func("2) Filter by RFM segment type")
            output_func("3) Filter by transaction date range")
            output_func("4) Clear all filters")
            output_func("5) Show segment statistics")
            output_func("6) Exit")
            try:
                choice = input_func("Select option: ").strip()
            except (EOFError, KeyboardInterrupt):
                output_func("")
                break

            if choice == "1":
                output_func(self.render(self.get_filtered()))
            elif choice == "2":
                self._prompt_segment(input_func, output_func)
            elif choice == "3":
                self._prompt_date_range(input_func, output_func)
            elif choice == "4":
                self.segment_filter = None
                self.start_date = None
                self.end_date = None
                output_func(self._filter_status())
                output_func(self.render(self.get_filtered()))
            elif choice == "5":
                output_func(self.render_segment_statistics())
            elif choice == "6":
                break
            else:
                output_func("Invalid option, please try again.")
