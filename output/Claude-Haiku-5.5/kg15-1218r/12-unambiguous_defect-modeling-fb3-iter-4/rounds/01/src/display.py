"""Command-line display and interactive querying of processed store analytics."""
import pandas as pd

DISPLAY_COLUMNS = [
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
DISPLAY_HEADERS = {
    "segment": "rfm_segment",
    "monetary": "avg_monthly_amount",
}
HELP_TEXT = """Commands:
  help                      show this help
  all                       show all rows
  segments                  list available RFM segment types
  stats                     show segment store-count and amount-contribution proportions
  segment <name>            filter rows by segment type (e.g. segment High-Value Customer)
  dates <start> <end>       filter rows by transaction date range (YYYY-MM-DD)
  quit                      exit"""


class DataDisplay:
    """Tabular display and interactive filtering of processed data."""

    def __init__(self):
        self._data = pd.DataFrame()
        self._view = pd.DataFrame()

    def load_processed_data(self, df):
        self._data = df.copy() if df is not None else pd.DataFrame()
        self._view = self._data
        self.print_table(self._view)

    def prepare_table(self, df):
        if df is None or df.empty:
            return pd.DataFrame(columns=[DISPLAY_HEADERS.get(c, c) for c in DISPLAY_COLUMNS])
        out = df.copy()
        out["trans_date"] = pd.to_datetime(out["trans_date"])
        out = out.sort_values(["biz_id", "trans_date"], kind="mergesort")
        out["trans_date"] = out["trans_date"].dt.strftime("%Y-%m-%d")
        cols = [c for c in DISPLAY_COLUMNS if c in out.columns]
        return out[cols].rename(columns=DISPLAY_HEADERS).reset_index(drop=True)

    def print_table(self, df):
        table = self.prepare_table(df)
        pd.set_option("display.max_columns", None)
        pd.set_option("display.width", 400)
        pd.set_option("display.max_colwidth", None)
        print(table.to_string(index=False))
        print(f"\nRows: {len(table)}")

    def filter_by_segment(self, segment_name):
        name = str(segment_name).strip().lower()
        if self._data.empty:
            self._view = self._data
        else:
            mask = self._data["segment"].astype(str).str.strip().str.lower() == name
            self._view = self._data[mask]
        return self._view

    def filter_by_date_range(self, start, end):
        start_ts = pd.to_datetime(start)
        end_ts = pd.to_datetime(end)
        if start_ts > end_ts:
            raise ValueError("Start date must not be later than end date.")
        if self._data.empty:
            self._view = self._data
        else:
            dates = pd.to_datetime(self._data["trans_date"])
            self._view = self._data[(dates >= start_ts) & (dates <= end_ts)]
        return self._view

    def reset_filter(self):
        self._view = self._data
        return self._view

    def available_segments(self):
        if self._data.empty or "segment" not in self._data.columns:
            return []
        return sorted(self._data["segment"].dropna().unique().tolist())

    def segment_statistics(self):
        columns = ["segment", "store_count", "store_count_proportion", "amount_contribution_proportion"]
        df = self._data
        if df.empty:
            return pd.DataFrame(columns=columns)
        total_stores = df["store_id"].nunique()
        total_amount = float(df["amount"].sum())
        store_counts = df.groupby("segment")["store_id"].nunique()
        amounts = df.groupby("segment")["amount"].sum()
        stats = pd.DataFrame(
            {
                "store_count": store_counts,
                "store_count_proportion": (store_counts / total_stores).round(4),
                "amount_contribution_proportion": (
                    amounts / total_amount if total_amount else amounts * 0.0
                ).round(4),
            }
        ).reset_index()
        return stats[columns]

    def run_interactive(self, input_func=input):
        print(HELP_TEXT)
        self.print_table(self._view)
        while True:
            try:
                raw = input_func("\nquery> ")
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if raw is None:
                break
            parts = raw.strip().split(maxsplit=1)
            if not parts:
                continue
            cmd = parts[0].lower()
            arg = parts[1].strip() if len(parts) > 1 else ""

            try:
                if cmd in ("quit", "exit", "q"):
                    break
                elif cmd == "help":
                    print(HELP_TEXT)
                    continue
                elif cmd == "all":
                    self.reset_filter()
                elif cmd == "segments":
                    for name in self.available_segments():
                        print(f"  - {name}")
                    continue
                elif cmd == "stats":
                    stats = self.segment_statistics()
                    print(stats.to_string(index=False) if not stats.empty else "No data.")
                    continue
                elif cmd == "segment":
                    if not arg:
                        print("Usage: segment <name>")
                        continue
                    self.filter_by_segment(arg)
                    if self._view.empty and arg.lower() not in [s.lower() for s in self.available_segments()]:
                        print(f"Unknown segment '{arg}'. Use 'segments' to list options.")
                        continue
                elif cmd == "dates":
                    dparts = arg.split()
                    if len(dparts) != 2:
                        print("Usage: dates <start YYYY-MM-DD> <end YYYY-MM-DD>")
                        continue
                    self.filter_by_date_range(dparts[0], dparts[1])
                else:
                    print(f"Unknown command '{cmd}'. Type 'help' for options.")
                    continue
            except (ValueError, TypeError) as exc:
                print(f"Invalid input: {exc}")
                continue

            self.print_table(self._view)
        print("Bye.")
