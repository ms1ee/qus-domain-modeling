"""Command-line tabular display and interactive query for processed store data."""

import pandas as pd


class DataDisplay:
    """Displays processed store analytics and supports interactive filtering."""

    SEGMENT_TYPES = [
        "High-Value Customer",
        "Important Retention Customer",
        "Important Development Customer",
        "Important Recovery Customer",
        "General Value Customer",
        "General Retained Customer",
        "General New Customer",
        "General Development Customer",
    ]

    REQUIRED_COLUMNS = [
        "biz_id", "trans_date", "store_id", "brand_name", "org_path",
        "private_domain_type", "segment", "monetary", "value_tag", "detail_link",
    ]

    DISPLAY_COLUMNS = [
        "biz_id", "trans_date", "store_id", "brand_name", "org_path",
        "private_domain_type", "segment", "monetary", "value_tag", "detail_link",
    ]

    RENAME_MAP = {
        "biz_id": "Biz ID",
        "trans_date": "Trans Date",
        "store_id": "Store ID",
        "brand_name": "Brand",
        "org_path": "Org Structure",
        "private_domain_type": "Private Domain Type",
        "segment": "RFM Segment",
        "monetary": "Avg Monthly Amount",
        "value_tag": "Value Tag",
        "detail_link": "Data Detail Link",
    }

    def __init__(self):
        self._df = None

    def load_processed_data(self, df):
        missing = [c for c in self.REQUIRED_COLUMNS if c not in df.columns]
        if missing:
            raise ValueError(f"Processed data is missing columns: {missing}")
        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        self._df = data.sort_values(["biz_id", "trans_date"], kind="mergesort").reset_index(drop=True)

    def _require_loaded(self):
        if self._df is None:
            raise RuntimeError("No processed data loaded. Call load_processed_data() first.")

    def get_table(self, segment=None, start_date=None, end_date=None):
        """Return filtered rows by segment type and/or inclusive date range."""
        self._require_loaded()
        df = self._df
        if segment:
            df = df[df["segment"].astype(str).str.lower() == segment.strip().lower()]
        if start_date is not None:
            df = df[df["trans_date"] >= pd.Timestamp(start_date)]
        if end_date is not None:
            end_exclusive = pd.Timestamp(end_date) + pd.Timedelta(days=1)
            df = df[df["trans_date"] < end_exclusive]
        return df.copy()

    def format_table(self, df):
        """Format rows as a text table."""
        if df is None or df.empty:
            return "No matching records."
        out = df[self.DISPLAY_COLUMNS].copy()
        out["trans_date"] = pd.to_datetime(out["trans_date"]).dt.strftime("%Y-%m-%d")
        out["monetary"] = out["monetary"].astype(float).round(2)
        out = out.rename(columns=self.RENAME_MAP)
        return out.to_string(index=False)

    def _render(self, segment, start, end):
        df = self.get_table(segment=segment, start_date=start, end_date=end)
        filters = []
        filters.append(f"segment={segment}" if segment else "segment=all")
        if start is not None or end is not None:
            s = start.strftime("%Y-%m-%d") if start is not None else "-inf"
            e = end.strftime("%Y-%m-%d") if end is not None else "+inf"
            filters.append(f"dates={s}..{e}")
        header = f"[Filters: {', '.join(filters)}] Records: {len(df)}"
        return header + "\n" + self.format_table(df)

    @staticmethod
    def _help_text():
        return (
            "Commands:\n"
            "  show                                  - show current results\n"
            "  segment <segment type>                - filter by RFM segment (e.g. High-Value Customer)\n"
            "  segment                               - clear segment filter\n"
            "  segments                              - list segment types\n"
            "  date <YYYY-MM-DD> <YYYY-MM-DD>        - filter by transaction date range\n"
            "  reset                                 - clear all filters\n"
            "  help                                  - show this help\n"
            "  quit                                  - exit"
        )

    def run_interactive(self, input_func=input, output_func=print):
        """Interactive query loop with real-time table updates."""
        self._require_loaded()
        segment = None
        start = None
        end = None

        output_func(self._help_text())
        output_func(self._render(segment, start, end))

        while True:
            try:
                line = input_func("query> ")
            except (EOFError, KeyboardInterrupt):
                output_func("")
                break

            cmd, _, arg = (line or "").strip().partition(" ")
            cmd = cmd.lower()
            arg = arg.strip()

            if cmd in ("quit", "exit", "q"):
                break
            elif cmd == "":
                continue
            elif cmd == "help":
                output_func(self._help_text())
                continue
            elif cmd == "segments":
                output_func("\n".join(self.SEGMENT_TYPES))
                continue
            elif cmd == "show":
                pass
            elif cmd == "segment":
                if not arg:
                    segment = None
                else:
                    segment = arg
                    if arg.lower() not in [s.lower() for s in self.SEGMENT_TYPES]:
                        output_func(f"Warning: '{arg}' is not a known segment type.")
            elif cmd == "date":
                parts = arg.split()
                if len(parts) != 2:
                    output_func("Usage: date <YYYY-MM-DD> <YYYY-MM-DD>")
                    continue
                try:
                    s = pd.to_datetime(parts[0])
                    e = pd.to_datetime(parts[1])
                except (ValueError, TypeError):
                    output_func("Invalid date format. Use YYYY-MM-DD.")
                    continue
                if s > e:
                    output_func("Start date must not be later than end date.")
                    continue
                start, end = s, e
            elif cmd == "reset":
                segment = None
                start = None
                end = None
            else:
                output_func(f"Unknown command: {cmd}. Type 'help' for commands.")
                continue

            output_func(self._render(segment, start, end))
