"""Command-line tabular display and interactive query for processed store data."""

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

HELP_TEXT = """Commands:
  table                      show the table with current filters
  segment <name>             filter by RFM segment (e.g. segment High-Value Customer)
  dates <start> <end>        filter by transaction date range (YYYY-MM-DD YYYY-MM-DD)
  stats                      show segment statistics (store and amount proportions)
  reset                      clear all filters
  help                       show this help
  quit                       exit"""


class DataDisplay:
    """Presents processed transaction-level data as a table with filters."""

    def __init__(self):
        self.data = None
        self.segment_filter = None
        self.start_date = None
        self.end_date = None

    # ------------------------------------------------------------------ #
    # Loading and filtering
    # ------------------------------------------------------------------ #
    def load_processed_data(self, df):
        if df is None or not isinstance(df, pd.DataFrame):
            raise TypeError("df must be a pandas DataFrame")
        missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
        if missing:
            raise ValueError(f"processed data is missing columns: {missing}")

        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        self.data = data.sort_values(["biz_id", "trans_date"]).reset_index(drop=True)
        self.reset_filters()

    def reset_filters(self):
        self.segment_filter = None
        self.start_date = None
        self.end_date = None

    def filter_data(self, segment=None, start=None, end=None):
        """Return rows matching the given segment and/or date range."""
        if self.data is None:
            return pd.DataFrame(columns=REQUIRED_COLUMNS)
        result = self.data
        if segment is not None:
            result = result[result["segment"].str.lower() == str(segment).lower()]
        if start is not None:
            result = result[result["trans_date"] >= pd.to_datetime(start)]
        if end is not None:
            result = result[result["trans_date"] <= pd.to_datetime(end)]
        return result.reset_index(drop=True)

    def filtered_data(self):
        return self.filter_data(self.segment_filter, self.start_date, self.end_date)

    # ------------------------------------------------------------------ #
    # Table presentation
    # ------------------------------------------------------------------ #
    def build_table(self, df=None):
        if df is None:
            df = self.filtered_data()
        if df.empty:
            return pd.DataFrame(columns=[h for _, h in TABLE_COLUMNS])

        table = df[[c for c, _ in TABLE_COLUMNS]].copy()
        table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d")
        table["monetary"] = table["monetary"].astype(float).round(2)
        table.columns = [h for _, h in TABLE_COLUMNS]
        return table.reset_index(drop=True)

    def show_table(self, df=None):
        table = self.build_table(df)
        if table.empty:
            print("No records match the current filters.")
        else:
            print(table.to_string(index=False))
        print(f"Rows: {len(table)}")

    # ------------------------------------------------------------------ #
    # Segment statistics
    # ------------------------------------------------------------------ #
    def segment_statistics(self, df=None):
        """Store-count and amount-contribution proportions per segment."""
        base = self.data if df is None else df
        columns = ["segment", "store_count", "store_ratio", "amount", "amount_ratio"]
        if base is None or base.empty:
            return pd.DataFrame(columns=columns)

        total_stores = base["store_id"].nunique()
        total_amount = float(base["amount"].sum())

        stat = (
            base.groupby("segment")
            .agg(store_count=("store_id", "nunique"), amount=("amount", "sum"))
            .reset_index()
        )
        stat["store_ratio"] = stat["store_count"] / total_stores if total_stores else 0.0
        stat["amount_ratio"] = stat["amount"] / total_amount if total_amount else 0.0
        stat["store_ratio"] = stat["store_ratio"].round(4)
        stat["amount_ratio"] = stat["amount_ratio"].round(4)
        stat["amount"] = stat["amount"].round(2)
        return stat[columns].sort_values("store_count", ascending=False).reset_index(drop=True)

    def show_statistics(self, df=None):
        stat = self.segment_statistics(df)
        if stat.empty:
            print("No statistics available.")
        else:
            print(stat.to_string(index=False))

    # ------------------------------------------------------------------ #
    # Interactive query
    # ------------------------------------------------------------------ #
    def interactive_query(self, input_func=input):
        print(HELP_TEXT)
        self.show_table()
        known_segments = sorted(self.data["segment"].unique()) if self.data is not None else []

        while True:
            try:
                line = input_func("query> ")
            except (EOFError, KeyboardInterrupt):
                print()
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
                print(HELP_TEXT)
            elif cmd in ("table", "show"):
                self.show_table()
            elif cmd == "segment":
                if not arg:
                    print("Usage: segment <name>. Known segments:")
                    for name in known_segments:
                        print(f"  - {name}")
                    continue
                matched = [s for s in known_segments if s.lower() == arg.lower()]
                if not matched:
                    print(f"Unknown segment '{arg}'. Known segments:")
                    for name in known_segments:
                        print(f"  - {name}")
                    continue
                self.segment_filter = matched[0]
                self.show_table()
            elif cmd == "dates":
                parts = arg.split()
                if len(parts) != 2:
                    print("Usage: dates <start YYYY-MM-DD> <end YYYY-MM-DD>")
                    continue
                try:
                    start = pd.to_datetime(parts[0])
                    end = pd.to_datetime(parts[1])
                except (ValueError, TypeError):
                    print("Invalid date format. Use YYYY-MM-DD.")
                    continue
                if start > end:
                    print("Start date must not be later than end date.")
                    continue
                self.start_date = start
                self.end_date = end
                self.show_table()
            elif cmd == "stats":
                self.show_statistics(self.filtered_data())
            elif cmd == "reset":
                self.reset_filters()
                self.show_table()
            else:
                print(f"Unknown command '{cmd}'. Type 'help' for the list of commands.")
