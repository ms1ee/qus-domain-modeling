"""Command-line display, segment statistics and interactive query of processed analytics."""
from __future__ import annotations

from typing import Callable, Optional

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

SEGMENT_ORDER = [
    "High-Value Customer",
    "Important Retention Customer",
    "Important Development Customer",
    "Important Recovery Customer",
    "General Value Customer",
    "General Retained Customer",
    "General New Customer",
    "General Development Customer",
]

HELP_TEXT = """Commands:
  show                      show the current (filtered) table
  segments                  list available segment types
  segment <name>            filter by segment type (no name clears the filter)
  dates <start> <end>       filter by transaction date range, YYYY-MM-DD (use - to skip a side)
  stats                     segment store-count and amount-contribution statistics
  link <row>                print the copyable data detail link of a row
  reset                     clear all filters
  help                      show this help
  quit                      exit"""


class DataDisplay:
    """Holds processed data, applies filters and renders tables."""

    def __init__(self) -> None:
        self.data: Optional[pd.DataFrame] = None
        self.view: Optional[pd.DataFrame] = None
        self.segment_filter: Optional[str] = None
        self.start_date: Optional[pd.Timestamp] = None
        self.end_date: Optional[pd.Timestamp] = None

    # --------------------------------------------------------------- loading
    def load_processed_data(self, df: pd.DataFrame) -> None:
        if df is None:
            raise ValueError("processed data must not be None")
        data = df.copy()
        if "trans_date" in data.columns:
            data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        self.data = data.reset_index(drop=True)
        self.reset_filters()

    def reset_filters(self) -> pd.DataFrame:
        self.segment_filter = None
        self.start_date = None
        self.end_date = None
        return self._refresh()

    def _refresh(self) -> pd.DataFrame:
        self.view = self._apply_filters()
        return self.view

    def _apply_filters(self) -> pd.DataFrame:
        if self.data is None:
            return pd.DataFrame()
        view = self.data
        if self.segment_filter is not None:
            view = view[view["segment"] == self.segment_filter]
        if self.start_date is not None:
            view = view[view["trans_date"] >= self.start_date]
        if self.end_date is not None:
            view = view[view["trans_date"] <= self.end_date]
        return view

    # --------------------------------------------------------------- filters
    def filter_by_segment(self, segment: Optional[str]) -> pd.DataFrame:
        """Filter rows by segment type (case-insensitive). None or empty clears the filter."""
        if segment is None or str(segment).strip() == "":
            self.segment_filter = None
            return self._refresh()
        lookup = {name.lower(): name for name in SEGMENT_ORDER}
        key = str(segment).strip().lower()
        if key not in lookup:
            raise ValueError(f"Unknown segment type: {segment}. Valid types: {', '.join(SEGMENT_ORDER)}")
        self.segment_filter = lookup[key]
        return self._refresh()

    def filter_by_date_range(self, start=None, end=None) -> pd.DataFrame:
        """Filter rows by transaction date range (inclusive). None or '-' skips a side."""
        start_ts = self._parse_date(start)
        end_ts = self._parse_date(end)
        if start_ts is not None and end_ts is not None and start_ts > end_ts:
            raise ValueError("start date must not be later than end date")
        self.start_date = start_ts
        self.end_date = end_ts
        return self._refresh()

    @staticmethod
    def _parse_date(value) -> Optional[pd.Timestamp]:
        if value is None or str(value).strip() in ("", "-"):
            return None
        try:
            return pd.Timestamp(pd.to_datetime(str(value).strip(), format="%Y-%m-%d"))
        except (ValueError, TypeError) as exc:
            raise ValueError(f"Invalid date '{value}', expected YYYY-MM-DD") from exc

    # ------------------------------------------------------------- rendering
    def _sorted_view(self, df: Optional[pd.DataFrame] = None) -> pd.DataFrame:
        data = self.view if df is None else df
        if data is None or data.empty:
            return pd.DataFrame()
        sort_cols = [c for c in ["biz_id", "trans_date"] if c in data.columns]
        if sort_cols:
            data = data.sort_values(sort_cols, na_position="last")
        return data.reset_index(drop=True)

    def format_table(self, df: Optional[pd.DataFrame] = None) -> str:
        data = self._sorted_view(df)
        if data.empty:
            return "No records to display."
        cols = [c for c in DISPLAY_COLUMNS if c in data.columns]
        table = data[cols].copy()
        if "trans_date" in table.columns:
            table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d")
        if "monetary" in table.columns:
            table["monetary"] = pd.to_numeric(table["monetary"], errors="coerce").round(2)
        table.insert(0, "row", range(1, len(table) + 1))
        with pd.option_context("display.max_columns", None,
                               "display.width", 300,
                               "display.max_colwidth", None):
            return table.to_string(index=False)

    def segment_statistics(self, df: Optional[pd.DataFrame] = None) -> pd.DataFrame:
        """Store-count proportion and transaction-amount contribution proportion per segment."""
        data = self.view if df is None else df
        columns = ["segment", "store_count", "store_ratio", "transaction_count",
                   "amount_total", "amount_ratio"]
        if data is None or data.empty:
            return pd.DataFrame(columns=columns)

        total_stores = data["store_id"].nunique()
        total_amount = float(pd.to_numeric(data["amount"], errors="coerce").sum())
        grouped = data.groupby("segment").agg(
            store_count=("store_id", "nunique"),
            transaction_count=("amount", "size"),
            amount_total=("amount", "sum"),
        ).reset_index()
        grouped["store_ratio"] = grouped["store_count"] / total_stores if total_stores else 0.0
        grouped["amount_ratio"] = (
            grouped["amount_total"] / total_amount if total_amount else 0.0
        )
        order = {name: i for i, name in enumerate(SEGMENT_ORDER)}
        grouped["_order"] = grouped["segment"].map(lambda s: order.get(s, len(order)))
        grouped = grouped.sort_values("_order").drop(columns="_order").reset_index(drop=True)
        return grouped[columns]

    def format_stats(self, df: Optional[pd.DataFrame] = None) -> str:
        stats = self.segment_statistics(df)
        if stats.empty:
            return "No statistics available."
        out = stats.copy()
        out["store_ratio"] = (out["store_ratio"] * 100).round(2).astype(str) + "%"
        out["amount_ratio"] = (out["amount_ratio"] * 100).round(2).astype(str) + "%"
        out["amount_total"] = out["amount_total"].round(2)
        with pd.option_context("display.max_columns", None, "display.width", 250):
            return out.to_string(index=False)

    def list_segments(self) -> str:
        return "\n".join(SEGMENT_ORDER)

    def get_detail_link(self, row_number: int) -> str:
        data = self._sorted_view()
        if data.empty:
            raise ValueError("No records in the current view.")
        if row_number < 1 or row_number > len(data):
            raise ValueError(f"Row must be between 1 and {len(data)}.")
        return str(data.iloc[row_number - 1]["detail_link"])

    # ----------------------------------------------------------- interaction
    def run_interactive(self, input_func: Optional[Callable[[str], str]] = None,
                        output: Callable[[str], None] = print) -> None:
        read = input_func if input_func is not None else input
        output(HELP_TEXT)
        output(self.format_table())
        while True:
            try:
                raw = read("query> ")
            except (EOFError, KeyboardInterrupt):
                output("")
                break
            line = raw.strip()
            if not line:
                continue
            parts = line.split(maxsplit=1)
            cmd = parts[0].lower()
            arg = parts[1].strip() if len(parts) > 1 else ""

            try:
                if cmd in ("quit", "exit", "q"):
                    break
                elif cmd == "help":
                    output(HELP_TEXT)
                elif cmd == "show":
                    output(self.format_table())
                elif cmd == "segments":
                    output(self.list_segments())
                elif cmd == "segment":
                    self.filter_by_segment(arg if arg else None)
                    output(self.format_table())
                elif cmd == "dates":
                    tokens = arg.split()
                    if len(tokens) != 2:
                        output("Usage: dates <start YYYY-MM-DD> <end YYYY-MM-DD>")
                        continue
                    self.filter_by_date_range(tokens[0], tokens[1])
                    output(self.format_table())
                elif cmd == "stats":
                    output(self.format_stats())
                elif cmd == "link":
                    try:
                        row = int(arg)
                    except ValueError:
                        output("Usage: link <row number>")
                        continue
                    output(self.get_detail_link(row))
                elif cmd == "reset":
                    self.reset_filters()
                    output(self.format_table())
                else:
                    output(f"Unknown command: {cmd}. Type 'help' for commands.")
            except ValueError as exc:
                output(f"Error: {exc}")
