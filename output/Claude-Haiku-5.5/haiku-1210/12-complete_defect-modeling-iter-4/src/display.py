"""Command-line tabular display and interactive query of processed store data."""

import pandas as pd

TABLE_COLUMNS = [
    ("biz_id", "Biz ID"),
    ("trans_date", "Trans Date"),
    ("store_id", "Store ID"),
    ("brand_name", "Brand"),
    ("org_path", "Org Structure"),
    ("private_domain_type", "Private Domain Type"),
    ("segment", "RFM Segment"),
    ("monetary", "Avg Monthly Amount"),
    ("value_tag", "Value Tag"),
    ("detail_link", "Data Detail Link"),
]
REQUIRED_COLUMNS = [col for col, _ in TABLE_COLUMNS] + ["amount"]
STAT_COLUMNS = ["segment", "store_count", "store_share", "amount_total", "amount_share"]

HELP_TEXT = """Commands:
  segment <name>                 filter by RFM segment type (use 'all' to clear)
  dates <YYYY-MM-DD> <YYYY-MM-DD> filter by transaction date range (use 'clear' to remove)
  stats                          show segment statistics (store and amount proportions)
  show                           show the current filtered table
  reset                          clear all filters
  help                           show this help
  quit                           exit"""


class DataDisplay:
    """Displays processed data as a table and supports interactive filtering."""

    def __init__(self):
        self._data = pd.DataFrame(columns=REQUIRED_COLUMNS)
        self._segment = None
        self._start = None
        self._end = None

    # ------------------------------------------------------------ loading
    def load_processed_data(self, df):
        if df is None:
            df = pd.DataFrame(columns=REQUIRED_COLUMNS)
        if len(df) > 0:
            missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
            if missing:
                raise ValueError(f"processed data is missing columns: {missing}")
        data = df.copy()
        if "trans_date" in data.columns:
            data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        self._data = data
        self._segment = None
        self._start = None
        self._end = None

        print("=== High-Value Store Operations Overview ===")
        print(f"Total transaction rows: {len(self._data)}")
        print()
        print("--- Segment statistics ---")
        self.show_segment_statistics()
        print()
        self.show_table()

    # ------------------------------------------------------------ filters
    def filter_by_segment(self, df, segment):
        if segment is None or df.empty:
            return df
        return df[df["segment"].astype(str).str.lower() == str(segment).lower()]

    def filter_by_date_range(self, df, start=None, end=None):
        if df.empty or (start is None and end is None):
            return df
        dates = pd.to_datetime(df["trans_date"], errors="coerce")
        mask = pd.Series(True, index=df.index)
        if start is not None:
            mask &= dates >= pd.Timestamp(start)
        if end is not None:
            mask &= dates <= pd.Timestamp(end)
        return df[mask]

    def current_view(self):
        view = self.filter_by_segment(self._data, self._segment)
        view = self.filter_by_date_range(view, self._start, self._end)
        return view

    # ------------------------------------------------------------ statistics
    def segment_statistics(self, df=None):
        base = self._data if df is None else df
        if base.empty:
            return pd.DataFrame(columns=STAT_COLUMNS)

        stores = base.drop_duplicates(subset=["store_id"])
        store_counts = stores.groupby("segment")["store_id"].size()
        amounts = base.groupby("segment")["amount"].sum()
        stat = pd.DataFrame({"store_count": store_counts, "amount_total": amounts}).fillna(0)

        total_stores = stat["store_count"].sum()
        total_amount = stat["amount_total"].sum()
        stat["store_share"] = stat["store_count"] / total_stores if total_stores else 0.0
        stat["amount_share"] = stat["amount_total"] / total_amount if total_amount else 0.0
        stat = stat.reset_index()
        return stat[STAT_COLUMNS]

    def show_segment_statistics(self, df=None):
        stat = self.segment_statistics(df)
        if stat.empty:
            print("No data to summarize.")
            return
        printable = stat.copy()
        printable["store_share"] = (printable["store_share"] * 100).round(2).astype(str) + "%"
        printable["amount_share"] = (printable["amount_share"] * 100).round(2).astype(str) + "%"
        printable["amount_total"] = printable["amount_total"].round(2)
        printable.columns = ["RFM Segment", "Store Count", "Store Share",
                             "Amount Total", "Amount Share"]
        print(printable.to_string(index=False))

    # ------------------------------------------------------------ tables
    def _format_table(self, df):
        labels = [label for _, label in TABLE_COLUMNS]
        if df.empty:
            return pd.DataFrame(columns=labels)
        view = df.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort")
        out = pd.DataFrame(index=range(len(view)))
        for col, label in TABLE_COLUMNS:
            if col == "trans_date":
                out[label] = pd.to_datetime(view[col]).dt.strftime("%Y-%m-%d").to_numpy()
            elif col == "monetary":
                out[label] = view[col].astype(float).round(2).to_numpy()
            else:
                out[label] = view[col].to_numpy()
        return out

    def show_table(self):
        view = self.current_view()
        print(f"Rows shown: {len(view)} of {len(self._data)}"
              f" | segment filter: {self._segment or 'none'}"
              f" | date filter: {self._describe_dates()}")
        table = self._format_table(view)
        print(table.to_string(index=False))

    def _describe_dates(self):
        if self._start is None and self._end is None:
            return "none"
        start = self._start.strftime("%Y-%m-%d") if self._start is not None else "..."
        end = self._end.strftime("%Y-%m-%d") if self._end is not None else "..."
        return f"{start} to {end}"

    # ------------------------------------------------------------ commands
    def _handle_segment(self, arg):
        if arg == "" or arg.lower() in ("all", "clear"):
            self._segment = None
            return
        names = sorted(self._data["segment"].dropna().astype(str).unique()) \
            if len(self._data) else []
        match = [n for n in names if n.lower() == arg.lower()]
        if not match:
            print(f"Unknown segment '{arg}'. Available segments:")
            for name in names:
                print(f"  - {name}")
            return
        self._segment = match[0]

    def _handle_dates(self, arg):
        if arg.lower() in ("", "clear", "all"):
            self._start = None
            self._end = None
            return
        parts = arg.split()
        if len(parts) != 2:
            print("Usage: dates <YYYY-MM-DD> <YYYY-MM-DD>")
            return
        try:
            start = pd.to_datetime(parts[0], format="%Y-%m-%d")
            end = pd.to_datetime(parts[1], format="%Y-%m-%d")
        except (ValueError, TypeError):
            print("Dates must use the YYYY-MM-DD format.")
            return
        if start > end:
            print("Start date must not be later than end date.")
            return
        self._start = start
        self._end = end

    def run_interactive(self, input_func=input):
        print(HELP_TEXT)
        self.show_table()
        while True:
            try:
                line = input_func("query> ")
            except (EOFError, KeyboardInterrupt):
                print()
                break
            line = (line or "").strip()
            if not line:
                continue
            cmd, _, arg = line.partition(" ")
            cmd = cmd.lower()
            arg = arg.strip()

            if cmd in ("quit", "exit", "q"):
                break
            elif cmd == "help":
                print(HELP_TEXT)
                continue
            elif cmd == "stats":
                self.show_segment_statistics(self.current_view())
                continue
            elif cmd == "segment":
                self._handle_segment(arg)
            elif cmd == "dates":
                self._handle_dates(arg)
            elif cmd == "reset":
                self._segment = None
                self._start = None
                self._end = None
            elif cmd == "show":
                pass
            else:
                print(f"Unknown command '{cmd}'. Type 'help' for the command list.")
                continue
            self.show_table()
