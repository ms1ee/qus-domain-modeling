"""Command-line display and interactive query for processed store data."""

import pandas as pd


class DataDisplay:
    """Shows the processed data as a table and supports interactive filtering."""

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
    COLUMN_LABELS = {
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
    HELP_TEXT = (
        "Commands:\n"
        "  show                      show the current filtered table\n"
        "  segments                  list available segment types\n"
        "  segment <name>            filter by segment type (use 'all' to clear)\n"
        "  dates <start> <end>       filter by trans_date range, YYYY-MM-DD (use 'all' to clear)\n"
        "  stats                     show segment statistics\n"
        "  reset                     clear all filters\n"
        "  help                      show this help\n"
        "  quit                      exit"
    )

    def __init__(self):
        self._data = pd.DataFrame()
        self._segment_filter = None
        self._start_date = None
        self._end_date = None

    # ------------------------------------------------------------------
    # Data loading and filtering
    # ------------------------------------------------------------------
    def load_processed_data(self, df):
        """Load the output of DataProcessor.process_all()."""
        data = df.copy() if df is not None else pd.DataFrame()
        if "trans_date" in data.columns:
            data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        sort_cols = [c for c in ["biz_id", "trans_date"] if c in data.columns]
        if sort_cols and not data.empty:
            data = data.sort_values(sort_cols, kind="mergesort")
        self._data = data.reset_index(drop=True)
        self._segment_filter = None
        self._start_date = None
        self._end_date = None

    def available_segments(self):
        if self._data.empty or "segment" not in self._data.columns:
            return []
        return sorted(self._data["segment"].dropna().unique().tolist())

    def filter_by_segment(self, segment):
        """Set the segment filter (None or 'all' clears it) and return filtered rows."""
        if segment is None or str(segment).strip().lower() in ("", "all"):
            self._segment_filter = None
        else:
            self._segment_filter = str(segment).strip()
        return self.get_filtered_data()

    def filter_by_date_range(self, start=None, end=None):
        """Set the trans_date range (None clears a bound) and return filtered rows."""
        start_ts = pd.to_datetime(start) if start else None
        end_ts = pd.to_datetime(end) if end else None
        if start_ts is not None and end_ts is not None and start_ts > end_ts:
            raise ValueError("start date must not be later than end date")
        self._start_date = start_ts
        self._end_date = end_ts
        return self.get_filtered_data()

    def reset_filters(self):
        self._segment_filter = None
        self._start_date = None
        self._end_date = None
        return self.get_filtered_data()

    def get_filtered_data(self):
        df = self._data
        if df.empty:
            return df.copy()
        if self._segment_filter is not None and "segment" in df.columns:
            df = df[df["segment"] == self._segment_filter]
        if self._start_date is not None and "trans_date" in df.columns:
            df = df[df["trans_date"] >= self._start_date]
        if self._end_date is not None and "trans_date" in df.columns:
            df = df[df["trans_date"] < self._end_date + pd.Timedelta(days=1)]
        return df.reset_index(drop=True)

    # ------------------------------------------------------------------
    # Rendering
    # ------------------------------------------------------------------
    def build_table(self, df=None):
        if df is None:
            df = self.get_filtered_data()
        cols = [c for c in self.DISPLAY_COLUMNS if c in df.columns]
        out = df[cols].copy()
        if "trans_date" in out.columns:
            out["trans_date"] = out["trans_date"].dt.strftime("%Y-%m-%d")
        if "monetary" in out.columns:
            out["monetary"] = out["monetary"].astype(float).round(2)
        return out.rename(columns=self.COLUMN_LABELS)

    def format_table(self, df=None):
        table = self.build_table(df)
        if table.empty:
            return "(no matching records)"
        return table.to_string(index=False, max_colwidth=None)

    def format_statistics(self):
        df = self._data
        if df.empty or "segment" not in df.columns:
            return "(no data)"
        total_stores = df["store_id"].nunique()
        total_amount = float(df["amount"].sum()) if "amount" in df.columns else 0.0
        stats = (
            df.groupby("segment")
            .agg(store_count=("store_id", "nunique"), amount_total=("amount", "sum"))
            .reset_index()
        )
        stats["store_ratio_%"] = (stats["store_count"] / max(total_stores, 1) * 100).round(2)
        stats["amount_ratio_%"] = (
            (stats["amount_total"] / total_amount * 100) if total_amount else 0.0
        )
        stats["amount_ratio_%"] = pd.Series(stats["amount_ratio_%"]).round(2)
        stats = stats.sort_values("store_count", ascending=False)
        stats = stats.rename(columns={"segment": "RFM Segment", "store_count": "Stores",
                                      "amount_total": "Amount"})
        return stats[["RFM Segment", "Stores", "store_ratio_%", "Amount",
                      "amount_ratio_%"]].to_string(index=False)

    def show(self, output_func=print):
        df = self.get_filtered_data()
        filters = []
        if self._segment_filter is not None:
            filters.append(f"segment={self._segment_filter}")
        if self._start_date is not None:
            filters.append(f"start={self._start_date.strftime('%Y-%m-%d')}")
        if self._end_date is not None:
            filters.append(f"end={self._end_date.strftime('%Y-%m-%d')}")
        output_func(
            f"Filters: {', '.join(filters) if filters else 'none'} | rows: {len(df)}"
        )
        output_func(self.format_table(df))

    # ------------------------------------------------------------------
    # Interactive loop
    # ------------------------------------------------------------------
    def run_interactive(self, input_func=input, output_func=print):
        if self._data.empty:
            output_func("No processed data to display.")
            return
        output_func("High-value store operations console. Type 'help' for commands.")
        self.show(output_func)

        while True:
            try:
                line = input_func("query> ").strip()
            except (EOFError, KeyboardInterrupt):
                output_func("")
                break
            if not line:
                continue

            parts = line.split(maxsplit=1)
            cmd = parts[0].lower()
            arg = parts[1].strip() if len(parts) > 1 else ""

            try:
                if cmd in ("quit", "exit", "q"):
                    break
                elif cmd == "help":
                    output_func(self.HELP_TEXT)
                elif cmd == "show":
                    self.show(output_func)
                elif cmd == "segments":
                    segs = self.available_segments()
                    output_func("\n".join(segs) if segs else "(no segments)")
                elif cmd == "segment":
                    self.filter_by_segment(arg)
                    self.show(output_func)
                elif cmd == "dates":
                    tokens = arg.split()
                    if not tokens or tokens[0].lower() == "all":
                        self.filter_by_date_range(None, None)
                    elif len(tokens) == 2:
                        self.filter_by_date_range(tokens[0], tokens[1])
                    else:
                        output_func("Usage: dates <start YYYY-MM-DD> <end YYYY-MM-DD> | dates all")
                        continue
                    self.show(output_func)
                elif cmd == "stats":
                    output_func(self.format_statistics())
                elif cmd == "reset":
                    self.reset_filters()
                    self.show(output_func)
                else:
                    output_func(f"Unknown command: {cmd}. Type 'help' for commands.")
            except (ValueError, TypeError) as exc:
                output_func(f"Error: {exc}")
