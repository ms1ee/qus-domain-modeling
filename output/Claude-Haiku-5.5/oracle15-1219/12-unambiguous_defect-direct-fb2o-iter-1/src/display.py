import pandas as pd

from data_processor import DataProcessor, SEGMENT_NAMES

DISPLAY_COLUMNS = [
    "biz_id", "trans_date", "store_id", "brand_name", "org_path",
    "private_domain_type", "segment", "monetary", "value_tag", "detail_link",
]
HEADER_RENAME = {
    "segment": "rfm_segment",
    "monetary": "avg_monthly_amount",
}
HELP_TEXT = """Commands:
  show                          show the current (filtered) table
  segments                      list available RFM segment types
  segment <name>                filter by segment type (e.g. segment High-Value Customer)
  dates <YYYY-MM-DD> <YYYY-MM-DD>  filter by transaction date range
  stats                         show segment store-count and amount proportions
  reset                         clear all filters
  help                          show this help
  quit                          exit
"""


class DataDisplay:
    def __init__(self):
        self._data = pd.DataFrame()
        self._view = pd.DataFrame()

    def load_processed_data(self, df):
        data = df.copy().reset_index(drop=True)
        if "trans_date" in data.columns:
            data["trans_date"] = pd.to_datetime(data["trans_date"])
        self._data = data
        self._view = data.copy()

    def build_table(self, df=None):
        source = self._view if df is None else df
        cols = [c for c in DISPLAY_COLUMNS if c in source.columns]
        if source.empty:
            return pd.DataFrame(columns=[HEADER_RENAME.get(c, c) for c in cols])

        table = source.copy()
        table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d")
        if "monetary" in table.columns:
            table["monetary"] = pd.to_numeric(table["monetary"], errors="coerce").round(2)
        table = table.sort_values(["biz_id", "trans_date", "store_id"])
        table = table[cols].rename(columns=HEADER_RENAME)
        return table.reset_index(drop=True)

    def show(self, df=None):
        table = self.build_table(df)
        if table.empty:
            print("No records to display.")
            return
        print(f"Rows: {len(table)}")
        print(table.to_string(index=False))

    def filter_by_segment(self, segment):
        name = segment.strip().lower()
        matched = [s for s in SEGMENT_NAMES if s.lower() == name]
        if not matched:
            print(f"Unknown segment '{segment}'. Use 'segments' to list valid types.")
            return
        self._view = self._data[self._data["segment"] == matched[0]].copy()
        self.show()

    def filter_by_date_range(self, start, end):
        start_ts = pd.to_datetime(start, errors="coerce")
        end_ts = pd.to_datetime(end, errors="coerce")
        if pd.isna(start_ts) or pd.isna(end_ts):
            print("Invalid date format. Use YYYY-MM-DD.")
            return
        mask = (self._view["trans_date"] >= start_ts) & (self._view["trans_date"] <= end_ts)
        self._view = self._view[mask].copy()
        self.show()

    def reset_filters(self):
        self._view = self._data.copy()

    def show_segments(self):
        for name in SEGMENT_NAMES:
            print(name)

    def show_statistics(self):
        stats = DataProcessor().segment_statistics(self._data)
        print(stats.to_string())

    def run_interactive(self):
        print("Interactive query mode. Type 'help' for commands.")
        self.show()
        while True:
            try:
                raw = input("query> ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not raw:
                continue
            parts = raw.split()
            cmd = parts[0].lower()
            args = parts[1:]

            if cmd in ("quit", "exit", "q"):
                break
            elif cmd == "help":
                print(HELP_TEXT)
            elif cmd == "show":
                self.show()
            elif cmd == "segments":
                self.show_segments()
            elif cmd == "segment":
                if not args:
                    print("Usage: segment <name>")
                else:
                    self.filter_by_segment(" ".join(args))
            elif cmd == "dates":
                if len(args) != 2:
                    print("Usage: dates <YYYY-MM-DD> <YYYY-MM-DD>")
                else:
                    self.filter_by_date_range(args[0], args[1])
            elif cmd == "stats":
                self.show_statistics()
            elif cmd == "reset":
                self.reset_filters()
                self.show()
            else:
                print(f"Unknown command '{cmd}'. Type 'help' for commands.")
