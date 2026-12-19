"""Command-line table display, drill-down links and interactive querying."""

import pandas as pd

SEGMENT_TYPES = [
    "High-Value Customer",
    "Important Retention Customer",
    "Important Development Customer",
    "Important Recovery Customer",
    "General Value Customer",
    "General Retained Customer",
    "General Development Customer",
    "General New Customer",
]

# (source column, table header) in display order; detail link is always last
COLUMN_LABELS = [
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
  help                         show this help
  show                         show the table with current filters
  segment <segment name>       filter by RFM segment type (e.g. segment High-Value Customer)
  segment all                  clear the segment filter
  segments                     show segment statistics (store and amount proportions)
  dates <YYYY-MM-DD> <YYYY-MM-DD>  filter by transaction date range (inclusive)
  dates all                    clear the date filter
  reset                        clear all filters
  quit                         exit"""


class DataDisplay:
    """Presents processed store data in tabular form and supports interactive queries."""

    def __init__(self):
        self.data = pd.DataFrame()
        self.segment_filter = None
        self.start_date = None
        self.end_date = None

    def load_processed_data(self, df):
        """Load the output of DataProcessor.process_all()."""
        data = df.copy() if df is not None else pd.DataFrame()
        if "trans_date" in data.columns:
            data["trans_date"] = pd.to_datetime(data["trans_date"])
        self.data = data.reset_index(drop=True)
        self.reset_filters()

    def reset_filters(self):
        self.segment_filter = None
        self.start_date = None
        self.end_date = None

    def current_view(self):
        """Return rows matching the current segment and date filters."""
        if self.data.empty:
            return self.data
        view = self.data
        if self.segment_filter is not None and "segment" in view.columns:
            view = view[view["segment"] == self.segment_filter]
        if self.start_date is not None:
            view = view[view["trans_date"] >= self.start_date]
        if self.end_date is not None:
            view = view[view["trans_date"] < self.end_date + pd.Timedelta(days=1)]
        return view

    def filter_by_segment(self, segment):
        """Set the segment filter (None or 'all' clears it) and return the filtered view."""
        if segment is None or str(segment).strip().lower() in ("", "all"):
            self.segment_filter = None
            return self.current_view()
        matched = None
        for seg in SEGMENT_TYPES:
            if seg.lower() == str(segment).strip().lower():
                matched = seg
                break
        if matched is None:
            raise ValueError(f"Unknown segment type: {segment}")
        self.segment_filter = matched
        return self.current_view()

    def filter_by_date_range(self, start, end):
        """Set the inclusive transaction date range (None clears it) and return the filtered view."""
        if start is None or end is None:
            self.start_date = None
            self.end_date = None
            return self.current_view()
        start_ts = pd.to_datetime(start)
        end_ts = pd.to_datetime(end)
        if start_ts > end_ts:
            raise ValueError("Start date must not be later than end date")
        self.start_date = start_ts.normalize()
        self.end_date = end_ts.normalize()
        return self.current_view()

    def build_table(self, df):
        """Organize rows by business group and transaction date with display headers."""
        headers = [label for _, label in COLUMN_LABELS]
        if df is None or df.empty:
            return pd.DataFrame(columns=headers)
        table = df.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort").copy()
        table["trans_date"] = table["trans_date"].dt.strftime("%Y-%m-%d")
        if "monetary" in table.columns:
            table["monetary"] = table["monetary"].astype(float).round(2)
        table = table[[col for col, _ in COLUMN_LABELS]]
        table.columns = headers
        return table.reset_index(drop=True)

    def render_table(self, df=None):
        """Return the formatted table text for the given rows (or the current view)."""
        if df is None:
            df = self.current_view()
        table = self.build_table(df)
        if table.empty:
            return "No records match the current filters."
        return table.to_string(index=False)

    def segment_statistics(self):
        """Store count proportion and amount contribution proportion per segment type."""
        columns = [
            "segment",
            "store_count",
            "store_count_proportion",
            "amount",
            "amount_contribution_proportion",
        ]
        if self.data.empty:
            return pd.DataFrame(columns=columns)

        stores = self.data.drop_duplicates(subset=["store_id"])
        total_stores = len(stores)
        total_amount = float(self.data["amount"].sum())

        store_counts = stores.groupby("segment")["store_id"].count()
        amounts = self.data.groupby("segment")["amount"].sum()
        stats = pd.DataFrame({"store_count": store_counts, "amount": amounts})
        stats = stats.fillna(0).reset_index()

        stats["store_count_proportion"] = stats["store_count"] / total_stores if total_stores else 0.0
        stats["amount_contribution_proportion"] = (
            stats["amount"] / total_amount if total_amount else 0.0
        )
        stats["store_count"] = stats["store_count"].astype(int)
        return stats[columns]

    def render_segment_statistics(self):
        stats = self.segment_statistics()
        if stats.empty:
            return "No segment statistics available."
        display = stats.copy()
        display["store_count_proportion"] = (display["store_count_proportion"] * 100).round(2)
        display["amount_contribution_proportion"] = (
            display["amount_contribution_proportion"] * 100
        ).round(2)
        display["amount"] = display["amount"].round(2)
        display = display.rename(
            columns={
                "segment": "RFM Segment",
                "store_count": "Stores",
                "store_count_proportion": "Store Share (%)",
                "amount": "Total Amount",
                "amount_contribution_proportion": "Amount Share (%)",
            }
        )
        return display.to_string(index=False)

    def _status_line(self, view):
        parts = [f"Showing {len(view)} of {len(self.data)} transaction rows"]
        parts.append(f"segment={self.segment_filter or 'all'}")
        if self.start_date is not None and self.end_date is not None:
            parts.append(
                f"dates={self.start_date:%Y-%m-%d}..{self.end_date:%Y-%m-%d}"
            )
        else:
            parts.append("dates=all")
        return " | ".join(parts)

    def run_interactive(self, input_func=input, output_func=print):
        """Interactive query loop; the table is refreshed after every command."""
        output_func(HELP_TEXT)
        view = self.current_view()
        output_func(self._status_line(view))
        output_func(self.render_table(view))

        while True:
            try:
                raw = input_func("query> ")
            except (EOFError, KeyboardInterrupt):
                output_func("")
                break

            raw = (raw or "").strip()
            if not raw:
                continue
            parts = raw.split(maxsplit=1)
            cmd = parts[0].lower()
            arg = parts[1].strip() if len(parts) > 1 else ""

            if cmd in ("quit", "exit", "q"):
                break
            if cmd == "help":
                output_func(HELP_TEXT)
                continue
            if cmd == "segments":
                output_func(self.render_segment_statistics())
                continue

            try:
                if cmd == "segment":
                    if not arg:
                        output_func("Usage: segment <segment name> | segment all")
                        continue
                    self.filter_by_segment(arg)
                elif cmd == "dates":
                    tokens = arg.split()
                    if len(tokens) == 1 and tokens[0].lower() == "all":
                        self.filter_by_date_range(None, None)
                    elif len(tokens) == 2:
                        self.filter_by_date_range(tokens[0], tokens[1])
                    else:
                        output_func("Usage: dates <YYYY-MM-DD> <YYYY-MM-DD> | dates all")
                        continue
                elif cmd == "reset":
                    self.reset_filters()
                elif cmd == "show":
                    pass
                else:
                    output_func(f"Unknown command: {cmd}. Type 'help' for the command list.")
                    continue
            except (ValueError, TypeError) as exc:
                output_func(f"Invalid input: {exc}")
                continue

            view = self.current_view()
            output_func(self._status_line(view))
            output_func(self.render_table(view))
