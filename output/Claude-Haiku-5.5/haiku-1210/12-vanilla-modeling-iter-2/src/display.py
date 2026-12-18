"""Command-line result display, segment statistics and interactive querying."""

from datetime import datetime

import pandas as pd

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

TABLE_COLUMNS = [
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

TABLE_HEADERS = {
    "biz_id": "Business Group",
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

STATS_COLUMNS = ["segment", "store_count", "store_pct", "amount_total", "amount_pct"]

HELP_TEXT = """Commands:
  segments               list RFM segment types
  segment <name|index>   filter by segment type ('segment all' clears)
  dates <start> <end>    filter trans_date range, format YYYY-MM-DD ('dates all' clears)
  stats                  segment statistics for the current filter
  clear                  clear all filters
  help                   show this help
  quit                   exit"""


def _parse_date(text):
    try:
        return pd.Timestamp(datetime.strptime(text.strip(), "%Y-%m-%d"))
    except ValueError as exc:
        raise ValueError(f"Invalid date '{text}', expected YYYY-MM-DD") from exc


class DataDisplay:
    """Displays processed store-transaction data and supports filtering."""

    def __init__(self):
        self.processed_df = pd.DataFrame(columns=REQUIRED_PROCESSED_COLUMNS)
        self.segment_filter = None
        self.start_date = None
        self.end_date = None

    def load_processed_data(self, df):
        """Load the output of DataProcessor.process_all()."""
        missing = [c for c in REQUIRED_PROCESSED_COLUMNS if c not in df.columns]
        if missing:
            raise ValueError(f"Processed data is missing columns: {missing}")
        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        self.processed_df = data.sort_values(
            ["biz_id", "trans_date"], kind="mergesort"
        ).reset_index(drop=True)
        self.reset_filters()

    def reset_filters(self):
        self.segment_filter = None
        self.start_date = None
        self.end_date = None

    def get_segment_types(self):
        if self.processed_df.empty:
            return []
        return sorted(self.processed_df["segment"].dropna().unique().tolist())

    def set_segment_filter(self, segment_type):
        """Set segment filter (None or empty clears it)."""
        if segment_type is None or str(segment_type).strip() == "":
            self.segment_filter = None
        else:
            self.segment_filter = str(segment_type).strip()

    def set_date_range(self, start=None, end=None):
        """Set the trans_date range filter (inclusive, YYYY-MM-DD strings or None)."""
        start_ts = _parse_date(start) if start else None
        end_ts = _parse_date(end) if end else None
        if start_ts is not None and end_ts is not None and start_ts > end_ts:
            raise ValueError("Start date must not be later than end date")
        self.start_date = start_ts
        self.end_date = end_ts

    def filter_data(self, segment_type=None, start_date=None, end_date=None):
        """Return the rows matching the given segment type and inclusive date range."""
        data = self.processed_df
        if segment_type:
            target = str(segment_type).strip().lower()
            data = data[data["segment"].astype(str).str.lower() == target]
        if start_date is not None:
            data = data[data["trans_date"] >= pd.Timestamp(start_date)]
        if end_date is not None:
            data = data[data["trans_date"] < pd.Timestamp(end_date) + pd.Timedelta(days=1)]
        return data.copy()

    def build_table(self, df):
        """Build the display table: business group / trans date ordered, link at the end."""
        table = df.copy()
        for col in TABLE_COLUMNS:
            if col not in table.columns:
                table[col] = None
        table = table[TABLE_COLUMNS].copy()
        if not table.empty:
            table["monetary"] = table["monetary"].astype(float).round(2)
        table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d")
        table = table.rename(columns=TABLE_HEADERS)
        return table

    def render_table(self, df=None):
        data = self.processed_df if df is None else df
        if data.empty:
            return "No matching records."
        return self.build_table(data).to_string(index=False)

    def segment_statistics(self, df=None):
        """Store count proportion and transaction amount contribution per segment."""
        data = self.processed_df if df is None else df
        if data.empty:
            return pd.DataFrame(columns=STATS_COLUMNS)

        total_stores = data["store_id"].nunique()
        total_amount = float(data["amount"].sum())
        rows = []
        for segment, group in data.groupby("segment"):
            store_count = int(group["store_id"].nunique())
            amount_total = float(group["amount"].sum())
            rows.append(
                {
                    "segment": segment,
                    "store_count": store_count,
                    "store_pct": round(100.0 * store_count / total_stores, 2)
                    if total_stores
                    else 0.0,
                    "amount_total": round(amount_total, 2),
                    "amount_pct": round(100.0 * amount_total / total_amount, 2)
                    if total_amount
                    else 0.0,
                }
            )
        stats = pd.DataFrame(rows, columns=STATS_COLUMNS)
        return stats.sort_values("store_count", ascending=False).reset_index(drop=True)

    def _current_filtered(self):
        return self.filter_data(self.segment_filter, self.start_date, self.end_date)

    def _describe_filters(self):
        seg = self.segment_filter if self.segment_filter else "all"
        if self.start_date is None and self.end_date is None:
            dates = "all"
        else:
            s = self.start_date.strftime("%Y-%m-%d") if self.start_date is not None else "-inf"
            e = self.end_date.strftime("%Y-%m-%d") if self.end_date is not None else "+inf"
            dates = f"{s} .. {e}"
        return f"segment={seg}, dates={dates}"

    def _show(self, output_func):
        filtered = self._current_filtered()
        output_func(f"\nFilters: {self._describe_filters()}")
        output_func(f"Rows: {len(filtered)}")
        output_func(self.render_table(filtered))

    def _handle_segment(self, arg, output_func):
        value = arg.strip()
        if value == "" or value.lower() == "all":
            self.segment_filter = None
            return True
        types = self.get_segment_types()
        if value.isdigit():
            idx = int(value)
            if 1 <= idx <= len(types):
                self.segment_filter = types[idx - 1]
                return True
            output_func(f"Invalid segment index {idx}. Use 'segments' to list.")
            return False
        matches = [t for t in types if t.lower() == value.lower()]
        if matches:
            self.segment_filter = matches[0]
            return True
        output_func(f"Unknown segment '{value}'. Use 'segments' to list.")
        return False

    def _handle_dates(self, arg, output_func):
        parts = arg.split()
        if not parts or (len(parts) == 1 and parts[0].lower() == "all"):
            self.start_date = None
            self.end_date = None
            return True
        if len(parts) != 2:
            output_func("Usage: dates <start YYYY-MM-DD> <end YYYY-MM-DD>")
            return False
        try:
            self.set_date_range(parts[0], parts[1])
        except ValueError as exc:
            output_func(str(exc))
            return False
        return True

    def run_interactive(self, input_func=input, output_func=print):
        """Interactive query loop; filtered results are re-rendered after each command."""
        output_func(HELP_TEXT)
        self._show(output_func)
        while True:
            try:
                line = input_func("query> ")
            except (EOFError, KeyboardInterrupt):
                output_func("\nExiting.")
                break

            command, _, arg = line.strip().partition(" ")
            command = command.lower()

            if command in ("quit", "exit", "q"):
                break
            if command == "help":
                output_func(HELP_TEXT)
                continue
            if command == "segments":
                types = self.get_segment_types()
                if not types:
                    output_func("No segment types available.")
                for i, name in enumerate(types, start=1):
                    output_func(f"  {i}. {name}")
                continue
            if command == "segment":
                self._handle_segment(arg, output_func)
            elif command == "dates":
                self._handle_dates(arg, output_func)
            elif command == "stats":
                stats = self.segment_statistics(self._current_filtered())
                output_func(stats.to_string(index=False) if not stats.empty else "No data.")
                continue
            elif command == "clear":
                self.reset_filters()
            elif command == "":
                continue
            else:
                output_func(f"Unknown command '{command}'. Type 'help' for commands.")
                continue
            self._show(output_func)
