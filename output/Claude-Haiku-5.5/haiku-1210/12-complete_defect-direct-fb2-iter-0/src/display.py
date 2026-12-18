"""Command-line display and interactive query of processed store analytics."""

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

HEADERS = {
    "biz_id": "Biz ID",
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


class DataDisplay:
    """Renders processed data as tables and supports interactive filtering."""

    def __init__(self) -> None:
        self._data: pd.DataFrame = pd.DataFrame(columns=DISPLAY_COLUMNS)

    def load_processed_data(self, df: pd.DataFrame) -> None:
        """Load the output of DataProcessor.process_all()."""
        if df is None:
            df = pd.DataFrame(columns=DISPLAY_COLUMNS)
        self._data = df.copy()

    # ------------------------------------------------------------ rendering
    def format_table(self, df: Optional[pd.DataFrame] = None) -> str:
        """Return the tabular text representation of the given (or loaded) data."""
        data = self._data if df is None else df
        if data is None or data.empty:
            return "No records to display."

        view = data.copy()
        view = view.sort_values(["biz_id", "trans_date", "store_id"]).reset_index(drop=True)
        view["trans_date"] = pd.to_datetime(view["trans_date"]).dt.strftime("%Y-%m-%d")
        view["monetary"] = pd.to_numeric(view["monetary"], errors="coerce").round(2)
        cols = [c for c in DISPLAY_COLUMNS if c in view.columns]
        view = view[cols].rename(columns=HEADERS)

        with pd.option_context(
            "display.max_columns", None,
            "display.width", 300,
            "display.max_colwidth", None,
        ):
            return view.to_string(index=False)

    def segment_statistics(self, df: Optional[pd.DataFrame] = None) -> pd.DataFrame:
        """Store-count and amount-contribution proportions for each segment type."""
        data = self._data if df is None else df
        columns = ["segment", "store_count", "store_ratio_pct", "amount", "amount_ratio_pct"]
        if data is None or data.empty:
            return pd.DataFrame(columns=columns)

        total_stores = data["store_id"].nunique()
        total_amount = float(pd.to_numeric(data["amount"], errors="coerce").sum())
        grp = (
            data.assign(amount=pd.to_numeric(data["amount"], errors="coerce"))
            .groupby("segment", as_index=False)
            .agg(store_count=("store_id", "nunique"), amount=("amount", "sum"))
        )
        grp["store_ratio_pct"] = (grp["store_count"] / max(total_stores, 1) * 100).round(2)
        if total_amount > 0:
            grp["amount_ratio_pct"] = (grp["amount"] / total_amount * 100).round(2)
        else:
            grp["amount_ratio_pct"] = 0.0
        grp["amount"] = grp["amount"].round(2)
        return grp[columns].sort_values("store_count", ascending=False).reset_index(drop=True)

    # -------------------------------------------------------------- filters
    @staticmethod
    def filter_by_segment(df: pd.DataFrame, segment: str) -> pd.DataFrame:
        """Rows whose segment matches the name (case-insensitive)."""
        if df is None or df.empty:
            return pd.DataFrame(columns=DISPLAY_COLUMNS)
        target = str(segment).strip().lower()
        mask = df["segment"].astype(str).str.strip().str.lower() == target
        return df[mask].reset_index(drop=True)

    @staticmethod
    def filter_by_date_range(
        df: pd.DataFrame, start: Optional[str] = None, end: Optional[str] = None
    ) -> pd.DataFrame:
        """Rows with trans_date within [start, end]; empty bounds are open."""
        if df is None or df.empty:
            return pd.DataFrame(columns=DISPLAY_COLUMNS)
        dates = pd.to_datetime(df["trans_date"], errors="coerce")
        mask = pd.Series(True, index=df.index)
        if start:
            mask &= dates >= pd.to_datetime(start)
        if end:
            mask &= dates <= pd.to_datetime(end)
        return df[mask].reset_index(drop=True)

    # ----------------------------------------------------------- interaction
    def run_interactive(
        self,
        input_func: Callable[[str], str] = input,
        output_func: Callable[[str], None] = print,
    ) -> None:
        """Interactive query loop; the table is re-rendered after every command."""
        current = self._data
        segments = sorted(self._data["segment"].dropna().unique().tolist()) if not self._data.empty else []
        menu = (
            "\nCommands:\n"
            "  s  - filter by segment type (name or number)\n"
            "  d  - filter by trans date range (YYYY-MM-DD, blank = open)\n"
            "  t  - show segment statistics\n"
            "  r  - reset filters\n"
            "  q  - quit\n"
        )
        try:
            while True:
                output_func(f"\nFiltered records: {len(current)} / {len(self._data)}")
                output_func(self.format_table(current))
                output_func(menu)
                cmd = input_func("Command: ").strip().lower()

                if cmd in ("q", "quit", "exit"):
                    break
                elif cmd in ("r", "reset"):
                    current = self._data
                elif cmd in ("s", "segment"):
                    output_func("Segment types:")
                    for i, name in enumerate(segments, 1):
                        output_func(f"  {i}. {name}")
                    choice = input_func("Segment name or number: ").strip()
                    selected = None
                    if choice.isdigit() and 1 <= int(choice) <= len(segments):
                        selected = segments[int(choice) - 1]
                    else:
                        matches = [s for s in segments if s.lower() == choice.lower()]
                        selected = matches[0] if matches else None
                    if selected is None:
                        output_func(f"Unknown segment: {choice!r}")
                    else:
                        current = self.filter_by_segment(self._data, selected)
                elif cmd in ("d", "date"):
                    start = input_func("Start date (YYYY-MM-DD, blank = open): ").strip()
                    end = input_func("End date (YYYY-MM-DD, blank = open): ").strip()
                    try:
                        current = self.filter_by_date_range(self._data, start or None, end or None)
                    except (ValueError, TypeError):
                        output_func("Invalid date format; expected YYYY-MM-DD.")
                elif cmd in ("t", "stats"):
                    stats = self.segment_statistics(self._data)
                    output_func(stats.to_string(index=False) if not stats.empty else "No data.")
                else:
                    output_func("Unknown command.")
        except (EOFError, KeyboardInterrupt):
            output_func("\nExiting.")
