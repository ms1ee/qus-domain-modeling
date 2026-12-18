"""Command-line display and interactive query for processed store data."""

import pandas as pd


class DataDisplay:
    """Tabular display with interactive filtering by segment and date range."""

    SEGMENT_NAMES = [
        "High-Value Customer",
        "Important Retention Customer",
        "Important Development Customer",
        "Important Recovery Customer",
        "General Value Customer",
        "General Retained Customer",
        "General Development Customer",
        "General New Customer",
    ]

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
        "org_path": "Org Path",
        "private_domain_type": "Private Domain",
        "segment": "RFM Segment",
        "monetary": "Avg Monthly Amount",
        "value_tag": "Value Tag",
        "detail_link": "Data Detail Link",
    }

    HELP_TEXT = (
        "Commands:\n"
        "  show                      - show all records (clears filters)\n"
        "  segments                  - show segment statistics\n"
        "  segment <segment name>    - filter by RFM segment type\n"
        "  dates <YYYY-MM-DD> <YYYY-MM-DD> - filter by transaction date range\n"
        "  reset                     - clear all filters\n"
        "  help                      - show this help\n"
        "  quit                      - exit"
    )

    def __init__(self):
        self._data = pd.DataFrame()
        self._view = pd.DataFrame()
        self._segment_filter = None
        self._date_range = None

    def load_processed_data(self, df):
        """Load the output of DataProcessor.process_all().

        Works with whatever subset of the expected columns is present.
        """
        if df is None:
            raise ValueError("Processed data must not be None")

        data = df.copy()
        if "trans_date" in data.columns and not data.empty:
            data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")

        sort_cols = [c for c in ["biz_id", "trans_date"] if c in data.columns]
        if sort_cols and not data.empty:
            data = data.sort_values(sort_cols, kind="mergesort").reset_index(drop=True)
        else:
            data = data.reset_index(drop=True)

        self._data = data
        self._segment_filter = None
        self._date_range = None
        self._view = self._data.copy()

    def _display_columns(self, df):
        return [c for c in self.DISPLAY_COLUMNS if c in df.columns]

    def get_view(self):
        """Return the currently filtered view."""
        return self._view.copy()

    def clear_filters(self):
        self._segment_filter = None
        self._date_range = None
        self._view = self._data.copy()
        return self._view.copy()

    def filter_by_segment(self, segment):
        """Filter the table by an RFM segment type (exact name)."""
        self._segment_filter = segment
        return self._apply_filters()

    def filter_by_date_range(self, start, end):
        """Filter the table by transaction date range (inclusive)."""
        start_ts = pd.to_datetime(start)
        end_ts = pd.to_datetime(end)
        if start_ts > end_ts:
            raise ValueError("Start date must not be later than end date")
        self._date_range = (start_ts, end_ts)
        return self._apply_filters()

    def _apply_filters(self):
        view = self._data
        if not view.empty:
            if self._segment_filter is not None and "segment" in view.columns:
                view = view[view["segment"] == self._segment_filter]
            if self._date_range is not None and "trans_date" in view.columns:
                start_ts, end_ts = self._date_range
                view = view[(view["trans_date"] >= start_ts) & (view["trans_date"] <= end_ts)]
        self._view = view.copy()
        return self._view.copy()

    def render_table(self, df=None):
        """Render a DataFrame as a text table with friendly headers."""
        source = self._view if df is None else df
        if source is None or source.empty:
            return "No matching records."
        cols = self._display_columns(source)
        if not cols:
            return "No displayable columns."
        out = source[cols].copy()
        if "trans_date" in out.columns:
            out["trans_date"] = pd.to_datetime(out["trans_date"]).dt.strftime("%Y-%m-%d")
        if "monetary" in out.columns:
            out["monetary"] = out["monetary"].map(
                lambda v: f"{v:,.2f}" if pd.notna(v) else ""
            )
        out = out.rename(columns=self.HEADERS)
        return out.to_string(index=False)

    def segment_statistics(self):
        """Store count and amount contribution proportions per segment type."""
        columns = [
            "segment",
            "store_count",
            "store_count_proportion",
            "amount",
            "amount_contribution_proportion",
        ]
        data = self._data
        has_data = (
            not data.empty
            and "store_id" in data.columns
            and "segment" in data.columns
        )
        has_amount = has_data and "amount" in data.columns

        total_stores = int(data["store_id"].nunique()) if has_data else 0
        total_amount = float(data["amount"].sum()) if has_amount else 0.0

        rows = []
        for seg in self.SEGMENT_NAMES:
            if has_data:
                sub = data[data["segment"] == seg]
            else:
                sub = pd.DataFrame()
            stores = int(sub["store_id"].nunique()) if not sub.empty else 0
            amount = float(sub["amount"].sum()) if (not sub.empty and has_amount) else 0.0
            rows.append(
                {
                    "segment": seg,
                    "store_count": stores,
                    "store_count_proportion": stores / total_stores if total_stores else 0.0,
                    "amount": amount,
                    "amount_contribution_proportion": amount / total_amount if total_amount else 0.0,
                }
            )
        return pd.DataFrame(rows, columns=columns)

    def _render_statistics(self):
        stats = self.segment_statistics()
        out = stats.copy()
        out["store_count_proportion"] = out["store_count_proportion"].map(lambda v: f"{v:.2%}")
        out["amount"] = out["amount"].map(lambda v: f"{v:,.2f}")
        out["amount_contribution_proportion"] = out["amount_contribution_proportion"].map(
            lambda v: f"{v:.2%}"
        )
        out = out.rename(
            columns={
                "segment": "RFM Segment",
                "store_count": "Stores",
                "store_count_proportion": "Store %",
                "amount": "Total Amount",
                "amount_contribution_proportion": "Amount %",
            }
        )
        return out.to_string(index=False)

    def _filter_summary(self):
        seg = self._segment_filter if self._segment_filter is not None else "all"
        if self._date_range is not None:
            dates = f"{self._date_range[0]:%Y-%m-%d} to {self._date_range[1]:%Y-%m-%d}"
        else:
            dates = "all"
        return f"Filters -> segment: {seg}; dates: {dates}; records: {len(self._view)}"

    def _match_segment(self, text):
        target = text.strip().lower()
        for seg in self.SEGMENT_NAMES:
            if seg.lower() == target:
                return seg
        return None

    def run_interactive(self, input_func=input, output_func=print):
        """Run the interactive query loop."""
        output_func("High-value store operations analytics")
        output_func(self.HELP_TEXT)
        output_func(self._filter_summary())
        output_func(self.render_table())

        while True:
            try:
                line = input_func("\nquery> ")
            except (EOFError, KeyboardInterrupt):
                output_func("")
                break

            if line is None:
                break
            line = line.strip()
            if not line:
                continue

            cmd, _, arg = line.partition(" ")
            cmd = cmd.lower()
            arg = arg.strip()

            if cmd in ("quit", "exit", "q"):
                break
            elif cmd == "help":
                output_func(self.HELP_TEXT)
            elif cmd == "show":
                self.clear_filters()
                output_func(self.render_table())
                output_func(self._filter_summary())
            elif cmd == "reset":
                self.clear_filters()
                output_func("Filters cleared.")
                output_func(self._filter_summary())
            elif cmd == "segments":
                output_func(self._render_statistics())
            elif cmd == "segment":
                seg = self._match_segment(arg)
                if seg is None:
                    output_func("Unknown segment. Valid segments:")
                    for name in self.SEGMENT_NAMES:
                        output_func(f"  - {name}")
                    continue
                self.filter_by_segment(seg)
                output_func(self.render_table())
                output_func(self._filter_summary())
            elif cmd == "dates":
                parts = arg.split()
                if len(parts) != 2:
                    output_func("Usage: dates <YYYY-MM-DD> <YYYY-MM-DD>")
                    continue
                try:
                    self.filter_by_date_range(parts[0], parts[1])
                except (ValueError, TypeError) as exc:
                    output_func(f"Invalid date range: {exc}")
                    continue
                output_func(self.render_table())
                output_func(self._filter_summary())
            else:
                output_func(f"Unknown command: {cmd}. Type 'help' for commands.")
