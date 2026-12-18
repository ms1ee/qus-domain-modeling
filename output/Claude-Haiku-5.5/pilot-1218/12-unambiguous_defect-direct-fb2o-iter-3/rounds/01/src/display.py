"""Command-line tabular display, segment statistics and interactive querying."""

import pandas as pd


class DataDisplay:
    SEGMENTS = [
        "High-Value Customer",
        "Important Retention Customer",
        "Important Development Customer",
        "Important Recovery Customer",
        "General Value Customer",
        "General Retained Customer",
        "General Development Customer",
        "General New Customer",
    ]
    DETAIL_LINK_HEADER = "Data Detail Link"
    TABLE_COLUMNS = [
        "biz_id",
        "trans_date",
        "store_id",
        "brand_name",
        "org_path",
        "private_domain_type",
        "segment",
        "avg_monthly_amount",
        "value_tag",
        DETAIL_LINK_HEADER,
    ]
    HELP_TEXT = (
        "Commands:\n"
        "  segment <name>        filter by RFM segment type (e.g. High-Value Customer)\n"
        "  dates <start> <end>   filter by transaction date range (YYYY-MM-DD)\n"
        "  clear                 remove all filters\n"
        "  stats                 show segment statistics\n"
        "  segments              list segment types\n"
        "  help                  show this help\n"
        "  quit                  exit"
    )

    def __init__(self):
        self.data = pd.DataFrame()
        self.segment_filter = None
        self.date_start = None
        self.date_end = None

    # ------------------------------------------------------------------
    def load_processed_data(self, df):
        if df is None:
            raise ValueError("No processed data provided.")
        d = df.copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"], errors="coerce")
        self.data = d
        self.clear_filters()

    def clear_filters(self):
        self.segment_filter = None
        self.date_start = None
        self.date_end = None

    # ------------------------------------------------------------------
    def filter_by_segment(self, segment):
        matched = self._match_segment(segment)
        if matched is None:
            raise ValueError(f"Unknown segment type: {segment}")
        self.segment_filter = matched
        return self.get_filtered_data()

    def filter_by_date_range(self, start, end):
        try:
            start_ts = pd.to_datetime(start)
            end_ts = pd.to_datetime(end)
        except (ValueError, TypeError) as exc:
            raise ValueError("Dates must be in YYYY-MM-DD format.") from exc
        if pd.isna(start_ts) or pd.isna(end_ts):
            raise ValueError("Dates must be in YYYY-MM-DD format.")
        if start_ts > end_ts:
            raise ValueError("Start date must not be after end date.")
        self.date_start = start_ts.normalize()
        self.date_end = end_ts.normalize()
        return self.get_filtered_data()

    def get_filtered_data(self):
        d = self.data
        if d.empty:
            return d.copy()
        if self.segment_filter is not None:
            d = d[d["segment"] == self.segment_filter]
        if self.date_start is not None:
            d = d[d["trans_date"].dt.normalize() >= self.date_start]
        if self.date_end is not None:
            d = d[d["trans_date"].dt.normalize() <= self.date_end]
        return d.copy()

    def _match_segment(self, segment):
        if segment is None:
            return None
        key = str(segment).strip().lower()
        for s in self.SEGMENTS:
            if s.lower() == key:
                return s
        return None

    # ------------------------------------------------------------------
    def build_table(self, df=None):
        d = (df if df is not None else self.get_filtered_data()).copy()
        if d.empty:
            return pd.DataFrame(columns=self.TABLE_COLUMNS)
        d = d.rename(
            columns={
                "monetary": "avg_monthly_amount",
                "detail_link": self.DETAIL_LINK_HEADER,
            }
        )
        for col in self.TABLE_COLUMNS:
            if col not in d.columns:
                d[col] = None
        d = d.sort_values(["biz_id", "trans_date"], kind="mergesort")
        return d[self.TABLE_COLUMNS].reset_index(drop=True)

    def render_table(self, df=None):
        table = self.build_table(df)
        if table.empty:
            return "No records match the current filters."
        table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d")
        table["avg_monthly_amount"] = pd.to_numeric(
            table["avg_monthly_amount"], errors="coerce"
        ).round(2)
        return table.to_string(index=False)

    def display_table(self, df=None):
        print(self.render_table(df))

    # ------------------------------------------------------------------
    def segment_statistics(self, df=None):
        d = df if df is not None else self.data
        columns = ["segment", "store_count", "store_ratio_pct", "amount_total", "amount_ratio_pct"]
        out = pd.DataFrame({"segment": self.SEGMENTS})
        if d is None or d.empty:
            out["store_count"] = 0
            out["store_ratio_pct"] = 0.0
            out["amount_total"] = 0.0
            out["amount_ratio_pct"] = 0.0
            return out[columns]

        store_counts = d.groupby("segment")["store_id"].nunique()
        amounts = d.groupby("segment")["amount"].sum()
        total_stores = d["store_id"].nunique()
        total_amount = float(d["amount"].sum())

        out["store_count"] = out["segment"].map(store_counts).fillna(0).astype(int)
        out["amount_total"] = out["segment"].map(amounts).fillna(0.0).astype(float)
        if total_stores:
            out["store_ratio_pct"] = (out["store_count"] / total_stores * 100).round(2)
        else:
            out["store_ratio_pct"] = 0.0
        if total_amount:
            out["amount_ratio_pct"] = (out["amount_total"] / total_amount * 100).round(2)
        else:
            out["amount_ratio_pct"] = 0.0
        out["amount_total"] = out["amount_total"].round(2)
        return out[columns]

    def display_statistics(self, df=None):
        print(self.segment_statistics(df).to_string(index=False))

    # ------------------------------------------------------------------
    def run_interactive(self, input_func=input, output_func=print):
        output_func("Interactive query mode. Type 'help' for commands.")
        output_func(self.render_table())
        while True:
            try:
                line = input_func("query> ")
            except EOFError:
                break
            if line is None:
                break
            line = line.strip()
            if not line:
                continue
            parts = line.split()
            cmd = parts[0].lower()
            try:
                if cmd in ("quit", "exit", "q"):
                    break
                elif cmd == "help":
                    output_func(self.HELP_TEXT)
                    continue
                elif cmd == "segments":
                    for s in self.SEGMENTS:
                        output_func(f"  - {s}")
                    continue
                elif cmd == "clear":
                    self.clear_filters()
                elif cmd == "stats":
                    output_func(self.segment_statistics().to_string(index=False))
                    continue
                elif cmd == "segment":
                    name = line[len(parts[0]):].strip()
                    self.filter_by_segment(name)
                elif cmd == "dates":
                    if len(parts) != 3:
                        output_func("Usage: dates <start YYYY-MM-DD> <end YYYY-MM-DD>")
                        continue
                    self.filter_by_date_range(parts[1], parts[2])
                else:
                    output_func(f"Unknown command: {cmd}. Type 'help' for commands.")
                    continue
            except ValueError as exc:
                output_func(f"Error: {exc}")
                continue
            output_func(self.render_table())
        output_func("Exiting interactive query mode.")
