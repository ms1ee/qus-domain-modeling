"""Command-line display and interactive querying of processed store data."""

import pandas as pd

from data_processor import SEGMENT_BY_CODE

DISPLAY_COLUMN_MAP = {
    "biz_id": "Business Group",
    "trans_date": "Trans Date",
    "store_id": "Store ID",
    "brand_name": "Brand",
    "org_path": "Org Structure",
    "private_domain_type": "Private Domain Type",
    "segment": "RFM Segment",
    "monetary": "Avg Monthly Amount",
    "value_tag": "Value Tag",
    "detail_link": "Data Detail Link",
}

VALID_SEGMENTS = list(SEGMENT_BY_CODE.values())


class DataDisplay:
    """Presents processed results as tables and supports interactive queries."""

    def __init__(self):
        self.processed_df = None
        self.current_df = None
        self._segment = None
        self._start = None
        self._end = None

    # ------------------------------------------------------------------
    # Loading and filtering
    # ------------------------------------------------------------------
    def load_processed_data(self, df):
        if df is None:
            raise ValueError("No processed data provided")
        self.processed_df = df.copy().reset_index(drop=True)
        self._segment = None
        self._start = None
        self._end = None
        self._apply_filters()

    def _ensure_loaded(self):
        if self.processed_df is None:
            raise RuntimeError("No processed data loaded. Call load_processed_data() first.")

    def _apply_filters(self):
        self._ensure_loaded()
        df = self.processed_df
        if self._segment is not None:
            df = df[df["segment"] == self._segment]
        if self._start is not None:
            df = df[pd.to_datetime(df["trans_date"]) >= self._start]
        if self._end is not None:
            df = df[pd.to_datetime(df["trans_date"]) < self._end + pd.Timedelta(days=1)]
        self.current_df = df.copy()
        return self.current_df

    def filter_by_segment(self, segment):
        """Filter by RFM segment name (case-insensitive)."""
        self._ensure_loaded()
        target = str(segment).strip().lower()
        matched = [s for s in VALID_SEGMENTS if s.lower() == target]
        if not matched:
            raise ValueError(
                f"Unknown segment '{segment}'. Valid segments: {', '.join(VALID_SEGMENTS)}"
            )
        self._segment = matched[0]
        return self._apply_filters()

    def filter_by_date_range(self, start=None, end=None):
        """Filter transactions to the inclusive date range [start, end]."""
        self._ensure_loaded()
        start_ts = self._parse_date(start, "start")
        end_ts = self._parse_date(end, "end")
        if start_ts is not None and end_ts is not None and start_ts > end_ts:
            raise ValueError("Start date must not be after end date")
        self._start = start_ts
        self._end = end_ts
        return self._apply_filters()

    @staticmethod
    def _parse_date(value, label):
        if value is None or str(value).strip() == "":
            return None
        try:
            return pd.to_datetime(str(value).strip(), format="%Y-%m-%d")
        except (ValueError, TypeError):
            raise ValueError(f"Invalid {label} date '{value}', expected YYYY-MM-DD")

    def reset_filters(self):
        self._ensure_loaded()
        self._segment = None
        self._start = None
        self._end = None
        return self._apply_filters()

    # ------------------------------------------------------------------
    # Tables
    # ------------------------------------------------------------------
    def build_table(self, df=None):
        self._ensure_loaded()
        src = self.current_df if df is None else df
        if src is None or src.empty:
            return pd.DataFrame(columns=list(DISPLAY_COLUMN_MAP.values()))

        ordered = src.sort_values(["biz_id", "trans_date"]).copy()
        cols = [c for c in DISPLAY_COLUMN_MAP if c in ordered.columns]
        table = ordered[cols].copy()
        table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d")
        if "monetary" in table.columns:
            table["monetary"] = pd.to_numeric(table["monetary"], errors="coerce").round(2)
        return table.rename(columns=DISPLAY_COLUMN_MAP).reset_index(drop=True)

    def render_table(self, df=None):
        table = self.build_table(df)
        if table.empty:
            return "No records match the current filters."
        with pd.option_context(
            "display.max_columns", None,
            "display.width", 400,
            "display.max_colwidth", None,
        ):
            return table.to_string(index=False)

    def display_table(self, df=None):
        print(self.render_table(df))

    # ------------------------------------------------------------------
    # Segment statistics
    # ------------------------------------------------------------------
    def segment_statistics(self, df=None):
        """Store-count and amount-contribution proportions per segment."""
        self._ensure_loaded()
        src = self.current_df if df is None else df
        columns = ["segment", "store_count", "store_share_pct", "amount", "amount_share_pct"]
        if src is None or src.empty:
            return pd.DataFrame(columns=columns)

        store_seg = src.groupby("store_id")["segment"].first()
        store_count = store_seg.groupby(store_seg).size()
        amount = src.groupby("segment")["amount"].sum()

        total_stores = store_count.sum()
        total_amount = amount.sum()
        index = store_count.index.union(amount.index)
        stats = pd.DataFrame(index=index)
        stats["store_count"] = store_count.reindex(index).fillna(0).astype(int)
        stats["store_share_pct"] = (
            stats["store_count"] / total_stores * 100 if total_stores else 0.0
        ).round(2)
        stats["amount"] = amount.reindex(index).fillna(0.0).round(2)
        stats["amount_share_pct"] = (
            stats["amount"] / total_amount * 100 if total_amount else 0.0
        ).round(2)
        stats = stats.sort_values("amount_share_pct", ascending=False).reset_index()
        stats = stats.rename(columns={"index": "segment"})
        return stats[columns]

    def display_segment_statistics(self):
        stats = self.segment_statistics()
        print("\nSegment statistics:")
        if stats.empty:
            print("No records match the current filters.")
            return
        with pd.option_context("display.width", 300):
            print(stats.to_string(index=False))

    # ------------------------------------------------------------------
    # Interactive mode
    # ------------------------------------------------------------------
    def _print_help(self):
        print("Commands:")
        print("  show                              show the current filtered table")
        print("  segments                          show segment statistics")
        print("  segment-list                      list valid segment names")
        print("  segment <name>                    filter by RFM segment")
        print("  dates <YYYY-MM-DD> <YYYY-MM-DD>   filter by inclusive date range")
        print("  reset                             clear all filters")
        print("  help                              show this help")
        print("  quit                              exit")

    def run_interactive(self):
        self._ensure_loaded()
        print("Interactive query mode. Type 'help' for commands.")
        while True:
            try:
                line = input("query> ")
            except (EOFError, KeyboardInterrupt):
                print()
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
                    self._print_help()
                elif cmd == "show":
                    self.display_table()
                elif cmd == "segments":
                    self.display_segment_statistics()
                elif cmd == "segment-list":
                    for name in VALID_SEGMENTS:
                        print(name)
                elif cmd == "segment":
                    if not arg:
                        raise ValueError("Usage: segment <name>")
                    self.filter_by_segment(arg)
                    self.display_table()
                elif cmd == "dates":
                    args = arg.split()
                    if len(args) != 2:
                        raise ValueError("Usage: dates <YYYY-MM-DD> <YYYY-MM-DD>")
                    self.filter_by_date_range(args[0], args[1])
                    self.display_table()
                elif cmd == "reset":
                    self.reset_filters()
                    self.display_table()
                else:
                    print(f"Unknown command '{cmd}'. Type 'help' for commands.")
            except ValueError as exc:
                print(f"Error: {exc}")
