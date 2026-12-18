"""Command-line display and interactive querying of processed store analytics."""

from __future__ import annotations

import pandas as pd


HELP_TEXT = """Commands:
  show                    Show the current (filtered) table
  segments                List available RFM segment types
  segment <name>          Filter by segment type (e.g. segment High-Value Customer)
  dates <start> <end>     Filter by transaction date range, format YYYY-MM-DD
  clear                   Remove all filters
  link <row_number>       Print the copyable data detail link of a table row
  help                    Show this help
  quit                    Exit"""


class DataDisplay:
    """Presents processed high-value store analytics as a table with interactive filters."""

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
        "private_domain_type": "Private Domain Type",
        "segment": "RFM Segment",
        "monetary": "Avg Monthly Amount",
        "value_tag": "Value Tag",
        "detail_link": "Data Detail Link",
    }
    REQUIRED_COLUMNS = [
        "store_id",
        "trans_date",
        "biz_id",
        "brand_name",
        "org_path",
        "private_domain_type",
        "segment",
        "monetary",
        "value_tag",
        "detail_link",
    ]

    def __init__(self) -> None:
        self._data: pd.DataFrame | None = None
        self._segment_filter: str | None = None
        self._start: pd.Timestamp | None = None
        self._end: pd.Timestamp | None = None

    # ------------------------------------------------------------------ #
    # Loading and filtering
    # ------------------------------------------------------------------ #
    def load_processed_data(self, df: pd.DataFrame) -> None:
        """Load the output of DataProcessor.process_all()."""
        if not isinstance(df, pd.DataFrame):
            raise TypeError("df must be a pandas DataFrame")
        missing = [c for c in self.REQUIRED_COLUMNS if c not in df.columns]
        if missing:
            raise ValueError(f"Processed data is missing columns: {missing}")

        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data = data.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort")
        self._data = data.reset_index(drop=True)
        self.clear_filters()

    def _ensure_loaded(self) -> None:
        if self._data is None:
            raise RuntimeError("No processed data loaded. Call load_processed_data() first.")

    def list_segments(self) -> list[str]:
        self._ensure_loaded()
        return sorted(self._data["segment"].dropna().unique().tolist())

    def _resolve_segment(self, name: str) -> str | None:
        target = name.strip().lower()
        for segment in self.list_segments():
            if segment.lower() == target:
                return segment
        return None

    def filter_by_segment(self, segment: str | None) -> pd.DataFrame:
        """Filter rows by RFM segment type (case-insensitive). None clears the filter."""
        self._ensure_loaded()
        if segment is None or not str(segment).strip():
            self._segment_filter = None
        else:
            resolved = self._resolve_segment(str(segment))
            self._segment_filter = resolved if resolved is not None else str(segment).strip()
        return self.get_filtered_data()

    def filter_by_date_range(self, start, end) -> pd.DataFrame:
        """Filter rows by inclusive transaction date range (YYYY-MM-DD)."""
        self._ensure_loaded()
        if start is None and end is None:
            self._start = None
            self._end = None
            return self.get_filtered_data()
        start_ts = pd.to_datetime(start, format="%Y-%m-%d") if start else None
        end_ts = pd.to_datetime(end, format="%Y-%m-%d") if end else None
        if start_ts is not None and end_ts is not None and start_ts > end_ts:
            raise ValueError("Start date must not be later than end date")
        self._start = start_ts
        self._end = end_ts
        return self.get_filtered_data()

    def clear_filters(self) -> None:
        self._segment_filter = None
        self._start = None
        self._end = None

    def get_filtered_data(self) -> pd.DataFrame:
        self._ensure_loaded()
        df = self._data
        if self._segment_filter is not None:
            df = df[df["segment"] == self._segment_filter]
        if self._start is not None:
            df = df[df["trans_date"] >= self._start]
        if self._end is not None:
            df = df[df["trans_date"] < self._end + pd.Timedelta(days=1)]
        return df.reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # Rendering
    # ------------------------------------------------------------------ #
    def build_table(self, df: pd.DataFrame | None = None) -> pd.DataFrame:
        source = self.get_filtered_data() if df is None else df
        table = source.reindex(columns=self.DISPLAY_COLUMNS).copy()
        table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d")
        table["monetary"] = pd.to_numeric(table["monetary"], errors="coerce").round(2)
        return table.rename(columns=self.HEADERS).reset_index(drop=True)

    def render_table(self, df: pd.DataFrame | None = None) -> str:
        table = self.build_table(df)
        if table.empty:
            return "No matching records."
        return table.to_string(index=False)

    def _filter_description(self) -> str:
        parts = []
        if self._segment_filter is not None:
            parts.append(f"segment={self._segment_filter}")
        if self._start is not None:
            parts.append(f"from={self._start.strftime('%Y-%m-%d')}")
        if self._end is not None:
            parts.append(f"to={self._end.strftime('%Y-%m-%d')}")
        return ", ".join(parts) if parts else "none"

    def show(self, output_func=print) -> None:
        self._ensure_loaded()
        filtered = self.get_filtered_data()
        output_func(f"Filters: {self._filter_description()} | Rows: {len(filtered)}")
        output_func(self.render_table(filtered))

    # ------------------------------------------------------------------ #
    # Interactive query
    # ------------------------------------------------------------------ #
    def run_interactive(self, input_func=input, output_func=print) -> None:
        self._ensure_loaded()
        output_func("Interactive query mode. Type 'help' for commands.")
        self.show(output_func)

        while True:
            try:
                line = input_func("query> ")
            except (EOFError, KeyboardInterrupt):
                output_func("")
                break

            line = (line or "").strip()
            if not line:
                continue

            parts = line.split()
            command = parts[0].lower()
            args = parts[1:]

            if command in ("quit", "exit", "q"):
                break
            elif command == "help":
                output_func(HELP_TEXT)
            elif command == "show":
                self.show(output_func)
            elif command == "segments":
                for name in self.list_segments():
                    output_func(f"  - {name}")
            elif command == "segment":
                name = " ".join(args)
                if not name:
                    output_func("Usage: segment <name>")
                    continue
                if self._resolve_segment(name) is None:
                    output_func(f"Unknown segment: {name}. Use 'segments' to list them.")
                    continue
                self.filter_by_segment(name)
                self.show(output_func)
            elif command == "dates":
                if len(args) != 2:
                    output_func("Usage: dates <start YYYY-MM-DD> <end YYYY-MM-DD>")
                    continue
                try:
                    self.filter_by_date_range(args[0], args[1])
                except (ValueError, TypeError) as exc:
                    output_func(f"Invalid date range: {exc}")
                    continue
                self.show(output_func)
            elif command == "clear":
                self.clear_filters()
                self.show(output_func)
            elif command == "link":
                if len(args) != 1 or not args[0].isdigit():
                    output_func("Usage: link <row_number>")
                    continue
                filtered = self.get_filtered_data()
                index = int(args[0])
                if index < 1 or index > len(filtered):
                    output_func(f"Row number must be between 1 and {len(filtered)}")
                    continue
                output_func(str(filtered.loc[index - 1, "detail_link"]))
            else:
                output_func(f"Unknown command: {command}. Type 'help' for commands.")
