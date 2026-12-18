"""Command-line tabular display, drill-down links and interactive filtering."""

from __future__ import annotations

from typing import Callable, Optional

import pandas as pd

try:
    from data_processor import compute_segment_statistics
except ImportError:  # pragma: no cover - fallback when imported as package
    from src.data_processor import compute_segment_statistics

DISPLAY_COLUMNS = [
    "biz_id",
    "trans_date",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "segment",
    "avg_monthly_amount",
    "value_tag",
    "detail_link",
]
LINK_HEADER = "Data Detail Link"

HELP_TEXT = """Commands:
  segments                  list available segment types
  segment <name>            filter by segment type (e.g. segment High-Value Customer)
  dates <start> <end>       filter by transaction date range (YYYY-MM-DD, inclusive)
  stats                     show segment statistics (store and amount proportions)
  clear                     remove all filters
  show                      show the current filtered table
  help                      show this help
  quit                      exit"""


class DataDisplay:
    """Holds processed transaction data and renders filtered tables."""

    def __init__(self) -> None:
        self._data: pd.DataFrame = pd.DataFrame()
        self._segment: Optional[str] = None
        self._start: Optional[pd.Timestamp] = None
        self._end: Optional[pd.Timestamp] = None

    # ------------------------------------------------------------ loading
    def load_processed_data(self, df: pd.DataFrame) -> None:
        if df is None:
            df = pd.DataFrame()
        data = df.copy()
        if "trans_date" in data.columns:
            data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
            sort_cols = [c for c in ["biz_id", "trans_date"] if c in data.columns]
            if sort_cols:
                data = data.sort_values(sort_cols, kind="mergesort")
        self._data = data.reset_index(drop=True)

    def get_data(self) -> pd.DataFrame:
        return self._data

    # ----------------------------------------------------------- filtering
    def filter_by_segment(self, segment: str, data: Optional[pd.DataFrame] = None) -> pd.DataFrame:
        src = self._data if data is None else data
        if src.empty or "segment" not in src.columns:
            return src.iloc[0:0].copy()
        name = str(segment).strip().strip("\"'").lower()
        mask = src["segment"].astype(str).str.strip().str.lower() == name
        return src[mask].copy()

    def filter_by_date_range(
        self,
        start: Optional[object] = None,
        end: Optional[object] = None,
        data: Optional[pd.DataFrame] = None,
    ) -> pd.DataFrame:
        src = self._data if data is None else data
        if src.empty or "trans_date" not in src.columns:
            return src.iloc[0:0].copy()
        dates = pd.to_datetime(src["trans_date"], errors="coerce")
        mask = pd.Series(True, index=src.index)
        if start is not None:
            mask &= dates >= pd.Timestamp(start)
        if end is not None:
            mask &= dates < pd.Timestamp(end) + pd.Timedelta(days=1)
        return src[mask].copy()

    def set_segment_filter(self, segment: Optional[str]) -> None:
        self._segment = None if not segment else str(segment).strip().strip("\"'")

    def set_date_filter(self, start: Optional[str], end: Optional[str]) -> None:
        s = pd.to_datetime(start) if start else None
        e = pd.to_datetime(end) if end else None
        if s is not None and e is not None and s > e:
            raise ValueError("Start date is after end date.")
        self._start, self._end = s, e

    def clear_filters(self) -> None:
        self._segment = None
        self._start = None
        self._end = None

    def current_view(self) -> pd.DataFrame:
        view = self._data
        if self._segment:
            view = self.filter_by_segment(self._segment, view)
        if self._start is not None or self._end is not None:
            view = self.filter_by_date_range(self._start, self._end, view)
        return view

    def list_segments(self) -> list:
        if self._data.empty or "segment" not in self._data.columns:
            return []
        return sorted(self._data["segment"].dropna().unique().tolist())

    # ----------------------------------------------------------- rendering
    def build_table(self, df: Optional[pd.DataFrame] = None) -> pd.DataFrame:
        src = self.current_view() if df is None else df
        if src is None or src.empty:
            return pd.DataFrame(columns=DISPLAY_COLUMNS).rename(columns={"detail_link": LINK_HEADER})
        view = src.copy()
        view = view.rename(columns={"monetary": "avg_monthly_amount"})
        view["trans_date"] = pd.to_datetime(view["trans_date"]).dt.strftime("%Y-%m-%d")
        if "avg_monthly_amount" in view.columns:
            view["avg_monthly_amount"] = pd.to_numeric(view["avg_monthly_amount"], errors="coerce").round(2)
        for col in DISPLAY_COLUMNS:
            if col not in view.columns:
                view[col] = ""
        table = view[DISPLAY_COLUMNS].reset_index(drop=True)
        return table.rename(columns={"detail_link": LINK_HEADER})

    def render_table(self, df: Optional[pd.DataFrame] = None) -> str:
        table = self.build_table(df)
        if table.empty:
            return "No records match the current filters."
        return table.to_string(index=False)

    def show(self, df: Optional[pd.DataFrame] = None) -> None:
        print(self.render_table(df))
        print(f"Rows: {len(self.build_table(df))}")

    def show_segment_statistics(self) -> None:
        stats = compute_segment_statistics(self._data)
        if stats.empty:
            print("No segment statistics available.")
            return
        table = stats.copy()
        table["store_count_proportion"] = (table["store_count_proportion"] * 100).round(2).astype(str) + "%"
        table["amount_contribution_proportion"] = (
            table["amount_contribution_proportion"] * 100
        ).round(2).astype(str) + "%"
        table["total_amount"] = table["total_amount"].round(2)
        print(table.to_string(index=False))

    # --------------------------------------------------------- interaction
    def run_interactive(
        self,
        input_func: Callable[[str], str] = input,
        output_func: Callable[..., None] = print,
    ) -> None:
        output_func(HELP_TEXT)
        self._print_view(output_func)
        while True:
            try:
                line = input_func("query> ")
            except (EOFError, KeyboardInterrupt):
                output_func("")
                break
            line = (line or "").strip()
            if not line:
                continue
            cmd, _, arg = line.partition(" ")
            cmd = cmd.lower()
            arg = arg.strip()

            if cmd in ("quit", "exit", "q"):
                break
            elif cmd == "help":
                output_func(HELP_TEXT)
            elif cmd == "segments":
                for name in self.list_segments():
                    output_func(f"  {name}")
            elif cmd == "segment":
                if not arg:
                    output_func("Usage: segment <name>")
                else:
                    self.set_segment_filter(arg)
                    self._print_view(output_func)
            elif cmd == "dates":
                parts = arg.split()
                if len(parts) != 2:
                    output_func("Usage: dates <start YYYY-MM-DD> <end YYYY-MM-DD>")
                    continue
                try:
                    self.set_date_filter(parts[0], parts[1])
                except (ValueError, TypeError) as exc:
                    output_func(f"Invalid date range: {exc}")
                    continue
                self._print_view(output_func)
            elif cmd == "stats":
                self.show_segment_statistics()
            elif cmd == "clear":
                self.clear_filters()
                self._print_view(output_func)
            elif cmd == "show":
                self._print_view(output_func)
            else:
                output_func(f"Unknown command: {cmd}. Type 'help' for the command list.")

    def _print_view(self, output_func: Callable[..., None]) -> None:
        view = self.current_view()
        output_func(self.render_table(view))
        output_func(f"Rows: {len(view)}")
