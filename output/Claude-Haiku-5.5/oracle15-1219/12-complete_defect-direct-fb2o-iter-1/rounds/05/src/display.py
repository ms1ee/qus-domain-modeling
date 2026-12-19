"""Command-line tabular display and interactive filtering of processed results."""
from __future__ import annotations

from typing import Optional
from urllib.parse import quote

import pandas as pd

from data_processor import SEGMENT_NAMES, DETAIL_LINK_BASE


HELP_TEXT = """Commands:
  help                         show this help
  table | show                 show the current filtered table
  segments                     show segment statistics (store and amount proportions)
  segment <name>               filter by segment type (e.g. High-Value Customer)
  segment all                  remove segment filter
  dates <start> <end>          filter by transaction date range (YYYY-MM-DD)
  clear                        remove all filters
  link <row>                   print the copyable Data Detail Link of a row
  quit | exit                  leave the tool"""

LINK_COLUMN = "Data Detail Link"


class DataDisplay:
    """Presents processed transaction data as tables with filters and detail links."""

    TABLE_COLUMNS = [
        "biz_id", "trans_date", "store_id", "brand_name", "org_path",
        "private_domain_type", "segment", "avg_monthly_amount", "value_tag",
        LINK_COLUMN,
    ]
    DEFAULTS = {
        "biz_id": "Unknown",
        "store_id": "Unknown",
        "brand_name": "Unknown Brand",
        "org_path": "Unknown",
        "private_domain_type": "Unknown",
        "segment": "Unknown",
        "value_tag": "Unknown",
        "amount": 0.0,
        "monetary": float("nan"),
    }

    def __init__(self):
        self._df: Optional[pd.DataFrame] = None
        self._segment: Optional[str] = None
        self._date_range: Optional[tuple] = None

    @staticmethod
    def _build_link(row) -> str:
        date_text = pd.Timestamp(row["trans_date"]).strftime("%Y-%m-%d")
        return (
            DETAIL_LINK_BASE
            + "?store_key=" + quote(str(row.get("store_key", "")), safe="")
            + "&store_id=" + quote(str(row["store_id"]), safe="")
            + "&biz_id=" + quote(str(row["biz_id"]), safe="")
            + "&trans_date=" + date_text
        )

    def load_processed_data(self, df: pd.DataFrame):
        """Load processed transaction rows; missing optional fields get defaults."""
        if df is None:
            raise ValueError("processed data is None")
        data = df.copy()
        for col, default in self.DEFAULTS.items():
            if col not in data.columns:
                data[col] = default
        if "trans_date" not in data.columns:
            raise ValueError("processed data is missing column: trans_date")
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        if "amount" in data.columns:
            data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        if LINK_COLUMN not in data.columns:
            if "detail_link" in data.columns:
                data[LINK_COLUMN] = data["detail_link"]
            else:
                data[LINK_COLUMN] = data.apply(self._build_link, axis=1)
        if "avg_monthly_amount" not in data.columns:
            data["avg_monthly_amount"] = data["monetary"]
        self._df = data.sort_values(["biz_id", "trans_date"]).reset_index(drop=True)
        self._segment = None
        self._date_range = None

    def _ensure_loaded(self):
        if self._df is None:
            raise ValueError("No processed data loaded.")

    def _current(self) -> pd.DataFrame:
        self._ensure_loaded()
        data = self._df
        if self._segment is not None:
            data = data[data["segment"] == self._segment]
        if self._date_range is not None:
            start, end = self._date_range
            data = data[(data["trans_date"] >= start) & (data["trans_date"] < end)]
        return data.copy()

    def get_table(self, df: Optional[pd.DataFrame] = None) -> pd.DataFrame:
        """Tabular view ordered by business group and transaction date; link column last."""
        source = self._current() if df is None else df
        if source.empty:
            return pd.DataFrame(columns=self.TABLE_COLUMNS)
        table = source.sort_values(["biz_id", "trans_date"]).copy()
        table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d")
        if "avg_monthly_amount" not in table.columns:
            table["avg_monthly_amount"] = table["monetary"]
        return table[self.TABLE_COLUMNS].reset_index(drop=True)

    def get_filtered_table(self) -> pd.DataFrame:
        return self.get_table(self._current())

    def _resolve_segment(self, name: str) -> str:
        lookup = {s.lower(): s for s in SEGMENT_NAMES}
        key = name.strip().lower()
        if key not in lookup:
            raise ValueError(
                f"unknown segment '{name}'. Valid: {', '.join(SEGMENT_NAMES)}"
            )
        return lookup[key]

    def filter_by_segment(self, segment: Optional[str]) -> pd.DataFrame:
        """Filter by segment type; None or 'all' clears the segment filter."""
        self._ensure_loaded()
        if segment is None or segment.strip().lower() in ("", "all"):
            self._segment = None
        else:
            self._segment = self._resolve_segment(segment)
        return self._current()

    def filter_by_date_range(self, start, end) -> pd.DataFrame:
        """Filter by inclusive transaction date range."""
        self._ensure_loaded()
        try:
            start_ts = pd.Timestamp(start).normalize()
            end_ts = pd.Timestamp(end).normalize()
        except (ValueError, TypeError) as exc:
            raise ValueError(f"invalid date: {exc}") from exc
        if start_ts > end_ts:
            raise ValueError("start date is after end date")
        self._date_range = (start_ts, end_ts + pd.Timedelta(days=1))
        return self._current()

    def clear_filters(self):
        self._segment = None
        self._date_range = None

    def segment_statistics(self) -> pd.DataFrame:
        """Store count and transaction amount proportions per segment type."""
        self._ensure_loaded()
        data = self._df
        total_stores = data["store_id"].nunique()
        total_amount = float(data["amount"].sum())
        rows = []
        for name in SEGMENT_NAMES:
            sub = data[data["segment"] == name]
            store_count = int(sub["store_id"].nunique())
            amount = float(sub["amount"].sum())
            rows.append({
                "segment": name,
                "store_count": store_count,
                "store_ratio_pct": round(store_count / total_stores * 100, 2) if total_stores else 0.0,
                "total_amount": round(amount, 2),
                "amount_ratio_pct": round(amount / total_amount * 100, 2) if total_amount else 0.0,
            })
        return pd.DataFrame(rows)

    @staticmethod
    def render(df: pd.DataFrame) -> str:
        if df is None or df.empty:
            return "No records match the current filters."
        return df.to_string(index=False)

    def _emit_table(self, output_func):
        table = self.get_filtered_table()
        seg = self._segment or "all"
        dr = "all dates"
        if self._date_range is not None:
            s, e = self._date_range
            dr = f"{s:%Y-%m-%d} to {(e - pd.Timedelta(days=1)):%Y-%m-%d}"
        output_func(f"Segment: {seg} | Dates: {dr} | Records: {len(table)}")
        output_func(self.render(table))

    def run_interactive(self, input_func=input, output_func=print):
        """Interactive command loop with real-time filtered table updates."""
        self._ensure_loaded()
        output_func(HELP_TEXT)
        self._emit_table(output_func)
        while True:
            try:
                raw = input_func("store-analytics> ")
            except (EOFError, KeyboardInterrupt):
                output_func("")
                break
            raw = (raw or "").strip()
            if not raw:
                continue
            cmd, _, arg = raw.partition(" ")
            cmd = cmd.lower()
            arg = arg.strip()
            try:
                if cmd in ("quit", "exit", "q"):
                    break
                elif cmd == "help":
                    output_func(HELP_TEXT)
                elif cmd in ("table", "show"):
                    self._emit_table(output_func)
                elif cmd == "segments":
                    output_func(self.render(self.segment_statistics()))
                elif cmd == "segment":
                    if not arg:
                        raise ValueError("usage: segment <name> (or 'segment all')")
                    self.filter_by_segment(arg)
                    self._emit_table(output_func)
                elif cmd == "dates":
                    parts = arg.split()
                    if len(parts) != 2:
                        raise ValueError("usage: dates <start YYYY-MM-DD> <end YYYY-MM-DD>")
                    self.filter_by_date_range(parts[0], parts[1])
                    self._emit_table(output_func)
                elif cmd == "clear":
                    self.clear_filters()
                    self._emit_table(output_func)
                elif cmd == "link":
                    if not arg.isdigit():
                        raise ValueError("usage: link <row number>")
                    table = self.get_filtered_table()
                    idx = int(arg)
                    if idx < 0 or idx >= len(table):
                        raise ValueError(f"row {idx} is out of range")
                    output_func(table.loc[idx, LINK_COLUMN])
                else:
                    output_func(f"Unknown command '{cmd}'. Type 'help' for commands.")
            except ValueError as exc:
                output_func(f"Error: {exc}")
        output_func("Goodbye.")
