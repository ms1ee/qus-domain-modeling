import pandas as pd


class DataDisplay:
    """Command-line tabular display, filtering and segment statistics."""

    COLUMNS = [
        ("biz_id", "Business Group"),
        ("trans_date", "Trans Date"),
        ("store_id", "Store ID"),
        ("brand_name", "Brand"),
        ("org_path", "Org Path"),
        ("private_domain_type", "Private Domain Type"),
        ("segment", "RFM Segment"),
        ("monetary", "Avg Monthly Amount"),
        ("value_tag", "Value Tag"),
        ("detail_link", "Data Detail Link"),
    ]

    def __init__(self):
        self.data = None

    def load_processed_data(self, df):
        if df is None:
            self.data = pd.DataFrame()
            return
        data = df.copy()
        if not data.empty and "trans_date" in data.columns:
            data["trans_date"] = pd.to_datetime(data["trans_date"])
            data = data.sort_values(["biz_id", "trans_date"], kind="mergesort")
        self.data = data.reset_index(drop=True)

    def _base(self, df=None):
        if df is not None:
            return df
        return self.data if self.data is not None else pd.DataFrame()

    # ------------------------------------------------------------- filtering
    def filter_by_segment(self, segment, df=None):
        data = self._base(df)
        if data.empty or "segment" not in data.columns:
            return data
        target = str(segment).strip().lower()
        return data[data["segment"].astype(str).str.lower() == target].reset_index(drop=True)

    def filter_by_date_range(self, start=None, end=None, df=None):
        data = self._base(df)
        if data.empty:
            return data
        dates = pd.to_datetime(data["trans_date"])
        mask = pd.Series(True, index=data.index)
        if start:
            mask &= dates >= pd.to_datetime(start)
        if end:
            mask &= dates <= pd.to_datetime(end)
        return data[mask].reset_index(drop=True)

    # ------------------------------------------------------------ statistics
    def segment_statistics(self, df=None):
        data = self._base(df)
        columns = ["segment", "store_count", "store_ratio", "amount_total", "amount_ratio"]
        if data.empty:
            return pd.DataFrame(columns=columns)

        total_stores = data["store_id"].nunique()
        total_amount = float(data["amount"].sum())
        grouped = (
            data.groupby("segment")
            .agg(store_count=("store_id", "nunique"), amount_total=("amount", "sum"))
            .reset_index()
        )
        grouped["store_ratio"] = grouped["store_count"] / total_stores if total_stores else 0.0
        grouped["amount_ratio"] = (
            grouped["amount_total"] / total_amount if total_amount else 0.0
        )
        grouped = grouped.sort_values("store_count", ascending=False).reset_index(drop=True)
        return grouped[columns]

    # --------------------------------------------------------------- display
    @staticmethod
    def _fmt(col, value):
        if value is None or (not isinstance(value, str) and pd.isna(value)):
            return ""
        if col == "trans_date":
            return pd.Timestamp(value).strftime("%Y-%m-%d")
        if col == "monetary":
            return f"{float(value):,.2f}"
        return str(value)

    def format_table(self, df=None):
        data = self._base(df)
        if data.empty:
            return "No matching records."

        headers = [h for _, h in self.COLUMNS]
        rows = []
        for _, record in data.iterrows():
            rows.append(
                [self._fmt(col, record[col]) if col in record.index else "" for col, _ in self.COLUMNS]
            )

        widths = [len(h) for h in headers]
        for row in rows:
            for i, cell in enumerate(row):
                widths[i] = max(widths[i], len(cell))

        def line(cells):
            return " | ".join(c.ljust(widths[i]) for i, c in enumerate(cells))

        separator = "-+-".join("-" * w for w in widths)
        lines = [line(headers), separator]
        lines.extend(line(r) for r in rows)
        return "\n".join(lines)

    def print_table(self, df=None):
        print(self.format_table(df))

    def format_statistics(self, df=None):
        stats = self.segment_statistics(df)
        if stats.empty:
            return "No segment statistics available."
        headers = ["Segment", "Stores", "Store %", "Amount Total", "Amount %"]
        rows = []
        for _, r in stats.iterrows():
            rows.append(
                [
                    str(r["segment"]),
                    str(int(r["store_count"])),
                    f"{r['store_ratio'] * 100:.2f}%",
                    f"{float(r['amount_total']):,.2f}",
                    f"{r['amount_ratio'] * 100:.2f}%",
                ]
            )
        widths = [len(h) for h in headers]
        for row in rows:
            for i, cell in enumerate(row):
                widths[i] = max(widths[i], len(cell))

        def line(cells):
            return " | ".join(c.ljust(widths[i]) for i, c in enumerate(cells))

        separator = "-+-".join("-" * w for w in widths)
        return "\n".join([line(headers), separator] + [line(r) for r in rows])

    def print_statistics(self, df=None):
        print(self.format_statistics(df))
