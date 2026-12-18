"""Command-line result display, drill-down links and interactive query."""

import numpy as np
import pandas as pd

# (column key, header title)
TABLE_COLUMNS = [
    ("biz_id", "Biz ID"),
    ("trans_date", "Trans Date"),
    ("store_id", "Store ID"),
    ("brand_name", "Brand"),
    ("org_path", "Org Path"),
    ("private_domain_type", "Private Domain"),
    ("segment", "RFM Segment"),
    ("avg_monthly_amount", "Avg Monthly Amount"),
    ("value_tag", "Value Tag"),
    ("store_link", "Store Link"),
    ("detail_link", "Data Detail Link"),
]

REQUIRED_COLUMNS = [
    "biz_id", "trans_date", "store_id", "org_path",
    "private_domain_type", "segment", "monetary", "value_tag", "detail_link",
]

STATS_HEADERS = [
    "Segment", "Store Count", "Store Count Share",
    "Amount Total", "Amount Contribution",
]

HELP_TEXT = """Commands:
  help                     show this help
  show                     show the current filtered table
  segments                 list segment types with store counts
  segment <name>           filter rows by segment type (e.g. High-Value Customer)
  dates <start> <end>      filter by transaction date range (YYYY-MM-DD, inclusive)
  stats                    show segment store-count and amount-contribution statistics
  clear                    clear all filters
  quit                     exit"""


def _format_value(col, value):
    if value is None:
        return ""
    try:
        if pd.isna(value):
            return ""
    except (TypeError, ValueError):
        pass
    if col == "trans_date" and hasattr(value, "strftime"):
        return value.strftime("%Y-%m-%d")
    if col == "avg_monthly_amount":
        try:
            return f"{float(value):,.2f}"
        except (TypeError, ValueError):
            return str(value)
    return str(value)


def _render_table(headers, rows):
    widths = [len(h) for h in headers]
    for row in rows:
        for i, cell in enumerate(row):
            widths[i] = max(widths[i], len(cell))

    def line(cells):
        return " | ".join(cell.ljust(widths[i]) for i, cell in enumerate(cells))

    separator = "-+-".join("-" * w for w in widths)
    return "\n".join([line(headers), separator] + [line(r) for r in rows])


