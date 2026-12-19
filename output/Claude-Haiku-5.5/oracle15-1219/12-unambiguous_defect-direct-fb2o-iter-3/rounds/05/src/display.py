"""Command-line display and interactive querying of processed store analytics."""

import pandas as pd


SEGMENT_ORDER = [
    "High-Value Customer",
    "Important Retention Customer",
    "Important Development Customer",
    "Important Recovery Customer",
    "General Value Customer",
    "General Retained Customer",
    "General Development Customer",
    "General New Customer",
]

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

DISPLAY_RENAME = {
    "biz_id": "Biz ID",
    "trans_date": "Trans Date",
    "store_id": "Store ID",
    "brand_name": "Brand",
    "org_path": "Org Path",
    "private_domain_type": "Private Domain Type",
    "segment": "RFM Segment",
    "monetary": "Avg Monthly Amount",
    "value_tag": "Value Tag",
    "detail_link": "Data Detail Link",
}


class DataDisplay:
    """Presents processed data as tables and supports interactive filtering."""

    def __init__(self):
        self.data = None

    def load_processed_data(self, df):
        self.data = df.copy()
        if "trans_date" in self.data.columns:
            self.data["trans_date"] = pd.to_datetime(self.data["trans_date"], errors="coerce")

    # ------------------------------------------------------------------ #
    # Statistics and filtering
    # ------------------------------------------------------------------ #
    def get_segment_statistics(self):
        columns = ["segment", "store_count", "store_ratio", "amount_sum", "amount_ratio"]
        if self.data is None or self.data.empty:
            return pd.DataFrame(columns=columns)

        df = self.data
        total_stores = df["store_id"].nunique()
        total_amount = float(df["amount"].sum())
        rows = []
        for seg in SEGMENT_ORDER:
            sub = df[df["segment"] == seg]
            store_count = int(sub["store_id"].nunique())
            amount_sum = float(sub["amount"].sum())
            rows.append({
                "segment": seg,
                "store_count": store_count,
                "store_ratio": round(store_count / total_stores, 4) if total_stores else 0.0,
                "amount_sum": round(amount_sum, 2),
                "amount_ratio": round(amount_sum / total_amount, 4) if total_amount else 0.0,
            })
        return pd.DataFrame(rows, columns=columns)

    def filter_data(self, segment=None, start=None, end=None):
        if self.data is None:
            return pd.DataFrame()
        df = self.data
        if segment:
            df = df[df["segment"] == segment]
        if start is not None:
            df = df[df["trans_date"] >= pd.Timestamp(start)]
        if end is not None:
            df = df[df["trans_date"] <= pd.Timestamp(end)]
        return df

    def filter_by_segment(self, segment):
        return self.filter_data(segment=segment)

    def filter_by_date_range(self, start, end):
        return self.filter_data(start=start, end=end)

    # ------------------------------------------------------------------ #
    # Table building and rendering
    # ------------------------------------------------------------------ #
    def build_table(self, df=None):
        if df is None:
            df = self.data
        if df is None or df.empty:
            return pd.DataFrame(columns=[DISPLAY_RENAME[c] for c in DISPLAY_COLUMNS])
        cols = [c for c in DISPLAY_COLUMNS if c in df.columns]
        table = df[cols].sort_values(["biz_id", "trans_date"]).reset_index(drop=True)
        table = table.rename(columns=DISPLAY_RENAME)
        return table

    def format_table(self, table):
        if table.empty:
            return "(no matching records)"
        return table.to_string(index=False)

    def print_table(self, df=None, output_func=print):
        table = self.build_table(df)
        output_func(self.format_table(table))
        return table

    # ------------------------------------------------------------------ #
    # Interactive session
    # ------------------------------------------------------------------ #
    def run_interactive(self, input_func=input, output_func=print):
        if self.data is None:
            output_func("No data loaded.")
            return

        state = {"segment": None, "start": None, "end": None}
        current = {"df": self.filter_data()}

        def refresh():
            current["df"] = self.filter_data(
                segment=state["segment"], start=state["start"], end=state["end"]
            )
            output_func(
                f"Filters -> segment: {state['segment'] or 'ALL'}, "
                f"start: {state['start'] or '-'}, end: {state['end'] or '-'}"
            )
            table = self.print_table(current["df"], output_func=output_func)
            output_func(f"Rows: {len(table)}")
            return table

        def help_text():
            output_func("Commands:")
            output_func("  show                      - show current filtered table")
            output_func("  segments                  - show segment statistics")
            output_func("  segment <name>            - filter by RFM segment type")
            output_func("  dates <YYYY-MM-DD> <YYYY-MM-DD> - filter by transaction date range")
            output_func("  link <row_no>             - print data detail link of a table row")
            output_func("  reset                     - clear all filters")
            output_func("  help                      - show this help")
            output_func("  quit                      - exit")

        table = refresh()
        help_text()

        while True:
            try:
                raw = input_func("query> ")
            except (EOFError, KeyboardInterrupt):
                output_func("")
                break
            if raw is None:
                break
            line = raw.strip()
            if not line:
                continue
            parts = line.split(maxsplit=1)
            cmd = parts[0].lower()
            arg = parts[1].strip() if len(parts) > 1 else ""

            try:
                if cmd in ("quit", "exit", "q"):
                    break
                elif cmd == "help":
                    help_text()
                elif cmd == "show":
                    table = refresh()
                elif cmd == "segments":
                    stats = self.get_segment_statistics()
                    output_func(stats.to_string(index=False))
                elif cmd == "segment":
                    if not arg:
                        output_func("Usage: segment <name>")
                        continue
                    match = next((s for s in SEGMENT_ORDER if s.lower() == arg.lower()), None)
                    if match is None:
                        output_func(f"Unknown segment. Valid types: {', '.join(SEGMENT_ORDER)}")
                        continue
                    state["segment"] = match
                    table = refresh()
                elif cmd == "dates":
                    dates = arg.split()
                    if len(dates) != 2:
                        output_func("Usage: dates <YYYY-MM-DD> <YYYY-MM-DD>")
                        continue
                    start = pd.Timestamp(dates[0])
                    end = pd.Timestamp(dates[1])
                    if start > end:
                        output_func("Start date must not be later than end date.")
                        continue
                    state["start"], state["end"] = start, end
                    table = refresh()
                elif cmd == "link":
                    try:
                        row_no = int(arg)
                    except ValueError:
                        output_func("Usage: link <row_no>")
                        continue
                    if row_no < 1 or row_no > len(table):
                        output_func(f"Row number must be between 1 and {len(table)}.")
                        continue
                    output_func(str(table.iloc[row_no - 1]["Data Detail Link"]))
                elif cmd == "reset":
                    state = {"segment": None, "start": None, "end": None}
                    table = refresh()
                else:
                    output_func("Unknown command. Type 'help' for the command list.")
            except (ValueError, KeyError) as exc:
                output_func(f"Error: {exc}")
