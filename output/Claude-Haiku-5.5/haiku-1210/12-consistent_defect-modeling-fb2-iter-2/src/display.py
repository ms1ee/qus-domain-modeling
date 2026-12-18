"""Command-line display and interactive query of processed store analytics."""

import pandas as pd

from data_processor import SEGMENT_TYPES


class DataDisplay:
    """Presents processed results as tables and supports interactive filtering."""

    TABLE_COLUMNS = [
        ("store_id", "Store ID"),
        ("brand_name", "Brand"),
        ("org_path", "Org Path"),
        ("private_domain_type", "Private Domain Type"),
        ("segment", "RFM Segment"),
        ("monetary", "Avg Monthly Amount"),
        ("value_tag", "Value Tag"),
        ("detail_link", "Data Detail Link"),
    ]
    REQUIRED_COLUMNS = [
        "biz_id",
        "trans_date",
        "amount",
        "store_id",
        "brand_name",
        "org_path",
        "private_domain_type",
        "segment",
        "monetary",
        "value_tag",
        "detail_link",
    ]

    def __init__(self):
        self._df = None
        self._filters = {"segment": None, "start": None, "end": None}

    def load_processed_data(self, df):
        """Load the output of DataProcessor.process_all()."""
        missing = [c for c in self.REQUIRED_COLUMNS if c not in df.columns]
        if missing:
            raise ValueError(f"Processed data is missing columns: {missing}")
        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        self._df = data.reset_index(drop=True)
        self._filters = {"segment": None, "start": None, "end": None}

    # ------------------------------------------------------------------ #
    # Filtering
    # ------------------------------------------------------------------ #
    def _require(self, df=None):
        if df is not None:
            return df
        if self._df is None:
            raise RuntimeError("No processed data loaded. Call load_processed_data() first.")
        return self._df

    def filter_by_segment(self, segment, df=None):
        data = self._require(df)
        target = str(segment).strip().lower()
        mask = data["segment"].astype(str).str.strip().str.lower() == target
        return data[mask].reset_index(drop=True)

    def filter_by_date_range(self, start, end, df=None):
        data = self._require(df)
        mask = pd.Series(True, index=data.index)
        if start is not None:
            mask &= data["trans_date"] >= pd.to_datetime(start)
        if end is not None:
            mask &= data["trans_date"] <= pd.to_datetime(end)
        return data[mask].reset_index(drop=True)

    def _apply_filters(self):
        data = self._require()
        if self._filters["segment"]:
            data = self.filter_by_segment(self._filters["segment"], data)
        if self._filters["start"] is not None or self._filters["end"] is not None:
            data = self.filter_by_date_range(self._filters["start"], self._filters["end"], data)
        return data

    # ------------------------------------------------------------------ #
    # Statistics and formatting
    # ------------------------------------------------------------------ #
    def segment_statistics(self, df=None):
        """Store count proportion and amount contribution proportion per segment type."""
        data = self._require(df)
        store_level = data.drop_duplicates(subset=["store_id"])
        total_stores = len(store_level)
        total_amount = float(data["amount"].sum()) if not data.empty else 0.0

        rows = []
        for seg in SEGMENT_TYPES:
            seg_stores = int((store_level["segment"] == seg).sum())
            seg_amount = float(data.loc[data["segment"] == seg, "amount"].sum())
            rows.append(
                {
                    "segment": seg,
                    "store_count": seg_stores,
                    "store_count_proportion": seg_stores / total_stores if total_stores else 0.0,
                    "amount_contribution_proportion": seg_amount / total_amount if total_amount else 0.0,
                }
            )
        return pd.DataFrame(rows)

    def format_table(self, df=None):
        data = self._require(df)
        if data.empty:
            return "No matching records."

        data = data.sort_values(["biz_id", "trans_date"], kind="mergesort")
        cols = ["biz_id", "trans_date"] + [c for c, _ in self.TABLE_COLUMNS]
        out = data[cols].copy()
        out["trans_date"] = out["trans_date"].dt.strftime("%Y-%m-%d")
        out["monetary"] = out["monetary"].astype(float).round(2)

        rename = {
            "biz_id": "Business Group",
            "trans_date": "Transaction Date",
        }
        rename.update(dict(self.TABLE_COLUMNS))
        out = out.rename(columns=rename)
        return out.to_string(index=False)

    def format_statistics(self, df=None):
        stats = self.segment_statistics(df).copy()
        stats["store_count_proportion"] = (stats["store_count_proportion"] * 100).round(2).astype(str) + "%"
        stats["amount_contribution_proportion"] = (
            stats["amount_contribution_proportion"] * 100
        ).round(2).astype(str) + "%"
        return stats.to_string(index=False)

    def show(self, df=None):
        """Print the table for the given data (or the loaded data)."""
        print(self.format_table(df))

    # ------------------------------------------------------------------ #
    # Interactive query
    # ------------------------------------------------------------------ #
    def run_interactive(self, input_func=input, output_func=print):
        menu = (
            "\nCommands:\n"
            "  1 - Show all records\n"
            "  2 - Show segment statistics\n"
            "  3 - Filter by segment type\n"
            "  4 - Filter by date range (YYYY-MM-DD)\n"
            "  5 - Clear filters\n"
            "  0 - Exit\n"
        )
        output_func(menu)
        self._refresh(output_func)

        while True:
            try:
                choice = str(input_func("Select command: ")).strip()
            except (EOFError, KeyboardInterrupt):
                output_func("\nExiting.")
                break

            if choice == "0":
                output_func("Exiting.")
                break
            elif choice == "1":
                self._filters = {"segment": None, "start": None, "end": None}
                self._refresh(output_func)
            elif choice == "2":
                output_func(self.format_statistics())
            elif choice == "3":
                output_func("Available segments:\n  " + "\n  ".join(SEGMENT_TYPES))
                seg = str(input_func("Segment type (blank to clear): ")).strip()
                self._filters["segment"] = seg or None
                self._refresh(output_func)
            elif choice == "4":
                start = str(input_func("Start date (blank for none): ")).strip()
                end = str(input_func("End date (blank for none): ")).strip()
                try:
                    self._filters["start"] = pd.to_datetime(start) if start else None
                    self._filters["end"] = pd.to_datetime(end) if end else None
                except (ValueError, TypeError):
                    output_func("Invalid date format. Use YYYY-MM-DD.")
                    continue
                self._refresh(output_func)
            elif choice == "5":
                self._filters = {"segment": None, "start": None, "end": None}
                self._refresh(output_func)
            else:
                output_func("Unknown command.")

    def _refresh(self, output_func):
        filtered = self._apply_filters()
        output_func(f"Records shown: {len(filtered)}")
        output_func(self.format_table(filtered))
