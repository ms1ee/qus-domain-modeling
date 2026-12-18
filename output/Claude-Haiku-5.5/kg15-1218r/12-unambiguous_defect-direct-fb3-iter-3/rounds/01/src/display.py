"""Command-line tabular display and interactive query for processed data."""

import pandas as pd

DISPLAY_COLUMNS = [
    ("biz_id", "Business Group"),
    ("trans_date", "Trans Date"),
    ("store_id", "Store ID"),
    ("brand_name", "Brand"),
    ("org_path", "Org Path"),
    ("private_domain_type", "Private Domain Type"),
    ("segment", "RFM Segment"),
    ("monetary", "Avg Monthly Amount"),
    ("value_tag", "Value Tag"),
    ("detail_link", "Data Detail Link"),
]
REQUIRED_COLUMNS = [col for col, _ in DISPLAY_COLUMNS] + ["amount", "store_id"]

HELP_TEXT = """Commands:
  show                      show the table with the current filters
  segments                  show segment statistics (store and amount proportions)
  types                     list the segment types present in the data
  segment <name|all>        filter by RFM segment type (case-insensitive)
  dates <start> <end>       filter by transaction date range (YYYY-MM-DD, inclusive)
  dates all                 clear the date range filter
  reset                     clear all filters
  help                      show this help
  quit                      exit"""


class DataDisplay:
    """Presents processed transaction data as a table with interactive filters."""

    def __init__(self):
        self.data = None
        self.segment_filter = None
        self.start_date = None
        self.end_date = None

    def load_processed_data(self, df):
        if df is None:
            raise ValueError("No processed data provided.")
        missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
        if missing:
            raise ValueError(f"Processed data is missing columns: {missing}")
        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        self.data = data.reset_index(drop=True)
        self.reset_filters()

    def _ensure_loaded(self):
        if self.data is None:
            raise ValueError("No data loaded. Call load_processed_data() first.")

    def available_segments(self):
        self._ensure_loaded()
        return sorted(self.data["segment"].dropna().unique().tolist())

    def set_segment_filter(self, segment):
        self._ensure_loaded()
        if segment is None or str(segment).strip().lower() in ("", "all"):
            self.segment_filter = None
            return
        lookup = {s.lower(): s for s in self.available_segments()}
        key = str(segment).strip().lower()
        if key not in lookup:
            raise ValueError(
                f"Unknown segment '{segment}'. Available: {', '.join(lookup.values())}"
            )
        self.segment_filter = lookup[key]

    def set_date_range(self, start, end):
        if start is None and end is None:
            self.start_date = None
            self.end_date = None
            return
        if start is None or end is None:
            raise ValueError("Both start and end dates are required.")
        try:
            start_ts = pd.to_datetime(start)
            end_ts = pd.to_datetime(end)
        except (ValueError, TypeError) as exc:
            raise ValueError(f"Invalid date: {exc}") from exc
        if start_ts > end_ts:
            raise ValueError("Start date must not be later than end date.")
        self.start_date = start_ts
        self.end_date = end_ts

    def reset_filters(self):
        self.segment_filter = None
        self.start_date = None
        self.end_date = None

    def describe_filters(self):
        seg = self.segment_filter if self.segment_filter is not None else "all"
        if self.start_date is None:
            dates = "all"
        else:
            dates = f"{self.start_date.strftime('%Y-%m-%d')} to {self.end_date.strftime('%Y-%m-%d')}"
        return f"Filters: segment={seg}, dates={dates}"

    def get_filtered_data(self):
        self._ensure_loaded()
        df = self.data
        mask = pd.Series(True, index=df.index)
        if self.segment_filter is not None:
            mask = mask & (df["segment"] == self.segment_filter)
        if self.start_date is not None:
            mask = mask & (df["trans_date"] >= self.start_date)
            mask = mask & (df["trans_date"] <= self.end_date)
        filtered = df[mask]
        return filtered.sort_values(
            ["biz_id", "trans_date", "store_id"], kind="mergesort"
        ).reset_index(drop=True)

    def build_table(self, df=None):
        self._ensure_loaded()
        source = self.get_filtered_data() if df is None else df
        keys = [col for col, _ in DISPLAY_COLUMNS]
        table = source.sort_values(
            ["biz_id", "trans_date", "store_id"], kind="mergesort"
        )[keys].copy()
        table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d")
        table["monetary"] = table["monetary"].astype(float).round(2)
        table = table.rename(columns=dict(DISPLAY_COLUMNS))
        return table.reset_index(drop=True)

    def render_table(self, df=None):
        table = self.build_table(df)
        header = self.describe_filters()
        if table.empty:
            return f"{header}\nNo records match the current filters."
        body = table.to_string(index=False, max_colwidth=None)
        return f"{header}\n{len(table)} row(s)\n{body}"

    def segment_statistics(self, df=None):
        self._ensure_loaded()
        source = self.data if df is None else df
        columns = ["segment", "store_count", "store_ratio", "amount_total", "amount_ratio"]
        if source.empty:
            return pd.DataFrame(columns=columns)
        total_stores = source["store_id"].nunique()
        total_amount = float(source["amount"].sum())
        rows = []
        for segment in sorted(source["segment"].dropna().unique()):
            sub = source[source["segment"] == segment]
            store_count = int(sub["store_id"].nunique())
            amount_total = float(sub["amount"].sum())
            rows.append(
                {
                    "segment": segment,
                    "store_count": store_count,
                    "store_ratio": f"{store_count / total_stores:.2%}" if total_stores else "0.00%",
                    "amount_total": round(amount_total, 2),
                    "amount_ratio": f"{amount_total / total_amount:.2%}" if total_amount else "0.00%",
                }
            )
        return pd.DataFrame(rows, columns=columns)

    def render_segment_statistics(self, df=None):
        stats = self.segment_statistics(df)
        if stats.empty:
            return "No segment statistics available."
        return "Segment statistics:\n" + stats.to_string(index=False)

    def run_interactive(self, input_func=input, output_func=print):
        self._ensure_loaded()
        output_func(HELP_TEXT)
        output_func(self.render_table())
        while True:
            try:
                line = input_func("query> ")
            except (EOFError, KeyboardInterrupt):
                output_func("")
                break
            parts = line.strip().split(maxsplit=1)
            if not parts:
                continue
            cmd = parts[0].lower()
            arg = parts[1].strip() if len(parts) > 1 else ""
            try:
                if cmd in ("quit", "exit", "q"):
                    break
                elif cmd == "help":
                    output_func(HELP_TEXT)
                elif cmd == "types":
                    output_func("Segment types: " + ", ".join(self.available_segments()))
                elif cmd == "segments":
                    output_func(self.render_segment_statistics())
                elif cmd == "segment":
                    self.set_segment_filter(arg)
                    output_func(self.render_table())
                elif cmd == "dates":
                    tokens = arg.split()
                    if not tokens or (len(tokens) == 1 and tokens[0].lower() == "all"):
                        self.set_date_range(None, None)
                    elif len(tokens) == 2:
                        self.set_date_range(tokens[0], tokens[1])
                    else:
                        raise ValueError(
                            "Usage: dates <start YYYY-MM-DD> <end YYYY-MM-DD> | dates all"
                        )
                    output_func(self.render_table())
                elif cmd == "reset":
                    self.reset_filters()
                    output_func(self.render_table())
                elif cmd == "show":
                    output_func(self.render_table())
                else:
                    output_func(f"Unknown command '{cmd}'. Type 'help' for the command list.")
            except ValueError as exc:
                output_func(f"Error: {exc}")
