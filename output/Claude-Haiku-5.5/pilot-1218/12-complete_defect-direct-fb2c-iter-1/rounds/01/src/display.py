"""Command-line display and interactive query for processed store analytics."""

import pandas as pd

from data_processor import SEGMENT_TYPES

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

HEADER_MAP = {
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
    """Presents processed results as tables and supports interactive filtering."""

    def __init__(self):
        self._data = pd.DataFrame()
        self._segment_filter = None
        self._start = None
        self._end = None

    # ------------------------------------------------------------------
    def load_processed_data(self, df):
        data = df.copy()
        if not data.empty:
            data["trans_date"] = pd.to_datetime(data["trans_date"])
            data = data.sort_values(["biz_id", "trans_date"], kind="mergesort").reset_index(drop=True)
        self._data = data
        self.reset_filters()

    def reset_filters(self):
        self._segment_filter = None
        self._start = None
        self._end = None

    def set_segment_filter(self, segment):
        if segment is None or segment.strip().lower() in ("", "all"):
            self._segment_filter = None
            return True
        candidates = self._data["segment"].dropna().unique().tolist() if not self._data.empty else []
        candidates = list(dict.fromkeys(SEGMENT_TYPES + candidates))
        for name in candidates:
            if name.lower() == segment.strip().lower():
                self._segment_filter = name
                return True
        return False

    def set_date_range(self, start=None, end=None):
        try:
            self._start = pd.to_datetime(start) if start else None
            self._end = pd.to_datetime(end) if end else None
        except (ValueError, TypeError):
            return False
        return True

    def current_view(self):
        view = self._data
        if view.empty:
            return view
        if self._segment_filter is not None:
            view = view[view["segment"] == self._segment_filter]
        if self._start is not None:
            view = view[view["trans_date"] >= self._start]
        if self._end is not None:
            view = view[view["trans_date"] <= self._end]
        return view

    def filter_by_segment(self, segment):
        self.set_segment_filter(segment)
        return self.current_view()

    def filter_by_date_range(self, start, end):
        self.set_date_range(start, end)
        return self.current_view()

    # ------------------------------------------------------------------
    def render_table(self, df=None):
        view = self.current_view() if df is None else df
        if view is None or view.empty:
            return "No records to display."
        cols = [c for c in DISPLAY_COLUMNS if c in view.columns]
        table = view[cols].copy()
        if "trans_date" in table.columns:
            table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d")
        if "monetary" in table.columns:
            table["monetary"] = table["monetary"].astype(float).round(2)
        table = table.rename(columns=HEADER_MAP)
        return table.to_string(index=False)

    def segment_statistics(self):
        """Store count and transaction amount contribution per segment."""
        columns = ["segment", "store_count", "store_ratio", "amount_sum", "amount_ratio"]
        data = self._data
        total_stores = data["store_id"].nunique() if not data.empty else 0
        total_amount = float(data["amount"].sum()) if not data.empty else 0.0

        rows = []
        for seg in SEGMENT_TYPES:
            subset = data[data["segment"] == seg] if not data.empty else data
            stores = subset["store_id"].nunique() if not subset.empty else 0
            amount = float(subset["amount"].sum()) if not subset.empty else 0.0
            rows.append(
                {
                    "segment": seg,
                    "store_count": stores,
                    "store_ratio": stores / total_stores if total_stores else 0.0,
                    "amount_sum": amount,
                    "amount_ratio": amount / total_amount if total_amount else 0.0,
                }
            )
        stats = pd.DataFrame(rows, columns=columns)
        stats["store_ratio"] = (stats["store_ratio"] * 100).round(2).astype(str) + "%"
        stats["amount_ratio"] = (stats["amount_ratio"] * 100).round(2).astype(str) + "%"
        stats["amount_sum"] = stats["amount_sum"].round(2)
        return stats

    # ------------------------------------------------------------------
    def interactive_session(self, input_func=input, output_func=print):
        output_func(
            "Commands: segment <name|all> | dates <YYYY-MM-DD> <YYYY-MM-DD> | "
            "stats | show | reset | quit"
        )
        output_func(self.render_table())
        while True:
            try:
                raw = input_func("query> ")
            except (EOFError, KeyboardInterrupt):
                output_func("")
                break
            cmd = (raw or "").strip()
            if not cmd:
                continue
            parts = cmd.split(maxsplit=1)
            verb = parts[0].lower()
            arg = parts[1].strip() if len(parts) > 1 else ""

            if verb in ("quit", "exit", "q"):
                break
            elif verb == "segment":
                if self.set_segment_filter(arg):
                    output_func(self.render_table())
                else:
                    output_func(f"Unknown segment type: {arg}")
            elif verb == "dates":
                bounds = arg.split()
                if len(bounds) == 2 and self.set_date_range(bounds[0], bounds[1]):
                    output_func(self.render_table())
                else:
                    output_func("Usage: dates <YYYY-MM-DD> <YYYY-MM-DD>")
            elif verb == "stats":
                output_func(self.segment_statistics().to_string(index=False))
            elif verb == "show":
                output_func(self.render_table())
            elif verb == "reset":
                self.reset_filters()
                output_func(self.render_table())
            elif verb == "help":
                output_func(
                    "Commands: segment <name|all> | dates <YYYY-MM-DD> <YYYY-MM-DD> | "
                    "stats | show | reset | quit"
                )
            else:
                output_func(f"Unknown command: {verb}")


class DataDisplayCompat(DataDisplay):
    """Alias kept for convenience."""
    pass
