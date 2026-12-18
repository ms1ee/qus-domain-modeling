"""Command-line display and interactive querying of processed store analytics."""
import pandas as pd

REQUIRED_PROCESSED_COLUMNS = [
    "biz_id",
    "trans_date",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "segment",
    "monetary",
    "value_tag",
    "amount",
    "detail_link",
]

DISPLAY_COLUMNS = [
    ("biz_id", "Biz ID"),
    ("trans_date", "Trans Date"),
    ("store_id", "Store ID"),
    ("brand_name", "Brand"),
    ("org_path", "Org Structure"),
    ("private_domain_type", "Private Domain Type"),
    ("segment", "RFM Segment"),
    ("monetary", "Avg Monthly Amount"),
    ("value_tag", "Value Tag"),
    ("detail_link", "Data Detail Link"),
]

HELP_TEXT = """Commands:
  segments                      list available RFM segment types
  segment <name>                filter by segment type (e.g. segment High-Value Customer)
  segment all                   clear the segment filter
  dates <YYYY-MM-DD> <YYYY-MM-DD>  filter transactions by date range (inclusive)
  dates clear                   clear the date filter
  stats                         show segment store-count and amount-contribution proportions
  reset                         clear all filters
  show                          redisplay the table with current filters
  help                          show this help
  quit                          exit
"""


