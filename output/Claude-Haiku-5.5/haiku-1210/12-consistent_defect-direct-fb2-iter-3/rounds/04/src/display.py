"""Command-line tabular display and interactive query of processed store data."""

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

COLUMN_LABELS = {
    "biz_id": "Business Group",
    "trans_date": "Trans Date",
    "store_id": "Store ID",
    "brand_name": "Brand",
    "org_path": "Org Path",
    "private_domain_type": "Private Domain",
    "segment": "RFM Segment",
    "monetary": "Avg Monthly Amount",
    "value_tag": "Value Tag",
    "detail_link": "Data Detail Link",
}

HELP_TEXT = """Commands:
  table                      show the current filtered table
  segments                   list available RFM segment types
  segment <name>             filter by RFM segment (e.g. segment High-Value Customer)
  dates <start> <end>        filter by transaction date range (YYYY-MM-DD)
  stats                      show segment statistics
  reset                      clear all filters
  help                       show this help
  quit                       exit"""


class DataDisplay:
    """Holds processed data and renders filtered tables for the command line."""

    def __init__(self):
        self._data = pd.DataFrame()
        self._view = pd.DataFrame()
        self._segment = None
        self._start = None
        self._end = None

    def load_processed_data(self, df):
        if df is None:
            raise ValueError("processed data must not be None")
        data = df.copy()
        if "trans_date" in data.columns:
            data["trans_date"] = pd.to_datetime(data["trans_date"])
        sort_cols = [c for c in ("biz_id", "trans_date") if c in data.columns]
        if sort_cols:
            data = data.sort_values(sort_cols, kind="mergesort")
        self._data = data.reset_index(drop=True)
        self._segment = None
        self._start = None
        self._end = None
        self._apply_filters()

    @property
    def view(self):
        return self._view.copy()

    def get_segments(self):
        if self._data.empty or "segment" not in self._data.columns:
            return []
        return sorted(self._data["segment"].dropna().unique().tolist())

    def set_segment_filter(self, segment):
        self._segment = None if segment is None else str(segment).strip()
        self._apply_filters()
        return self.view

    def set_date_range(self, start=None, end=None):
        start_ts = pd.to_datetime(start) if start else None
        end_ts = pd.to_datetime(end) if end else None
        self._start = start_ts
        self._end = end_ts
        self._apply_filters()
        return self.view

    def reset_filters(self):
        self._segment = None
        self._start = None
        self._end = None
        self._apply_filters()
        return self.view

    def _apply_filters(self):
        if self._data.empty:
            self._view = self._data.copy()
            return
        mask = pd.Series(True, index=self._data.index)
        if self._segment:
            mask &= self._data["segment"].astype(str).str.lower() == self._segment.lower()
        if self._start is not None:
            mask &= self._data["trans_date"] >= self._start
        if self._end is not None:
            mask &= self._data["trans_date"] < self._end + pd.Timedelta(days=1)
        self._view = self._data.loc[mask].reset_index(drop=True)

    def format_table(self, df=None):
        data = self._view if df is None else df
        if data is None or data.empty:
            return "No records match the current filters."
        cols = [c for c in DISPLAY_COLUMNS if c in data.columns]
        out = data[cols].copy()
        if "trans_date" in out.columns:
            out["trans_date"] = pd.to_datetime(out["trans_date"]).dt.strftime("%Y-%m-%d")
        if "monetary" in out.columns:
            out["monetary"] = out["monetary"].map(lambda v: f"{float(v):,.2f}")
        return out.rename(columns=COLUMN_LABELS).to_string(index=False)

    def format_segment_statistics(self, stats_df):
        if stats_df is None or stats_df.empty:
            return "No statistics available."
        out = stats_df.copy()
        out["store_ratio"] = out["store_ratio"].map(lambda v: f"{v * 100:.2f}%")
        out["transaction_amount"] = out["transaction_amount"].map(lambda v: f"{v:,.2f}")
        out["amount_ratio"] = out["amount_ratio"].map(lambda v: f"{v * 100:.2f}%")
        out = out.rename(
            columns={
                "segment": "RFM Segment",
                "store_count": "Store Count",
                "store_ratio": "Store Share",
                "transaction_amount": "Transaction Amount",
                "amount_ratio": "Amount Share",
            }
        )
        return out.to_string(index=False)

    def print_table(self, df=None):
        print(self.format_table(df))

    def run_interactive(self, stats_df=None, input_func=input, output=print):
        """Interactive query loop for filtering and viewing results."""
        output("Interactive query mode. Type 'help' for commands.")
        output(self.format_table())
        while True:
            try:
                raw = input_func("query> ")
            except (EOFError, KeyboardInterrupt):
                output("")
                break
            cmd, _, arg = raw.strip().partition(" ")
            cmd = cmd.lower()
            arg = arg.strip()

            if cmd in ("quit", "exit", "q"):
                break
            elif cmd == "help":
                output(HELP_TEXT)
            elif cmd == "table":
                output(self.format_table())
            elif cmd == "segments":
                segments = self.get_segments()
                output("\n".join(segments) if segments else "No segments available.")
            elif cmd == "segment":
                if not arg:
                    output("Usage: segment <name>")
                    continue
                self.set_segment_filter(arg)
                output(self.format_table())
            elif cmd == "dates":
                parts = arg.split()
                if len(parts) != 2:
                    output("Usage: dates <start YYYY-MM-DD> <end YYYY-MM-DD>")
                    continue
                try:
                    self.set_date_range(parts[0], parts[1])
                except (ValueError, TypeError):
                    output("Invalid date format. Use YYYY-MM-DD.")
                    continue
                output(self.format_table())
            elif cmd == "reset":
                self.reset_filters()
                output(self.format_table())
            elif cmd == "stats":
                output(self.format_segment_statistics(stats_df))
            elif cmd == "":
                continue
            else:
                output(f"Unknown command: {cmd}. Type 'help' for commands.")
