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
REQUIRED_COLUMNS = DISPLAY_COLUMNS + ["amount"]


class DataDisplay:
    """Presents processed analytics data as tables and supports queries."""

    def __init__(self):
        self._df = pd.DataFrame(columns=REQUIRED_COLUMNS)

    # ------------------------------------------------------------------ #
    def load_processed_data(self, df):
        if df is None:
            df = pd.DataFrame(columns=REQUIRED_COLUMNS)
        missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
        if missing:
            raise ValueError(f"Processed data is missing columns: {missing}")
        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        self._df = data.sort_values(["biz_id", "trans_date"], kind="mergesort").reset_index(drop=True)

    # ------------------------------------------------------------------ #
    def _build_view(self, data):
        view = data[DISPLAY_COLUMNS].copy()
        view["trans_date"] = pd.to_datetime(view["trans_date"]).dt.strftime("%Y-%m-%d")
        view["monetary"] = pd.to_numeric(view["monetary"], errors="coerce").round(2)
        view = view.rename(columns={"monetary": "avg_monthly_amount"})
        return view

    def format_table(self, df=None):
        """Return the grouped table text (rows grouped by biz_id, sorted by date)."""
        data = self._df if df is None else df
        if data is None or data.empty:
            return "No records to display."
        view = self._build_view(data)
        parts = []
        with pd.option_context(
            "display.max_columns", None,
            "display.width", 400,
            "display.max_colwidth", None,
        ):
            for biz, grp in view.groupby("biz_id", sort=True):
                parts.append(f"=== Business Group: {biz} ({len(grp)} rows) ===")
                parts.append(grp.drop(columns=["biz_id"]).to_string(index=False))
        return "\n\n".join(parts)

    def display_table(self, df=None):
        print(self.format_table(df))

    # ------------------------------------------------------------------ #
    def segment_statistics(self, df=None):
        """Store-count and amount-contribution proportions per segment."""
        data = self._df if df is None else df
        columns = ["segment", "store_count", "amount", "store_count_proportion",
                   "amount_contribution_proportion"]
        if data is None or data.empty:
            return pd.DataFrame(columns=columns)

        total_stores = data["store_id"].nunique()
        total_amount = float(pd.to_numeric(data["amount"], errors="coerce").sum())
        grouped = (
            data.groupby("segment")
            .agg(
                store_count=("store_id", "nunique"),
                amount=("amount", "sum"),
            )
            .reset_index()
        )
        grouped["store_count_proportion"] = (
            grouped["store_count"] / total_stores if total_stores else 0.0
        )
        grouped["amount_contribution_proportion"] = (
            grouped["amount"] / total_amount if total_amount else 0.0
        )
        grouped["store_count_proportion"] = grouped["store_count_proportion"].round(4)
        grouped["amount_contribution_proportion"] = grouped["amount_contribution_proportion"].round(4)
        return grouped[columns].sort_values("store_count", ascending=False).reset_index(drop=True)

    # ------------------------------------------------------------------ #
    def filter_by_segment(self, segment, df=None):
        data = self._df if df is None else df
        if data is None or data.empty:
            return data
        target = str(segment).strip().lower()
        mask = data["segment"].astype(str).str.strip().str.lower() == target
        return data[mask].reset_index(drop=True)

    def filter_by_date_range(self, start, end, df=None):
        data = self._df if df is None else df
        if data is None or data.empty:
            return data
        try:
            start_ts = pd.to_datetime(start)
            end_ts = pd.to_datetime(end)
        except (ValueError, TypeError) as exc:
            raise ValueError(f"Invalid date: {exc}") from exc
        if start_ts > end_ts:
            raise ValueError("Start date must not be after end date.")
        dates = pd.to_datetime(data["trans_date"])
        mask = (dates >= start_ts) & (dates <= end_ts)
        return data[mask].reset_index(drop=True)

    # ------------------------------------------------------------------ #
    def run_interactive(self, input_func=input, output_func=print):
        menu = (
            "\nCommands:\n"
            "  1 - show all records\n"
            "  2 - filter by segment type (e.g. High-Value Customer)\n"
            "  3 - filter by date range (YYYY-MM-DD YYYY-MM-DD)\n"
            "  4 - show segment statistics\n"
            "  5 - quit"
        )
        output_func(menu)
        while True:
            try:
                choice = input_func("Select> ").strip()
            except (EOFError, KeyboardInterrupt):
                output_func("")
                break

            try:
                if choice == "1":
                    self.display_table(self._df)
                elif choice == "2":
                    segment = input_func("Segment type: ").strip()
                    result = self.filter_by_segment(segment)
                    output_func(f"{len(result)} matching rows.")
                    self.display_table(result)
                elif choice == "3":
                    start = input_func("Start date (YYYY-MM-DD): ").strip()
                    end = input_func("End date (YYYY-MM-DD): ").strip()
                    result = self.filter_by_date_range(start, end)
                    output_func(f"{len(result)} matching rows.")
                    self.display_table(result)
                elif choice == "4":
                    stats = self.segment_statistics()
                    if stats.empty:
                        output_func("No records to summarize.")
                    else:
                        output_func(stats.to_string(index=False))
                elif choice in ("5", "q", "quit", "exit"):
                    break
                elif choice == "":
                    continue
                else:
                    output_func("Unknown command.")
                    output_func(menu)
            except ValueError as exc:
                output_func(f"Error: {exc}")
