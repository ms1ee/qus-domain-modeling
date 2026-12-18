"""Command-line tabular display and interactive query for processed store data."""

import numpy as np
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
HEADERS = {
    "biz_id": "Business Group",
    "trans_date": "Trans Date",
    "store_id": "Store ID",
    "brand_name": "Brand",
    "org_path": "Org Structure",
    "private_domain_type": "Private Domain",
    "segment": "RFM Segment",
    "monetary": "Avg Monthly Amount",
    "value_tag": "Value Tag",
    "detail_link": "Data Detail Link",
}
HELP_TEXT = """Commands:
  all                         show all records
  segments                    show segment statistics
  segment <name>              filter by RFM segment (e.g. segment High-Value Customer)
  dates <start> <end>         filter by trans_date range, YYYY-MM-DD ('-' for open end)
  help                        show this help
  quit                        exit"""


def _segment_statistics(df):
    columns = ["segment", "store_count", "store_ratio", "amount_sum", "amount_ratio"]
    if df is None or df.empty:
        return pd.DataFrame(columns=columns)
    stores = df.drop_duplicates(subset=["store_id"])
    total_stores = max(len(stores), 1)
    total_amount = float(pd.to_numeric(df["amount"], errors="coerce").sum())
    total_amount = total_amount if abs(total_amount) > 1e-12 else 1.0
    store_cnt = stores.groupby("segment")["store_id"].nunique()
    amt = df.groupby("segment")["amount"].sum().astype(float)
    segments = sorted(set(store_cnt.index) | set(amt.index))
    store_cnt = store_cnt.reindex(segments, fill_value=0)
    amt = amt.reindex(segments, fill_value=0.0)
    return pd.DataFrame(
        {
            "segment": segments,
            "store_count": store_cnt.to_numpy(),
            "store_ratio": store_cnt.to_numpy() / total_stores,
            "amount_sum": amt.to_numpy(),
            "amount_ratio": amt.to_numpy() / total_amount,
        },
        columns=columns,
    )


def _format_value(col, value):
    if value is None or (not isinstance(value, str) and pd.isna(value)):
        return ""
    if col == "trans_date":
        return pd.Timestamp(value).strftime("%Y-%m-%d")
    if col in ("monetary", "frequency"):
        return f"{float(value):,.2f}"
    if col == "recency":
        return str(int(value))
    return str(value)


class DataDisplay:
    """Holds processed transactions and renders filtered tables."""

    def __init__(self):
        self._df = pd.DataFrame(columns=DISPLAY_COLUMNS)

    def load_processed_data(self, df):
        data = df.copy() if df is not None else pd.DataFrame(columns=DISPLAY_COLUMNS)
        if not data.empty:
            data["trans_date"] = pd.to_datetime(data["trans_date"])
            data = data.sort_values(["biz_id", "trans_date"], kind="mergesort")
        self._df = data.reset_index(drop=True)

    def get_data(self):
        return self._df.copy()

    def filter_by_segment(self, segment):
        if self._df.empty:
            return self._df.copy()
        target = str(segment).strip().lower()
        mask = self._df["segment"].astype(str).str.strip().str.lower() == target
        return self._df[mask].reset_index(drop=True)

    def filter_by_date_range(self, start=None, end=None):
        if self._df.empty:
            return self._df.copy()
        mask = pd.Series(True, index=self._df.index)
        dates = pd.to_datetime(self._df["trans_date"])
        if start:
            mask &= dates >= pd.Timestamp(start)
        if end:
            mask &= dates <= pd.Timestamp(end)
        return self._df[mask].reset_index(drop=True)

    def format_table(self, df=None):
        data = self._df if df is None else df
        if data is None or data.empty:
            return "No records."
        headers = [HEADERS[c] for c in DISPLAY_COLUMNS]
        rows = []
        for _, rec in data.iterrows():
            rows.append([_format_value(c, rec[c]) for c in DISPLAY_COLUMNS])
        widths = [len(h) for h in headers]
        for row in rows:
            for i, cell in enumerate(row):
                widths[i] = max(widths[i], len(cell))
        sep = "-+-".join("-" * w for w in widths)
        lines = [
            " | ".join(h.ljust(widths[i]) for i, h in enumerate(headers)),
            sep,
        ]
        for row in rows:
            lines.append(" | ".join(cell.ljust(widths[i]) for i, cell in enumerate(row)))
        lines.append(f"({len(rows)} rows)")
        return "\n".join(lines)

    def format_segment_statistics(self, df=None):
        stats = _segment_statistics(self._df if df is None else df)
        if stats.empty:
            return "No segment statistics."
        lines = ["Segment | Stores | Store % | Amount | Amount %"]
        for _, r in stats.iterrows():
            lines.append(
                f"{r['segment']} | {int(r['store_count'])} | {r['store_ratio'] * 100:.1f}% | "
                f"{r['amount_sum']:,.2f} | {r['amount_ratio'] * 100:.1f}%"
            )
        return "\n".join(lines)

    def show(self, df=None, output=print):
        output(self.format_table(df))

    def run_interactive(self, input_func=input, output=print):
        output(HELP_TEXT)
        self.show(output=output)
        while True:
            try:
                line = input_func("query> ")
            except (EOFError, KeyboardInterrupt):
                output("")
                break
            if line is None:
                break
            parts = line.strip().split(maxsplit=1)
            if not parts:
                continue
            cmd = parts[0].lower()
            arg = parts[1].strip() if len(parts) > 1 else ""

            if cmd in ("quit", "exit", "q"):
                break
            elif cmd == "help":
                output(HELP_TEXT)
            elif cmd == "all":
                self.show(output=output)
            elif cmd == "segments":
                output(self.format_segment_statistics())
            elif cmd == "segment":
                if not arg:
                    output("Usage: segment <name>")
                    continue
                result = self.filter_by_segment(arg)
                if result.empty and arg.lower() not in set(
                    self._df["segment"].astype(str).str.lower()
                ):
                    output(f"Unknown segment '{arg}'. Available: {', '.join(sorted(set(self._df['segment'].astype(str))))}")
                    continue
                self.show(result, output=output)
            elif cmd == "dates":
                tokens = arg.split()
                if len(tokens) != 2:
                    output("Usage: dates <start YYYY-MM-DD> <end YYYY-MM-DD>  ('-' for open)")
                    continue
                start = None if tokens[0] == "-" else tokens[0]
                end = None if tokens[1] == "-" else tokens[1]
                try:
                    if start:
                        pd.Timestamp(start)
                    if end:
                        pd.Timestamp(end)
                except (ValueError, TypeError):
                    output("Invalid date format, use YYYY-MM-DD.")
                    continue
                self.show(self.filter_by_date_range(start, end), output=output)
            else:
                output(f"Unknown command '{cmd}'. Type 'help' for commands.")
