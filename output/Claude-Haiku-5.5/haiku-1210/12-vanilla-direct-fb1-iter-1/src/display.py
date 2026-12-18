"""Command-line display and interactive querying of processed store data."""

import pandas as pd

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

DISPLAY_HEADERS = {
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

REQUIRED_PROCESSED_COLUMNS = ["biz_id", "store_id", "trans_date", "segment", "value_tag", "detail_link"]

HELP_TEXT = (
    "Commands:\n"
    "  show                      - show the table with current filters\n"
    "  segment <name>            - filter by RFM segment (e.g. High-Value Customer)\n"
    "  segment all               - clear the segment filter\n"
    "  dates <start> <end>       - filter by transaction date range (YYYY-MM-DD, use - for open)\n"
    "  dates all                 - clear the date filter\n"
    "  segments                  - show segment statistics\n"
    "  reset                     - clear all filters\n"
    "  help                      - show this help\n"
    "  quit                      - exit"
)


class DataDisplay:
    """Presents processed analytics data as tables and supports interactive queries."""

    def __init__(self):
        self.data = None

    def load_processed_data(self, df):
        if df is None:
            raise ValueError("No processed data provided")
        missing = [c for c in REQUIRED_PROCESSED_COLUMNS if c not in df.columns]
        if missing:
            raise ValueError(f"Processed data is missing columns: {missing}")
        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        self.data = data.reset_index(drop=True)

    def _source(self, df=None):
        if df is not None:
            return df.copy()
        if self.data is None:
            raise ValueError("No processed data loaded. Call load_processed_data() first.")
        return self.data.copy()

    def build_table(self, df=None):
        """Build the display table: rows by business group and date, link column last."""
        source = self._source(df)
        if source.empty:
            return pd.DataFrame(columns=[DISPLAY_HEADERS[c] for c in DISPLAY_COLUMNS])

        source["trans_date"] = pd.to_datetime(source["trans_date"], errors="coerce")
        source = source.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort")
        for col in DISPLAY_COLUMNS:
            if col not in source.columns:
                source[col] = ""
        source["trans_date"] = source["trans_date"].dt.strftime("%Y-%m-%d")
        if pd.api.types.is_numeric_dtype(source["monetary"]):
            source["monetary"] = source["monetary"].round(2)

        table = source[DISPLAY_COLUMNS].rename(columns=DISPLAY_HEADERS)
        return table.reset_index(drop=True)

    def filter_by_segment(self, segment, df=None):
        source = self._source(df)
        if segment is None:
            return source
        target = str(segment).strip().lower()
        mask = source["segment"].astype(str).str.strip().str.lower() == target
        return source[mask].reset_index(drop=True)

    def filter_by_date_range(self, start=None, end=None, df=None):
        source = self._source(df)
        if start is not None and str(start).strip() not in ("", "-"):
            start_ts = pd.to_datetime(start)
            source = source[source["trans_date"] >= start_ts]
        if end is not None and str(end).strip() not in ("", "-"):
            end_ts = pd.to_datetime(end)
            source = source[source["trans_date"] <= end_ts]
        return source.reset_index(drop=True)

    def apply_filters(self, segment=None, start=None, end=None, df=None):
        result = self._source(df)
        if segment is not None and str(segment).strip() and str(segment).strip().lower() != "all":
            result = self.filter_by_segment(segment, result)
        if start is not None or end is not None:
            result = self.filter_by_date_range(start, end, result)
        return result.reset_index(drop=True)

    def segment_summary(self, df=None):
        source = self._source(df)
        if source.empty:
            return pd.DataFrame(columns=["segment", "store_count", "store_ratio", "amount_sum", "amount_ratio"])
        stores = source.groupby("segment")["store_id"].nunique()
        amounts = source.groupby("segment")["amount"].sum() if "amount" in source.columns else None
        total_stores = source["store_id"].nunique()
        out = pd.DataFrame({"segment": stores.index})
        out["store_count"] = stores.values
        out["store_ratio"] = (out["store_count"] / total_stores).round(4)
        if amounts is not None:
            total_amount = float(amounts.sum())
            out["amount_sum"] = amounts.reindex(out["segment"]).values
            out["amount_ratio"] = (out["amount_sum"] / total_amount).round(4) if total_amount else 0.0
        return out

    def render(self, table):
        if table is None or table.empty:
            return "No matching records."
        with pd.option_context(
            "display.max_columns", None,
            "display.width", 300,
            "display.max_colwidth", None,
        ):
            return table.to_string(index=False)

    def run_interactive(self, input_func=input, output_func=print):
        if self.data is None:
            output_func("No processed data loaded.")
            return

        seg_filter = None
        start = None
        end = None

        output_func(HELP_TEXT)
        result = self.apply_filters(seg_filter, start, end)
        output_func(f"Matched {len(result)} rows")
        output_func(self.render(self.build_table(result)))

        while True:
            try:
                line = input_func("query> ")
            except (EOFError, KeyboardInterrupt):
                output_func("")
                break
            if line is None:
                break
            stripped = line.strip()
            if not stripped:
                continue
            parts = stripped.split()
            cmd = parts[0].lower()

            if cmd in ("quit", "exit", "q"):
                break
            elif cmd == "help":
                output_func(HELP_TEXT)
                continue
            elif cmd == "segments":
                output_func(self.render(self.segment_summary()))
                continue
            elif cmd == "reset":
                seg_filter, start, end = None, None, None
            elif cmd == "segment":
                arg = stripped[len(parts[0]):].strip()
                if not arg or arg.lower() == "all":
                    seg_filter = None
                else:
                    seg_filter = arg
            elif cmd == "dates":
                if len(parts) < 2:
                    output_func("Usage: dates <start> <end> | dates all")
                    continue
                if parts[1].lower() == "all":
                    start, end = None, None
                else:
                    if len(parts) < 3:
                        output_func("Usage: dates <start> <end>")
                        continue
                    s_raw, e_raw = parts[1], parts[2]
                    try:
                        s_val = None if s_raw == "-" else pd.to_datetime(s_raw)
                        e_val = None if e_raw == "-" else pd.to_datetime(e_raw)
                    except Exception:
                        output_func("Invalid date format. Use YYYY-MM-DD.")
                        continue
                    start, end = s_val, e_val
            elif cmd == "show":
                pass
            else:
                output_func(f"Unknown command: {cmd}. Type 'help' for usage.")
                continue

            result = self.apply_filters(seg_filter, start, end)
            output_func(f"Matched {len(result)} rows")
            output_func(self.render(self.build_table(result)))
