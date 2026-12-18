"""Command-line display of processed results and interactive querying."""

from __future__ import annotations

from typing import Callable, Optional

import pandas as pd

from src.data_processor import SEGMENT_MAP, compute_segment_statistics

DISPLAY_SPEC = [
    ("biz_id", "Biz ID"),
    ("trans_date", "Trans Date"),
    ("store_id", "Store ID"),
    ("brand_name", "Brand"),
    ("org_path", "Org Path"),
    ("private_domain_type", "Private Domain Type"),
    ("segment", "RFM Segment"),
    ("monetary", "Avg Monthly Amount"),
    ("value_tag", "Value Tag"),
    ("detail_link", "Data Detail Link"),
]

REQUIRED_COLUMNS = [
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
    "amount",
]

MENU_TEXT = (
    "Commands:\n"
    "  1  show table with current filters\n"
    "  2  filter by RFM segment type\n"
    "  3  filter by trans_date range (YYYY-MM-DD)\n"
    "  4  segment statistics (store count / amount contribution)\n"
    "  5  reset all filters\n"
    "  h  help\n"
    "  q  quit"
)


class DataDisplay:
    """Holds processed data, applies filters and renders tables."""

    def __init__(self) -> None:
        self._data = pd.DataFrame()
        self._filtered = pd.DataFrame()
        self._segment_filter: Optional[str] = None
        self._start: Optional[pd.Timestamp] = None
        self._end: Optional[pd.Timestamp] = None

    # ------------------------------------------------------------------ #
    # Loading and filtering
    # ------------------------------------------------------------------ #
    def load_processed_data(self, df: pd.DataFrame) -> None:
        if df is None:
            raise ValueError("processed data must not be None")
        missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
        if missing:
            raise ValueError(f"processed data is missing columns: {missing}")
        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        self._data = data
        self.reset_filters()

    def reset_filters(self) -> None:
        self._segment_filter = None
        self._start = None
        self._end = None
        self._apply()

    def set_segment_filter(self, segment: Optional[str]) -> None:
        if segment is not None and segment not in SEGMENT_MAP.values():
            raise ValueError(f"unknown segment type: {segment}")
        self._segment_filter = segment
        self._apply()

    def set_date_range(self, start: Optional[str], end: Optional[str]) -> None:
        s = pd.Timestamp(start) if start else None
        e = pd.Timestamp(end) if end else None
        if s is not None and e is not None and s > e:
            raise ValueError("start date is after end date")
        self._start = s
        self._end = e
        self._apply()

    def get_filtered_data(self) -> pd.DataFrame:
        return self._filtered.copy()

    def _apply(self) -> None:
        df = self._data
        if df.empty:
            self._filtered = df.copy()
            return
        mask = pd.Series(True, index=df.index)
        if self._segment_filter:
            mask &= df["segment"] == self._segment_filter
        if self._start is not None:
            mask &= df["trans_date"] >= self._start
        if self._end is not None:
            mask &= df["trans_date"] < self._end + pd.Timedelta(days=1)
        self._filtered = df[mask].copy()

    def _filter_description(self) -> str:
        parts = []
        if self._segment_filter:
            parts.append(f"segment={self._segment_filter}")
        if self._start is not None:
            parts.append(f"from={self._start:%Y-%m-%d}")
        if self._end is not None:
            parts.append(f"to={self._end:%Y-%m-%d}")
        return ", ".join(parts) if parts else "no filters"

    # ------------------------------------------------------------------ #
    # Rendering
    # ------------------------------------------------------------------ #
    def build_table(self) -> pd.DataFrame:
        headers = [h for _, h in DISPLAY_SPEC]
        df = self._filtered
        if df.empty:
            return pd.DataFrame(columns=headers)
        table = df.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort").copy()
        table["trans_date"] = table["trans_date"].dt.strftime("%Y-%m-%d")
        table["monetary"] = table["monetary"].round(2)
        table = table[[src for src, _ in DISPLAY_SPEC]].rename(columns=dict(DISPLAY_SPEC))
        return table.reset_index(drop=True)

    def render_table(self) -> str:
        table = self.build_table()
        header = f"Showing {len(table)} transaction row(s) [{self._filter_description()}]"
        if table.empty:
            return header + "\n(no rows match the current filters)"
        with pd.option_context(
            "display.max_colwidth", None, "display.width", 400, "display.max_columns", None
        ):
            body = table.to_string(index=False)
        return f"{header}\n{body}"

    def render_statistics(self) -> str:
        stats = compute_segment_statistics(self._filtered)
        if stats.empty:
            return "No segment statistics (no rows match the current filters)."
        view = stats.copy()
        view["store_ratio"] = (view["store_ratio"] * 100).round(2).astype(str) + "%"
        view["amount_ratio"] = (view["amount_ratio"] * 100).round(2).astype(str) + "%"
        view = view.rename(
            columns={
                "segment": "RFM Segment",
                "store_count": "Store Count",
                "store_ratio": "Store Share",
                "amount_total": "Amount Total",
                "amount_ratio": "Amount Contribution",
            }
        )
        return view.to_string(index=False)

    # ------------------------------------------------------------------ #
    # Interaction
    # ------------------------------------------------------------------ #
    def run_interactive(
        self,
        input_func: Callable[[str], str] = input,
        output_func: Callable[[str], None] = print,
    ) -> None:
        output_func(MENU_TEXT)
        output_func(self.render_table())
        while True:
            try:
                raw = input_func("\nCommand> ")
            except (EOFError, KeyboardInterrupt):
                output_func("\nExiting interactive mode.")
                break

            cmd = raw.strip().lower()
            if cmd in ("q", "quit", "exit"):
                output_func("Exiting interactive mode.")
                break
            if cmd in ("h", "help", "?"):
                output_func(MENU_TEXT)
                continue
            if cmd == "4":
                output_func(self.render_statistics())
                continue

            if cmd == "1":
                pass
            elif cmd == "2":
                self._interactive_segment(input_func, output_func)
            elif cmd == "3":
                self._interactive_dates(input_func, output_func)
            elif cmd == "5":
                self.reset_filters()
            else:
                output_func("Unknown command. Type 'h' for help.")
                continue

            output_func(self.render_table())

    def _interactive_segment(self, input_func, output_func) -> None:
        segments = list(dict.fromkeys(SEGMENT_MAP.values()))
        for idx, name in enumerate(segments, start=1):
            output_func(f"  {idx}. {name}")
        output_func("  0. all segments")
        answer = input_func("Segment number or name (blank = all): ").strip()
        if answer in ("", "0") or answer.lower() == "all":
            self.set_segment_filter(None)
            return
        if answer.isdigit() and 1 <= int(answer) <= len(segments):
            name = segments[int(answer) - 1]
        else:
            name = next((s for s in segments if s.lower() == answer.lower()), None)
        if name is None:
            output_func(f"Unknown segment: {answer}")
            return
        self.set_segment_filter(name)

    def _interactive_dates(self, input_func, output_func) -> None:
        start = input_func("Start date YYYY-MM-DD (blank = no lower bound): ").strip() or None
        end = input_func("End date YYYY-MM-DD (blank = no upper bound): ").strip() or None
        try:
            self.set_date_range(start, end)
        except ValueError as exc:
            output_func(f"Invalid date range: {exc}")
