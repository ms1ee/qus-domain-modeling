"""Command-line table display and interactive querying of processed store data."""

import pandas as pd

DISPLAY_COLUMNS = [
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
]

HELP_TEXT = """Commands:
  show                     Re-display the current filtered table
  segment <name>           Filter by RFM segment type (e.g. segment High-Value Customer)
  segment                  Clear the segment filter
  dates <start> <end>      Filter by transaction date range, YYYY-MM-DD (inclusive)
  dates                    Clear the date filter
  segments                 Show store and amount proportions per segment type
  reset                    Clear all filters
  help                     Show this help
  quit                     Exit"""


def _parse_date(value):
    if value is None:
        return None
    text = str(value).strip()
    if text == "":
        return None
    try:
        return pd.Timestamp(text).normalize()
    except (ValueError, TypeError):
        raise ValueError(f"Invalid date: {value!r}; expected YYYY-MM-DD")


class DataDisplay:
    """Holds processed data, applies filters and renders tables."""

    def __init__(self):
        self._data = None
        self._segment = None
        self._start = None
        self._end = None

    # ----- data loading and filters -------------------------------------

    def load_processed_data(self, df):
        if df is None:
            raise ValueError("processed data must not be None")
        missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
        if missing:
            raise ValueError(f"processed data is missing columns: {missing}")
        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        self._data = data
        self.clear_filters()

    def set_segment_filter(self, segment):
        if segment is None or str(segment).strip() == "":
            self._segment = None
        else:
            self._segment = str(segment).strip()

    def set_date_filter(self, start=None, end=None):
        start_ts = _parse_date(start)
        end_ts = _parse_date(end)
        if start_ts is not None and end_ts is not None and start_ts > end_ts:
            raise ValueError("start date must not be later than end date")
        self._start = start_ts
        self._end = end_ts

    def clear_filters(self):
        self._segment = None
        self._start = None
        self._end = None

    def _require_loaded(self):
        if self._data is None:
            raise RuntimeError("No processed data loaded; call load_processed_data() first")

    def get_filtered_data(self):
        """Return the processed rows matching the current filters, sorted by biz_id and date."""
        self._require_loaded()
        df = self._data
        if self._segment is not None:
            target = self._segment.lower()
            df = df[df["segment"].astype(str).str.strip().str.lower() == target]
        if self._start is not None:
            df = df[df["trans_date"] >= self._start]
        if self._end is not None:
            df = df[df["trans_date"] < self._end + pd.Timedelta(days=1)]
        return df.sort_values(["biz_id", "trans_date"], kind="mergesort").reset_index(drop=True)

    # ----- rendering -----------------------------------------------------

    def build_table(self, df=None):
        """Build the display table with human-readable headers."""
        if df is None:
            df = self.get_filtered_data()
        source_cols = [c for c, _ in DISPLAY_COLUMNS]
        table = df[source_cols].copy()
        table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d")
        table["monetary"] = pd.to_numeric(table["monetary"]).round(2)
        table = table.rename(columns=dict(DISPLAY_COLUMNS))
        return table

    def render_table(self, df=None):
        table = self.build_table(df)
        if table.empty:
            return "No records match the current filters."
        return table.to_string(index=False)

    def print_table(self, df=None, output_func=print):
        output_func(self.render_table(df))

    def filter_summary(self):
        parts = []
        parts.append(f"segment={self._segment}" if self._segment else "segment=all")
        if self._start is not None or self._end is not None:
            start = self._start.strftime("%Y-%m-%d") if self._start is not None else "-inf"
            end = self._end.strftime("%Y-%m-%d") if self._end is not None else "+inf"
            parts.append(f"dates={start}..{end}")
        else:
            parts.append("dates=all")
        return ", ".join(parts)

    def segment_summary(self):
        """Store-count and amount-contribution proportions per segment type."""
        self._require_loaded()
        df = self._data
        total_stores = df["store_id"].nunique()
        total_amount = float(df["amount"].sum()) if "amount" in df.columns else 0.0
        rows = []
        for segment, group in df.groupby("segment"):
            store_count = group["store_id"].nunique()
            amount = float(group["amount"].sum()) if "amount" in group.columns else 0.0
            rows.append(
                {
                    "RFM Segment": segment,
                    "Store Count": store_count,
                    "Store Ratio": round(store_count / total_stores, 4) if total_stores else 0.0,
                    "Amount Total": round(amount, 2),
                    "Amount Ratio": round(amount / total_amount, 4) if total_amount else 0.0,
                }
            )
        table = pd.DataFrame(
            rows,
            columns=["RFM Segment", "Store Count", "Store Ratio", "Amount Total", "Amount Ratio"],
        )
        return table.sort_values("Store Count", ascending=False, kind="mergesort").reset_index(drop=True)

    # ----- interactive query --------------------------------------------

    def run_interactive(self, input_func=input, output_func=print):
        self._require_loaded()
        output_func(HELP_TEXT)
        output_func("")
        output_func(f"[{self.filter_summary()}]")
        self.print_table(output_func=output_func)

        while True:
            try:
                line = input_func("query> ")
            except (EOFError, KeyboardInterrupt):
                output_func("")
                break

            if line is None:
                break
            line = line.strip()
            if not line:
                continue

            command, _, argument = line.partition(" ")
            command = command.lower()
            argument = argument.strip()

            if command in ("quit", "exit", "q"):
                break
            if command == "help":
                output_func(HELP_TEXT)
            elif command == "segments":
                output_func(self.segment_summary().to_string(index=False))
            elif command == "segment":
                self.set_segment_filter(argument if argument else None)
            elif command == "dates":
                parts = argument.split()
                if not parts:
                    self.set_date_filter(None, None)
                elif len(parts) == 2:
                    try:
                        self.set_date_filter(parts[0], parts[1])
                    except ValueError as exc:
                        output_func(f"Error: {exc}")
                        continue
                else:
                    output_func("Usage: dates <start YYYY-MM-DD> <end YYYY-MM-DD>")
                    continue
            elif command == "reset":
                self.clear_filters()
            elif command == "show":
                pass
            else:
                output_func(f"Unknown command: {command}. Type 'help' for the command list.")
                continue

            output_func(f"[{self.filter_summary()}]")
            self.print_table(output_func=output_func)

        output_func("Bye.")
