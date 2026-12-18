"""Operation history: recording, viewing, saving and loading."""

import datetime
import json
import os

REQUIRED_KEYS = ("timestamp", "operationType", "resultData")


class OperationHistory:
    """In-memory operation history with JSON persistence."""

    def __init__(self):
        self._records = []

    def add(self, operation_type, result_data):
        """Append a record and return its index."""
        record = {
            "timestamp": datetime.datetime.now().isoformat(timespec="seconds"),
            "operationType": str(operation_type),
            "resultData": str(result_data),
        }
        self._records.append(record)
        return len(self._records) - 1

    def records(self):
        return [dict(r) for r in self._records]

    def __len__(self):
        return len(self._records)

    def get(self, index):
        if not 0 <= index < len(self._records):
            raise IndexError("历史记录编号超出范围。")
        return dict(self._records[index])

    def save(self, path):
        """Save all records to a JSON file. Returns the number of records saved."""
        if not path:
            raise ValueError("保存路径不能为空。")
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(self._records, fh, ensure_ascii=False, indent=2)
        return len(self._records)

    def load(self, path):
        """Load records from a JSON file and append them. Returns count loaded."""
        if not path or not os.path.isfile(path):
            raise ValueError("历史记录文件不存在。")
        try:
            with open(path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except json.JSONDecodeError as exc:
            raise ValueError("历史记录文件格式错误。") from exc
        if not isinstance(data, list):
            raise ValueError("历史记录文件格式错误。")
        for item in data:
            if not isinstance(item, dict) or any(k not in item for k in REQUIRED_KEYS):
                raise ValueError("历史记录内容不完整。")
        loaded = [{k: str(item[k]) for k in REQUIRED_KEYS} for item in data]
        self._records.extend(loaded)
        return len(loaded)
