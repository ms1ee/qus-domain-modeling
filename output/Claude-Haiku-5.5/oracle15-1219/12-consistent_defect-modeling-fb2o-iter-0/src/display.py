"""Command-line display and interactive query of processed high-value store data."""

import sys

import pandas as pd


SEGMENT_ORDER = [
    "High-Value Customer",
    "Important Retention Customer",
    "Important Development Customer",
    "Important Recovery Customer",
    "General Value Customer",
    "General Retained Customer",
    "General Development Customer",
    "General New Customer",
]

# Column headers use the data field names so the table columns match the processed data.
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

MENU = (
    "\nCommands: [s] filter by segment  [d] filter by date range  "
    "[r] reset filters  [t] segment statistics  [q] quit"
)


class DataDisplay:
    def __init__(self):
        self._data = pd.DataFrame()
        self._segment = None
        self._start = None
        self._end = None

    def load_processed_data(self, df):
        if df is None or len(df) == 0:
            print("No processed data to display.")
            return
        self._data = self._prepare(df)
        self._segment = None
        self._start = None
        self._end = None
        self._print_segment_statistics()
        self._render_current()
        if self._is_interactive():
            self._interactive_loop()

    # ------------------------------------------------------------------ #
    @staticmethod
    def _is_interactive():
        try:
            return sys.stdin is not None and sys.stdin.isatty()
        except (AttributeError, ValueError, OSError):
            return False

    @staticmethod
    def _read_input(prompt):
        """Return the user's input, or None if input is unavailable."""
        try:
            return input(prompt)
        except (EOFError, KeyboardInterrupt, OSError, ValueError, RuntimeError):
            print()
            return None

    def _prepare(self, df):
        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        return data.sort_values(
            ["biz_id", "trans_date", "store_id"], kind="mergesort"
        ).reset_index(drop=True)

    def _filtered(self):
        data = self._data
        mask = pd.Series(True, index=data.index)
        if self._segment:
            mask &= data["segment"] == self._segment
        if self._start is not None:
            mask &= data["trans_date"] >= self._start
        if self._end is not None:
            mask &= data["trans_date"] <= self._end
        return data[mask]

    def _render_table(self, df):
        if len(df) == 0:
            print("No records match the current filters.")
            return
        view = df[TABLE_COLUMNS].copy()
        view["trans_date"] = view["trans_date"].dt.strftime("%Y-%m-%d")
        print(view.to_string(index=False))

    def _render_current(self):
        filtered = self._filtered()
        seg = self._segment or "All"
        start = self._start.strftime("%Y-%m-%d") if self._start is not None else "-"
        end = self._end.strftime("%Y-%m-%d") if self._end is not None else "-"
        print("\n" + "=" * 100)
        print(f"Segment: {seg} | Date from: {start} | Date to: {end} | Rows: {len(filtered)}")
        print("=" * 100)
        self._render_table(filtered)

    def _print_segment_statistics(self):
        data = self._data
        total_stores = data["store_id"].nunique()
        total_amount = float(data["amount"].sum())
        grouped = data.groupby("segment")
        store_counts = grouped["store_id"].nunique()
        amounts = grouped["amount"].sum()

        print("\nRFM segment statistics")
        print("-" * 100)
        if total_stores == 0 or total_amount == 0:
            print("No data.")
            return
        rows = []
        for seg in SEGMENT_ORDER:
            if seg not in store_counts.index:
                continue
            rows.append(
                {
                    "Segment": seg,
                    "Store Count": int(store_counts[seg]),
                    "Store Proportion": f"{store_counts[seg] / total_stores:.2%}",
                    "Amount Contribution": f"{amounts[seg] / total_amount:.2%}",
                }
            )
        print(pd.DataFrame(rows).to_string(index=False))

    def _interactive_loop(self):
        while True:
            print(MENU)
            cmd = self._read_input("Command > ")
            if cmd is None:
                break
            cmd = cmd.strip().lower()

            if cmd in ("q", "quit", "exit"):
                break
            elif cmd == "s":
                self._choose_segment()
            elif cmd == "d":
                self._choose_dates()
            elif cmd == "r":
                self._segment = None
                self._start = None
                self._end = None
            elif cmd == "t":
                self._print_segment_statistics()
                continue
            else:
                print("Unknown command.")
                continue
            self._render_current()

    def _available_segments(self):
        present = set(self._data["segment"].dropna().unique())
        return [s for s in SEGMENT_ORDER if s in present] + sorted(
            s for s in present if s not in SEGMENT_ORDER
        )

    def _choose_segment(self):
        segments = self._available_segments()
        print("Available segments:")
        for i, seg in enumerate(segments, start=1):
            print(f"  {i}. {seg}")
        choice = self._read_input("Enter segment name or number (blank = all): ")
        if choice is None:
            return
        choice = choice.strip()
        if not choice:
            self._segment = None
            return
        if choice.isdigit() and 1 <= int(choice) <= len(segments):
            self._segment = segments[int(choice) - 1]
            return
        matches = [s for s in segments if s.lower() == choice.lower()]
        if matches:
            self._segment = matches[0]
        else:
            print("Unknown segment; filter unchanged.")

    def _choose_dates(self):
        start_raw = self._read_input("Start date YYYY-MM-DD (blank = no lower bound): ")
        if start_raw is None:
            return
        end_raw = self._read_input("End date YYYY-MM-DD (blank = no upper bound): ")
        if end_raw is None:
            return
        start_raw = start_raw.strip()
        end_raw = end_raw.strip()
        try:
            start = pd.to_datetime(start_raw, format="%Y-%m-%d") if start_raw else None
            end = pd.to_datetime(end_raw, format="%Y-%m-%d") if end_raw else None
        except ValueError:
            print("Invalid date format; filter unchanged.")
            return
        if start is not None and end is not None and start > end:
            print("Start date is after end date; filter unchanged.")
            return
        self._start = start
        self._end = end
