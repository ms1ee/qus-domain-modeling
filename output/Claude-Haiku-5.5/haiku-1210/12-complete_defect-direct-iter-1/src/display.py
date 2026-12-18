"""Command-line tabular display and interactive query for processed results."""

import pandas as pd

from src.data_processor import SEGMENT_NAMES, compute_segment_statistics

REQUIRED_PROCESSED_COLUMNS = [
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

HELP_TEXT = """Commands:
  all                    show all records
  segment <name>         filter by RFM segment type (e.g. High-Value Customer)
  segments               list available segment types
  date <start> <end>     filter by transaction date range (YYYY-MM-DD)
  stats                  store-count and amount-contribution proportions per segment
  link <row_number>      print the data detail link of a row (row number = table index)
  help                   show this help
  quit                   exit
"""


class DataDisplay:
    """Presents processed high-value store transactions as a table."""

    def __init__(self):
        self.raw_df = None
        self.view_df = None

    def load_processed_data(self, df):
        missing = [c for c in REQUIRED_PROCESSED_COLUMNS if c not in df.columns]
        if missing:
            raise ValueError(f"processed data is missing columns: {missing}")

        raw = df.copy()
        raw["trans_date"] = pd.to_datetime(raw["trans_date"], errors="coerce")
        raw = raw.sort_values(["biz_id", "trans_date"], kind="mergesort").reset_index(drop=True)
        self.raw_df = raw

        self.view_df = pd.DataFrame(
            {
                "biz_id": raw["biz_id"],
                "trans_date": raw["trans_date"].dt.strftime("%Y-%m-%d"),
                "store_id": raw["store_id"],
                "brand_name": raw["brand_name"],
                "org_path": raw["org_path"],
                "private_domain_type": raw["private_domain_type"],
                "rfm_segment": raw["segment"],
                "avg_monthly_amount": raw["monetary"].round(2),
                "value_tag": raw["value_tag"],
                "Data Detail Link": raw["detail_link"],
            }
        )

    def _ensure_loaded(self):
        if self.view_df is None:
            raise RuntimeError("No processed data loaded. Call load_processed_data() first.")

    def filter_by_segment(self, segment):
        self._ensure_loaded()
        name = str(segment).strip().lower()
        mask = self.raw_df["segment"].astype(str).str.lower() == name
        return self.view_df[mask]

    def filter_by_date_range(self, start, end):
        self._ensure_loaded()
        s = pd.to_datetime(start)
        e = pd.to_datetime(end)
        if s > e:
            raise ValueError("start date must not be later than end date")
        mask = (self.raw_df["trans_date"] >= s) & (self.raw_df["trans_date"] <= e)
        return self.view_df[mask]

    def format_table(self, df):
        if df is None or len(df) == 0:
            return "No records."
        return df.to_string(index=True)

    def show(self, df, output_func=print):
        output_func(self.format_table(df))
        output_func(f"{0 if df is None else len(df)} row(s)")

    def format_statistics(self):
        self._ensure_loaded()
        stats = compute_segment_statistics(self.raw_df)
        return stats.to_string(index=False)

    def run_interactive(self, input_func=input, output_func=print):
        """Interactive query loop; filtered results are re-rendered after each command."""
        self._ensure_loaded()
        current = self.view_df
        output_func(HELP_TEXT)
        self.show(current, output_func)

        while True:
            try:
                line = input_func("query> ")
            except (EOFError, KeyboardInterrupt):
                output_func("")
                break

            line = (line or "").strip()
            if not line:
                continue

            parts = line.split(None, 1)
            cmd = parts[0].lower()
            arg = parts[1].strip() if len(parts) > 1 else ""

            try:
                if cmd in ("quit", "exit", "q"):
                    break
                elif cmd == "help":
                    output_func(HELP_TEXT)
                elif cmd == "all":
                    current = self.view_df
                    self.show(current, output_func)
                elif cmd == "segments":
                    for name in SEGMENT_NAMES:
                        output_func(f"  {name}")
                elif cmd == "segment":
                    if not arg:
                        output_func("Usage: segment <name>")
                        continue
                    current = self.filter_by_segment(arg)
                    self.show(current, output_func)
                elif cmd == "date":
                    tokens = arg.split()
                    if len(tokens) != 2:
                        output_func("Usage: date <start YYYY-MM-DD> <end YYYY-MM-DD>")
                        continue
                    current = self.filter_by_date_range(tokens[0], tokens[1])
                    self.show(current, output_func)
                elif cmd == "stats":
                    output_func(self.format_statistics())
                elif cmd == "link":
                    try:
                        row = int(arg)
                        link = self.view_df.loc[row, "Data Detail Link"]
                        output_func(str(link))
                    except (ValueError, KeyError):
                        output_func("Usage: link <row_number> (a valid table index)")
                else:
                    output_func(f"Unknown command: {cmd}. Type 'help' for commands.")
            except ValueError as exc:
                output_func(f"Invalid input: {exc}")
        return None