class DataDisplay:
    """Holds processed rows and renders them as tables with query filters."""

    def __init__(self):
        self.data = pd.DataFrame(columns=[c for c, _ in TABLE_COLUMNS] + ["amount"])
        self.segment_filter = None
        self.start_date = None
        self.end_date = None

    # -- loading -----------------------------------------------------------

    def load_processed_data(self, df):
        """Load the output of DataProcessor.process_all()."""
        if df is None or df.empty:
            self.data = pd.DataFrame(columns=[c for c, _ in TABLE_COLUMNS] + ["amount"])
            return

        missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
        if missing:
            raise ValueError(f"processed data is missing columns: {missing}")

        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["avg_monthly_amount"] = pd.to_numeric(data["monetary"], errors="coerce")

        if "git_repo" in data.columns:
            data["store_link"] = [
                f"repo://{repo}/{sid}?date={dt.strftime('%Y-%m-%d')}"
                for repo, sid, dt in zip(data["git_repo"], data["store_id"], data["trans_date"])
            ]
        else:
            data["store_link"] = ""

        if "amount" not in data.columns:
            data["amount"] = np.nan

        data = data.sort_values(["biz_id", "trans_date"], kind="mergesort").reset_index(drop=True)
        self.data = data

    # -- filtering ---------------------------------------------------------

    def filter_rows(self, segment_type=None, start_date=None, end_date=None):
        """Return rows matching the segment type and/or the inclusive date range."""
        result = self.data
        if result.empty:
            return result.copy()

        if segment_type:
            wanted = str(segment_type).strip().lower()
            result = result[result["segment"].astype(str).str.lower() == wanted]
        if start_date:
            start = pd.to_datetime(start_date)
            result = result[result["trans_date"] >= start]
        if end_date:
            end = pd.to_datetime(end_date)
            result = result[result["trans_date"] <= end]
        return result.copy()

    def set_filters(self, segment_type=None, start_date=None, end_date=None):
        """Set persistent query filters used by current_view()."""
        if start_date:
            pd.to_datetime(start_date)  # validate
        if end_date:
            pd.to_datetime(end_date)  # validate
        self.segment_filter = segment_type or None
        self.start_date = start_date or None
        self.end_date = end_date or None

    def clear_filters(self):
        self.set_filters()

    def current_view(self):
        return self.filter_rows(self.segment_filter, self.start_date, self.end_date)

    # -- rendering ---------------------------------------------------------

    def format_table(self, df=None):
        """Render rows as a text table with the drill-down link columns at the end."""
        source = self.current_view() if df is None else df
        if source.empty:
            return "(no rows)"
        headers = [title for _, title in TABLE_COLUMNS]
        rows = []
        for _, record in source.iterrows():
            row = []
            for col, _ in TABLE_COLUMNS:
                value = record[col] if col in source.columns else ""
                row.append(_format_value(col, value))
            rows.append(row)
        return _render_table(headers, rows)

    def segment_statistics(self, df=None):
        """Store count proportion and amount contribution proportion per segment."""
        source = self.current_view() if df is None else df
        columns = ["segment", "store_count", "store_count_proportion",
                   "amount_total", "amount_contribution_proportion"]
        if source.empty:
            return pd.DataFrame(columns=columns)

        total_stores = source["store_id"].nunique()
        grouped = source.groupby("segment").agg(
            store_count=("store_id", "nunique"),
            amount_total=("amount", "sum"),
        ).reset_index()
        grouped["store_count_proportion"] = grouped["store_count"] / total_stores if total_stores else 0.0
        total_amount = grouped["amount_total"].sum()
        if total_amount:
            grouped["amount_contribution_proportion"] = grouped["amount_total"] / total_amount
        else:
            grouped["amount_contribution_proportion"] = 0.0
        return grouped[columns]

    def format_stats(self, df=None):
        stats = self.segment_statistics(df)
        if stats.empty:
            return "(no rows)"
        rows = []
        for _, r in stats.iterrows():
            rows.append([
                str(r["segment"]),
                str(int(r["store_count"])),
                f"{r['store_count_proportion'] * 100:.2f}%",
                f"{r['amount_total']:,.2f}",
                f"{r['amount_contribution_proportion'] * 100:.2f}%",
            ])
        return _render_table(STATS_HEADERS, rows)

    def list_segments(self):
        if self.data.empty:
            return "(no segments)"
        counts = self.data.groupby("segment")["store_id"].nunique().sort_values(ascending=False)
        rows = [[name, str(int(n))] for name, n in counts.items()]
        return _render_table(["Segment", "Store Count"], rows)

    # -- interaction -------------------------------------------------------

    def _print_view(self, output):
        view = self.current_view()
        description = []
        if self.segment_filter:
            description.append(f"segment={self.segment_filter}")
        if self.start_date:
            description.append(f"start={self.start_date}")
        if self.end_date:
            description.append(f"end={self.end_date}")
        label = ", ".join(description) if description else "no filters"
        output(f"[{label}] {len(view)} row(s)")
        output(self.format_table(view))

    def run_interactive(self, input_func=input, output=print):
        """Read commands from input_func and print filtered results after each query."""
        output("Interactive query mode. Type 'help' for commands.")
        self._print_view(output)
        while True:
            try:
                line = input_func("query> ").strip()
            except (EOFError, KeyboardInterrupt):
                output("\nExiting.")
                break
            if not line:
                continue

            cmd, _, arg = line.partition(" ")
            cmd = cmd.lower()
            arg = arg.strip()

            if cmd in ("quit", "exit", "q"):
                break
            elif cmd == "help":
                output(HELP_TEXT)
            elif cmd == "segments":
                output(self.list_segments())
            elif cmd == "segment":
                if not arg:
                    output("usage: segment <name>")
                    continue
                known = set(self.data["segment"].astype(str).str.lower()) if not self.data.empty else set()
                if known and arg.lower() not in known:
                    output(f"warning: segment '{arg}' not found in data")
                self.segment_filter = arg
                self._print_view(output)
            elif cmd == "dates":
                parts = arg.split()
                if len(parts) != 2:
                    output("usage: dates <start YYYY-MM-DD> <end YYYY-MM-DD>")
                    continue
                try:
                    pd.to_datetime(parts[0])
                    pd.to_datetime(parts[1])
                except (ValueError, TypeError):
                    output("error: dates must be in YYYY-MM-DD format")
                    continue
                self.start_date, self.end_date = parts[0], parts[1]
                self._print_view(output)
            elif cmd == "clear":
                self.clear_filters()
                self._print_view(output)
            elif cmd == "show":
                self._print_view(output)
            elif cmd == "stats":
                output(self.format_stats())
            else:
                output(f"unknown command: {cmd} (type 'help')")
