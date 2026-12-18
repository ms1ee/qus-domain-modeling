"""Command-line display and interactive querying of processed high-value store analytics."""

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
]

TABLE_COLUMNS = [
    "biz_id",
    "trans_date",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "segment",
    "average_monthly_amount",
    "value_tag",
    "detail_link",
]

STAT_COLUMNS = [
    "segment",
    "store_count",
    "store_count_proportion",
    "amount_total",
    "amount_contribution_proportion",
]

HELP_TEXT = (
    "Commands:\n"
    "  segment <name>        filter by RFM segment type (e.g. High-Value Customer)\n"
    "  dates <start> <end>   filter by transaction date range, YYYY-MM-DD, inclusive\n"
    "  reset                 clear all filters\n"
    "  segments              list available segment types\n"
    "  stats                 show segment statistics\n"
    "  show                  show the table with current filters\n"
    "  help                  show this help\n"
    "  quit                  exit"
)


def _to_timestamp(value):
    if value is None:
        return None
    if isinstance(value, str) and not value.strip():
        return None
    return pd.to_datetime(value)


class DataDisplay:
    """Displays processed results as tables and supports interactive filtering."""

    def __init__(self):
        self.data = pd.DataFrame(columns=REQUIRED_COLUMNS)
        self.segment_filter = None
        self.start_date = None
        self.end_date = None

    # ------------------------------------------------------------------ #
    # Loading and state
    # ------------------------------------------------------------------ #
    def load_processed_data(self, df):
        if df is None:
            raise ValueError("No processed data provided")
        missing = [col for col in REQUIRED_COLUMNS if col not in df.columns]
        if missing:
            raise ValueError(f"Processed data is missing columns: {missing}")

        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        self.data = data.sort_values(["biz_id", "trans_date", "store_id"]).reset_index(drop=True)
        self.reset_filters()

    def reset_filters(self):
        self.segment_filter = None
        self.start_date = None
        self.end_date = None

    def available_segments(self):
        if self.data.empty:
            return []
        return sorted(self.data["segment"].dropna().unique().tolist())

    # ------------------------------------------------------------------ #
    # Filtering
    # ------------------------------------------------------------------ #
    def filter_rows(self, segment=None, start=None, end=None):
        result = self.data
        seg = None if segment is None or not str(segment).strip() else str(segment).strip().lower()
        if seg is not None:
            result = result[result["segment"].astype(str).str.lower() == seg]

        start_ts = _to_timestamp(start)
        if start_ts is not None:
            result = result[result["trans_date"] >= start_ts]

        end_ts = _to_timestamp(end)
        if end_ts is not None:
            result = result[result["trans_date"] < end_ts + pd.Timedelta(days=1)]
        return result

    def filter_by_segment(self, segment):
        """Set the segment filter (None clears it) and return the filtered view."""
        if segment is None or not str(segment).strip():
            self.segment_filter = None
        else:
            self.segment_filter = str(segment).strip()
        return self.current_view()

    def filter_by_date_range(self, start=None, end=None):
        """Set the date-range filter (None clears a bound) and return the filtered view."""
        self.start_date = _to_timestamp(start)
        self.end_date = _to_timestamp(end)
        return self.current_view()

    def current_view(self):
        return self.filter_rows(self.segment_filter, self.start_date, self.end_date)

    # ------------------------------------------------------------------ #
    # Formatting
    # ------------------------------------------------------------------ #
    def to_display_frame(self, df):
        if df is None or df.empty:
            return pd.DataFrame(columns=TABLE_COLUMNS)
        view = df[REQUIRED_COLUMNS].copy()
        view = view.rename(columns={"monetary": "average_monthly_amount"})
        view["trans_date"] = pd.to_datetime(view["trans_date"]).dt.strftime("%Y-%m-%d")
        view["average_monthly_amount"] = view["average_monthly_amount"].astype(float).round(2)
        return view[TABLE_COLUMNS]

    def format_table(self, df=None):
        if df is None:
            df = self.current_view()
        if df.empty:
            return "No records match the current filters."
        return self.to_display_frame(df).to_string(index=False, max_colwidth=None)

    def show_table(self, df=None):
        print(self.format_table(df))

    def describe_filters(self):
        parts = []
        if self.segment_filter:
            parts.append(f"segment={self.segment_filter}")
        if self.start_date is not None:
            parts.append(f"start={self.start_date:%Y-%m-%d}")
        if self.end_date is not None:
            parts.append(f"end={self.end_date:%Y-%m-%d}")
        return ", ".join(parts) if parts else "none"

    # ------------------------------------------------------------------ #
    # Statistics
    # ------------------------------------------------------------------ #
    def segment_statistics(self):
        if self.data.empty:
            return pd.DataFrame(columns=STAT_COLUMNS)

        stores = self.data.drop_duplicates("store_id")
        counts = stores["segment"].value_counts()
        total_stores = float(counts.sum())

        if "amount" in self.data.columns:
            amounts = self.data.groupby("segment")["amount"].sum()
        else:
            amounts = self.data.groupby("segment")["monetary"].sum()
        amounts = amounts.reindex(counts.index, fill_value=0.0).astype(float)
        total_amount = float(amounts.sum())

        return pd.DataFrame(
            {
                "segment": counts.index,
                "store_count": counts.to_numpy(),
                "store_count_proportion": counts.to_numpy() / total_stores,
                "amount_total": amounts.to_numpy(),
                "amount_contribution_proportion": (
                    amounts.to_numpy() / total_amount if total_amount > 0 else 0.0
                ),
            },
            columns=STAT_COLUMNS,
        )

    def format_statistics(self):
        stats = self.segment_statistics()
        if stats.empty:
            return "No segment statistics available."
        view = stats.copy()
        view["store_count_proportion"] = (view["store_count_proportion"] * 100).round(2).astype(str) + "%"
        view["amount_contribution_proportion"] = (
            (view["amount_contribution_proportion"] * 100).round(2).astype(str) + "%"
        )
        view["amount_total"] = view["amount_total"].round(2)
        return view.to_string(index=False)

    # ------------------------------------------------------------------ #
    # Interactive query
    # ------------------------------------------------------------------ #
    def _print_view(self, output_func):
        view = self.current_view()
        output_func(f"[filters: {self.describe_filters()}] rows: {len(view)}")
        output_func(self.format_table(view))

    def _resolve_segment(self, name):
        for seg in self.available_segments():
            if seg.lower() == name.strip().lower():
                return seg
        return None

    def run_interactive(self, input_func=input, output_func=print):
        output_func("Interactive query mode. Type 'help' for commands.")
        self._print_view(output_func)

        while True:
            try:
                raw = input_func("query> ")
            except (EOFError, KeyboardInterrupt):
                output_func("")
                break

            command = (raw or "").strip()
            if not command:
                self._print_view(output_func)
                continue

            parts = command.split(maxsplit=1)
            keyword = parts[0].lower()
            argument = parts[1].strip() if len(parts) > 1 else ""

            if keyword in ("quit", "exit"):
                break
            elif keyword == "help":
                output_func(HELP_TEXT)
            elif keyword == "reset":
                self.reset_filters()
                self._print_view(output_func)
            elif keyword == "segments":
                segments = self.available_segments()
                output_func("Available segments:")
                for seg in segments:
                    output_func(f"  - {seg}")
            elif keyword == "stats":
                output_func(self.format_statistics())
            elif keyword == "show":
                self._print_view(output_func)
            elif keyword == "segment":
                if not argument:
                    output_func("Usage: segment <name>")
                    continue
                resolved = self._resolve_segment(argument)
                if resolved is None:
                    output_func(f"Unknown segment '{argument}'. Use 'segments' to list valid names.")
                    continue
                self.filter_by_segment(resolved)
                self._print_view(output_func)
            elif keyword == "dates":
                tokens = argument.split()
                if len(tokens) != 2:
                    output_func("Usage: dates <start YYYY-MM-DD> <end YYYY-MM-DD>")
                    continue
                try:
                    start_ts = pd.to_datetime(tokens[0])
                    end_ts = pd.to_datetime(tokens[1])
                except (ValueError, TypeError):
                    output_func("Invalid date format. Use YYYY-MM-DD.")
                    continue
                if start_ts > end_ts:
                    output_func("Start date must not be later than end date.")
                    continue
                self.filter_by_date_range(start_ts, end_ts)
                self._print_view(output_func)
            else:
                output_func(f"Unknown command '{keyword}'. Type 'help' for commands.")
