"""Command-line display and interactive query for processed store analytics."""

import pandas as pd


class DataDisplay:
    """Presents processed results as tables and supports interactive filtering."""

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
    ]

    # (source column, displayed column name)
    DISPLAY_MAP = [
        ("biz_id", "biz_id"),
        ("trans_date", "trans_date"),
        ("store_id", "store_id"),
        ("brand_name", "brand"),
        ("org_path", "org_path"),
        ("private_domain_type", "private_domain_type"),
        ("segment", "rfm_segment"),
        ("monetary", "avg_monthly_amount"),
        ("value_tag", "value_tag"),
        ("detail_link", "data_detail_link"),
    ]

    HELP_TEXT = (
        "Commands:\n"
        "  show                      - show current filtered table\n"
        "  segments                  - show segment statistics\n"
        "  segment <name>            - filter by segment type (e.g. High-Value Customer)\n"
        "  dates <start> <end>       - filter by transaction date range (YYYY-MM-DD)\n"
        "  reset                     - clear all filters\n"
        "  help                      - show this help\n"
        "  quit                      - exit"
    )

    def __init__(self):
        self._data = None
        self._view = None
        self._segment_filter = None
        self._start_date = None
        self._end_date = None

    # ------------------------------------------------------------------
    def load_processed_data(self, df):
        if df is None:
            raise ValueError("processed data must not be None")
        missing = [c for c in self.REQUIRED_COLUMNS if c not in df.columns]
        if missing:
            raise ValueError(f"processed data is missing columns: {missing}")

        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data = data.sort_values(["biz_id", "trans_date"], kind="mergesort").reset_index(drop=True)
        self._data = data
        self.reset_filters()

    def reset_filters(self):
        self._segment_filter = None
        self._start_date = None
        self._end_date = None
        self._view = self._data.copy() if self._data is not None else None
        return self._view

    def _apply_filters(self):
        if self._data is None:
            return None
        view = self._data
        if self._segment_filter is not None:
            view = view[view["segment"] == self._segment_filter]
        if self._start_date is not None:
            view = view[view["trans_date"] >= self._start_date]
        if self._end_date is not None:
            view = view[view["trans_date"] <= self._end_date]
        self._view = view.copy()
        return self._view

    def available_segments(self):
        if self._data is None or self._data.empty:
            return []
        return sorted(self._data["segment"].dropna().unique().tolist())

    def filter_by_segment(self, segment_name):
        """Filter by segment type (case-insensitive). Returns the filtered DataFrame."""
        if self._data is None:
            raise RuntimeError("No data loaded.")
        name = str(segment_name).strip()
        match = None
        for seg in self.available_segments():
            if seg.lower() == name.lower():
                match = seg
                break
        if match is None:
            # Unknown segment name: filter yields no rows, keep the requested name.
            match = name
        self._segment_filter = match
        return self._apply_filters()

    def filter_by_date_range(self, start, end):
        """Filter by inclusive date range. Raises ValueError on invalid dates."""
        if self._data is None:
            raise RuntimeError("No data loaded.")
        start_ts = pd.to_datetime(start, errors="coerce") if start is not None else None
        end_ts = pd.to_datetime(end, errors="coerce") if end is not None else None
        if start is not None and pd.isna(start_ts):
            raise ValueError(f"invalid start date: {start}")
        if end is not None and pd.isna(end_ts):
            raise ValueError(f"invalid end date: {end}")
        if start_ts is not None and end_ts is not None and start_ts > end_ts:
            raise ValueError("start date is after end date")
        self._start_date = start_ts
        self._end_date = end_ts
        return self._apply_filters()

    # ------------------------------------------------------------------
    def build_table(self, df=None):
        source = self._view if df is None else df
        if source is None:
            return pd.DataFrame(columns=[name for _, name in self.DISPLAY_MAP])
        table = source[[src for src, _ in self.DISPLAY_MAP]].copy()
        table = table.rename(columns={src: dst for src, dst in self.DISPLAY_MAP})
        table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d")
        table["avg_monthly_amount"] = table["avg_monthly_amount"].round(2)
        return table

    def render_table(self, df=None):
        table = self.build_table(df)
        if table.empty:
            return "(no rows match the current filters)"
        return table.to_string(index=False)

    def show(self):
        if self._view is None:
            print("No data loaded.")
            return
        filters = []
        if self._segment_filter is not None:
            filters.append(f"segment={self._segment_filter}")
        if self._start_date is not None:
            filters.append(f"start={self._start_date.strftime('%Y-%m-%d')}")
        if self._end_date is not None:
            filters.append(f"end={self._end_date.strftime('%Y-%m-%d')}")
        print(f"Rows: {len(self._view)}  Filters: {', '.join(filters) if filters else 'none'}")
        print(self.render_table(self._view))

    def segment_statistics(self):
        if self._data is None:
            return pd.DataFrame()
        total_stores = self._data["store_id"].nunique()
        has_amount = "amount" in self._data.columns
        total_amount = float(self._data["amount"].sum()) if has_amount else 0.0
        rows = []
        for seg, group in self._data.groupby("segment"):
            store_count = group["store_id"].nunique()
            seg_amount = float(group["amount"].sum()) if has_amount else 0.0
            rows.append(
                {
                    "segment": seg,
                    "store_count": int(store_count),
                    "store_count_proportion": round(store_count / total_stores, 4) if total_stores else 0.0,
                    "amount_contribution_proportion": round(seg_amount / total_amount, 4)
                    if total_amount
                    else 0.0,
                }
            )
        return pd.DataFrame(rows)

    # ------------------------------------------------------------------
    def run_interactive(self):
        print(self.HELP_TEXT)
        self.show()
        while True:
            try:
                line = input("query> ").strip()
            except EOFError:
                print()
                break
            if not line:
                continue
            parts = line.split()
            cmd = parts[0].lower()

            if cmd in ("quit", "exit", "q"):
                break
            elif cmd == "help":
                print(self.HELP_TEXT)
            elif cmd == "show":
                self.show()
            elif cmd in ("reset", "all"):
                self.reset_filters()
                self.show()
            elif cmd == "segments":
                stats = self.segment_statistics()
                print(stats.to_string(index=False) if not stats.empty else "(no data)")
            elif cmd == "segment":
                name = line[len(parts[0]):].strip()
                if not name:
                    print("Usage: segment <name>")
                    print("Available: " + ", ".join(self.available_segments()))
                    continue
                self.filter_by_segment(name)
                self.show()
            elif cmd == "dates":
                if len(parts) != 3:
                    print("Usage: dates <start YYYY-MM-DD> <end YYYY-MM-DD>")
                    continue
                try:
                    self.filter_by_date_range(parts[1], parts[2])
                except ValueError as exc:
                    print(f"Error: {exc}")
                    continue
                self.show()
            else:
                print(f"Unknown command: {cmd}. Type 'help' for the command list.")
