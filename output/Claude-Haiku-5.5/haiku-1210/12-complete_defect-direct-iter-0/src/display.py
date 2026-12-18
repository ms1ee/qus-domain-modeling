"""Command-line presentation and interactive querying of processed store data."""

from __future__ import annotations

import pandas as pd

from data_processor import SEGMENT_ORDER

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

DISPLAY_LABELS = {
    "biz_id": "Business Group",
    "trans_date": "Trans Date",
    "store_id": "Store ID",
    "brand_name": "Brand",
    "org_path": "Org Path",
    "private_domain_type": "Private Domain Type",
    "segment": "RFM Segment",
    "monetary": "Avg Monthly Amount",
    "value_tag": "Value Tag",
    "detail_link": "Data Detail Link",
}

REQUIRED_COLUMNS = DISPLAY_COLUMNS + ["amount"]

HELP_TEXT = """
Commands:
  segments                     list RFM segment types
  segment <name|index|all>     filter by segment type (case-insensitive; 'all' clears)
  dates <YYYY-MM-DD> <YYYY-MM-DD>   filter by transaction date range (inclusive)
  stats                        show store-count and amount-contribution share per segment
  reset                        clear all filters
  show                         re-display the current results
  help                         show this help
  quit                         exit
"""


def _parse_date(value) -> pd.Timestamp:
    ts = pd.to_datetime(value, format="%Y-%m-%d", errors="coerce")
    if pd.isna(ts):
        raise ValueError(f"Invalid date '{value}', expected YYYY-MM-DD")
    return ts


