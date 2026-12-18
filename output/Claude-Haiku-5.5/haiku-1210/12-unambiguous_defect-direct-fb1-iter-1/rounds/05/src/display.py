"""Command-line display and interactive query for processed store analytics."""

import pandas as pd

from data_processor import DataProcessor, SEGMENT_NAMES


class DataDisplay:
    """Renders processed results as tables and supports interactive filtering."""

    TABLE_MAP = [
        ("biz_id", "Biz ID"),
        ("trans_date", "Trans Date"),
        ("store_id", "Store ID"),
        ("brand_name", "Brand"),
        ("org_path", "Org Path"),
        ("private_domain_type", "Private Domain"),
        ("segment", "RFM Segment"),
        ("monetary", "Avg Monthly Amount"),
        ("value_tag", "Value Tag"),
        ("detail_link", "Data Detail Link"),
    ]

    HELP_TEXT = (
        "Commands:\n"
        "  show                          - show the current filtered table\n"
        "  segments                      - show segment statistics\n"
        "  segment <name>                - filter by RFM segment (e.g. High-Value Customer)\n"
        "  segment all                   - clear segment filter\n"
        "  dates <YYYY-MM-DD> <YYYY-MM-DD> - filter by transaction date range\n"
        "  dates clear                   - clear date filter\n"
        "  clear                         - clear all filters\n"
        "  help                          - show this help\n"
        "  quit                          - exit"
    )

    def __init__(self):
        self.data = pd.DataFrame()
        self.segment_filter = None
        self.start_date = None
        self.end_date = None

    # ------------------------------------------------------------------
    # Loading and filter state
    # ------------------------------------------------------------------
    def load_processed_data(self, df):
        if df is None:
            raise ValueError("No processed data provided")
        data = df.copy()
        if "trans_date" in data.columns:
            data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        sort_cols = [c for c in ["biz_id", "trans_date"] if c in data.columns]
        if sort_cols:
            data = data.sort_values(sort_cols, kind="mergesort")
        self.data = data.reset_index(drop=True)
        self.reset_filters()

    def reset_filters(self):
        self.segment_filter = None
        self.start_date = None
        self.end_date = None

    def set_segment_filter(self, segment):
        self.segment_filter = segment

    def set_date_range(self, start, end):
        self.start_date = pd.Timestamp(start) if start is not None else None
        self.end_date = pd.Timestamp(end) if end is not None else None

    # ------------------------------------------------------------------
    # Filtering
    # ------------------------------------------------------------------
    @staticmethod
    def filter_by_segment(df, segment):
        if segment is None or df.empty or "segment" not in df.columns:
            return df
        return df[df["segment"] == segment]

    @staticmethod
    def filter_by_date_range(df, start=None, end=None):
        if df.empty or (start is None and end is None) or "trans_date" not in df.columns:
            return df
        result = df
        if start is not None:
            result = result[result["trans_date"] >= pd.Timestamp(start)]
        if end is not None:
            # inclusive end date
            result = result[result["trans_date"] < pd.Timestamp(end) + pd.Timedelta(days=1)]
        return result

    def get_filtered_data(self):
        df = self.filter_by_segment(self.data, self.segment_filter)
        df = self.filter_by_date_range(df, self.start_date, self.end_date)
        return df

    # ------------------------------------------------------------------
    # Rendering
    # ------------------------------------------------------------------
    def build_table(self, df=None):
        if df is None:
            df = self.get_filtered_data()
        if df.empty:
            return pd.DataFrame(columns=[h for _, h in self.TABLE_MAP])

        table = pd.DataFrame(index=range(len(df)))
        for src, header in self.TABLE_MAP:
            if src == "trans_date" and src in df.columns:
                table[header] = pd.to_datetime(df[src]).dt.strftime("%Y-%m-%d").values
            elif src == "monetary" and src in df.columns:
                table[header] = pd.to_numeric(df[src], errors="coerce").astype(float).round(2).values
            elif src in df.columns:
                table[header] = df[src].values
            else:
                table[header] = None
        return table

    @staticmethod
    def render_table(table):
        if table is None or table.empty:
            return "No records match the current filters."
        return table.to_string(index=False)

    def render_segment_statistics(self):
        stats = DataProcessor().segment_statistics(self.data)
        if stats.empty:
            return "No segment statistics available."
        show = stats.copy()
        show["store_ratio"] = (show["store_ratio"] * 100).round(2).astype(str) + "%"
        show["amount_ratio"] = (show["amount_ratio"] * 100).round(2).astype(str) + "%"
        show["transaction_amount"] = show["transaction_amount"].round(2)
        return show.to_string(index=False)

    def render_current(self):
        df = self.get_filtered_data()
        seg = self.segment_filter or "All"
        if self.start_date is not None or self.end_date is not None:
            s = self.start_date.strftime("%Y-%m-%d") if self.start_date is not None else "*"
            e = self.end_date.strftime("%Y-%m-%d") if self.end_date is not None else "*"
            date_txt = f"{s} to {e}"
        else:
            date_txt = "All"
        stores = df["store_id"].nunique() if (not df.empty and "store_id" in df.columns) else 0
        header = (
            f"Segment filter: {seg} | Date range: {date_txt} | "
            f"Rows: {len(df)} | Stores: {stores}"
        )
        return header + "\n" + self.render_table(self.build_table(df))

    # ------------------------------------------------------------------
    # Interactive query
    # ------------------------------------------------------------------
    @staticmethod
    def _match_segment(name):
        lowered = name.strip().lower()
        for seg in SEGMENT_NAMES:
            if seg.lower() == lowered:
                return seg
        return None

    def run_interactive(self, input_func=input, output_func=print):
        out = output_func
        out("Retail High-Value Store Analytics - interactive query")
        out("Type 'help' for commands.")
        out(self.render_current())

        while True:
            try:
                line = input_func("query> ")
            except (EOFError, KeyboardInterrupt):
                out("")
                break

            line = (line or "").strip()
            if not line:
                continue

            parts = line.split(maxsplit=1)
            cmd = parts[0].lower()
            arg = parts[1].strip() if len(parts) > 1 else ""

            if cmd in ("quit", "exit", "q"):
                break
            if cmd == "help":
                out(self.HELP_TEXT)
                continue
            if cmd == "segments":
                out(self.render_segment_statistics())
                continue
            if cmd == "segment":
                if arg.lower() in ("", "all", "clear"):
                    self.set_segment_filter(None)
                else:
                    matched = self._match_segment(arg)
                    if matched is None:
                        out(f"Unknown segment '{arg}'. Valid segments: {', '.join(SEGMENT_NAMES)}")
                        continue
                    self.set_segment_filter(matched)
            elif cmd == "dates":
                if arg.lower() in ("", "clear"):
                    self.set_date_range(None, None)
                else:
                    tokens = arg.split()
                    if len(tokens) != 2:
                        out("Usage: dates <YYYY-MM-DD> <YYYY-MM-DD>")
                        continue
                    try:
                        start = pd.Timestamp(tokens[0])
                        end = pd.Timestamp(tokens[1])
                    except (ValueError, TypeError):
                        out("Invalid date format. Use YYYY-MM-DD.")
                        continue
                    if start > end:
                        out("Start date must not be later than end date.")
                        continue
                    self.set_date_range(start, end)
            elif cmd == "clear":
                self.reset_filters()
            elif cmd == "show":
                pass
            else:
                out(f"Unknown command '{cmd}'. Type 'help' for commands.")
                continue

            out(self.render_current())
