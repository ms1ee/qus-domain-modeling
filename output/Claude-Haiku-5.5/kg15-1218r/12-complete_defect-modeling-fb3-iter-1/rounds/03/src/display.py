"""Command-line tabular display and interactive query of processed store data."""

import pandas as pd

REQUIRED_COLUMNS = [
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
    "amount",
]

TABLE_COLUMNS = [
    ("biz_id", "Business Group"),
    ("trans_date", "Transaction Date"),
    ("store_id", "Store ID"),
    ("brand_name", "Brand"),
    ("org_path", "Org Structure"),
    ("private_domain_type", "Private Domain Type"),
    ("segment", "RFM Segment"),
    ("monetary", "Avg Monthly Amount"),
    ("value_tag", "Value Tag"),
    ("detail_link", "Data Detail Link"),
]

HELP_TEXT = """Commands:
  help                     show this help
  segments                 list available RFM segment types
  segment <name>           filter by segment type (e.g. segment High-Value Customer)
  segment                  clear segment filter
  dates <start> <end>      filter by transaction date range (YYYY-MM-DD)
  clear                    clear all filters
  show                     show the current table
  stats                    show segment statistics (store and amount proportions)
  quit                     exit"""


class DataDisplay:
    """Displays processed data as tables and supports interactive filtering."""

    def __init__(self):
        self._df = None
        self._segment_filter = None
        self._start = None
        self._end = None

    # ------------------------------------------------------------ loading
    def load_processed_data(self, df):
        """Load the DataFrame produced by DataProcessor.process_all()."""
        missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
        if missing:
            raise ValueError(f"processed data is missing columns: {missing}")
        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data["monetary"] = pd.to_numeric(data["monetary"], errors="coerce")
        self._df = data.sort_values(["biz_id", "trans_date"], kind="mergesort").reset_index(
            drop=True
        )
        self._segment_filter = None
        self._start = None
        self._end = None

    def _resolve(self, df=None):
        if df is not None:
            return df
        if self._df is None:
            raise RuntimeError("No processed data loaded. Call load_processed_data() first.")
        return self._df

    # ------------------------------------------------------------ filters
    def filter_by_segment(self, segment, df=None):
        data = self._resolve(df)
        if segment is None:
            return data.copy()
        return data[data["segment"].str.lower() == str(segment).strip().lower()].copy()

    def filter_by_date_range(self, start, end, df=None):
        data = self._resolve(df)
        start_ts = pd.Timestamp(start) if start is not None else None
        end_ts = pd.Timestamp(end) if end is not None else None
        mask = pd.Series(True, index=data.index)
        if start_ts is not None:
            mask &= data["trans_date"] >= start_ts
        if end_ts is not None:
            mask &= data["trans_date"] <= end_ts
        return data[mask].copy()

    def _current_view(self):
        view = self._resolve()
        view = self.filter_by_segment(self._segment_filter, view)
        view = self.filter_by_date_range(self._start, self._end, view)
        return view

    # ------------------------------------------------------------ tables
    def build_table(self, df=None):
        """Table with rows ordered by business group and transaction date;
        'Data Detail Link' is the last column."""
        data = self._resolve(df)
        headers = [header for _, header in TABLE_COLUMNS]
        if data.empty:
            return pd.DataFrame(columns=headers)
        table = data.sort_values(["biz_id", "trans_date"], kind="mergesort")[
            [col for col, _ in TABLE_COLUMNS]
        ].copy()
        table["trans_date"] = table["trans_date"].dt.strftime("%Y-%m-%d")
        table["monetary"] = table["monetary"].map(
            lambda v: "" if pd.isna(v) else f"{float(v):,.2f}"
        )
        table.columns = headers
        return table.reset_index(drop=True)

    def print_table(self, df=None, output_func=print):
        table = self.build_table(df)
        output_func(f"Rows: {len(table)}")
        if table.empty:
            output_func("No records match the current filters.")
            return
        output_func(table.to_string(index=False))

    # -------------------------------------------------------- statistics
    def segment_statistics(self, df=None):
        """Store count proportion and transaction amount contribution per segment."""
        data = self._resolve(df)
        columns = [
            "segment",
            "store_count",
            "amount_total",
            "store_count_proportion",
            "amount_contribution_proportion",
        ]
        if data.empty:
            return pd.DataFrame(columns=columns)
        total_stores = data["store_id"].nunique()
        total_amount = float(data["amount"].sum())
        grouped = (
            data.groupby("segment")
            .agg(store_count=("store_id", "nunique"), amount_total=("amount", "sum"))
            .reset_index()
        )
        grouped["store_count_proportion"] = (
            grouped["store_count"] / total_stores if total_stores else 0.0
        )
        grouped["amount_contribution_proportion"] = (
            grouped["amount_total"] / total_amount if total_amount else 0.0
        )
        return grouped[columns].sort_values("store_count", ascending=False).reset_index(drop=True)

    def print_segment_statistics(self, df=None, output_func=print):
        stats = self.segment_statistics(df)
        if stats.empty:
            output_func("No segment statistics available.")
            return
        printable = stats.copy()
        printable["store_count_proportion"] = printable["store_count_proportion"].map(
            lambda v: f"{v:.2%}"
        )
        printable["amount_contribution_proportion"] = printable[
            "amount_contribution_proportion"
        ].map(lambda v: f"{v:.2%}")
        printable["amount_total"] = printable["amount_total"].map(lambda v: f"{v:,.2f}")
        output_func("Segment statistics:")
        output_func(printable.to_string(index=False))

    # ---------------------------------------------------------- interactive
    def run_interactive(self, input_func=input, output_func=print):
        """Interactive query loop. Filtered results are re-rendered after each change."""
        self._resolve()
        self._segment_filter = None
        self._start = None
        self._end = None
        output_func("Interactive query mode. Type 'help' for commands.")
        self.print_table(output_func=output_func)

        segments = sorted(self._resolve()["segment"].dropna().unique().tolist())

        while True:
            try:
                line = input_func("query> ")
            except (EOFError, KeyboardInterrupt):
                output_func("")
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
                output_func(HELP_TEXT)
            elif cmd == "segments":
                for name in segments:
                    output_func(f"  - {name}")
            elif cmd == "segment":
                if not arg:
                    self._segment_filter = None
                    self.print_table(self._current_view(), output_func=output_func)
                else:
                    match = [s for s in segments if s.lower() == arg.lower()]
                    if not match:
                        output_func(f"Unknown segment '{arg}'. Use 'segments' to list them.")
                    else:
                        self._segment_filter = match[0]
                        self.print_table(self._current_view(), output_func=output_func)
            elif cmd == "dates":
                parts = arg.split()
                if len(parts) != 2:
                    output_func("Usage: dates <start YYYY-MM-DD> <end YYYY-MM-DD>")
                    continue
                try:
                    start = pd.Timestamp(parts[0])
                    end = pd.Timestamp(parts[1])
                except (ValueError, TypeError):
                    output_func("Invalid date format. Use YYYY-MM-DD.")
                    continue
                if start > end:
                    output_func("Start date must not be later than end date.")
                    continue
                self._start = start
                self._end = end
                self.print_table(self._current_view(), output_func=output_func)
            elif cmd == "clear":
                self._segment_filter = None
                self._start = None
                self._end = None
                self.print_table(output_func=output_func)
            elif cmd == "show":
                self.print_table(self._current_view(), output_func=output_func)
            elif cmd == "stats":
                self.print_segment_statistics(output_func=output_func)
            else:
                output_func(f"Unknown command '{cmd}'. Type 'help' for commands.")
