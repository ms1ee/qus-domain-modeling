import pandas as pd

from data_processor import DataProcessor


DISPLAY_COLUMNS = [
    "biz_id", "trans_date", "store_id", "brand_name", "org_path",
    "private_domain_type", "segment", "monetary", "value_tag", "data_link", "detail_link",
]

DERIVED_COLUMNS = ["recency", "frequency", "monetary", "segment", "value_tag", "detail_link", "data_link"]

HELP_TEXT = """Commands:
  segment <name>      filter by RFM segment type (e.g. segment High-Value Customer)
  date <start> <end>  filter by transaction date range (YYYY-MM-DD YYYY-MM-DD)
  reset               clear all filters
  stats               show segment statistics (store count / amount contribution)
  show                show the current filtered table
  help                show this help
  quit                exit"""


class DataDisplay:
    """Command-line tabular display and interactive query of processed data."""

    def __init__(self):
        self.data = None
        self.segment_filter = None
        self.start_date = None
        self.end_date = None

    def load_processed_data(self, df):
        self.data = self._complete(df.copy())
        self.segment_filter = None
        self.start_date = None
        self.end_date = None
        print(f"Loaded {len(self.data)} processed records.")
        self.run_interactive()

    # ------------------------------------------------------------------
    # Completion of derived columns (RFM, value tag, links)
    # ------------------------------------------------------------------
    def _complete(self, df):
        """Ensure every display column exists, computing derived fields when missing."""
        if df is None or df.empty:
            return df
        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        if all(c in data.columns for c in ["segment", "monetary", "value_tag", "detail_link"]):
            if "data_link" not in data.columns:
                data["data_link"] = self._make_data_links(data)
            return data

        processor = DataProcessor()
        base = data[["store_id", "trans_date", "amount"]]
        rfm = processor.calculate_rfm_metrics(base)
        decomp = processor.time_series_decomposition(base)
        tags = processor.generate_value_tags(rfm, decomp)
        seg = processor.rfm_segmentation(rfm)

        keep = [c for c in data.columns if c not in DERIVED_COLUMNS]
        result = data[keep].merge(
            rfm[["store_id", "recency", "frequency", "monetary"]], on="store_id", how="left")
        result = result.merge(seg[["store_id", "segment"]], on="store_id", how="left")
        result = result.merge(tags, on="store_id", how="left")

        if "git_repo" not in result.columns:
            result["git_repo"] = "unknown"
        date_strings = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = [
            f"repo://{repo}/detail?store_id={sid}&date={d}"
            for repo, sid, d in zip(result["git_repo"], result["store_id"], date_strings)
        ]
        result["data_link"] = self._make_data_links(result)
        return result

    @staticmethod
    def _make_data_links(df):
        repos = df["git_repo"] if "git_repo" in df.columns else pd.Series(["unknown"] * len(df), index=df.index)
        dates = pd.to_datetime(df["trans_date"]).dt.strftime("%Y-%m-%d")
        return [f"repo://{repo}/{sid}?date={d}" for repo, sid, d in zip(repos, df["store_id"], dates)]

    # ------------------------------------------------------------------
    # Filtering
    # ------------------------------------------------------------------
    def filter_by_segment(self, segment, df=None):
        base = self.data if df is None else df
        if base is None or segment is None:
            return base
        mask = base["segment"].astype(str).str.lower() == str(segment).strip().lower()
        return base[mask]

    def filter_by_date_range(self, start, end, df=None):
        base = self.data if df is None else df
        if base is None:
            return base
        dates = pd.to_datetime(base["trans_date"])
        mask = pd.Series(True, index=base.index)
        if start is not None:
            mask &= dates >= pd.Timestamp(start)
        if end is not None:
            mask &= dates <= pd.Timestamp(end)
        return base[mask]

    def get_filtered(self):
        if self.data is None:
            return pd.DataFrame(columns=DISPLAY_COLUMNS)
        result = self.filter_by_segment(self.segment_filter, self.data)
        result = self.filter_by_date_range(self.start_date, self.end_date, result)
        return result

    # ------------------------------------------------------------------
    # Presentation
    # ------------------------------------------------------------------
    def format_table(self, df):
        if df is None or df.empty:
            return "(no records)"
        table = self._complete(df.copy())
        table = table.sort_values(["biz_id", "trans_date"]) if "biz_id" in table.columns \
            else table.sort_values(["trans_date"])
        table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d")
        table["monetary"] = table["monetary"].astype(float).round(2)
        table = table[DISPLAY_COLUMNS]
        return table.to_string(index=False)

    def segment_statistics(self, df=None):
        base = self.data if df is None else df
        if base is None or base.empty:
            return pd.DataFrame(columns=[
                "segment", "store_count", "store_count_proportion",
                "amount", "amount_contribution_proportion",
            ])
        total_stores = base["store_id"].nunique()
        total_amount = float(base["amount"].sum())
        grouped = base.groupby("segment").agg(
            store_count=("store_id", "nunique"),
            amount=("amount", "sum"),
        ).reset_index()
        grouped["store_count_proportion"] = (
            grouped["store_count"] / total_stores if total_stores else 0.0
        )
        grouped["amount_contribution_proportion"] = (
            grouped["amount"] / total_amount if total_amount else 0.0
        )
        return grouped[[
            "segment", "store_count", "store_count_proportion",
            "amount", "amount_contribution_proportion",
        ]]

    # ------------------------------------------------------------------
    # Interaction
    # ------------------------------------------------------------------
    def run_interactive(self, input_func=input):
        if self.data is not None:
            self.data = self._complete(self.data)
        print(HELP_TEXT)
        print(self.format_table(self.get_filtered()))
        while True:
            try:
                line = input_func("query> ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line:
                continue

            cmd, _, arg = line.partition(" ")
            cmd = cmd.lower()
            arg = arg.strip()

            if cmd in ("quit", "exit", "q"):
                break
            elif cmd in ("segment", "seg"):
                self.segment_filter = arg or None
            elif cmd == "date":
                parts = arg.split()
                if len(parts) != 2:
                    print("Usage: date <start YYYY-MM-DD> <end YYYY-MM-DD>")
                    continue
                start = pd.to_datetime(parts[0], errors="coerce")
                end = pd.to_datetime(parts[1], errors="coerce")
                if pd.isna(start) or pd.isna(end):
                    print("Invalid date format. Use YYYY-MM-DD.")
                    continue
                self.start_date, self.end_date = start, end
            elif cmd == "reset":
                self.segment_filter = None
                self.start_date = None
                self.end_date = None
            elif cmd == "stats":
                print(self.segment_statistics(self.data).to_string(index=False))
                continue
            elif cmd == "help":
                print(HELP_TEXT)
                continue
            elif cmd == "show":
                pass
            else:
                print(f"Unknown command: {cmd}")
                print(HELP_TEXT)
                continue

            filtered = self.get_filtered()
            print(f"Filters -> segment: {self.segment_filter or 'ALL'}, "
                  f"date: {self._date_text()}, rows: {len(filtered)}")
            print(self.format_table(filtered))

    def _date_text(self):
        if self.start_date is None and self.end_date is None:
            return "ALL"
        s = self.start_date.strftime("%Y-%m-%d") if self.start_date is not None else "-inf"
        e = self.end_date.strftime("%Y-%m-%d") if self.end_date is not None else "+inf"
        return f"{s} to {e}"
