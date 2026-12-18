"""Command-line display, drill-down links and interactive querying."""

import pandas as pd


class DataDisplay:
    """Presents processed store analytics as tables and supports interactive queries."""

    COLUMNS = [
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

    def __init__(self) -> None:
        self.processed_df = None

    def load_processed_data(self, df: pd.DataFrame) -> None:
        """Load processed pipeline output and print the table."""
        missing = [c for c in self.COLUMNS if c not in df.columns]
        if missing:
            raise ValueError(f"Processed data is missing columns: {missing}")

        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data = data.sort_values(["biz_id", "trans_date", "store_id"]).reset_index(drop=True)
        self.processed_df = data

        print(
            f"Loaded {len(data)} transaction rows for {data['store_id'].nunique()} high-value stores."
        )
        self.show_table(data)

    def _require_data(self) -> pd.DataFrame:
        if self.processed_df is None:
            raise ValueError("No processed data loaded.")
        return self.processed_df

    def format_table(self, df: pd.DataFrame) -> str:
        if df is None or len(df) == 0:
            return "(no rows)"
        view = df[self.COLUMNS].copy()
        view["trans_date"] = pd.to_datetime(view["trans_date"]).dt.strftime("%Y-%m-%d")
        view["monetary"] = pd.to_numeric(view["monetary"], errors="coerce").round(2)
        return view.to_string(index=False)

    def show_table(self, df: pd.DataFrame = None) -> None:
        data = df if df is not None else self._require_data()
        print(self.format_table(data))

    def filter_by_segment(self, segment: str) -> pd.DataFrame:
        data = self._require_data()
        target = str(segment).strip().lower()
        return data[data["segment"].astype(str).str.strip().str.lower() == target].reset_index(drop=True)

    def filter_by_date_range(self, start=None, end=None) -> pd.DataFrame:
        data = self._require_data()
        result = data
        if start is not None and str(start).strip() != "":
            result = result[result["trans_date"] >= pd.to_datetime(start)]
        if end is not None and str(end).strip() != "":
            result = result[result["trans_date"] <= pd.to_datetime(end)]
        return result.reset_index(drop=True)

    def segment_statistics(self) -> pd.DataFrame:
        """Store count proportion and transaction amount contribution per segment."""
        data = self._require_data()
        total_stores = data["store_id"].nunique()
        total_amount = float(pd.to_numeric(data["amount"], errors="coerce").sum())

        grouped = (
            data.groupby("segment")
            .agg(store_count=("store_id", "nunique"), amount_sum=("amount", "sum"))
            .reset_index()
        )
        grouped["store_ratio_pct"] = (grouped["store_count"] / total_stores * 100).round(2) if total_stores else 0.0
        if total_amount:
            grouped["amount_ratio_pct"] = (grouped["amount_sum"] / total_amount * 100).round(2)
        else:
            grouped["amount_ratio_pct"] = 0.0
        grouped["amount_sum"] = grouped["amount_sum"].round(2)
        return grouped.sort_values("store_count", ascending=False).reset_index(drop=True)

    def run_interactive(self) -> None:
        """Simple interactive loop for filtering and summarizing results."""
        self._require_data()
        menu = (
            "\nOptions:\n"
            "  1) Show all rows\n"
            "  2) Filter by segment type\n"
            "  3) Filter by date range (YYYY-MM-DD, blank = open)\n"
            "  4) Segment statistics\n"
            "  q) Quit\n"
        )
        while True:
            try:
                print(menu)
                choice = input("Select option: ").strip().lower()
            except (EOFError, KeyboardInterrupt):
                print()
                break

            if choice in ("q", "quit", "exit"):
                break
            try:
                if choice == "1":
                    self.show_table()
                elif choice == "2":
                    segments = sorted(self.processed_df["segment"].dropna().unique())
                    print("Available segments:")
                    for s in segments:
                        print(f"  - {s}")
                    seg = input("Segment name: ")
                    result = self.filter_by_segment(seg)
                    print(f"{len(result)} rows matched.")
                    self.show_table(result)
                elif choice == "3":
                    start = input("Start date (YYYY-MM-DD): ")
                    end = input("End date (YYYY-MM-DD): ")
                    result = self.filter_by_date_range(start, end)
                    print(f"{len(result)} rows matched.")
                    self.show_table(result)
                elif choice == "4":
                    print(self.segment_statistics().to_string(index=False))
                else:
                    print("Unknown option.")
            except ValueError as exc:
                print(f"Invalid input: {exc}")
