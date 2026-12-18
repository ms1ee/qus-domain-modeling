"""Command-line tabular display and interactive query support."""

import pandas as pd

SEGMENT_ORDER = [
    "High-Value Customer",
    "Important Retention Customer",
    "Important Development Customer",
    "Important Recovery Customer",
    "General Value Customer",
    "General Retained Customer",
    "General Development Customer",
    "General New Customer",
]

HEADER_MAP = {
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

HELP_TEXT = """Commands:
  segments                      list RFM segment types
  segment <name>                filter by segment (e.g. segment High-Value Customer)
  segment clear                 remove segment filter
  dates <start> <end>           filter trans_date range, YYYY-MM-DD (inclusive)
  dates clear                   remove date filter
  stats                         show segment statistics
  reset                         clear all filters
  help                          show this help
  quit                          exit"""


class DataDisplay:
    """Displays processed store transaction data in tabular form."""

    def __init__(self):
        self._data = pd.DataFrame()

    # ------------------------------------------------------------------ #
    # Loading and access
    # ------------------------------------------------------------------ #
    def load_processed_data(self, df):
        data = df.copy() if df is not None else pd.DataFrame()
        if not data.empty and "trans_date" in data.columns:
            data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        self._data = data.reset_index(drop=True)

    def get_data(self):
        return self._data.copy()

    def _source(self, df):
        return self._data if df is None else df

    def get_segments(self):
        if self._data.empty or "segment" not in self._data.columns:
            return []
        return sorted(self._data["segment"].dropna().unique().tolist())

    # ------------------------------------------------------------------ #
    # Filtering
    # ------------------------------------------------------------------ #
    def filter_by_segment(self, segment, df=None):
        src = self._source(df)
        if src.empty or "segment" not in src.columns:
            return src.copy()
        target = str(segment).strip().lower()
        return src[src["segment"].astype(str).str.lower() == target].copy()

    def filter_by_date_range(self, start=None, end=None, df=None):
        src = self._source(df)
        if src.empty or "trans_date" not in src.columns:
            return src.copy()
        mask = pd.Series(True, index=src.index)
        if start is not None:
            mask &= src["trans_date"] >= pd.Timestamp(start)
        if end is not None:
            mask &= src["trans_date"] < pd.Timestamp(end) + pd.Timedelta(days=1)
        return src[mask].copy()

    # ------------------------------------------------------------------ #
    # Rendering
    # ------------------------------------------------------------------ #
    def build_table(self, df=None):
        src = self._source(df)
        columns = list(HEADER_MAP.values())
        if src is None or src.empty:
            return pd.DataFrame(columns=columns)

        table = src.copy()
        table["trans_date"] = pd.to_datetime(table["trans_date"], errors="coerce")
        table = table.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort")
        table["trans_date"] = table["trans_date"].dt.strftime("%Y-%m-%d")
        if "monetary" in table.columns:
            table["monetary"] = pd.to_numeric(table["monetary"], errors="coerce").round(2)
        table = table.reindex(columns=list(HEADER_MAP.keys())).rename(columns=HEADER_MAP)
        return table.reset_index(drop=True)

    def render(self, df=None):
        table = self.build_table(df)
        if table.empty:
            return "(no matching records)"
        return table.to_string(index=False)

    def segment_statistics(self, df=None):
        src = self._source(df)
        columns = ["segment", "store_count", "store_ratio", "amount_total", "amount_ratio"]
        if src is None or src.empty or "segment" not in src.columns:
            return pd.DataFrame(columns=columns)

        total_stores = src["store_id"].nunique()
        total_amount = pd.to_numeric(src["amount"], errors="coerce").sum()
        rows = []
        for seg in SEGMENT_ORDER:
            part = src[src["segment"] == seg]
            stores = part["store_id"].nunique()
            amount = pd.to_numeric(part["amount"], errors="coerce").sum() if not part.empty else 0.0
            rows.append(
                {
                    "segment": seg,
                    "store_count": int(stores),
                    "store_ratio": stores / total_stores if total_stores else 0.0,
                    "amount_total": round(float(amount), 2),
                    "amount_ratio": float(amount) / float(total_amount) if total_amount else 0.0,
                }
            )
        return pd.DataFrame(rows, columns=columns)

    def render_statistics(self, df=None):
        stats = self.segment_statistics(df)
        if stats.empty:
            return "(no segment statistics)"
        view = stats.copy()
        view["store_ratio"] = view["store_ratio"].map(lambda x: f"{x:.2%}")
        view["amount_ratio"] = view["amount_ratio"].map(lambda x: f"{x:.2%}")
        view = view.rename(
            columns={
                "segment": "RFM Segment",
                "store_count": "Store Count",
                "store_ratio": "Store Share",
                "amount_total": "Total Amount",
                "amount_ratio": "Amount Share",
            }
        )
        return view.to_string(index=False)

    # ------------------------------------------------------------------ #
    # Interaction
    # ------------------------------------------------------------------ #
    def _match_segment(self, name):
        target = name.strip().lower()
        for seg in SEGMENT_ORDER:
            if seg.lower() == target:
                return seg
        for seg in self.get_segments():
            if seg.lower() == target:
                return seg
        return None

    def _current_view(self, state):
        view = self._data
        if state["segment"]:
            view = self.filter_by_segment(state["segment"], df=view)
        if state["start"] is not None or state["end"] is not None:
            view = self.filter_by_date_range(state["start"], state["end"], df=view)
        return view

    def _print_current(self, state, output_func):
        view = self._current_view(state)
        seg_text = state["segment"] if state["segment"] else "all"
        if state["start"] is not None or state["end"] is not None:
            start_text = state["start"].strftime("%Y-%m-%d") if state["start"] is not None else "-inf"
            end_text = state["end"].strftime("%Y-%m-%d") if state["end"] is not None else "+inf"
            date_text = f"{start_text} to {end_text}"
        else:
            date_text = "all"
        output_func(f"Filters -> segment: {seg_text} | dates: {date_text} | records: {len(view)}")
        output_func(self.render(view))

    def run_interactive(self, input_func=input, output_func=print):
        state = {"segment": None, "start": None, "end": None}
        output_func(f"Loaded {len(self._data)} transaction records.")
        self._print_current(state, output_func)
        output_func(HELP_TEXT)

        while True:
            try:
                line = input_func("query> ")
            except (EOFError, KeyboardInterrupt):
                output_func("")
                break

            parts = line.strip().split()
            if not parts:
                continue
            cmd = parts[0].lower()
            args = parts[1:]

            if cmd in ("quit", "exit", "q"):
                break
            elif cmd == "help":
                output_func(HELP_TEXT)
            elif cmd == "segments":
                for seg in SEGMENT_ORDER:
                    output_func(f"  - {seg}")
            elif cmd == "segment":
                name = " ".join(args)
                if not name or name.lower() in ("all", "clear"):
                    state["segment"] = None
                else:
                    canonical = self._match_segment(name)
                    if canonical is None:
                        output_func(f"Unknown segment: '{name}'. Type 'segments' to list valid names.")
                        continue
                    state["segment"] = canonical
                self._print_current(state, output_func)
            elif cmd == "dates":
                if not args or args[0].lower() in ("all", "clear"):
                    state["start"] = None
                    state["end"] = None
                elif len(args) != 2:
                    output_func("Usage: dates <start YYYY-MM-DD> <end YYYY-MM-DD>")
                    continue
                else:
                    try:
                        start = pd.Timestamp(args[0])
                        end = pd.Timestamp(args[1])
                    except (ValueError, TypeError):
                        output_func("Invalid date format. Use YYYY-MM-DD.")
                        continue
                    if start > end:
                        output_func("Start date must not be later than end date.")
                        continue
                    state["start"] = start
                    state["end"] = end
                self._print_current(state, output_func)
            elif cmd == "stats":
                output_func(self.render_statistics(self._current_view(state)))
            elif cmd == "reset":
                state = {"segment": None, "start": None, "end": None}
                self._print_current(state, output_func)
            else:
                output_func(f"Unknown command: '{cmd}'. Type 'help' for usage.")
