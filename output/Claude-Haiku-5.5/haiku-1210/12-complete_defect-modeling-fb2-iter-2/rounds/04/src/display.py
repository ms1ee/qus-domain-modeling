"""Command-line tabular display and interactive query for processed store data."""

import pandas as pd

COLUMN_SPEC = [
    ("biz_id", "Business Group"),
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

HELP_TEXT = """Commands:
  segment <name>            filter by RFM segment (e.g. segment High-Value Customer)
  segment all               clear segment filter
  dates <start> <end>       filter by trans_date range, YYYY-MM-DD (inclusive)
  dates clear               clear date filter
  stats                     show segment statistics (store and amount proportions)
  show                      redisplay the current filtered table
  help                      show this help
  quit                      exit"""


class DataDisplay:
    """Displays processed data as a table and supports interactive filtering."""

    def __init__(self):
        self._df = None
        self._segment_filter = None
        self._date_range = None

    # ------------------------------------------------------------------ #
    # Loading and display
    # ------------------------------------------------------------------ #
    def load_processed_data(self, df):
        """Load processed data and print the full table."""
        if df is None:
            raise ValueError("Processed data is None")
        data = df.copy().reset_index(drop=True)
        if "trans_date" in data.columns:
            data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        self._df = data
        self._segment_filter = None
        self._date_range = None
        print(f"Loaded {len(self._df)} transaction records.")
        print(self.format_table(self.current_view()))

    def current_view(self):
        """Return the data after applying the active filters, sorted for display."""
        if self._df is None:
            return pd.DataFrame()
        view = self.filter_by_segment(self._df, self._segment_filter)
        view = self.filter_by_date_range(view, *(self._date_range or (None, None)))
        sort_cols = [c for c in ["biz_id", "trans_date"] if c in view.columns]
        if sort_cols:
            view = view.sort_values(sort_cols, kind="mergesort")
        return view

    def format_table(self, df):
        """Format a DataFrame as a text table with the display columns."""
        if df is None or df.empty:
            return "(no matching records)"

        columns = [c for c, _ in COLUMN_SPEC if c in df.columns]
        headers = [h for c, h in COLUMN_SPEC if c in df.columns]

        rows = []
        for _, rec in df.iterrows():
            rows.append([self._format_cell(col, rec[col]) for col in columns])
        return self._render(headers, rows)

    @staticmethod
    def _format_cell(col, value):
        if value is None or (not isinstance(value, (list, tuple)) and pd.isna(value)):
            return ""
        if col == "trans_date":
            return pd.Timestamp(value).strftime("%Y-%m-%d")
        if col == "monetary":
            try:
                return f"{float(value):,.2f}"
            except (TypeError, ValueError):
                return str(value)
        return str(value)

    @staticmethod
    def _render(headers, rows):
        widths = [len(h) for h in headers]
        for row in rows:
            for i, cell in enumerate(row):
                widths[i] = max(widths[i], len(cell))
        header_line = " | ".join(h.ljust(widths[i]) for i, h in enumerate(headers))
        separator = "-+-".join("-" * w for w in widths)
        body = [" | ".join(cell.ljust(widths[i]) for i, cell in enumerate(row)) for row in rows]
        return "\n".join([header_line, separator] + body)

    # ------------------------------------------------------------------ #
    # Filtering and statistics
    # ------------------------------------------------------------------ #
    @staticmethod
    def filter_by_segment(df, segment):
        """Keep rows whose segment equals the given name (None keeps all)."""
        if df is None or segment is None or "segment" not in df.columns:
            return df
        return df[df["segment"] == segment]

    @staticmethod
    def filter_by_date_range(df, start=None, end=None):
        """Keep rows with trans_date within [start, end] (inclusive)."""
        if df is None or df.empty or "trans_date" not in df.columns:
            return df
        mask = pd.Series(True, index=df.index)
        if start is not None:
            mask &= df["trans_date"] >= pd.Timestamp(start)
        if end is not None:
            mask &= df["trans_date"] <= pd.Timestamp(end)
        return df[mask]

    @staticmethod
    def segment_statistics(df):
        """Store-count and amount-contribution proportions per segment."""
        columns = ["segment", "store_count", "store_ratio", "amount_sum", "amount_ratio"]
        if df is None or df.empty or "segment" not in df.columns:
            return pd.DataFrame(columns=columns)

        stores = df.drop_duplicates(subset=["store_id"])[["store_id", "segment"]]
        total_stores = stores["store_id"].nunique()
        total_amount = float(pd.to_numeric(df["amount"], errors="coerce").sum())

        store_count = stores.groupby("segment")["store_id"].nunique()
        amount_sum = (
            df.assign(amount=pd.to_numeric(df["amount"], errors="coerce"))
            .groupby("segment")["amount"]
            .sum()
        )
        out = pd.DataFrame({"store_count": store_count, "amount_sum": amount_sum}).fillna(0)
        out = out.reset_index()
        out["store_ratio"] = out["store_count"] / total_stores if total_stores else 0.0
        out["amount_ratio"] = out["amount_sum"] / total_amount if total_amount else 0.0
        return out[columns].sort_values("store_count", ascending=False).reset_index(drop=True)

    def _format_stats(self, stats):
        if stats.empty:
            return "(no segment statistics)"
        rows = []
        for _, r in stats.iterrows():
            rows.append(
                [
                    str(r["segment"]),
                    str(int(r["store_count"])),
                    f"{r['store_ratio'] * 100:.2f}%",
                    f"{r['amount_sum']:,.2f}",
                    f"{r['amount_ratio'] * 100:.2f}%",
                ]
            )
        headers = ["RFM Segment", "Stores", "Store Share", "Amount", "Amount Share"]
        return self._render(headers, rows)

    # ------------------------------------------------------------------ #
    # Interactive query
    # ------------------------------------------------------------------ #
    def run_interactive(self, input_func=input, output_func=print):
        """Run the interactive query loop. Each command re-renders the table."""
        if self._df is None:
            raise ValueError("No data loaded. Call load_processed_data() first.")

        output_func(HELP_TEXT)
        valid_segments = sorted(
            str(s) for s in self._df["segment"].dropna().unique()
        ) if "segment" in self._df.columns else []

        while True:
            try:
                line = input_func("query> ")
            except (EOFError, KeyboardInterrupt):
                output_func("")
                break

            line = (line or "").strip()
            if not line:
                continue

            parts = line.split(maxsplit=1)
            cmd = parts[0].lower()
            arg = parts[1].strip() if len(parts) > 1 else ""

            if cmd in ("quit", "exit", "q"):
                break
            elif cmd == "help":
                output_func(HELP_TEXT)
                continue
            elif cmd == "segment":
                if arg.lower() in ("", "all", "clear"):
                    self._segment_filter = None
                else:
                    match = next(
                        (s for s in valid_segments if s.lower() == arg.lower()), None
                    )
                    if match is None:
                        output_func(f"Unknown segment '{arg}'. Available: {', '.join(valid_segments)}")
                        continue
                    self._segment_filter = match
            elif cmd == "dates":
                tokens = arg.split()
                if not tokens or tokens[0].lower() == "clear":
                    self._date_range = None
                elif len(tokens) == 2:
                    try:
                        start = pd.to_datetime(tokens[0], format="%Y-%m-%d")
                        end = pd.to_datetime(tokens[1], format="%Y-%m-%d")
                    except (ValueError, TypeError):
                        output_func("Invalid date format. Use YYYY-MM-DD.")
                        continue
                    if start > end:
                        output_func("Start date must not be later than end date.")
                        continue
                    self._date_range = (start, end)
                else:
                    output_func("Usage: dates <start YYYY-MM-DD> <end YYYY-MM-DD> | dates clear")
                    continue
            elif cmd == "stats":
                output_func(self._format_stats(self.segment_statistics(self._df)))
                continue
            elif cmd == "show":
                pass
            else:
                output_func(f"Unknown command '{cmd}'. Type 'help' for commands.")
                continue

            view = self.current_view()
            seg_text = self._segment_filter or "all"
            date_text = (
                f"{self._date_range[0]:%Y-%m-%d} to {self._date_range[1]:%Y-%m-%d}"
                if self._date_range else "all"
            )
            output_func(
                f"Filters -> segment: {seg_text}; dates: {date_text}; records: {len(view)}"
            )
            output_func(self.format_table(view))
