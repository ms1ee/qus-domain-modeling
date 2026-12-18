"""Command-line display and interactive query for processed store data."""

import pandas as pd

from data_processor import SEGMENT_NAMES


# Column order follows the PRD: store ID, brand, organizational structure,
# private domain type, RFM segment, average monthly amount, value tag, and
# finally the data detail link. Original column names are preserved.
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

REQUIRED_COLUMNS = [
    "biz_id",
    "trans_date",
    "store_id",
    "amount",
    "segment",
    "monetary",
    "value_tag",
    "detail_link",
]

HELP_TEXT = (
    "Commands:\n"
    "  segment <name>          filter by RFM segment (e.g. segment High-Value Customer)\n"
    "  segment all             clear segment filter\n"
    "  dates <start> <end>     filter by transaction date range (YYYY-MM-DD)\n"
    "  dates all               clear date filter\n"
    "  stats                   show segment statistics\n"
    "  show                    re-display the current filtered table\n"
    "  help                    show this help\n"
    "  quit                    exit"
)


class DataDisplay:
    """Holds processed data and renders filtered tables."""

    def __init__(self):
        self._data = pd.DataFrame()

    def load_processed_data(self, df):
        if df is None:
            raise ValueError("No processed data provided")
        missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
        if missing:
            raise ValueError(f"Processed data is missing columns: {missing}")
        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        self._data = data.reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # Filters
    # ------------------------------------------------------------------ #
    @staticmethod
    def resolve_segment(name):
        """Return canonical segment name (case-insensitive) or None."""
        if name is None:
            return None
        target = name.strip().lower()
        for seg in SEGMENT_NAMES:
            if seg.lower() == target:
                return seg
        return None

    def filter_by_segment(self, df, segment):
        if segment is None or df is None or df.empty:
            return df
        return df[df["segment"] == segment]

    def filter_by_date_range(self, df, start=None, end=None):
        if df is None or df.empty:
            return df
        out = df
        if start is not None:
            out = out[out["trans_date"] >= pd.Timestamp(start)]
        if end is not None:
            out = out[out["trans_date"] <= pd.Timestamp(end)]
        return out

    # ------------------------------------------------------------------ #
    # Statistics
    # ------------------------------------------------------------------ #
    def segment_statistics(self):
        """Store count and transaction amount contribution per segment."""
        cols = ["segment", "store_count", "store_ratio", "amount_sum", "amount_ratio"]
        data = self._data
        if data.empty:
            return pd.DataFrame(columns=cols)

        total_stores = data["store_id"].nunique()
        total_amount = float(data["amount"].sum())

        grp = (
            data.groupby("segment")
            .agg(
                store_count=("store_id", "nunique"),
                amount_sum=("amount", "sum"),
            )
            .reset_index()
        )
        grp["store_ratio"] = (grp["store_count"] / total_stores).round(4)
        if total_amount > 0:
            grp["amount_ratio"] = (grp["amount_sum"] / total_amount).round(4)
        else:
            grp["amount_ratio"] = 0.0
        grp["amount_sum"] = grp["amount_sum"].round(2)
        return grp.sort_values("store_count", ascending=False).reset_index(drop=True)[cols]

    # ------------------------------------------------------------------ #
    # Rendering
    # ------------------------------------------------------------------ #
    def format_table(self, df=None):
        data = self._data if df is None else df
        if data is None or data.empty:
            return "No records match the current filters."

        view = data.sort_values(["biz_id", "trans_date"], kind="mergesort")
        cols = [c for c in DISPLAY_COLUMNS if c in view.columns]
        out = view[cols].copy()
        out["trans_date"] = pd.to_datetime(out["trans_date"]).dt.strftime("%Y-%m-%d")
        return out.to_string(index=False)

    def show(self, df=None, output_func=print):
        data = self._data if df is None else df
        count = 0 if data is None else len(data)
        output_func(self.format_table(data))
        output_func(f"Rows: {count}")

    def format_statistics(self):
        stats = self.segment_statistics()
        if stats.empty:
            return "No statistics available."
        return stats.to_string(index=False)

    # ------------------------------------------------------------------ #
    # Interactive query
    # ------------------------------------------------------------------ #
    def run_interactive(self, input_func=input, output_func=print,
                        segment=None, start=None, end=None):
        seg = self.resolve_segment(segment) if segment else None
        start_ts = pd.Timestamp(start) if start else None
        end_ts = pd.Timestamp(end) if end else None

        output_func(HELP_TEXT)
        self._render_view(seg, start_ts, end_ts, output_func)

        while True:
            try:
                line = input_func("query> ")
            except (EOFError, KeyboardInterrupt):
                output_func("")
                break

            if line is None:
                break
            cmd, _, arg = line.strip().partition(" ")
            cmd = cmd.lower()
            arg = arg.strip()

            if cmd in ("quit", "exit", "q"):
                break
            elif cmd == "":
                pass
            elif cmd == "help":
                output_func(HELP_TEXT)
                continue
            elif cmd == "stats":
                output_func(self.format_statistics())
                continue
            elif cmd == "segment":
                if arg == "" or arg.lower() == "all":
                    seg = None
                else:
                    resolved = self.resolve_segment(arg)
                    if resolved is None:
                        output_func(f"Unknown segment '{arg}'. Options: {', '.join(SEGMENT_NAMES)}")
                        continue
                    seg = resolved
            elif cmd == "dates":
                parts = arg.split()
                if not parts or parts[0].lower() == "all":
                    start_ts, end_ts = None, None
                elif len(parts) == 2:
                    try:
                        start_ts = pd.Timestamp(parts[0])
                        end_ts = pd.Timestamp(parts[1])
                    except (ValueError, TypeError):
                        output_func("Invalid date format. Use YYYY-MM-DD.")
                        continue
                    if start_ts > end_ts:
                        output_func("Start date must not be later than end date.")
                        continue
                else:
                    output_func("Usage: dates <start YYYY-MM-DD> <end YYYY-MM-DD> | dates all")
                    continue
            elif cmd == "show":
                pass
            else:
                output_func(f"Unknown command '{cmd}'. Type 'help' for options.")
                continue

            self._render_view(seg, start_ts, end_ts, output_func)

        return None

    def _render_view(self, segment, start_ts, end_ts, output_func):
        view = self.filter_by_segment(self._data, segment)
        view = self.filter_by_date_range(view, start_ts, end_ts)
        filters = [f"segment={segment or 'all'}"]
        if start_ts is not None or end_ts is not None:
            s = start_ts.strftime("%Y-%m-%d") if start_ts is not None else "-inf"
            e = end_ts.strftime("%Y-%m-%d") if end_ts is not None else "+inf"
            filters.append(f"dates={s}..{e}")
        else:
            filters.append("dates=all")
        output_func("Filters: " + ", ".join(filters))
        self.show(view, output_func=output_func)
