"""Command-line tabular display and interactive query for processed store data."""

from __future__ import annotations

from typing import Callable, List, Optional

import pandas as pd

HELP_TEXT = """Commands:
  help                      show this help
  show                      show the current filtered table
  segments                  list available RFM segment types
  stats                     show segment store-count and amount-contribution proportions
  segment <name>            filter rows by segment type (e.g. segment High-Value Customer)
  dates <start> <end>       filter by transaction date range, YYYY-MM-DD (inclusive)
  links                     print the data detail links of the current view
  reset                     clear all filters
  quit                      exit"""


class DataDisplay:
    """Presents processed high-value store transactions as tables and supports filtering."""

    DISPLAY_COLUMNS: List[str] = [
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
    HEADERS = {
        "biz_id": "Business Group",
        "trans_date": "Trans Date",
        "store_id": "Store ID",
        "brand_name": "Brand",
        "org_path": "Org Structure",
        "private_domain_type": "Private Domain",
        "segment": "RFM Segment",
        "monetary": "Avg Monthly Amount",
        "value_tag": "Value Tag",
        "detail_link": "Data Detail Link",
    }
    STATS_COLUMNS = [
        "segment",
        "store_count",
        "store_count_proportion",
        "amount",
        "amount_contribution_proportion",
    ]

    def __init__(self) -> None:
        self._data: pd.DataFrame = pd.DataFrame()
        self._segment_filter: Optional[str] = None
        self._start: Optional[pd.Timestamp] = None
        self._end: Optional[pd.Timestamp] = None

    # ----------------------------------------------------------------- loading
    def load_processed_data(self, df: pd.DataFrame) -> None:
        """Load processed data, then display the tabular result."""
        if not isinstance(df, pd.DataFrame):
            raise TypeError("load_processed_data expects a pandas DataFrame")
        data = df.copy()
        if "trans_date" in data.columns:
            data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        sort_cols = [c for c in ("biz_id", "trans_date", "store_id") if c in data.columns]
        if sort_cols and not data.empty:
            data = data.sort_values(sort_cols, kind="mergesort")
        self._data = data.reset_index(drop=True)
        self.reset_filters()
        self.show()

    # ---------------------------------------------------------------- filters
    def filter_by_segment(self, segment: Optional[str]) -> pd.DataFrame:
        self._segment_filter = segment.strip() if segment and segment.strip() else None
        return self.current_view()

    def filter_by_date_range(self, start=None, end=None) -> pd.DataFrame:
        start_ts = pd.to_datetime(start) if start else None
        end_ts = pd.to_datetime(end) if end else None
        if start_ts is not None and end_ts is not None and start_ts > end_ts:
            raise ValueError("start date must not be later than end date")
        self._start = start_ts
        self._end = end_ts
        return self.current_view()

    def reset_filters(self) -> pd.DataFrame:
        self._segment_filter = None
        self._start = None
        self._end = None
        return self.current_view()

    def current_view(self) -> pd.DataFrame:
        view = self._data
        if view.empty:
            return view.copy()
        if self._segment_filter and "segment" in view.columns:
            view = view[view["segment"].astype(str).str.lower() == self._segment_filter.lower()]
        if self._start is not None and "trans_date" in view.columns:
            view = view[view["trans_date"] >= self._start]
        if self._end is not None and "trans_date" in view.columns:
            view = view[view["trans_date"] < self._end + pd.Timedelta(days=1)]
        return view.reset_index(drop=True)

    def segments(self) -> List[str]:
        if self._data.empty or "segment" not in self._data.columns:
            return []
        return sorted(self._data["segment"].dropna().unique().tolist())

    def _match_segment(self, name: str) -> Optional[str]:
        for seg in self.segments():
            if seg.lower() == name.strip().lower():
                return seg
        return None

    # ------------------------------------------------------------- statistics
    def segment_statistics(self) -> pd.DataFrame:
        """Store-count and amount-contribution proportions per segment type (full dataset)."""
        if self._data.empty or "segment" not in self._data.columns:
            return pd.DataFrame(columns=self.STATS_COLUMNS)
        data = self._data
        total_stores = data["store_id"].nunique()
        total_amount = float(pd.to_numeric(data["amount"], errors="coerce").sum())
        grouped = (
            data.assign(amount=pd.to_numeric(data["amount"], errors="coerce"))
            .groupby("segment")
            .agg(store_count=("store_id", "nunique"), amount=("amount", "sum"))
            .reset_index()
        )
        grouped["store_count_proportion"] = grouped["store_count"] / total_stores if total_stores else 0.0
        grouped["amount_contribution_proportion"] = (
            grouped["amount"] / total_amount if total_amount > 0 else 0.0
        )
        grouped = grouped.sort_values("store_count", ascending=False)
        return grouped[self.STATS_COLUMNS].reset_index(drop=True)

    # ---------------------------------------------------------------- display
    def format_table(self, df: Optional[pd.DataFrame] = None) -> str:
        view = self.current_view() if df is None else df
        if view.empty:
            return "No records match the current filters."
        cols = [c for c in self.DISPLAY_COLUMNS if c in view.columns]
        table = view[cols].copy()
        if "trans_date" in table.columns:
            table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d")
        if "monetary" in table.columns:
            table["monetary"] = table["monetary"].map(
                lambda v: f"{float(v):,.2f}" if pd.notna(v) else "-"
            )
        table = table.rename(columns=self.HEADERS)
        with pd.option_context("display.max_colwidth", None, "display.width", 300):
            return table.to_string(index=False)

    def show(self, df: Optional[pd.DataFrame] = None, output: Callable[[str], None] = print) -> None:
        view = self.current_view() if df is None else df
        filters = []
        if self._segment_filter:
            filters.append(f"segment={self._segment_filter}")
        if self._start is not None:
            filters.append(f"from={self._start:%Y-%m-%d}")
        if self._end is not None:
            filters.append(f"to={self._end:%Y-%m-%d}")
        filter_text = ", ".join(filters) if filters else "none"
        output(f"Filters: {filter_text} | Rows: {len(view)}")
        output(self.format_table(view))

    def show_segment_statistics(self, output: Callable[[str], None] = print) -> None:
        stats = self.segment_statistics()
        if stats.empty:
            output("No segment statistics available.")
            return
        printable = stats.copy()
        printable["store_count_proportion"] = printable["store_count_proportion"].map(lambda v: f"{v:.2%}")
        printable["amount"] = printable["amount"].map(lambda v: f"{v:,.2f}")
        printable["amount_contribution_proportion"] = printable["amount_contribution_proportion"].map(
            lambda v: f"{v:.2%}"
        )
        output("Segment statistics:")
        output(printable.to_string(index=False))

    # ----------------------------------------------------------- interactive
    def run_interactive(
        self,
        input_func: Callable[[str], str] = input,
        output: Callable[[str], None] = print,
    ) -> None:
        output(HELP_TEXT)
        self.show(output=output)
        while True:
            try:
                raw = input_func("query> ")
            except (EOFError, KeyboardInterrupt):
                output("")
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
                    output(HELP_TEXT)
                elif cmd == "show":
                    self.show(output=output)
                elif cmd == "segments":
                    segs = self.segments()
                    output("\n".join(segs) if segs else "No segments available.")
                elif cmd == "stats":
                    self.show_segment_statistics(output=output)
                elif cmd == "segment":
                    if not arg:
                        output("Usage: segment <name>")
                        continue
                    name = self._match_segment(arg)
                    if name is None:
                        output(f"Unknown segment '{arg}'. Use 'segments' to list valid names.")
                        continue
                    self.filter_by_segment(name)
                    self.show(output=output)
                elif cmd == "dates":
                    parts = arg.split()
                    if len(parts) != 2:
                        output("Usage: dates <YYYY-MM-DD> <YYYY-MM-DD>")
                        continue
                    self.filter_by_date_range(parts[0], parts[1])
                    self.show(output=output)
                elif cmd == "reset":
                    self.reset_filters()
                    self.show(output=output)
                elif cmd == "links":
                    view = self.current_view()
                    if view.empty or "detail_link" not in view.columns:
                        output("No links in the current view.")
                    else:
                        for link in view["detail_link"].tolist():
                            output(str(link))
                else:
                    output(f"Unknown command '{cmd}'. Type 'help' for the list of commands.")
            except (ValueError, TypeError) as exc:
                output(f"Error: {exc}")