class DataDisplay:
    """Holds processed transactions and renders them as tables."""

    def __init__(self):
        self.data = None

    # ------------------------------------------------------------- loading
    def load_processed_data(self, df):
        """Load the output of DataProcessor.process_all()."""
        if df is None:
            raise ValueError("processed data must not be None")
        missing = [c for c in REQUIRED_PROCESSED_COLUMNS if c not in df.columns]
        if missing:
            raise ValueError(f"processed data is missing columns: {missing}")
        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        self.data = data.sort_values(["biz_id", "trans_date"], kind="mergesort").reset_index(drop=True)

    def _check_loaded(self):
        if self.data is None:
            raise RuntimeError("No processed data loaded; call load_processed_data first")

    # ------------------------------------------------------------- helpers
    @staticmethod
    def _parse_date(value):
        if value is None:
            return None
        if isinstance(value, pd.Timestamp):
            return value.normalize()
        text = str(value).strip()
        if not text:
            return None
        return pd.Timestamp(pd.to_datetime(text, format="%Y-%m-%d"))

    def segment_names(self):
        self._check_loaded()
        return sorted(self.data["segment"].dropna().astype(str).unique().tolist())

    def _match_segment(self, name):
        target = name.strip().lower()
        for seg in self.segment_names():
            if seg.lower() == target:
                return seg
        return None

    # ------------------------------------------------------------- filtering
    def apply_filters(self, segment=None, start_date=None, end_date=None):
        """Return rows matching the segment type and/or the inclusive date range."""
        self._check_loaded()
        result = self.data
        if segment:
            matched = self._match_segment(segment)
            if matched is None:
                return result.iloc[0:0].reset_index(drop=True)
            result = result[result["segment"] == matched]
        start = self._parse_date(start_date)
        end = self._parse_date(end_date)
        if start is not None:
            result = result[result["trans_date"] >= start]
        if end is not None:
            result = result[result["trans_date"] <= end]
        return result.reset_index(drop=True)

    # ------------------------------------------------------------- statistics
    def segment_statistics(self, df=None):
        """Store-count proportion and transaction-amount contribution per segment."""
        self._check_loaded()
        source = self.data if df is None else df
        if len(source) == 0:
            return pd.DataFrame(
                columns=[
                    "segment",
                    "store_count",
                    "store_count_proportion",
                    "amount",
                    "amount_contribution_proportion",
                ]
            )

        stores = source.drop_duplicates(subset=["store_id"])[["store_id", "segment"]]
        total_stores = len(stores)
        total_amount = float(source["amount"].sum())

        store_counts = stores.groupby("segment").size()
        amounts = source.groupby("segment")["amount"].sum()
        stats = pd.DataFrame({"store_count": store_counts, "amount": amounts}).fillna(0)
        stats["store_count_proportion"] = (
            stats["store_count"] / total_stores if total_stores else 0.0
        )
        stats["amount_contribution_proportion"] = (
            stats["amount"] / total_amount if total_amount else 0.0
        )
        stats["store_count_proportion"] = stats["store_count_proportion"].round(4)
        stats["amount_contribution_proportion"] = stats["amount_contribution_proportion"].round(4)
        stats["amount"] = stats["amount"].round(2)
        stats = stats.sort_values("store_count", ascending=False).reset_index()
        return stats[
            [
                "segment",
                "store_count",
                "store_count_proportion",
                "amount",
                "amount_contribution_proportion",
            ]
        ]

    # ------------------------------------------------------------- formatting
    def format_table(self, df=None):
        """Render rows as a text table with the Data Detail Link as the last column."""
        self._check_loaded()
        source = self.data if df is None else df
        if len(source) == 0:
            return "(no rows match the current filter)"
        out = source[[c for c, _ in DISPLAY_COLUMNS]].copy()
        out["trans_date"] = pd.to_datetime(out["trans_date"]).dt.strftime("%Y-%m-%d")
        out["monetary"] = out["monetary"].astype(float).round(2)
        out = out.rename(columns=dict(DISPLAY_COLUMNS))
        return out.to_string(index=False)

    def show(self, df=None, output_func=print):
        output_func(self.format_table(df))

    # ------------------------------------------------------------- interaction
    def run_interactive(
        self,
        input_func=input,
        output_func=print,
        segment=None,
        start_date=None,
        end_date=None,
    ):
        """Interactive query loop. Filtered results are re-rendered after each change."""
        self._check_loaded()
        state = {"segment": segment, "start": start_date, "end": end_date}

        output_func(HELP_TEXT)
        self._render(state, output_func)

        while True:
            try:
                line = input_func("query> ")
            except (EOFError, KeyboardInterrupt):
                output_func("\nExiting.")
                break
            line = (line or "").strip()
            if not line:
                continue
            parts = line.split()
            cmd = parts[0].lower()

            if cmd in ("quit", "exit", "q"):
                break
            elif cmd == "help":
                output_func(HELP_TEXT)
                continue
            elif cmd == "segments":
                for name in self.segment_names():
                    output_func(f"  {name}")
                continue
            elif cmd == "segment":
                name = line[len(parts[0]):].strip()
                if not name or name.lower() == "all":
                    state["segment"] = None
                else:
                    matched = self._match_segment(name)
                    if matched is None:
                        output_func(f"Unknown segment '{name}'. Use 'segments' to list valid types.")
                        continue
                    state["segment"] = matched
            elif cmd == "dates":
                if len(parts) == 2 and parts[1].lower() == "clear":
                    state["start"] = None
                    state["end"] = None
                elif len(parts) == 3:
                    try:
                        start = self._parse_date(parts[1])
                        end = self._parse_date(parts[2])
                    except (ValueError, TypeError):
                        output_func("Dates must use the format YYYY-MM-DD.")
                        continue
                    if start is not None and end is not None and start > end:
                        output_func("Start date must not be after end date.")
                        continue
                    state["start"] = parts[1]
                    state["end"] = parts[2]
                else:
                    output_func("Usage: dates <YYYY-MM-DD> <YYYY-MM-DD> | dates clear")
                    continue
            elif cmd == "reset":
                state = {"segment": None, "start": None, "end": None}
            elif cmd == "stats":
                output_func(self.segment_statistics().to_string(index=False))
                continue
            elif cmd == "show":
                pass
            else:
                output_func(f"Unknown command '{parts[0]}'. Type 'help' for commands.")
                continue

            self._render(state, output_func)

    def _render(self, state, output_func):
        filtered = self.apply_filters(
            segment=state["segment"],
            start_date=state["start"],
            end_date=state["end"],
        )
        seg_text = state["segment"] or "all"
        date_text = (
            f"{state['start'] or '...'} to {state['end'] or '...'}"
            if (state["start"] or state["end"])
            else "all"
        )
        output_func(
            f"Filters -> segment: {seg_text} | dates: {date_text} | rows: {len(filtered)}"
        )
        output_func(self.format_table(filtered))
