"""Command-line tabular display, segment statistics and interactive querying."""

import pandas as pd

DISPLAY_COLUMNS = [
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
REQUIRED_COLUMNS = DISPLAY_COLUMNS + ["amount"]
STAT_COLUMNS = [
    "segment",
    "store_count",
    "store_count_proportion",
    "amount_total",
    "amount_contribution_proportion",
]

HELP_TEXT = (
    "Commands:\n"
    "  segment <name>         filter by segment type, e.g. segment High-Value Customer\n"
    "  dates <start> <end>    filter by transaction date range (YYYY-MM-DD)\n"
    "  stats                  segment statistics for the current view\n"
    "  segments               list available segment types\n"
    "  reset                  clear all filters\n"
    "  help                   show this help\n"
    "  quit                   exit"
)


class DataDisplay:
    """Displays processed high-value store data and supports interactive filtering."""

    def __init__(self):
        self._data = pd.DataFrame(columns=REQUIRED_COLUMNS)
        self._segment_filter = None
        self._date_start = None
        self._date_end = None

    # ------------------------------------------------------------------ #
    # Loading
    # ------------------------------------------------------------------ #
    def load_processed_data(self, df):
        if df is None:
            raise ValueError("processed data is None")
        missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
        if missing:
            raise ValueError(f"processed data is missing columns: {missing}")
        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data = data.sort_values(["biz_id", "trans_date"], kind="mergesort")
        self._data = data.reset_index(drop=True)
        self.clear_filters()
        print(self.render_table())

    # ------------------------------------------------------------------ #
    # Filters
    # ------------------------------------------------------------------ #
    def available_segments(self):
        if self._data.empty:
            return []
        return sorted(self._data["segment"].dropna().unique().tolist())

    def filter_by_segment(self, segment_name):
        """Set the segment filter (case-insensitive). Returns False if unknown."""
        target = str(segment_name).strip().lower()
        for name in self.available_segments():
            if str(name).lower() == target:
                self._segment_filter = name
                return True
        return False

    def filter_by_date_range(self, start, end):
        """Set the transaction date range filter (inclusive)."""
        try:
            start_ts = pd.to_datetime(start)
            end_ts = pd.to_datetime(end)
        except (ValueError, TypeError) as exc:
            raise ValueError(f"invalid date: {exc}") from exc
        if start_ts > end_ts:
            raise ValueError("start date must not be later than end date")
        self._date_start = start_ts.normalize()
        self._date_end = end_ts.normalize()

    def clear_filters(self):
        self._segment_filter = None
        self._date_start = None
        self._date_end = None

    def current_view(self):
        view = self._data
        if self._segment_filter is not None:
            view = view.loc[view["segment"] == self._segment_filter]
        if self._date_start is not None and self._date_end is not None:
            dates = pd.to_datetime(view["trans_date"])
            mask = (dates >= self._date_start) & (dates < self._date_end + pd.Timedelta(days=1))
            view = view.loc[mask]
        return view.copy()

    # ------------------------------------------------------------------ #
    # Statistics
    # ------------------------------------------------------------------ #
    def segment_statistics(self, df=None):
        data = self._data if df is None else df
        if data.empty:
            return pd.DataFrame(columns=STAT_COLUMNS)

        stores = data.drop_duplicates(subset=["store_id"])
        total_stores = len(stores)
        store_counts = stores.groupby("segment")["store_id"].nunique()
        amount_totals = data.groupby("segment")["amount"].sum()
        total_amount = float(amount_totals.sum())

        stats = pd.DataFrame(
            {"store_count": store_counts, "amount_total": amount_totals}
        ).fillna(0)
        stats.index.name = "segment"
        stats["store_count_proportion"] = (
            stats["store_count"] / total_stores if total_stores else 0.0
        )
        stats["amount_contribution_proportion"] = (
            stats["amount_total"] / total_amount if total_amount else 0.0
        )
        return stats.reset_index()[STAT_COLUMNS]

    # ------------------------------------------------------------------ #
    # Rendering
    # ------------------------------------------------------------------ #
    def render_table(self, df=None):
        view = self.current_view() if df is None else df
        if view.empty:
            return "No records match the current filters."
        out = view[DISPLAY_COLUMNS].copy()
        out["trans_date"] = pd.to_datetime(out["trans_date"]).dt.strftime("%Y-%m-%d")
        out["monetary"] = out["monetary"].astype(float).round(2)
        header = f"Records: {len(out)} | Stores: {out['store_id'].nunique()}"
        filters = self._filter_description()
        return f"{header} | Filters: {filters}\n" + out.to_string(index=False)

    def render_statistics(self):
        stats = self.segment_statistics(self.current_view())
        if stats.empty:
            return "No segment statistics available."
        out = stats.copy()
        out["store_count_proportion"] = (out["store_count_proportion"] * 100).round(2).astype(str) + "%"
        out["amount_contribution_proportion"] = (
            out["amount_contribution_proportion"] * 100
        ).round(2).astype(str) + "%"
        out["amount_total"] = out["amount_total"].round(2)
        return out.to_string(index=False)

    def _filter_description(self):
        parts = []
        if self._segment_filter is not None:
            parts.append(f"segment={self._segment_filter}")
        if self._date_start is not None and self._date_end is not None:
            parts.append(
                f"dates={self._date_start:%Y-%m-%d}..{self._date_end:%Y-%m-%d}"
            )
        return ", ".join(parts) if parts else "none"

    # ------------------------------------------------------------------ #
    # Interactive session
    # ------------------------------------------------------------------ #
    def run_interactive(self, input_func=input, output_func=print):
        output_func(HELP_TEXT)
        while True:
            try:
                line = input_func("query> ")
            except (EOFError, KeyboardInterrupt):
                output_func("")
                break

            command, _, argument = line.strip().partition(" ")
            command = command.lower()
            argument = argument.strip()

            if command in ("quit", "exit", "q"):
                break
            if command == "":
                continue
            if command == "help":
                output_func(HELP_TEXT)
            elif command == "segment":
                if not argument:
                    output_func("Usage: segment <name>")
                elif not self.filter_by_segment(argument):
                    output_func(
                        f"Unknown segment '{argument}'. Available: {', '.join(self.available_segments())}"
                    )
                else:
                    output_func(self.render_table())
            elif command == "dates":
                parts = argument.split()
                if len(parts) != 2:
                    output_func("Usage: dates <start YYYY-MM-DD> <end YYYY-MM-DD>")
                    continue
                try:
                    self.filter_by_date_range(parts[0], parts[1])
                except ValueError as exc:
                    output_func(f"Error: {exc}")
                    continue
                output_func(self.render_table())
            elif command == "stats":
                output_func(self.render_statistics())
            elif command == "segments":
                output_func("\n".join(self.available_segments()) or "No segments available.")
            elif command == "reset":
                self.clear_filters()
                output_func(self.render_table())
            else:
                output_func(f"Unknown command '{command}'. Type 'help' for the command list.")
