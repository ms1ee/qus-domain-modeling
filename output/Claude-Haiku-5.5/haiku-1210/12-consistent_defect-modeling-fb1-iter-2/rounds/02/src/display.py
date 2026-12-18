"""Command-line tabular display and interactive query of processed data."""

import pandas as pd

# Defined locally to avoid cross-module imports, so this module loads
# whether it is imported as `display` or as `src.display`.
SEGMENT_NAMES = [
    "High-Value Customer",
    "Important Retention Customer",
    "Important Development Customer",
    "Important Recovery Customer",
    "General Value Customer",
    "General Retained Customer",
    "General Development Customer",
    "General New Customer",
]

DISPLAY_COLUMNS = [
    "biz_id", "trans_date", "store_id", "brand_name", "org_path",
    "private_domain_type", "segment", "monetary", "value_tag", "detail_link",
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

HELP_TEXT = """Commands:
  help                          show this help
  show                          show the table with current filters
  segments                      list segment types
  segment <name>                filter by segment type (use 'segment all' to clear)
  dates <YYYY-MM-DD> <YYYY-MM-DD>  filter by transaction date range ('dates clear' to clear)
  clear                         clear all filters
  quit                          exit"""


class DataDisplay:
    """Displays processed transaction data and supports interactive filtering."""

    def __init__(self):
        self._df = pd.DataFrame()

    def load_processed_data(self, df):
        data = df.copy()
        if "trans_date" in data.columns:
            data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        self._df = data.reset_index(drop=True)

    def filter_data(self, segment_type=None, start_date=None, end_date=None):
        data = self._df
        if data.empty:
            return data
        if segment_type:
            target = str(segment_type).strip().casefold()
            data = data[data["segment"].astype(str).str.casefold() == target]
        if start_date is not None:
            data = data[data["trans_date"] >= pd.Timestamp(start_date)]
        if end_date is not None:
            data = data[data["trans_date"] <= pd.Timestamp(end_date)]
        return data

    def build_table(self, df=None):
        data = self._df if df is None else df
        if data.empty:
            return pd.DataFrame(columns=[COLUMN_LABELS[c] for c in DISPLAY_COLUMNS])
        table = data[DISPLAY_COLUMNS].sort_values(
            ["biz_id", "trans_date", "store_id"], kind="mergesort"
        )
        table = table.rename(columns=COLUMN_LABELS).reset_index(drop=True)
        table["Trans Date"] = pd.to_datetime(table["Trans Date"]).dt.strftime("%Y-%m-%d")
        table["Avg Monthly Amount"] = table["Avg Monthly Amount"].map(lambda v: f"{float(v):,.2f}")
        return table

    def render(self, segment_type=None, start_date=None, end_date=None):
        filtered = self.filter_data(segment_type, start_date, end_date)
        if filtered.empty:
            return "No matching records."
        return self.build_table(filtered).to_string(index=False)

    def show(self, segment_type=None, start_date=None, end_date=None):
        print(self.render(segment_type, start_date, end_date))

    def run_interactive(self, input_func=input, output_func=print):
        """Interactive loop supporting segment and date-range filters."""
        segment = None
        start = None
        end = None
        segments_available = []
        if not self._df.empty and "segment" in self._df.columns:
            present = set(self._df["segment"])
            segments_available = [s for s in SEGMENT_NAMES if s in present]

        output_func(HELP_TEXT)
        self._print_state(output_func, segment, start, end)
        output_func(self.render(segment, start, end))

        while True:
            try:
                line = input_func("query> ")
            except (EOFError, KeyboardInterrupt):
                output_func("")
                break
            if line is None:
                break
            line = line.strip()
            if not line:
                continue
            parts = line.split(None, 1)
            cmd = parts[0].lower()
            arg = parts[1].strip() if len(parts) > 1 else ""

            if cmd in ("quit", "exit", "q"):
                break
            elif cmd == "help":
                output_func(HELP_TEXT)
                continue
            elif cmd == "segments":
                output_func("Segment types:")
                for s in segments_available:
                    output_func(f"  - {s}")
                continue
            elif cmd == "segment":
                if not arg or arg.lower() == "all":
                    segment = None
                else:
                    match = [s for s in segments_available if s.casefold() == arg.casefold()]
                    if not match:
                        output_func(f"Unknown segment type: {arg}")
                        continue
                    segment = match[0]
            elif cmd == "dates":
                tokens = arg.split()
                if not tokens or tokens[0].lower() == "clear":
                    start, end = None, None
                elif len(tokens) == 2:
                    s_ts = pd.to_datetime(tokens[0], format="%Y-%m-%d", errors="coerce")
                    e_ts = pd.to_datetime(tokens[1], format="%Y-%m-%d", errors="coerce")
                    if pd.isna(s_ts) or pd.isna(e_ts):
                        output_func("Invalid date format, use YYYY-MM-DD.")
                        continue
                    if s_ts > e_ts:
                        output_func("Start date is after end date.")
                        continue
                    start, end = s_ts, e_ts
                else:
                    output_func("Usage: dates <YYYY-MM-DD> <YYYY-MM-DD> | dates clear")
                    continue
            elif cmd == "clear":
                segment, start, end = None, None, None
            elif cmd == "show":
                pass
            else:
                output_func(f"Unknown command: {cmd}. Type 'help' for commands.")
                continue

            self._print_state(output_func, segment, start, end)
            output_func(self.render(segment, start, end))

        return None

    @staticmethod
    def _print_state(output_func, segment, start, end):
        seg_text = segment if segment else "all"
        if start is not None and end is not None:
            date_text = f"{start.strftime('%Y-%m-%d')} to {end.strftime('%Y-%m-%d')}"
        else:
            date_text = "all"
        output_func(f"[Filters] segment: {seg_text} | dates: {date_text}")
