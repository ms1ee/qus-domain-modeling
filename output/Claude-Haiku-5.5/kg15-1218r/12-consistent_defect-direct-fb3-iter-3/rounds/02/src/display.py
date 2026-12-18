"""Command-line tabular display and interactive query for processed results."""

import pandas as pd


class DataDisplay:
    """Presents processed store-transaction data in tables and supports filtering."""

    COLUMN_MAP = {
        "biz_id": "Business Group",
        "trans_date": "Transaction Date",
        "store_id": "Store ID",
        "brand_name": "Brand",
        "org_path": "Org Structure",
        "private_domain_type": "Private Domain Type",
        "segment": "RFM Segment",
        "monetary": "Avg Monthly Amount",
        "value_tag": "Value Tag",
        "detail_link": "Data Detail Link",
    }

    def __init__(self):
        self.data = pd.DataFrame()
        self.filtered = pd.DataFrame()
        self.segment_filter = None
        self.date_range = None

    def load_processed_data(self, df):
        self.data = df.copy() if df is not None else pd.DataFrame()
        if "trans_date" in self.data.columns:
            self.data["trans_date"] = pd.to_datetime(self.data["trans_date"], errors="coerce")
        self.reset_filters()

    # ----------------------------------------------------------- filtering
    def reset_filters(self):
        self.segment_filter = None
        self.date_range = None
        self._apply_filters()

    def filter_by_segment(self, segment=None):
        """Filter by RFM segment type (case-insensitive). None clears the filter."""
        self.segment_filter = segment.strip() if segment and segment.strip() else None
        self._apply_filters()
        return self.filtered

    def filter_by_date_range(self, start=None, end=None):
        """Filter transactions by inclusive date range (YYYY-MM-DD). None clears."""
        if start is None and end is None:
            self.date_range = None
        else:
            start_ts = pd.to_datetime(start) if start else None
            end_ts = pd.to_datetime(end) if end else None
            self.date_range = (start_ts, end_ts)
        self._apply_filters()
        return self.filtered

    def _apply_filters(self):
        f = self.data
        if f.empty:
            self.filtered = f.copy()
            return
        if self.segment_filter and "segment" in f.columns:
            target = self.segment_filter.lower()
            f = f[f["segment"].astype(str).str.lower() == target]
        if self.date_range and "trans_date" in f.columns:
            start_ts, end_ts = self.date_range
            if start_ts is not None:
                f = f[f["trans_date"] >= start_ts]
            if end_ts is not None:
                f = f[f["trans_date"] <= end_ts + pd.Timedelta(days=1) - pd.Timedelta(seconds=1)]
        self.filtered = f.copy()

    def available_segments(self):
        if self.data.empty or "segment" not in self.data.columns:
            return []
        return sorted(self.data["segment"].dropna().unique().tolist())

    # ------------------------------------------------------------ rendering
    def build_table(self, df=None):
        base = self.filtered if df is None else df
        if base is None or base.empty:
            return pd.DataFrame(columns=list(self.COLUMN_MAP.values()))
        cols = [c for c in self.COLUMN_MAP if c in base.columns]
        table = base[cols].copy()
        sort_cols = [c for c in ["biz_id", "trans_date"] if c in table.columns]
        if sort_cols:
            table = table.sort_values(sort_cols, kind="mergesort")
        if "trans_date" in table.columns:
            table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d")
        if "monetary" in table.columns:
            table["monetary"] = table["monetary"].round(2)
        # Keep the data detail link as the last column
        ordered = [c for c in self.COLUMN_MAP if c in table.columns and c != "detail_link"]
        if "detail_link" in table.columns:
            ordered.append("detail_link")
        table = table[ordered].rename(columns=self.COLUMN_MAP)
        return table.reset_index(drop=True)

    def segment_statistics(self, df=None):
        """Store-count and amount-contribution proportions per segment type."""
        cols = ["segment", "store_count", "store_ratio", "amount_total", "amount_ratio"]
        base = self.data if df is None else df
        if base is None or base.empty or "segment" not in base.columns:
            return pd.DataFrame(columns=cols)

        total_stores = base["store_id"].nunique()
        total_amount = float(base["amount"].sum())
        rows = []
        for seg, g in base.groupby("segment"):
            store_count = g["store_id"].nunique()
            amount_total = float(g["amount"].sum())
            rows.append({
                "segment": seg,
                "store_count": int(store_count),
                "store_ratio": round(100.0 * store_count / total_stores, 2) if total_stores else 0.0,
                "amount_total": round(amount_total, 2),
                "amount_ratio": round(100.0 * amount_total / total_amount, 2) if total_amount else 0.0,
            })
        result = pd.DataFrame(rows, columns=cols)
        return result.sort_values("store_count", ascending=False).reset_index(drop=True)

    def render(self, df=None):
        table = self.build_table(df)
        if table.empty:
            return "No records to display."
        return table.to_string(index=False)

    def render_statistics(self, df=None):
        stats = self.segment_statistics(df)
        if stats.empty:
            return "No segment statistics available."
        return stats.to_string(index=False)

    # ---------------------------------------------------------- interaction
    def interactive_session(self, input_func=input, output_func=print):
        """Command loop for interactive querying."""
        output_func("Interactive query. Type 'help' for commands.")
        output_func(self.render())
        while True:
            try:
                line = input_func("query> ")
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
                output_func(self._help_text())
            elif cmd in ("segment", "seg"):
                self.filter_by_segment(arg if arg else None)
                output_func(self.render())
            elif cmd == "segments":
                segs = self.available_segments()
                output_func("\n".join(segs) if segs else "No segments available.")
            elif cmd == "date":
                parts = arg.split()
                if not parts or parts[0].lower() == "clear":
                    self.filter_by_date_range(None, None)
                elif len(parts) == 2:
                    try:
                        self.filter_by_date_range(parts[0], parts[1])
                    except (ValueError, TypeError):
                        output_func("Invalid date format. Use: date YYYY-MM-DD YYYY-MM-DD")
                        continue
                else:
                    output_func("Usage: date YYYY-MM-DD YYYY-MM-DD | date clear")
                    continue
                output_func(self.render())
            elif cmd == "reset":
                self.reset_filters()
                output_func(self.render())
            elif cmd == "show":
                output_func(self.render())
            elif cmd == "stats":
                output_func(self.render_statistics(self.filtered))
            else:
                output_func(f"Unknown command: {cmd}. Type 'help' for commands.")

    @staticmethod
    def _help_text():
        return (
            "Commands:\n"
            "  segments                      list available RFM segment types\n"
            "  segment <name>                filter by segment type (no name clears)\n"
            "  date <start> <end>            filter by date range YYYY-MM-DD\n"
            "  date clear                    clear date filter\n"
            "  stats                         segment store/amount proportions\n"
            "  show                          show current filtered table\n"
            "  reset                         clear all filters\n"
            "  help                          show this help\n"
            "  quit                          exit"
        )
