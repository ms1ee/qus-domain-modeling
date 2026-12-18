"""Command-line tabular display, segment statistics and interactive querying."""

from datetime import date, datetime

import pandas as pd

TABLE_COLUMNS = [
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
    "  segment <name>         filter by RFM segment type (empty = clear segment filter)\n"
    "  dates <start> <end>    filter by trans_date range, format YYYY-MM-DD (inclusive)\n"
    "  segments               show segment statistics\n"
    "  clear                  clear all filters\n"
    "  help                   show this help\n"
    "  quit                   exit"
)


def _to_timestamp(value):
    if value is None:
        return None
    if isinstance(value, pd.Timestamp):
        return value.normalize()
    if isinstance(value, (datetime, date)):
        return pd.Timestamp(value).normalize()
    return pd.to_datetime(str(value).strip(), format="%Y-%m-%d").normalize()


class DataDisplay:
    """Displays processed transaction data in tabular form and supports queries."""

    def __init__(self):
        self.data = pd.DataFrame()

    def load_processed_data(self, df):
        if df is None:
            self.data = pd.DataFrame()
            return
        data = df.copy()
        if "trans_date" in data.columns:
            data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        self.data = data

    # ------------------------------------------------------------------
    # Statistics
    # ------------------------------------------------------------------
    def segment_types(self):
        if self.data.empty or "segment" not in self.data.columns:
            return []
        return sorted(self.data["segment"].dropna().unique().tolist())

    def segment_statistics(self):
        """Store count proportion and transaction amount contribution per segment."""
        columns = ["segment_type", "store_count_proportion", "amount_contribution_proportion"]
        if self.data.empty or "segment" not in self.data.columns:
            return pd.DataFrame(columns=columns)

        store_counts = self.data.groupby("segment")["store_id"].nunique()
        amount_sums = self.data.groupby("segment")["amount"].sum()
        stats = pd.DataFrame({"stores": store_counts, "amount": amount_sums}).fillna(0.0)

        total_stores = self.data["store_id"].nunique()
        total_amount = float(self.data["amount"].sum())
        stats["store_count_proportion"] = (
            stats["stores"] / total_stores if total_stores else 0.0
        )
        stats["amount_contribution_proportion"] = (
            stats["amount"] / total_amount if total_amount else 0.0
        )
        stats = stats.sort_values("store_count_proportion", ascending=False).reset_index()
        result = pd.DataFrame(
            {
                "segment_type": stats["segment"],
                "store_count_proportion": stats["store_count_proportion"].round(4),
                "amount_contribution_proportion": stats["amount_contribution_proportion"].round(4),
            }
        )
        return result.reset_index(drop=True)

    # ------------------------------------------------------------------
    # Filtering
    # ------------------------------------------------------------------
    def filter_by_segment(self, segment):
        return self.query(segment=segment)

    def filter_by_date_range(self, start=None, end=None):
        return self.query(start=start, end=end)

    def query(self, segment=None, start=None, end=None):
        result = self.data
        if result.empty:
            return result
        if segment:
            seg_lower = str(segment).strip().lower()
            result = result[result["segment"].astype(str).str.lower() == seg_lower]
        start_ts = _to_timestamp(start)
        end_ts = _to_timestamp(end)
        if start_ts is not None:
            result = result[result["trans_date"] >= start_ts]
        if end_ts is not None:
            result = result[result["trans_date"] <= end_ts]
        return result

    # ------------------------------------------------------------------
    # Rendering
    # ------------------------------------------------------------------
    def render_table(self, df=None):
        if df is None:
            df = self.data
        if df is None or df.empty:
            return "No records match the current filter."

        sort_cols = [c for c in ["biz_id", "trans_date", "store_id"] if c in df.columns]
        view = df.sort_values(sort_cols) if sort_cols else df.copy()
        cols = [c for c in TABLE_COLUMNS if c in view.columns]
        view = view[cols].copy()
        if "trans_date" in view.columns:
            view["trans_date"] = pd.to_datetime(view["trans_date"]).dt.strftime("%Y-%m-%d")
        if "monetary" in view.columns:
            view["monetary"] = view["monetary"].astype(float).round(2)
        view = view.rename(columns=COLUMN_LABELS)
        return view.to_string(index=False)

    def render_statistics(self):
        stats = self.segment_statistics()
        if stats.empty:
            return "No segment statistics available."
        return stats.to_string(index=False)

    # ------------------------------------------------------------------
    # Interaction
    # ------------------------------------------------------------------
    def interactive_session(self, input_func=input, output_func=print):
        segment = None
        start = None
        end = None
        output_func(HELP_TEXT)
        output_func("")
        self._show(output_func, segment, start, end)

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
            if cmd == "help":
                output_func(HELP_TEXT)
                continue
            if cmd == "segments":
                output_func(self.render_statistics())
                continue
            if cmd == "clear":
                segment, start, end = None, None, None
            elif cmd == "segment":
                segment = arg.strip("\"'") or None
            elif cmd == "dates":
                parts = arg.split()
                if len(parts) == 0:
                    start, end = None, None
                elif len(parts) == 2:
                    try:
                        start = _to_timestamp(parts[0])
                        end = _to_timestamp(parts[1])
                    except ValueError:
                        output_func("Invalid date format. Use YYYY-MM-DD.")
                        continue
                    if start > end:
                        output_func("Start date must not be later than end date.")
                        start, end = None, None
                        continue
                else:
                    output_func("Usage: dates <start YYYY-MM-DD> <end YYYY-MM-DD>")
                    continue
            else:
                output_func(f"Unknown command: {cmd}. Type 'help' for options.")
                continue

            self._show(output_func, segment, start, end)

    def _show(self, output_func, segment, start, end):
        filtered = self.query(segment=segment, start=start, end=end)
        desc = []
        desc.append(f"segment={segment}" if segment else "segment=all")
        if start is not None or end is not None:
            s = start.strftime("%Y-%m-%d") if start is not None else "-"
            e = end.strftime("%Y-%m-%d") if end is not None else "-"
            desc.append(f"dates={s}..{e}")
        else:
            desc.append("dates=all")
        output_func(f"[{', '.join(desc)}] rows={len(filtered)}")
        output_func(self.render_table(filtered))
        output_func("")
