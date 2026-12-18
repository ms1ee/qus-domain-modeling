"""Command-line tabular display and interactive query for processed store data."""

from __future__ import annotations

from typing import Callable, List, Optional

import pandas as pd


HELP_TEXT = """Commands:
  table                      show the table with the current filters
  segments                   list available RFM segment types
  segment <name>             filter by segment type (use 'segment clear' to reset)
  dates <start> <end>        filter by transaction date range, YYYY-MM-DD (use 'dates clear' to reset)
  stats                      show segment statistics (store count and amount proportions)
  reset                      clear all filters
  help                       show this help
  quit                       exit"""


class DataDisplay:
    """Holds processed data, applies filters and renders tables."""

    SEGMENT_ORDER: List[str] = [
        "High-Value Customer",
        "Important Retention Customer",
        "Important Development Customer",
        "Important Recovery Customer",
        "General Value Customer",
        "General Retained Customer",
        "General Development Customer",
        "General New Customer",
    ]

    # (source column, displayed header). The detail link is the last column.
    TABLE_COLUMNS = [
        ("biz_id", "biz_id"),
        ("trans_date", "trans_date"),
        ("store_id", "store_id"),
        ("brand_name", "brand_name"),
        ("org_path", "org_path"),
        ("private_domain_type", "private_domain_type"),
        ("segment", "rfm_segment"),
        ("monetary", "avg_monthly_amount"),
        ("value_tag", "value_tag"),
        ("detail_link", "Data Detail Link"),
    ]

    def __init__(self):
        self._data: Optional[pd.DataFrame] = None
        self._segment: Optional[str] = None
        self._start: Optional[pd.Timestamp] = None
        self._end: Optional[pd.Timestamp] = None

    # ------------------------------------------------------------------ #
    # loading and filtering
    # ------------------------------------------------------------------ #
    def load_processed_data(self, df: pd.DataFrame):
        """Load processed data and display the tabular result."""
        if df is None:
            raise ValueError("processed data must not be None")
        data = df.copy()
        if "trans_date" in data.columns:
            data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        self._data = data.reset_index(drop=True)
        self.reset_filters()
        print(self._status_line())
        print(self.render_table())

    def _check_loaded(self):
        if self._data is None:
            raise RuntimeError("No processed data loaded. Call load_processed_data() first.")

    def reset_filters(self):
        self._segment = None
        self._start = None
        self._end = None

    def filter_by_segment(self, segment: Optional[str]) -> pd.DataFrame:
        """Set the segment filter (None clears it) and return filtered rows."""
        self._check_loaded()
        self._segment = segment
        return self.get_filtered_data()

    def filter_by_date_range(self, start=None, end=None) -> pd.DataFrame:
        """Set the transaction date range (inclusive) and return filtered rows."""
        self._check_loaded()
        self._start = pd.to_datetime(start) if start not in (None, "") else None
        self._end = pd.to_datetime(end).normalize() if end not in (None, "") else None
        return self.get_filtered_data()

    def get_filtered_data(self) -> pd.DataFrame:
        self._check_loaded()
        df = self._data
        mask = pd.Series(True, index=df.index)
        if self._segment is not None and "segment" in df.columns:
            mask &= df["segment"] == self._segment
        if self._start is not None and "trans_date" in df.columns:
            mask &= df["trans_date"] >= self._start
        if self._end is not None and "trans_date" in df.columns:
            mask &= df["trans_date"] < self._end + pd.Timedelta(days=1)
        return df[mask].copy()

    def available_segments(self) -> List[str]:
        self._check_loaded()
        present = []
        if "segment" in self._data.columns:
            present = [s for s in self._data["segment"].dropna().unique().tolist()]
        ordered = [s for s in self.SEGMENT_ORDER if s in present]
        extra = [s for s in present if s not in self.SEGMENT_ORDER]
        return ordered + sorted(extra)

    # ------------------------------------------------------------------ #
    # tables and statistics
    # ------------------------------------------------------------------ #
    def get_table(self) -> pd.DataFrame:
        df = self.get_filtered_data()
        sort_cols = [c for c in ["biz_id", "trans_date"] if c in df.columns]
        if sort_cols:
            df = df.sort_values(sort_cols, kind="mergesort")
        cols = [src for src, _ in self.TABLE_COLUMNS if src in df.columns]
        table = df[cols].reset_index(drop=True)
        if "trans_date" in table.columns:
            table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d")
        if "monetary" in table.columns:
            table["monetary"] = pd.to_numeric(table["monetary"], errors="coerce").round(2)
        rename = {src: label for src, label in self.TABLE_COLUMNS}
        return table.rename(columns=rename)

    def render_table(self, table: Optional[pd.DataFrame] = None) -> str:
        if table is None:
            table = self.get_table()
        if table.empty:
            return "No records match the current filters."
        return table.to_string(index=False)

    def segment_statistics(self) -> pd.DataFrame:
        """Store count and transaction amount proportions per segment (unfiltered data)."""
        self._check_loaded()
        data = self._data
        columns = ["segment", "store_count", "store_ratio", "amount_total", "amount_ratio"]
        if data.empty or "segment" not in data.columns:
            return pd.DataFrame(columns=columns)

        total_stores = data["store_id"].nunique()
        total_amount = float(pd.to_numeric(data["amount"], errors="coerce").sum())

        rows = []
        for seg in self.available_segments():
            sub = data[data["segment"] == seg]
            store_count = int(sub["store_id"].nunique())
            amount_total = float(pd.to_numeric(sub["amount"], errors="coerce").sum())
            rows.append(
                {
                    "segment": seg,
                    "store_count": store_count,
                    "store_ratio": store_count / total_stores if total_stores else 0.0,
                    "amount_total": round(amount_total, 2),
                    "amount_ratio": amount_total / total_amount if total_amount else 0.0,
                }
            )
        return pd.DataFrame(rows, columns=columns)

    def render_statistics(self) -> str:
        stats = self.segment_statistics()
        if stats.empty:
            return "No segment statistics available."
        shown = stats.copy()
        shown["store_ratio"] = shown["store_ratio"].map(lambda v: f"{v:.2%}")
        shown["amount_ratio"] = shown["amount_ratio"].map(lambda v: f"{v:.2%}")
        return shown.to_string(index=False)

    # ------------------------------------------------------------------ #
    # interactive query
    # ------------------------------------------------------------------ #
    def run_interactive(
        self,
        input_func: Callable[[str], str] = input,
        output_func: Callable[[str], None] = print,
    ):
        self._check_loaded()
        output_func(HELP_TEXT)
        output_func(self._status_line())
        output_func(self.render_table())

        while True:
            try:
                raw = input_func("query> ")
            except EOFError:
                break
            if raw is None:
                break
            cmd = raw.strip()
            if not cmd:
                continue
            parts = cmd.split(maxsplit=1)
            verb = parts[0].lower()
            arg = parts[1].strip() if len(parts) > 1 else ""

            if verb in ("quit", "exit", "q"):
                break
            elif verb == "help":
                output_func(HELP_TEXT)
            elif verb == "segments":
                for name in self.available_segments():
                    output_func(f"  - {name}")
            elif verb == "table":
                output_func(self.render_table())
            elif verb == "segment":
                if not arg or arg.lower() == "clear":
                    self.filter_by_segment(None)
                else:
                    matches = [s for s in self.available_segments() if s.lower() == arg.lower()]
                    if matches:
                        self.filter_by_segment(matches[0])
                    else:
                        output_func(f"Unknown segment '{arg}'. Use 'segments' to list them.")
                        continue
                output_func(self._status_line())
                output_func(self.render_table())
            elif verb == "dates":
                tokens = arg.split()
                if not tokens or tokens[0].lower() == "clear":
                    self._start = None
                    self._end = None
                elif len(tokens) == 2:
                    try:
                        self.filter_by_date_range(tokens[0], tokens[1])
                    except (ValueError, TypeError):
                        output_func("Invalid dates. Use: dates YYYY-MM-DD YYYY-MM-DD")
                        continue
                else:
                    output_func("Usage: dates <start YYYY-MM-DD> <end YYYY-MM-DD> | dates clear")
                    continue
                output_func(self._status_line())
                output_func(self.render_table())
            elif verb == "stats":
                output_func(self.render_statistics())
            elif verb == "reset":
                self.reset_filters()
                output_func(self._status_line())
                output_func(self.render_table())
            else:
                output_func(f"Unknown command '{verb}'. Type 'help' for the command list.")

    def _status_line(self) -> str:
        seg = self._segment if self._segment is not None else "all"
        start = self._start.strftime("%Y-%m-%d") if self._start is not None else "-"
        end = self._end.strftime("%Y-%m-%d") if self._end is not None else "-"
        return f"[filters] segment={seg} | start={start} | end={end}"
