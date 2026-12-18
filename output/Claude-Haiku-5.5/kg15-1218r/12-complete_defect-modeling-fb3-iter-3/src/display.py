"""Command-line tabular display and interactive query for processed store data."""

import pandas as pd

REQUIRED_COLUMNS = [
    "biz_id", "trans_date", "store_id", "brand_name", "org_path",
    "private_domain_type", "segment", "amount", "monetary", "value_tag", "detail_link",
]
DISPLAY_COLUMNS = [
    "biz_id", "trans_date", "store_id", "brand_name", "org_path",
    "private_domain_type", "segment", "monetary", "value_tag", "detail_link",
]

HELP_TEXT = """Commands:
  show                        Show the current table
  segment <name>              Filter by segment type (e.g. High-Value Customer)
  segment all                 Clear the segment filter
  date <YYYY-MM-DD> <YYYY-MM-DD>  Filter by transaction date range
  reset                       Clear all filters
  stats                       Show segment statistics (store and amount proportions)
  link <row number>           Print the data detail link of a table row
  help                        Show this help
  quit                        Exit"""


class DataDisplay:
    """Presents processed high-value store transactions as an interactive table."""

    def __init__(self):
        self._data = pd.DataFrame(columns=REQUIRED_COLUMNS)
        self._segment_filter = None
        self._date_range = None
        self._view = self._data.copy()

    def load_processed_data(self, df):
        missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
        if missing:
            raise ValueError(f"Processed data is missing columns: {missing}")
        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data = data.sort_values(["biz_id", "trans_date"], kind="mergesort").reset_index(drop=True)
        self._data = data
        self._segment_filter = None
        self._date_range = None
        self._refresh_view()

    def _refresh_view(self):
        view = self._data
        if self._segment_filter is not None:
            view = view[view["segment"] == self._segment_filter]
        if self._date_range is not None:
            start, end = self._date_range
            view = view[(view["trans_date"] >= start) & (view["trans_date"] < end)]
        self._view = view.reset_index(drop=True)

    def get_view(self):
        return self._view.copy()

    def available_segments(self):
        if self._data.empty:
            return []
        return sorted(self._data["segment"].dropna().unique().tolist())

    def set_segment_filter(self, segment):
        if segment is None:
            self._segment_filter = None
        else:
            name = str(segment).strip()
            matches = [s for s in self.available_segments() if s.lower() == name.lower()]
            if not matches:
                raise ValueError(
                    f"Unknown segment '{name}'. Available: {', '.join(self.available_segments())}"
                )
            self._segment_filter = matches[0]
        self._refresh_view()

    def set_date_range(self, start, end):
        start_ts = pd.to_datetime(str(start), format="%Y-%m-%d", errors="coerce")
        end_ts = pd.to_datetime(str(end), format="%Y-%m-%d", errors="coerce")
        if pd.isna(start_ts) or pd.isna(end_ts):
            raise ValueError("Dates must use the YYYY-MM-DD format.")
        if start_ts > end_ts:
            raise ValueError("Start date must not be later than end date.")
        self._date_range = (start_ts, end_ts + pd.Timedelta(days=1))
        self._refresh_view()

    def clear_filters(self):
        self._segment_filter = None
        self._date_range = None
        self._refresh_view()

    def render_table(self):
        if self._view.empty:
            return "No records match the current filters."
        table = self._view[DISPLAY_COLUMNS].copy()
        table["trans_date"] = table["trans_date"].dt.strftime("%Y-%m-%d")
        table["monetary"] = table["monetary"].map(lambda v: f"{float(v):,.2f}")
        table.insert(0, "#", range(1, len(table) + 1))
        header = (
            f"Records: {len(table)} | Segment filter: {self._segment_filter or 'ALL'} | "
            f"Date range: {self._format_range()}"
        )
        return header + "\n" + table.to_string(index=False)

    def _format_range(self):
        if self._date_range is None:
            return "ALL"
        start, end = self._date_range
        end_inclusive = end - pd.Timedelta(days=1)
        return f"{start.strftime('%Y-%m-%d')} to {end_inclusive.strftime('%Y-%m-%d')}"

    def render_segment_statistics(self):
        if self._data.empty:
            return "No data available."
        total_stores = self._data["store_id"].nunique()
        total_amount = float(self._data["amount"].sum())
        stats = self._data.groupby("segment").agg(
            stores=("store_id", "nunique"),
            amount=("amount", "sum"),
        ).reset_index()
        stats["store_count_proportion"] = stats["stores"] / max(total_stores, 1)
        if total_amount > 0:
            stats["amount_contribution_proportion"] = stats["amount"] / total_amount
        else:
            stats["amount_contribution_proportion"] = 0.0
        stats = stats.sort_values("stores", ascending=False, kind="mergesort")
        out = pd.DataFrame({
            "segment": stats["segment"],
            "store_count": stats["stores"],
            "store_count_%": stats["store_count_proportion"].map(lambda v: f"{v * 100:.2f}%"),
            "amount": stats["amount"].map(lambda v: f"{float(v):,.2f}"),
            "amount_contribution_%": stats["amount_contribution_proportion"].map(
                lambda v: f"{v * 100:.2f}%"
            ),
        })
        return out.to_string(index=False)

    def get_link(self, row_number):
        if self._view.empty:
            raise ValueError("No rows are currently displayed.")
        number = int(row_number)
        if number < 1 or number > len(self._view):
            raise ValueError(f"Row number must be between 1 and {len(self._view)}.")
        return str(self._view.iloc[number - 1]["detail_link"])

    def run_interactive(self, input_func=input, output_func=print):
        output_func("High-value store operations analytics. Type 'help' for commands.")
        output_func(self.render_table())
        while True:
            try:
                raw = input_func("analytics> ")
            except (EOFError, KeyboardInterrupt):
                output_func("")
                break
            line = raw.strip()
            if not line:
                continue
            cmd, _, arg = line.partition(" ")
            cmd = cmd.lower()
            arg = arg.strip()
            try:
                if cmd in ("quit", "exit", "q"):
                    break
                elif cmd == "help":
                    output_func(HELP_TEXT)
                elif cmd == "show":
                    output_func(self.render_table())
                elif cmd == "segment":
                    if not arg or arg.lower() in ("all", "none"):
                        self.set_segment_filter(None)
                    else:
                        self.set_segment_filter(arg)
                    output_func(self.render_table())
                elif cmd == "date":
                    parts = arg.split()
                    if len(parts) != 2:
                        raise ValueError("Usage: date YYYY-MM-DD YYYY-MM-DD")
                    self.set_date_range(parts[0], parts[1])
                    output_func(self.render_table())
                elif cmd == "reset":
                    self.clear_filters()
                    output_func(self.render_table())
                elif cmd == "stats":
                    output_func(self.render_segment_statistics())
                elif cmd == "link":
                    if not arg:
                        raise ValueError("Usage: link <row number>")
                    output_func(f"Data Detail Link: {self.get_link(arg)}")
                else:
                    output_func(f"Unknown command '{cmd}'. Type 'help' for commands.")
            except ValueError as exc:
                output_func(f"Error: {exc}")
