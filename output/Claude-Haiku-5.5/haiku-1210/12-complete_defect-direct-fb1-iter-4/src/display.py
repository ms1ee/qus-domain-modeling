"""Command-line display and interactive query for processed high-value store data."""

import pandas as pd


class DataDisplay:
    """Presents processed analytics results as tables and supports interactive filtering."""

    COLUMN_ORDER = [
        "biz_id", "trans_date", "store_id", "brand_name", "org_path",
        "private_domain_type", "segment", "monetary", "value_tag", "detail_link",
    ]
    COLUMN_LABELS = {
        "biz_id": "biz_id",
        "trans_date": "trans_date",
        "store_id": "store_id",
        "brand_name": "brand",
        "org_path": "org_structure",
        "private_domain_type": "private_domain_type",
        "segment": "rfm_segment",
        "monetary": "avg_monthly_amount",
        "value_tag": "value_tag",
        "detail_link": "Data Detail Link",
    }
    STAT_COLUMNS = ["segment", "store_count", "store_ratio", "amount_total", "amount_ratio"]

    def __init__(self):
        self.df = None

    def load_processed_data(self, df):
        """Load processed data. Missing optional columns are tolerated."""
        data = df.copy() if df is not None else pd.DataFrame()
        if "trans_date" in data.columns and not data.empty:
            data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        sort_cols = [c for c in ["biz_id", "trans_date", "store_id"] if c in data.columns]
        if sort_cols and not data.empty:
            data = data.sort_values(sort_cols, kind="mergesort")
        self.df = data.reset_index(drop=True)

    def _require_loaded(self):
        if self.df is None:
            raise RuntimeError("No processed data loaded. Call load_processed_data() first.")

    # ------------------------------------------------------------- filtering
    @staticmethod
    def filter_by_segment(df, segment):
        if segment is None or df.empty or "segment" not in df.columns:
            return df
        return df[df["segment"] == segment]

    @staticmethod
    def filter_by_date_range(df, start=None, end=None):
        if df.empty or "trans_date" not in df.columns or (start is None and end is None):
            return df
        dates = pd.to_datetime(df["trans_date"], errors="coerce")
        mask = pd.Series(True, index=df.index)
        if start is not None:
            mask &= dates >= pd.Timestamp(start)
        if end is not None:
            mask &= dates <= pd.Timestamp(end)
        return df[mask]

    def apply_filters(self, segment=None, start=None, end=None):
        self._require_loaded()
        view = self.filter_by_segment(self.df, segment)
        return self.filter_by_date_range(view, start, end)

    # ------------------------------------------------------------- tables
    def build_table(self, df=None):
        self._require_loaded()
        source = self.df if df is None else df
        columns = [c for c in self.COLUMN_ORDER if c in source.columns]
        table = source[columns].copy()
        if "trans_date" in table.columns and not table.empty:
            table["trans_date"] = pd.to_datetime(table["trans_date"], errors="coerce").dt.strftime("%Y-%m-%d")
        if "monetary" in table.columns:
            table["monetary"] = table["monetary"].round(2)
        return table.rename(columns=self.COLUMN_LABELS)

    def print_table(self, df=None):
        table = self.build_table(df)
        if table.empty:
            print("No records match the current filters.")
        else:
            print(table.to_string(index=False))

    def segment_statistics(self, df=None):
        self._require_loaded()
        source = self.df if df is None else df
        if source.empty or "segment" not in source.columns:
            return pd.DataFrame(columns=self.STAT_COLUMNS)
        total_stores = source["store_id"].nunique()
        total_amount = float(source["amount"].sum())
        stats = (
            source.groupby("segment")
            .agg(store_count=("store_id", "nunique"), amount_total=("amount", "sum"))
            .reset_index()
        )
        stats["store_ratio"] = (stats["store_count"] / total_stores).round(4) if total_stores else 0.0
        stats["amount_ratio"] = (stats["amount_total"] / total_amount).round(4) if total_amount else 0.0
        stats["amount_total"] = stats["amount_total"].round(2)
        return stats[self.STAT_COLUMNS]

    # ------------------------------------------------------------ interaction
    @staticmethod
    def _safe_input(prompt):
        try:
            return input(prompt).strip()
        except EOFError:
            return "q"

    def run_interactive(self):
        self._require_loaded()
        segment = None
        start = None
        end = None
        segments = (
            sorted(self.df["segment"].dropna().unique())
            if "segment" in self.df.columns and not self.df.empty
            else []
        )

        while True:
            view = self.apply_filters(segment, start, end)
            print("\n=== High-Value Store Operations Analytics ===")
            print(
                f"Filters -> segment: {segment or 'ALL'} | "
                f"date range: {start.date() if start is not None else '-'} to "
                f"{end.date() if end is not None else '-'} | rows: {len(view)}"
            )
            self.print_table(view)
            print(
                "\nCommands:\n"
                "  1  Filter by segment type\n"
                "  2  Filter by date range\n"
                "  3  Clear all filters\n"
                "  4  Show segment statistics\n"
                "  5  Refresh current view\n"
                "  q  Quit"
            )
            choice = self._safe_input("Command: ").lower()

            if choice in ("q", "quit", "exit"):
                break
            elif choice == "1":
                print("Available segments:")
                for idx, name in enumerate(segments, 1):
                    print(f"  {idx}. {name}")
                value = self._safe_input("Enter segment name or number (blank = ALL): ")
                if not value:
                    segment = None
                elif value.isdigit() and 1 <= int(value) <= len(segments):
                    segment = segments[int(value) - 1]
                elif value in segments:
                    segment = value
                else:
                    print("Unknown segment type.")
            elif choice == "2":
                start_text = self._safe_input("Start date (YYYY-MM-DD, blank = none): ")
                end_text = self._safe_input("End date (YYYY-MM-DD, blank = none): ")
                new_start = pd.to_datetime(start_text, errors="coerce") if start_text else None
                new_end = pd.to_datetime(end_text, errors="coerce") if end_text else None
                if (start_text and pd.isna(new_start)) or (end_text and pd.isna(new_end)):
                    print("Invalid date format. Use YYYY-MM-DD.")
                else:
                    start = new_start if start_text else None
                    end = new_end if end_text else None
            elif choice == "3":
                segment = None
                start = None
                end = None
            elif choice == "4":
                print(self.segment_statistics(self.apply_filters(None, None, None)).to_string(index=False))
            elif choice == "5":
                continue
            else:
                print("Unknown command.")
