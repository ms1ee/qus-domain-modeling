"""Command-line display and interactive querying of processed store analytics."""

import pandas as pd

try:
    from .data_processor import DataProcessor, SEGMENT_NAMES
except ImportError:  # executed as a script from within src/
    from data_processor import DataProcessor, SEGMENT_NAMES


REQUIRED_COLUMNS = [
    "biz_id", "trans_date", "store_id", "brand_name", "org_path",
    "private_domain_type", "segment", "monetary", "value_tag", "detail_link",
]

TABLE_HEADERS = {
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

HELP_TEXT = """Commands:
  segments                         list segment types
  segment <name>                   filter by RFM segment type (use 'segment all' to clear)
  dates <YYYY-MM-DD> <YYYY-MM-DD>  filter by transaction date range ('dates clear' to clear)
  reset                            clear all filters
  stats                            show segment store-count and amount proportions
  table                            show the current filtered table
  help                             show this help
  quit                             exit"""


class DataDisplay:
    """Holds processed data, applies filters and renders tables."""

    def __init__(self):
        self.processed_df = None
        self.segment_filter = None
        self.start_date = None
        self.end_date = None
        self.processor = DataProcessor()

    # ------------------------------------------------------------------ #
    def load_processed_data(self, df):
        missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
        if missing:
            raise ValueError(f"Processed data is missing columns: {missing}")
        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        self.processed_df = data.sort_values(["biz_id", "trans_date"]).reset_index(drop=True)
        self.reset_filters()

    def _check_loaded(self):
        if self.processed_df is None:
            raise RuntimeError("No processed data loaded; call load_processed_data() first.")

    def reset_filters(self):
        self.segment_filter = None
        self.start_date = None
        self.end_date = None

    def set_segment_filter(self, segment):
        if segment is not None and segment not in SEGMENT_NAMES:
            raise ValueError(f"Unknown segment: {segment}")
        self.segment_filter = segment

    def set_date_range(self, start, end):
        start_ts = pd.to_datetime(start) if start is not None else None
        end_ts = pd.to_datetime(end) if end is not None else None
        if start_ts is not None and end_ts is not None and start_ts > end_ts:
            raise ValueError("Start date is after end date.")
        self.start_date = start_ts
        self.end_date = end_ts

    def get_filtered_data(self):
        self._check_loaded()
        data = self.processed_df
        if self.segment_filter:
            data = data[data["segment"] == self.segment_filter]
        if self.start_date is not None:
            data = data[data["trans_date"] >= self.start_date]
        if self.end_date is not None:
            data = data[data["trans_date"] <= self.end_date]
        return data.reset_index(drop=True)

    # ------------------------------------------------------------------ #
    def build_table(self, df=None):
        data = df if df is not None else self.get_filtered_data()
        table = data[list(TABLE_HEADERS.keys())].copy()
        table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d")
        table["monetary"] = pd.to_numeric(table["monetary"], errors="coerce").round(2)
        return table.rename(columns=TABLE_HEADERS)

    def render_table(self, df=None):
        table = self.build_table(df)
        if table.empty:
            return "No matching records."
        return table.to_string(index=False)

    def render_segment_statistics(self):
        self._check_loaded()
        stats = self.processor.segment_statistics(self.processed_df).copy()
        if stats.empty:
            return "No segment statistics available."
        stats["store_ratio"] = (stats["store_ratio"] * 100).round(2).astype(str) + "%"
        stats["amount_ratio"] = (stats["amount_ratio"] * 100).round(2).astype(str) + "%"
        stats["amount_sum"] = stats["amount_sum"].round(2)
        stats = stats.rename(columns={
            "segment": "RFM Segment",
            "store_count": "Store Count",
            "store_ratio": "Store Proportion",
            "amount_sum": "Amount Sum",
            "amount_ratio": "Amount Contribution",
        })
        return stats.to_string(index=False)

    # ------------------------------------------------------------------ #
    def run_interactive(self, input_func=input, output_func=print):
        self._check_loaded()
        output_func(HELP_TEXT)
        output_func(self.render_table())

        segment_lookup = {s.lower(): s for s in SEGMENT_NAMES}

        while True:
            try:
                line = input_func("query> ")
            except EOFError:
                break
            if line is None:
                break

            command, _, argument = line.strip().partition(" ")
            command = command.lower()
            argument = argument.strip()

            if command in ("quit", "exit", "q"):
                break
            elif command == "help":
                output_func(HELP_TEXT)
                continue
            elif command == "segments":
                for name in SEGMENT_NAMES:
                    output_func(f"  - {name}")
                continue
            elif command == "stats":
                output_func(self.render_segment_statistics())
                continue
            elif command == "table":
                output_func(self.render_table())
                continue
            elif command == "segment":
                if not argument or argument.lower() == "all":
                    self.set_segment_filter(None)
                elif argument.lower() in segment_lookup:
                    self.set_segment_filter(segment_lookup[argument.lower()])
                else:
                    output_func(f"Unknown segment '{argument}'. Type 'segments' to list options.")
                    continue
            elif command == "dates":
                if not argument or argument.lower() == "clear":
                    self.set_date_range(None, None)
                else:
                    parts = argument.split()
                    if len(parts) != 2:
                        output_func("Usage: dates <YYYY-MM-DD> <YYYY-MM-DD>")
                        continue
                    try:
                        self.set_date_range(parts[0], parts[1])
                    except (ValueError, TypeError) as exc:
                        output_func(f"Invalid date range: {exc}")
                        continue
            elif command == "reset":
                self.reset_filters()
            else:
                output_func(f"Unknown command '{command}'. Type 'help' for options.")
                continue

            filtered = self.get_filtered_data()
            output_func(f"Filtered rows: {len(filtered)}")
            output_func(self.render_table(filtered))
