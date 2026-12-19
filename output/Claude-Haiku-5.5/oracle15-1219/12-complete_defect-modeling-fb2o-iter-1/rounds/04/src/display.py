"""Command-line display and interactive query of processed store analytics."""

import pandas as pd


class DataDisplay:
    """Presents processed results in a table and supports interactive filtering."""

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
    REQUIRED_COLUMNS = list(COLUMN_LABELS.keys()) + ["amount"]

    HELP_TEXT = (
        "Commands:\n"
        "  show                      - show the current filtered table\n"
        "  segments                  - list available segment types\n"
        "  segment <name|number>     - filter by RFM segment type (no argument clears it)\n"
        "  dates <start> <end>       - filter by transaction date range (YYYY-MM-DD)\n"
        "  dates clear               - clear the date range filter\n"
        "  clear                     - clear all filters\n"
        "  stats                     - segment store-count and amount-contribution statistics\n"
        "  help                      - show this help\n"
        "  quit                      - exit"
    )

    def __init__(self):
        self._df = pd.DataFrame(columns=self.REQUIRED_COLUMNS)
        self._filters = {"segment": None, "start_date": None, "end_date": None}

    def load_processed_data(self, df):
        if df is None:
            raise ValueError("processed data is None")
        missing = [c for c in self.REQUIRED_COLUMNS if c not in df.columns]
        if missing:
            raise ValueError(f"processed data is missing columns: {missing}")
        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        self._df = data.reset_index(drop=True)
        self._filters = {"segment": None, "start_date": None, "end_date": None}

    def get_segments(self):
        if len(self._df) == 0:
            return []
        return sorted(self._df["segment"].dropna().unique().tolist())

    def filter_data(self, segment=None, start_date=None, end_date=None):
        """Return the subset of processed rows matching the given filters."""
        df = self._df
        mask = pd.Series(True, index=df.index)
        if segment:
            mask &= df["segment"] == segment
        if start_date is not None:
            mask &= df["trans_date"] >= pd.Timestamp(start_date)
        if end_date is not None:
            mask &= df["trans_date"] <= pd.Timestamp(end_date)
        return df[mask].copy()

    def build_table(self, df):
        """Rows ordered by business group and transaction date, with display labels."""
        columns = list(self.COLUMN_LABELS.keys())
        if df is None or len(df) == 0:
            return pd.DataFrame(columns=list(self.COLUMN_LABELS.values()))
        table = df.sort_values(["biz_id", "trans_date"], kind="mergesort")[columns].copy()
        table["trans_date"] = table["trans_date"].dt.strftime("%Y-%m-%d")
        table["monetary"] = table["monetary"].astype(float).round(2)
        table = table.rename(columns=self.COLUMN_LABELS)
        return table.reset_index(drop=True)

    def format_table(self, df):
        table = self.build_table(df)
        if len(table) == 0:
            return "No records match the current filters."
        return table.to_string(index=False)

    def segment_statistics(self, df=None):
        """Store-count proportion and transaction-amount contribution proportion per segment."""
        base = self._df if df is None else df
        columns = ["segment", "store_count", "store_count_proportion", "amount_contribution_proportion"]
        if base is None or len(base) == 0:
            return pd.DataFrame(columns=columns)

        total_stores = base["store_id"].nunique()
        total_amount = float(base["amount"].sum())
        grouped = (
            base.groupby("segment")
            .agg(store_count=("store_id", "nunique"), amount_total=("amount", "sum"))
            .reset_index()
        )
        grouped["store_count_proportion"] = grouped["store_count"] / total_stores if total_stores else 0.0
        grouped["amount_contribution_proportion"] = (
            grouped["amount_total"] / total_amount if total_amount else 0.0
        )
        grouped["store_count_proportion"] = grouped["store_count_proportion"].astype(float).round(4)
        grouped["amount_contribution_proportion"] = grouped["amount_contribution_proportion"].astype(float).round(4)
        return grouped[columns].reset_index(drop=True)

    def format_statistics(self, df=None):
        stats = self.segment_statistics(df)
        if len(stats) == 0:
            return "No statistics available."
        pretty = stats.copy()
        pretty["store_count_proportion"] = (pretty["store_count_proportion"] * 100).round(2).astype(str) + "%"
        pretty["amount_contribution_proportion"] = (
            (pretty["amount_contribution_proportion"] * 100).round(2).astype(str) + "%"
        )
        return pretty.to_string(index=False)

    def run_interactive(self, input_func=input, output_func=print):
        """Interactive loop: each filter command re-renders the table in place."""
        out = output_func
        out("Retail High-Value Store Operations - Query Console")
        out(self.HELP_TEXT)
        self._render(out)

        while True:
            try:
                line = input_func("query> ").strip()
            except (EOFError, KeyboardInterrupt):
                out("")
                break
            if not line:
                continue

            cmd, _, arg = line.partition(" ")
            cmd = cmd.lower()
            arg = arg.strip()

            if cmd in ("quit", "exit", "q"):
                break
            elif cmd == "help":
                out(self.HELP_TEXT)
            elif cmd == "segments":
                segments = self.get_segments()
                if not segments:
                    out("No segments available.")
                for idx, name in enumerate(segments, start=1):
                    out(f"  {idx}. {name}")
            elif cmd == "segment":
                self._set_segment(arg, out)
                self._render(out)
            elif cmd == "dates":
                self._set_dates(arg, out)
                self._render(out)
            elif cmd == "clear":
                self._filters = {"segment": None, "start_date": None, "end_date": None}
                self._render(out)
            elif cmd == "show":
                self._render(out)
            elif cmd == "stats":
                out(self.format_statistics())
            else:
                out(f"Unknown command: {cmd}. Type 'help' for the command list.")
        return None

    # ------------------------------------------------------------------ #
    def _render(self, out):
        filtered = self.filter_data(
            segment=self._filters["segment"],
            start_date=self._filters["start_date"],
            end_date=self._filters["end_date"],
        )
        active = []
        if self._filters["segment"]:
            active.append(f"segment={self._filters['segment']}")
        if self._filters["start_date"] is not None:
            active.append(f"start={pd.Timestamp(self._filters['start_date']).strftime('%Y-%m-%d')}")
        if self._filters["end_date"] is not None:
            active.append(f"end={pd.Timestamp(self._filters['end_date']).strftime('%Y-%m-%d')}")
        out(f"Filters: {', '.join(active) if active else 'none'} | rows: {len(filtered)}")
        out(self.format_table(filtered))

    def _set_segment(self, arg, out):
        if not arg:
            self._filters["segment"] = None
            return
        segments = self.get_segments()
        if arg.isdigit():
            idx = int(arg) - 1
            if 0 <= idx < len(segments):
                self._filters["segment"] = segments[idx]
                return
            out(f"Invalid segment number: {arg}")
            return
        for name in segments:
            if name.lower() == arg.lower():
                self._filters["segment"] = name
                return
        out(f"Unknown segment: {arg}. Type 'segments' to list available segments.")

    def _set_dates(self, arg, out):
        parts = arg.split()
        if not parts or parts == ["clear"]:
            self._filters["start_date"] = None
            self._filters["end_date"] = None
            return
        if len(parts) != 2:
            out("Usage: dates <start YYYY-MM-DD> <end YYYY-MM-DD>")
            return
        try:
            start = pd.Timestamp(parts[0])
            end = pd.Timestamp(parts[1])
        except (ValueError, TypeError):
            out("Invalid date format. Use YYYY-MM-DD.")
            return
        if start > end:
            out("Start date must not be later than end date.")
            return
        self._filters["start_date"] = start
        self._filters["end_date"] = end
