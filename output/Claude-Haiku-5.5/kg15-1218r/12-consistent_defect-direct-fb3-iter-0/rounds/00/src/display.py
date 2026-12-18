"""Command-line tabular display and interactive query of processed store data."""

import pandas as pd


class DataDisplay:
    """Presents processed transactions as a table and supports interactive filtering."""

    REQUIRED_COLUMNS = [
        "biz_id", "trans_date", "store_id", "brand_name", "org_path",
        "private_domain_type", "segment", "monetary", "value_tag", "detail_link",
    ]

    HEADERS = {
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
        "  segment <name>        filter by RFM segment type, e.g. segment High-Value Customer\n"
        "  date <start> <end>    filter by transaction date range YYYY-MM-DD (use - for open end)\n"
        "  clear                 clear all filters\n"
        "  show                  show the current table\n"
        "  help                  show this help\n"
        "  quit                  exit"
    )

    def __init__(self):
        self._data = None
        self._segment_filter = None
        self._date_start = None
        self._date_end = None

    # ------------------------------------------------------------ loading
    def load_processed_data(self, df):
        if df is None:
            raise ValueError("processed data must not be None")
        if not isinstance(df, pd.DataFrame):
            raise TypeError("processed data must be a pandas DataFrame")
        missing = [c for c in self.REQUIRED_COLUMNS if c not in df.columns]
        if missing:
            raise ValueError(f"processed data is missing columns: {missing}")
        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data = data.sort_values(["biz_id", "trans_date"], kind="mergesort").reset_index(drop=True)
        self._data = data
        self.clear_filters()

    def _check_loaded(self):
        if self._data is None:
            raise RuntimeError("No processed data loaded. Call load_processed_data() first.")

    # ------------------------------------------------------------ filters
    def available_segments(self):
        self._check_loaded()
        return sorted(self._data["segment"].dropna().unique().tolist())

    def filter_by_segment(self, segment):
        """Filter by segment type (case-insensitive). Empty value clears the filter."""
        self._check_loaded()
        if segment is None or str(segment).strip() == "":
            self._segment_filter = None
            return
        wanted = str(segment).strip().lower()
        for name in self.available_segments():
            if name.lower() == wanted:
                self._segment_filter = name
                return
        raise ValueError(
            f"Unknown segment '{segment}'. Available: {', '.join(self.available_segments())}"
        )

    def filter_by_date_range(self, start=None, end=None):
        """Filter transactions to the inclusive date range. None means open-ended."""
        self._check_loaded()
        start_ts = self._parse_date(start) if start not in (None, "") else None
        end_ts = self._parse_date(end) if end not in (None, "") else None
        if start_ts is not None and end_ts is not None and start_ts > end_ts:
            raise ValueError("start date must not be later than end date")
        self._date_start = start_ts
        self._date_end = end_ts

    @staticmethod
    def _parse_date(value):
        ts = pd.to_datetime(str(value).strip(), errors="coerce")
        if pd.isna(ts):
            raise ValueError(f"Invalid date '{value}', expected YYYY-MM-DD")
        return ts.normalize()

    def clear_filters(self):
        self._segment_filter = None
        self._date_start = None
        self._date_end = None

    def get_filtered_data(self):
        self._check_loaded()
        data = self._data
        mask = pd.Series(True, index=data.index)
        if self._segment_filter is not None:
            mask &= data["segment"] == self._segment_filter
        if self._date_start is not None:
            mask &= data["trans_date"] >= self._date_start
        if self._date_end is not None:
            mask &= data["trans_date"] <= self._date_end
        return data.loc[mask].reset_index(drop=True)

    # ----------------------------------------------------------- rendering
    def get_table(self):
        filtered = self.get_filtered_data()
        table = filtered[self.REQUIRED_COLUMNS].copy()
        table["trans_date"] = table["trans_date"].dt.strftime("%Y-%m-%d")
        table["monetary"] = pd.to_numeric(table["monetary"], errors="coerce").round(2)
        return table.rename(columns=self.HEADERS)

    def render_table(self):
        self._check_loaded()
        table = self.get_table()
        seg = self._segment_filter or "all"
        if self._date_start is not None or self._date_end is not None:
            start = self._date_start.strftime("%Y-%m-%d") if self._date_start is not None else "open"
            end = self._date_end.strftime("%Y-%m-%d") if self._date_end is not None else "open"
            dates = f"{start} .. {end}"
        else:
            dates = "all"
        status = f"Rows: {len(table)} | segment: {seg} | dates: {dates}"
        if table.empty:
            return status + "\nNo records match the current filters."
        return status + "\n" + table.to_string(index=False)

    # --------------------------------------------------------- interaction
    def run_interactive(self, input_func=input, output_func=print):
        self._check_loaded()
        output_func(self.HELP_TEXT)
        output_func(self.render_table())
        while True:
            try:
                line = input_func("query> ")
            except (EOFError, KeyboardInterrupt):
                output_func("")
                break
            line = (line or "").strip()
            if not line:
                continue
            parts = line.split(maxsplit=1)
            cmd = parts[0].lower()
            arg = parts[1].strip() if len(parts) > 1 else ""

            if cmd in ("quit", "exit"):
                break
            elif cmd == "help":
                output_func(self.HELP_TEXT)
            elif cmd == "show":
                output_func(self.render_table())
            elif cmd == "clear":
                self.clear_filters()
                output_func(self.render_table())
            elif cmd == "segment":
                if not arg:
                    output_func("Usage: segment <name>")
                    continue
                try:
                    self.filter_by_segment(arg)
                except ValueError as exc:
                    output_func(str(exc))
                    continue
                output_func(self.render_table())
            elif cmd == "date":
                tokens = arg.split()
                if len(tokens) != 2:
                    output_func("Usage: date <start> <end>   (use - for an open end)")
                    continue
                start = None if tokens[0] == "-" else tokens[0]
                end = None if tokens[1] == "-" else tokens[1]
                try:
                    self.filter_by_date_range(start, end)
                except ValueError as exc:
                    output_func(str(exc))
                    continue
                output_func(self.render_table())
            else:
                output_func(f"Unknown command '{cmd}'. Type 'help' for the command list.")
