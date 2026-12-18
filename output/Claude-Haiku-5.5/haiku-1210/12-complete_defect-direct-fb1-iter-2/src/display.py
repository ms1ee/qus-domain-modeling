"""Command-line display, segment statistics and interactive querying."""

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

HELP_TEXT = """
Commands:
  all                       show all records
  segment <name>            filter by RFM segment type (e.g. High-Value Customer)
  segments                  list available segment types
  date <start> <end>        filter by trans_date range, format YYYY-MM-DD
  stats                     show segment store/amount proportions
  help                      show this help
  quit                      exit
"""


class DataDisplay:
    """Presents processed analytics data in tabular form."""

    def __init__(self):
        self.data = pd.DataFrame(columns=DISPLAY_COLUMNS + ["amount"])

    def load_processed_data(self, df):
        if df is None:
            df = pd.DataFrame(columns=DISPLAY_COLUMNS + ["amount"])
        data = df.copy()
        # Tolerate reduced inputs: add any missing display columns as empty values
        for col in DISPLAY_COLUMNS + ["amount"]:
            if col not in data.columns:
                data[col] = pd.Series(index=data.index, dtype=object)
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        sort_keys = [c for c in ["biz_id", "trans_date"] if c in data.columns]
        if sort_keys and not data.empty:
            data = data.sort_values(sort_keys, kind="mergesort")
        self.data = data.reset_index(drop=True)

    def get_filtered(self, segment=None, start_date=None, end_date=None):
        """Return rows filtered by segment type and/or trans_date range."""
        df = self.data
        if segment:
            target = segment.strip().lower()
            seg_values = df["segment"].astype(str).str.strip().str.lower()
            df = df[seg_values == target]
        if start_date is not None and str(start_date).strip():
            start = pd.to_datetime(start_date)
            df = df[df["trans_date"].dt.normalize() >= start.normalize()]
        if end_date is not None and str(end_date).strip():
            end = pd.to_datetime(end_date)
            df = df[df["trans_date"].dt.normalize() <= end.normalize()]
        return df

    def list_segments(self):
        if self.data.empty:
            return []
        return sorted(self.data["segment"].dropna().unique().tolist())

    def format_table(self, df):
        """Return the display table as text."""
        if df is None or df.empty:
            return "No records match the current filter."
        view = df.reindex(columns=DISPLAY_COLUMNS).copy()
        view["trans_date"] = pd.to_datetime(view["trans_date"], errors="coerce").dt.strftime(
            "%Y-%m-%d"
        )
        monetary = pd.to_numeric(view["monetary"], errors="coerce")
        view["monetary"] = monetary.round(2)
        view = view.rename(columns=DISPLAY_HEADERS)
        return view.to_string(index=False)

    def segment_statistics(self):
        """Store count and transaction amount proportions per segment."""
        columns = [
            "segment",
            "store_count",
            "store_share_pct",
            "amount",
            "amount_share_pct",
        ]
        if self.data.empty or "amount" not in self.data.columns:
            return pd.DataFrame(columns=columns)

        data = self.data.dropna(subset=["segment"])
        if data.empty:
            return pd.DataFrame(columns=columns)

        amounts = pd.to_numeric(data["amount"], errors="coerce").fillna(0.0)
        data = data.assign(amount=amounts)

        total_stores = data["store_id"].nunique()
        total_amount = float(data["amount"].sum())
        grouped = (
            data.groupby("segment")
            .agg(store_count=("store_id", "nunique"), amount=("amount", "sum"))
            .reset_index()
        )
        grouped["store_share_pct"] = (
            grouped["store_count"] / total_stores * 100.0 if total_stores else 0.0
        )
        grouped["amount_share_pct"] = (
            grouped["amount"] / total_amount * 100.0 if total_amount else 0.0
        )
        grouped["store_share_pct"] = grouped["store_share_pct"].round(2)
        grouped["amount_share_pct"] = grouped["amount_share_pct"].round(2)
        return grouped[columns]

    def _show(self, df, output_func):
        output_func(self.format_table(df))
        output_func(f"Rows: {0 if df is None else len(df)}")

    def display(self, segment=None, start_date=None, end_date=None, output_func=print):
        self._show(self.get_filtered(segment, start_date, end_date), output_func)

    def run_interactive(self, input_func=input, output_func=print):
        """Interactive query loop with real-time filtered table output."""
        output_func(HELP_TEXT)
        self.display(output_func=output_func)
        while True:
            try:
                line = input_func("query> ").strip()
            except EOFError:
                break
            if not line:
                continue

            parts = line.split(maxsplit=1)
            verb = parts[0].lower()
            arg = parts[1].strip() if len(parts) > 1 else ""

            if verb in ("quit", "exit", "q"):
                break
            elif verb == "help":
                output_func(HELP_TEXT)
            elif verb == "all":
                self.display(output_func=output_func)
            elif verb == "segments":
                for name in self.list_segments():
                    output_func(f"  - {name}")
            elif verb == "segment":
                if not arg:
                    output_func("Usage: segment <name>")
                    continue
                self.display(segment=arg, output_func=output_func)
            elif verb == "date":
                tokens = arg.split()
                if len(tokens) != 2:
                    output_func("Usage: date <start YYYY-MM-DD> <end YYYY-MM-DD>")
                    continue
                try:
                    pd.to_datetime(tokens[0])
                    pd.to_datetime(tokens[1])
                except (ValueError, TypeError):
                    output_func("Invalid date format. Use YYYY-MM-DD.")
                    continue
                self.display(start_date=tokens[0], end_date=tokens[1], output_func=output_func)
            elif verb == "stats":
                stats = self.segment_statistics()
                if stats.empty:
                    output_func("No data available for statistics.")
                else:
                    output_func(stats.to_string(index=False))
            else:
                output_func(f"Unknown command: {line}")
                output_func(HELP_TEXT)
