"""Command-line tabular display and interactive query of processed store data."""

import pandas as pd


REPORT_COLUMNS = [
    "biz_id",
    "trans_date",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "segment",
    "avg_monthly_amount",
    "value_tag",
    "detail_link",
]

HELP_TEXT = """Commands:
  segment <name>            filter by RFM segment type (e.g. segment High-Value Customer)
  dates <start> <end>       filter by transaction date range (YYYY-MM-DD YYYY-MM-DD)
  clear                     remove all filters
  stats                     show segment statistics
  show                      show the current filtered table
  help                      show this help
  quit                      exit"""


class DataDisplay:
    """Displays processed data in tabular form and supports interactive filtering."""

    def __init__(self):
        self.processed_df = None

    def load_processed_data(self, df):
        self.processed_df = df.copy() if df is not None else pd.DataFrame()

    def _ensure_loaded(self):
        if self.processed_df is None:
            self.processed_df = pd.DataFrame()

    def build_report(self, df=None):
        """Build the report table sorted by business group and transaction date."""
        self._ensure_loaded()
        source = self.processed_df if df is None else df
        if source.empty:
            return pd.DataFrame(columns=REPORT_COLUMNS)
        report = source.copy()
        report["avg_monthly_amount"] = report["monetary"]
        report["trans_date"] = pd.to_datetime(report["trans_date"]).dt.strftime("%Y-%m-%d")
        report = report.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort")
        return report[REPORT_COLUMNS].reset_index(drop=True)

    def filter_data(self, segment_type=None, start_date=None, end_date=None):
        """Return processed rows matching the segment type and/or date range."""
        self._ensure_loaded()
        df = self.processed_df
        if df.empty:
            return df.copy()
        mask = pd.Series(True, index=df.index)
        if segment_type:
            mask &= df["segment"].astype(str).str.strip().str.lower() == str(segment_type).strip().lower()
        dates = pd.to_datetime(df["trans_date"])
        if start_date:
            mask &= dates >= pd.to_datetime(start_date)
        if end_date:
            mask &= dates <= pd.to_datetime(end_date)
        return df[mask].copy()

    def render_table(self, df=None):
        report = self.build_report(df)
        if report.empty:
            return "No records match the current filters."
        return report.to_string(index=False)

    def render_segment_statistics(self):
        from data_processor import DataProcessor

        stats = DataProcessor.segment_statistics(self.processed_df)
        if stats.empty:
            return "No segment statistics available."
        stats = stats.copy()
        stats["store_count_proportion"] = stats["store_count_proportion"].map(lambda v: f"{v:.2%}")
        stats["amount_contribution_proportion"] = stats["amount_contribution_proportion"].map(
            lambda v: f"{v:.2%}"
        )
        return stats.to_string(index=False)

    def run_interactive(self, input_func=input, output_func=print):
        """Interactive loop: filters update the displayed table in real time."""
        self._ensure_loaded()
        segment_filter = None
        start_date = None
        end_date = None

        output_func(HELP_TEXT)
        output_func(self._render_filtered(segment_filter, start_date, end_date))

        while True:
            try:
                line = input_func("query> ")
            except (EOFError, KeyboardInterrupt):
                output_func("")
                break

            line = (line or "").strip()
            if not line:
                continue
            cmd, _, rest = line.partition(" ")
            cmd = cmd.lower()
            rest = rest.strip()

            if cmd in ("quit", "exit"):
                break
            elif cmd == "help":
                output_func(HELP_TEXT)
                continue
            elif cmd == "stats":
                output_func(self.render_segment_statistics())
                continue
            elif cmd == "clear":
                segment_filter, start_date, end_date = None, None, None
            elif cmd == "segment":
                if not rest:
                    output_func("Usage: segment <name>")
                    continue
                segment_filter = rest
            elif cmd == "dates":
                parts = rest.split()
                if len(parts) != 2:
                    output_func("Usage: dates <start YYYY-MM-DD> <end YYYY-MM-DD>")
                    continue
                try:
                    start_date = pd.to_datetime(parts[0]).strftime("%Y-%m-%d")
                    end_date = pd.to_datetime(parts[1]).strftime("%Y-%m-%d")
                except (ValueError, TypeError):
                    output_func("Invalid date format. Use YYYY-MM-DD.")
                    continue
            elif cmd == "show":
                pass
            else:
                output_func(f"Unknown command: {cmd}. Type 'help' for options.")
                continue

            output_func(self._render_filtered(segment_filter, start_date, end_date))

    def _render_filtered(self, segment_filter, start_date, end_date):
        filtered = self.filter_data(segment_filter, start_date, end_date)
        header = (
            f"Filters -> segment: {segment_filter or 'ALL'}, "
            f"start: {start_date or 'ANY'}, end: {end_date or 'ANY'}, "
            f"rows: {len(filtered)}"
        )
        return header + "\n" + self.render_table(filtered)
