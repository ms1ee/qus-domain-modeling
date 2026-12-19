"""Command-line display and interactive query of processed store data."""

from __future__ import annotations

from typing import Callable, List, Optional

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

COLUMN_HEADERS = {
    "monetary": "avg_monthly_amount",
    "detail_link": "Data Detail Link",
}

HELP_TEXT = (
    "Commands:\n"
    "  1  show all rows (clears filters)\n"
    "  2  filter by RFM segment type\n"
    "  3  filter by date range (enter: YYYY-MM-DD YYYY-MM-DD, '-' for open end)\n"
    "  4  clear filters\n"
    "  h  show this help\n"
    "  q  quit"
)


class DataDisplay:
    """Shows processed data as a table and supports interactive filtering."""

    def __init__(self) -> None:
        self._data = pd.DataFrame(columns=DISPLAY_COLUMNS)
        self._segment: Optional[str] = None
        self._start: Optional[pd.Timestamp] = None
        self._end: Optional[pd.Timestamp] = None

    # ------------------------------------------------------------ loading
    def load_processed_data(self, df: pd.DataFrame) -> None:
        if df is None:
            raise ValueError("processed data must not be None")
        data = df.copy()
        if "trans_date" in data.columns:
            data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        self._data = data
        self.clear_filters()
        if data.empty:
            print("No processed rows to display.")
            return
        self._print_current()

    # ------------------------------------------------------------ filters
    def clear_filters(self) -> None:
        self._segment = None
        self._start = None
        self._end = None

    def filter_by_segment(self, segment: Optional[str]) -> pd.DataFrame:
        self._segment = segment if segment else None
        view = self.current_view()
        self._print_current()
        return view

    def filter_by_date_range(
        self, start: Optional[pd.Timestamp], end: Optional[pd.Timestamp]
    ) -> pd.DataFrame:
        self._start = pd.Timestamp(start) if start is not None else None
        self._end = pd.Timestamp(end) if end is not None else None
        view = self.current_view()
        self._print_current()
        return view

    def current_view(self) -> pd.DataFrame:
        view = self._data
        if view.empty:
            return view
        if self._segment and "segment" in view.columns:
            view = view[view["segment"] == self._segment]
        if self._start is not None:
            view = view[view["trans_date"] >= self._start]
        if self._end is not None:
            view = view[view["trans_date"] <= self._end]
        sort_cols = [c for c in ["biz_id", "trans_date", "store_id"] if c in view.columns]
        if sort_cols:
            view = view.sort_values(sort_cols, kind="mergesort")
        return view

    # ---------------------------------------------------------- rendering
    def render_table(self, df: pd.DataFrame) -> str:
        if df is None or df.empty:
            return "(no rows)"
        cols = [c for c in DISPLAY_COLUMNS if c in df.columns]
        table = df[cols].copy()
        if "trans_date" in table.columns:
            table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d")
        if "monetary" in table.columns:
            table["monetary"] = table["monetary"].map(
                lambda v: f"{float(v):,.2f}" if pd.notna(v) else ""
            )
        table = table.rename(columns=COLUMN_HEADERS)
        return table.to_string(index=False)

    def _summary(self, view: pd.DataFrame) -> str:
        start = self._start.strftime("%Y-%m-%d") if self._start is not None else "open"
        end = self._end.strftime("%Y-%m-%d") if self._end is not None else "open"
        stores = int(view["store_id"].nunique()) if (not view.empty and "store_id" in view) else 0
        return (
            f"Rows: {len(view)} | Stores: {stores} | "
            f"Segment: {self._segment or 'All'} | Dates: {start} .. {end}"
        )

    def _print_current(self) -> None:
        view = self.current_view()
        print()
        print(self._summary(view))
        print(self.render_table(view))

    # -------------------------------------------------------- interaction
    def _segment_choices(self) -> List[str]:
        if self._data.empty or "segment" not in self._data.columns:
            return []
        return sorted(self._data["segment"].dropna().unique().tolist())

    def _choose_segment(self, input_func: Callable[[str], str], output: Callable[[str], None]) -> Optional[str]:
        choices = self._segment_choices()
        if not choices:
            output("No segment information available.")
            return None
        for idx, name in enumerate(choices, start=1):
            output(f"  {idx}. {name}")
        raw = input_func("segment (number or name, blank to cancel): ").strip()
        if not raw:
            return None
        if raw.isdigit() and 1 <= int(raw) <= len(choices):
            return choices[int(raw) - 1]
        for name in choices:
            if name.lower() == raw.lower():
                return name
        output(f"Unknown segment: {raw}")
        return None

    def _ask_date_range(self, input_func: Callable[[str], str], output: Callable[[str], None]):
        raw = input_func("date range (YYYY-MM-DD YYYY-MM-DD): ").strip()
        parts = raw.split()
        if len(parts) != 2:
            output("Please enter exactly two dates, use '-' for an open end.")
            return None
        values = []
        for part in parts:
            if part == "-":
                values.append(None)
                continue
            try:
                values.append(pd.to_datetime(part, format="%Y-%m-%d"))
            except (ValueError, TypeError):
                output(f"Invalid date: {part}")
                return None
        return values[0], values[1]

    def interactive_session(
        self,
        input_func: Callable[[str], str] = input,
        output: Callable[[str], None] = print,
    ) -> None:
        output(HELP_TEXT)
        while True:
            try:
                choice = input_func("query> ").strip().lower()
            except (EOFError, KeyboardInterrupt):
                output("")
                break
            if choice in ("q", "quit", "exit"):
                break
            if choice in ("h", "help", "?"):
                output(HELP_TEXT)
            elif choice in ("1", "all"):
                self.clear_filters()
                self._print_current()
            elif choice in ("4", "reset"):
                self.clear_filters()
                self._print_current()
            elif choice == "2":
                segment = self._choose_segment(input_func, output)
                if segment:
                    self.filter_by_segment(segment)
            elif choice == "3":
                dates = self._ask_date_range(input_func, output)
                if dates is not None:
                    self.filter_by_date_range(dates[0], dates[1])
            elif choice == "":
                continue
            else:
                output("Unknown command. Type 'h' for help.")
