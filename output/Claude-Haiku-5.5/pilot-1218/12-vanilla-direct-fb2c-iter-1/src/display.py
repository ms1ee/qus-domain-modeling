"""Command-line display and interactive querying of processed store analytics."""

import pandas as pd


class DataDisplay:
    """Presents processed results in tabular form and supports interactive filtering."""

    SEGMENT_NAMES = [
        "High-Value Customer",
        "Important Retention Customer",
        "Important Development Customer",
        "Important Recovery Customer",
        "General Value Customer",
        "General Retained Customer",
        "General Development Customer",
        "General New Customer",
    ]

    # (source column, display header)
    TABLE_COLUMNS = [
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
        "  all                          show all records\n"
        "  segments                     list available segment types\n"
        "  segment <segment name>       filter by RFM segment type\n"
        "  dates <YYYY-MM-DD> <YYYY-MM-DD>  filter by transaction date range\n"
        "  help                         show this help\n"
        "  quit                         exit"
    )

    def __init__(self):
        self.data = None

    def load_processed_data(self, df):
        data = df.copy()
        if "trans_date" in data.columns:
            data["trans_date"] = pd.to_datetime(data["trans_date"])
        self.data = data

    def _require_data(self):
        if self.data is None:
            raise ValueError("No processed data loaded. Call load_processed_data() first.")

    def build_table(self, df=None):
        """Return the display table: rows by biz_id and trans_date, links at the end."""
        self._require_data()
        source = self.data if df is None else df
        if source is None or source.empty:
            return pd.DataFrame(columns=[h for _, h in self.TABLE_COLUMNS])

        cols = [c for c, _ in self.TABLE_COLUMNS if c in source.columns]
        table = source[cols].copy()
        table["trans_date"] = pd.to_datetime(table["trans_date"])
        table = table.sort_values(["biz_id", "trans_date"]).reset_index(drop=True)
        table["trans_date"] = table["trans_date"].dt.strftime("%Y-%m-%d")
        if "monetary" in table.columns:
            table["monetary"] = table["monetary"].round(2)

        headers = {c: h for c, h in self.TABLE_COLUMNS}
        table = table.rename(columns=headers)
        ordered = [h for _, h in self.TABLE_COLUMNS if h in table.columns]
        return table[ordered]

    def render(self, df=None):
        table = self.build_table(df)
        if table.empty:
            return "No records to display."
        return table.to_string(index=False)

    def show(self, df=None):
        print(self.render(df))

    def filter_by_segment(self, segment):
        self._require_data()
        if self.data.empty or "segment" not in self.data.columns:
            return self.data.iloc[0:0]
        target = str(segment).strip().lower()
        mask = self.data["segment"].astype(str).str.strip().str.lower() == target
        return self.data[mask]

    def filter_by_date_range(self, start, end):
        self._require_data()
        start_ts = pd.to_datetime(start)
        end_ts = pd.to_datetime(end)
        if start_ts > end_ts:
            raise ValueError("Start date must not be later than end date.")
        mask = (self.data["trans_date"] >= start_ts) & (self.data["trans_date"] <= end_ts)
        return self.data[mask]

    def run_interactive(self):
        self._require_data()
        print("Retail High-Value Store Operations Analytics")
        print(self.HELP_TEXT)
        self.show()

        while True:
            try:
                raw = input("store-ops> ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                break

            if not raw:
                continue

            parts = raw.split()
            cmd = parts[0].lower()

            if cmd in ("quit", "exit", "q"):
                break
            elif cmd == "help":
                print(self.HELP_TEXT)
            elif cmd == "all":
                self.show()
            elif cmd == "segments":
                for name in self.SEGMENT_NAMES:
                    print(f"  - {name}")
            elif cmd == "segment":
                name = raw[len(parts[0]):].strip()
                if not name:
                    print("Usage: segment <segment name>")
                    continue
                filtered = self.filter_by_segment(name)
                if filtered.empty:
                    print(f"No records match segment '{name}'.")
                else:
                    self.show(filtered)
            elif cmd == "dates":
                if len(parts) != 3:
                    print("Usage: dates <YYYY-MM-DD> <YYYY-MM-DD>")
                    continue
                try:
                    filtered = self.filter_by_date_range(parts[1], parts[2])
                except (ValueError, TypeError) as exc:
                    print(f"Invalid date range: {exc}")
                    continue
                if filtered.empty:
                    print("No records in the given date range.")
                else:
                    self.show(filtered)
            else:
                print(f"Unknown command: {raw}. Type 'help' for available commands.")