class DataDisplay:
    """Holds processed data, applies filters and renders tables."""

    def __init__(self):
        self._data = pd.DataFrame(columns=REQUIRED_COLUMNS)
        self._segment_filter: str | None = None
        self._start_date: pd.Timestamp | None = None
        self._end_date: pd.Timestamp | None = None

    # ------------------------------------------------------------------
    # Loading and state
    # ------------------------------------------------------------------
    def load_processed_data(self, df: pd.DataFrame):
        missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
        if missing:
            raise ValueError(f"Processed data is missing columns: {missing}")
        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        self._data = data.sort_values(
            ["biz_id", "trans_date", "store_id"], kind="mergesort"
        ).reset_index(drop=True)
        self._segment_filter = None
        self._start_date = None
        self._end_date = None

    def get_segment_types(self) -> list:
        if self._data.empty:
            return []
        present = set(self._data["segment"].dropna().unique().tolist())
        ordered = [s for s in SEGMENT_ORDER if s in present]
        extra = sorted(present - set(SEGMENT_ORDER))
        return ordered + extra

    # ------------------------------------------------------------------
    # Filtering
    # ------------------------------------------------------------------
    def filter_by_segment(self, segment: str | None, df: pd.DataFrame | None = None) -> pd.DataFrame:
        base = self._data if df is None else df
        if not segment:
            return base
        return base[base["segment"] == segment]

    def filter_by_date_range(self, start, end, df: pd.DataFrame | None = None) -> pd.DataFrame:
        base = self._data if df is None else df
        start_ts = _parse_date(start) if start is not None else None
        end_ts = _parse_date(end) if end is not None else None
        mask = pd.Series(True, index=base.index)
        if start_ts is not None:
            mask &= base["trans_date"] >= start_ts
        if end_ts is not None:
            mask &= base["trans_date"] <= end_ts
        return base[mask]

    def set_segment_filter(self, segment: str | None):
        self._segment_filter = segment

    def set_date_filter(self, start=None, end=None):
        self._start_date = _parse_date(start) if start is not None else None
        self._end_date = _parse_date(end) if end is not None else None

    def clear_filters(self):
        self._segment_filter = None
        self._start_date = None
        self._end_date = None

    def filtered_data(self) -> pd.DataFrame:
        result = self.filter_by_segment(self._segment_filter)
        if self._start_date is not None or self._end_date is not None:
            start = self._start_date.strftime("%Y-%m-%d") if self._start_date is not None else None
            end = self._end_date.strftime("%Y-%m-%d") if self._end_date is not None else None
            result = self.filter_by_date_range(start, end, df=result)
        return result

    # ------------------------------------------------------------------
    # Statistics and rendering
    # ------------------------------------------------------------------
    def segment_statistics(self) -> pd.DataFrame:
        columns = ["segment", "store_count", "store_share_pct", "amount_sum", "amount_share_pct"]
        if self._data.empty:
            return pd.DataFrame(columns=columns)

        total_stores = self._data["store_id"].nunique()
        total_amount = float(self._data["amount"].sum())
        grouped = (
            self._data.groupby("segment")
            .agg(store_count=("store_id", "nunique"), amount_sum=("amount", "sum"))
            .reset_index()
        )
        grouped["store_share_pct"] = (grouped["store_count"] / total_stores * 100).round(2)
        if total_amount > 0:
            grouped["amount_share_pct"] = (grouped["amount_sum"] / total_amount * 100).round(2)
        else:
            grouped["amount_share_pct"] = 0.0
        grouped["amount_sum"] = grouped["amount_sum"].round(2)
        grouped["segment"] = pd.Categorical(
            grouped["segment"], categories=SEGMENT_ORDER, ordered=True
        )
        grouped = grouped.sort_values("segment").reset_index(drop=True)
        grouped["segment"] = grouped["segment"].astype(str)
        return grouped[columns]

    def render_table(self, df: pd.DataFrame | None = None) -> str:
        data = self.filtered_data() if df is None else df
        if data.empty:
            return "No records match the current filters."
        view = data[DISPLAY_COLUMNS].copy()
        view["trans_date"] = pd.to_datetime(view["trans_date"]).dt.strftime("%Y-%m-%d")
        view["monetary"] = view["monetary"].round(2)
        view = view.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort")
        view = view.rename(columns=DISPLAY_LABELS)
        return view.to_string(index=False)

    def _filter_description(self) -> str:
        parts = []
        parts.append(f"segment={self._segment_filter or 'all'}")
        if self._start_date is not None or self._end_date is not None:
            start = self._start_date.strftime("%Y-%m-%d") if self._start_date is not None else "*"
            end = self._end_date.strftime("%Y-%m-%d") if self._end_date is not None else "*"
            parts.append(f"dates={start}..{end}")
        else:
            parts.append("dates=all")
        return ", ".join(parts)

    def _print_result(self):
        data = self.filtered_data()
        print(f"\nFilters: {self._filter_description()} | matching rows: {len(data)}")
        print(self.render_table(data))
        print()

    # ------------------------------------------------------------------
    # Interactive loop
    # ------------------------------------------------------------------
    def _set_segment_from_args(self, text: str):
        text = text.strip()
        if not text or text.lower() == "all":
            self.set_segment_filter(None)
            return
        types = self.get_segment_types()
        if text.isdigit():
            idx = int(text) - 1
            if 0 <= idx < len(types):
                self.set_segment_filter(types[idx])
            else:
                print(f"Index {text} is out of range.")
            return
        for seg in types:
            if seg.lower() == text.lower():
                self.set_segment_filter(seg)
                return
        print(f"Unknown segment '{text}'. Use 'segments' to list valid types.")

    def run_interactive(self, input_func=input):
        if self._data.empty:
            print("No processed data to display.")
            return

        print(HELP_TEXT)
        self._print_result()
        while True:
            try:
                raw = input_func("query> ")
            except (EOFError, KeyboardInterrupt):
                print()
                break

            parts = raw.strip().split()
            if not parts:
                continue
            cmd = parts[0].lower()
            args = parts[1:]

            if cmd in ("quit", "exit", "q"):
                break
            elif cmd == "help":
                print(HELP_TEXT)
                continue
            elif cmd == "segments":
                for idx, seg in enumerate(self.get_segment_types(), start=1):
                    print(f"  {idx}. {seg}")
                continue
            elif cmd == "stats":
                print(self.segment_statistics().to_string(index=False))
                continue
            elif cmd == "segment":
                self._set_segment_from_args(" ".join(args))
            elif cmd == "dates":
                if len(args) != 2:
                    print("Usage: dates <YYYY-MM-DD> <YYYY-MM-DD>")
                    continue
                try:
                    start = _parse_date(args[0])
                    end = _parse_date(args[1])
                except ValueError as exc:
                    print(exc)
                    continue
                if start > end:
                    print("Start date must not be later than end date.")
                    continue
                self._start_date = start
                self._end_date = end
            elif cmd == "reset":
                self.clear_filters()
            elif cmd == "show":
                pass
            else:
                print(f"Unknown command '{cmd}'. Type 'help' for the command list.")
                continue

            self._print_result()
