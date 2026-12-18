"""Operation history: record, list, save and load results."""

import datetime as dt
import json
import os

import pandas as pd


class HistoryManager:
    """Keeps an ordered list of operation records with optional result tables."""

    def __init__(self):
        self._records = []
        self._next_id = 1

    def __len__(self):
        return len(self._records)

    def add(self, operation, summary, data=None):
        """Append a record. Returns the record id."""
        record = {
            "id": self._next_id,
            "time": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "operation": str(operation),
            "summary": dict(summary) if summary else {},
            "data": data.copy() if isinstance(data, pd.DataFrame) else None,
        }
        self._next_id += 1
        self._records.append(record)
        return record["id"]

    def records(self):
        return list(self._records)

    def get(self, record_id):
        for record in self._records:
            if record["id"] == record_id:
                return record
        raise ValueError(f"未找到编号为 {record_id} 的历史记录")

    def save(self, directory):
        """Save history index (JSON) and result tables (CSV) into directory. Returns record count."""
        os.makedirs(directory, exist_ok=True)
        data_dir = os.path.join(directory, "data")
        os.makedirs(data_dir, exist_ok=True)
        items = []
        for record in self._records:
            has_data = record["data"] is not None
            if has_data:
                record["data"].to_csv(
                    os.path.join(data_dir, f"{record['id']}.csv"),
                    index=False,
                    encoding="utf-8-sig",
                )
            items.append({
                "id": record["id"],
                "time": record["time"],
                "operation": record["operation"],
                "summary": record["summary"],
                "has_data": has_data,
            })
        payload = {"next_id": self._next_id, "records": items}
        with open(os.path.join(directory, "history.json"), "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False, indent=2, default=str)
        return len(items)

    def load(self, directory):
        """Load history from a directory created by save(). Replaces current records.
        Returns the number of loaded records."""
        index_path = os.path.join(directory, "history.json")
        if not os.path.isfile(index_path):
            raise ValueError(f"目录中未找到历史记录文件：{index_path}")
        try:
            with open(index_path, "r", encoding="utf-8") as fh:
                payload = json.load(fh)
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"读取历史记录失败：{exc}") from exc
        records = []
        for item in payload.get("records", []):
            data = None
            csv_path = os.path.join(directory, "data", f"{item['id']}.csv")
            if item.get("has_data") and os.path.isfile(csv_path):
                data = pd.read_csv(csv_path, encoding="utf-8-sig")
            records.append({
                "id": int(item["id"]),
                "time": item.get("time", ""),
                "operation": item.get("operation", ""),
                "summary": item.get("summary", {}) or {},
                "data": data,
            })
        self._records = records
        max_id = max([r["id"] for r in records], default=0)
        self._next_id = max(int(payload.get("next_id", 1)), max_id + 1)
        return len(records)
