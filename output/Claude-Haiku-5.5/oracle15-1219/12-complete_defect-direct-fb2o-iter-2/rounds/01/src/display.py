"""Command-line display and interactive query of processed store data."""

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

HELP_TEXT = """Commands:
  show                          Show the current filtered table
  segments                      Show segment statistics
  segment <name>                Filter by segment type (e.g. High-Value Customer)
  dates <YYYY-MM-DD> <YYYY-MM-DD>  Filter by transaction date range (inclusive)
  reset                         Clear all filters
  help                          Show this help
  quit                          Exit"""


class DataDisplay:
    """Holds processed data, applies filters and renders tables."""

    def __init__(self):
        self.data = None
        self.filtered = None
        self.segment_filter = None
        self.start_date = None
        self.end_date = None

    def load_processed_data(self, df):
        self.data = df.copy()
        if "trans_date" in self.data.columns:
            self.data["trans_date"] = pd.to_datetime(self.data["trans_date"])
        self.reset_filters()

    def _check_loaded(self):
        if self.data is None:
            raise ValueError("No processed data loaded. Call load_processed_data() first.")

    def _apply_filters(self):
        self._check_loaded()
        df = self.data
        if self.segment_filter:
            seg = self.segment_filter.strip().lower()
            df = df[df["segment"].astype(str).str.strip().str.lower() == seg]
        if self.start_date is not None:
            df = df[df["trans_date"] >= self.start_date]
        if self.end_date is not None:
            df = df[df["trans_date"] < self.end_date + pd.Timedelta(days=1)]
        self.filtered = df.reset_index(drop=True)
        return self.filtered

    def reset_filters(self):
        self.segment_filter = None
        self.start_date = None
        self.end_date = None
        self._apply_filters()

    def filter_by_segment(self, segment):
        """Filter by segment name (None or empty clears the segment filter)."""
        self.segment_filter = segment if segment else None
        self._apply_filters()
        return self.build_table()

    def filter_by_date_range(self, start, end):
        """Filter by inclusive transaction date range; None clears a bound."""
        self.start_date = pd.to_datetime(start) if start else None
        self.end_date = pd.to_datetime(end) if end else None
        if self.start_date is not None and self.end_date is not None and self.start_date > self.end_date:
            raise ValueError("Start date must not be later than end date.")
        self._apply_filters()
        return self.build_table()

    def build_table(self, df=None):
        """Build the display table: rows ordered by biz_id and trans_date."""
        self._check_loaded()
        source = self.filtered if df is None else df
        if source is None or source.empty:
            return pd.DataFrame(columns=DISPLAY_COLUMNS[:-1] + ["avg_monthly_amount", "detail_link"])

        cols = [c for c in DISPLAY_COLUMNS if c in source.columns]
        table = source[cols].copy()
        table = table.sort_values(
            [c for c in ["biz_id", "trans_date"] if c in table.columns], kind="mergesort"
        ).reset_index(drop=True)
        if "trans_date" in table.columns:
            table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d")
        table = table.rename(columns={"monetary": "avg_monthly_amount"})
        return table

    def render(self, df=None):
        """Return the table as formatted text."""
        table = self.build_table(df)
        if table.empty:
            return "No records match the current filters."
        with pd.option_context(
            "display.max_rows", None,
            "display.max_columns", None,
            "display.width", 300,
            "display.max_colwidth", None,
        ):
            return table.to_string(index=False)

    def segment_summary(self):
        """Store count proportion and transaction amount contribution per segment."""
        self._check_loaded()
        d = self.data
        columns = ["segment", "store_count", "store_ratio", "amount", "amount_ratio"]
        if d.empty:
            return pd.DataFrame(columns=columns)
        total_stores = d["store_id"].nunique()
        total_amount = d["amount"].sum()
        rows = []
        for seg, g in d.groupby("segment"):
            store_count = g["store_id"].nunique()
            amount = g["amount"].sum()
            rows.append(
                {
                    "segment": seg,
                    "store_count": int(store_count),
                    "store_ratio": round(store_count / total_stores, 4) if total_stores else 0.0,
                    "amount": round(float(amount), 2),
                    "amount_ratio": round(amount / total_amount, 4) if total_amount else 0.0,
                }
            )
        return pd.DataFrame(rows, columns=columns).sort_values("store_count", ascending=False).reset_index(drop=True)

    def render_segment_summary(self):
        summary = self.segment_summary()
        if summary.empty:
            return "No segment data available."
        view = summary.copy()
        view["store_ratio"] = (view["store_ratio"] * 100).map(lambda v: f"{v:.2f}%")
        view["amount_ratio"] = (view["amount_ratio"] * 100).map(lambda v: f"{v:.2f}%")
        with pd.option_context("display.width", 300, "display.max_columns", None):
            return view.to_string(index=False)

    def run_interactive(self, input_func=input, output_func=print):
        """Interactive query loop with real-time filtered table updates."""
        self._check_loaded()
        output_func(HELP_TEXT)
        output_func(self.render(self.reset_filters_and_build()))
        while True:
            try:
                raw = input_func("\nquery> ")
            except (EOFError, KeyboardInterrupt):
                output_func("")
                break
            command = raw.strip()
            if not command:
                continue
            parts = command.split()
            keyword = parts[0].lower()
            try:
                if keyword in ("quit", "exit", "q"):
                    break
                elif keyword == "help":
                    output_func(HELP_TEXT)
                elif keyword == "show":
                    output_func(self.render())
                elif keyword == "segments":
                    output_func(self.render_segment_summary())
                elif keyword == "segment":
                    name = command[len(parts[0]):].strip()
                    if not name:
                        self.filter_by_segment(None)
                        output_func("Segment filter cleared.")
                    else:
                        known = {s.lower() for s in self.data["segment"].astype(str).unique()}
                        if name.lower() not in known:
                            output_func(f"Unknown segment '{name}'. Available: {sorted(set(self.data['segment'].astype(str)))}")
                            continue
                        self.filter_by_segment(name)
                    output_func(self.render())
                elif keyword == "dates":
                    if len(parts) != 3:
                        output_func("Usage: dates <YYYY-MM-DD> <YYYY-MM-DD>")
                        continue
                    self.filter_by_date_range(parts[1], parts[2])
                    output_func(self.render())
                elif keyword == "reset":
                    self.reset_filters()
                    output_func(self.render(self.filtered))
                else:
                    output_func(f"Unknown command: {command}. Type 'help' for options.")
            except ValueError as exc:
                output_func(f"Error: {exc}")
        return None

    def reset_filters_and_build(self):
        self.reset_filters()
        return self.filtered
