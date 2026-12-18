"""Command-line display and interactive querying of processed store data."""
import numpy as np
import pandas as pd


class DataDisplay:
    """Renders processed analytics as tables and supports interactive filtering."""

    SEGMENT_TYPES = [
        "High-Value Customer",
        "Important Retention Customer",
        "Important Development Customer",
        "Important Recovery Customer",
        "General Value Customer",
        "General Retained Customer",
        "General Development Customer",
        "General New Customer",
    ]

    # (source column, display header) - the detail link is always last.
    TABLE_COLUMNS = [
        ("biz_id", "Business Group"),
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

    REQUIRED_COLUMNS = [c for c, _ in TABLE_COLUMNS] + ["amount"]

    def __init__(self):
        self._data = None
        self._segment_filter = None
        self._date_range = None

    # ------------------------------------------------------------ loading
    def load_processed_data(self, df):
        if df is None:
            raise ValueError("processed data must not be None")
        data = df.copy()
        # Tolerate inputs that lack some display columns: add them as empty.
        for col in self.REQUIRED_COLUMNS:
            if col not in data.columns:
                data[col] = np.nan
        self._data = data
        self._segment_filter = None
        self._date_range = None
        print(f"Loaded {len(self._data)} transaction rows.")
        print(self.render_table())

    # ------------------------------------------------------------ filtering
    def filter_by_segment(self, segment):
        """Set (or clear with None) the segment filter and return filtered rows."""
        self._ensure_loaded()
        if segment is None:
            self._segment_filter = None
        else:
            match = self._match_segment(segment)
            if match is None:
                raise ValueError(f"Unknown segment type: {segment}")
            self._segment_filter = match
        return self.get_filtered_data()

    def filter_by_date_range(self, start, end):
        """Set the transaction date range filter and return filtered rows."""
        self._ensure_loaded()
        start_ts = pd.to_datetime(start).normalize()
        end_ts = pd.to_datetime(end).normalize()
        if start_ts > end_ts:
            raise ValueError("Start date must not be after end date")
        self._date_range = (start_ts, end_ts)
        return self.get_filtered_data()

    def clear_filters(self):
        self._segment_filter = None
        self._date_range = None

    def get_filtered_data(self):
        self._ensure_loaded()
        mask = pd.Series(True, index=self._data.index)
        if self._segment_filter is not None:
            mask &= self._data["segment"] == self._segment_filter
        if self._date_range is not None:
            start_ts, end_ts = self._date_range
            dates = pd.to_datetime(self._data["trans_date"], errors="coerce").dt.normalize()
            mask &= (dates >= start_ts) & (dates <= end_ts)
        return self._data[mask]

    def _match_segment(self, segment):
        target = str(segment).strip().lower()
        for name in self.SEGMENT_TYPES:
            if name.lower() == target:
                return name
        return None

    def _ensure_loaded(self):
        if self._data is None:
            raise RuntimeError("No processed data loaded. Call load_processed_data() first.")

    # ------------------------------------------------------------ rendering
    def build_table(self, df):
        headers = [label for _, label in self.TABLE_COLUMNS]
        if df is None or df.empty:
            return pd.DataFrame(columns=headers)
        table = df.sort_values(["biz_id", "trans_date"], kind="mergesort")
        out = table[[c for c, _ in self.TABLE_COLUMNS]].copy()
        out["trans_date"] = pd.to_datetime(out["trans_date"], errors="coerce").dt.strftime("%Y-%m-%d")
        out["monetary"] = pd.to_numeric(out["monetary"], errors="coerce").round(2)
        out.columns = headers
        return out.reset_index(drop=True)

    def render_table(self):
        filtered = self.get_filtered_data()
        if filtered.empty:
            return f"No records match the current filters. {self._filter_text()}"
        table = self.build_table(filtered)
        return f"{table.to_string(index=False)}\n({len(table)} rows) {self._filter_text()}"

    def _filter_text(self):
        seg = self._segment_filter if self._segment_filter else "all"
        if self._date_range:
            s, e = self._date_range
            dates = f"{s:%Y-%m-%d} to {e:%Y-%m-%d}"
        else:
            dates = "all"
        return f"[segment: {seg}; dates: {dates}]"

    def segment_statistics(self, df=None):
        """Store count and amount contribution proportions for each segment."""
        if df is None:
            self._ensure_loaded()
            data = self._data
        else:
            data = df
        columns = ["segment_type", "store_count", "store_count_proportion", "amount_contribution_proportion"]
        if data is None or data.empty:
            return pd.DataFrame(columns=columns)

        total_stores = data["store_id"].nunique()
        total_amount = float(pd.to_numeric(data["amount"], errors="coerce").sum())
        rows = []
        for seg in self.SEGMENT_TYPES:
            subset = data[data["segment"] == seg]
            store_count = subset["store_id"].nunique()
            seg_amount = float(pd.to_numeric(subset["amount"], errors="coerce").sum())
            rows.append(
                {
                    "segment_type": seg,
                    "store_count": int(store_count),
                    "store_count_proportion": round(store_count / total_stores, 4) if total_stores else 0.0,
                    "amount_contribution_proportion": round(seg_amount / total_amount, 4) if total_amount else 0.0,
                }
            )
        return pd.DataFrame(rows, columns=columns)

    # ------------------------------------------------------------ interaction
    def _help_text(self):
        return (
            "Commands:\n"
            "  show                          - show the table with current filters\n"
            "  segment <name>                - filter by RFM segment type (or 'segment all')\n"
            "  date <YYYY-MM-DD> <YYYY-MM-DD> - filter by transaction date range (or 'date all')\n"
            "  reset                         - clear all filters\n"
            "  stats                         - segment store/amount proportions\n"
            "  segments                      - list segment types\n"
            "  help                          - show this help\n"
            "  quit                          - exit"
        )

    def run_interactive(self):
        self._ensure_loaded()
        print(self._help_text())
        while True:
            try:
                line = input("\nquery> ")
            except (EOFError, KeyboardInterrupt):
                print()
                break
            parts = line.strip().split()
            if not parts:
                continue
            cmd = parts[0].lower()
            try:
                if cmd in ("quit", "exit", "q"):
                    break
                elif cmd == "help":
                    print(self._help_text())
                elif cmd == "show":
                    print(self.render_table())
                elif cmd == "segment":
                    name = " ".join(parts[1:])
                    if not name:
                        print("Usage: segment <name> | segment all")
                        continue
                    if name.lower() in ("all", "none", "clear"):
                        self._segment_filter = None
                    else:
                        self.filter_by_segment(name)
                    print(self.render_table())
                elif cmd == "date":
                    if len(parts) == 2 and parts[1].lower() in ("all", "none", "clear"):
                        self._date_range = None
                    elif len(parts) == 3:
                        self.filter_by_date_range(parts[1], parts[2])
                    else:
                        print("Usage: date <YYYY-MM-DD> <YYYY-MM-DD> | date all")
                        continue
                    print(self.render_table())
                elif cmd == "reset":
                    self.clear_filters()
                    print(self.render_table())
                elif cmd == "stats":
                    stats = self.segment_statistics()
                    print(stats.to_string(index=False))
                elif cmd == "segments":
                    for name in self.SEGMENT_TYPES:
                        print(f"  - {name}")
                else:
                    print(f"Unknown command: {cmd}. Type 'help' for the command list.")
            except (ValueError, RuntimeError) as exc:
                print(f"Error: {exc}")
        print("Goodbye.")
