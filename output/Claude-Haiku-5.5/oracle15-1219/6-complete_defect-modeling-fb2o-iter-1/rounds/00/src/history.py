"""Operation history recording, saving and loading."""
import datetime as _dt
import json
import os
from dataclasses import asdict

from models import HistoryRecord

REQUIRED_KEYS = ("timestamp", "operationType", "parameters")
TIME_FORMAT = "%Y-%m-%d %H:%M:%S"


class HistoryManager:
    """Keeps the operation history of the current session."""

    def __init__(self):
        self.started_at = _dt.datetime.now().strftime(TIME_FORMAT)
        self._records = []

    @property
    def records(self):
        return list(self._records)

    def add(self, operation_type, parameters, result_content="", saved_path=""):
        record = HistoryRecord(
            timestamp=_dt.datetime.now().strftime(TIME_FORMAT),
            operationType=operation_type,
            parameters=parameters,
            resultContent=result_content,
            savedPath=saved_path,
        )
        self._records.append(record)
        return record

    def latest(self):
        return self._records[-1] if self._records else None

    def save_to_file(self, path):
        """Save all session records to a JSON file; returns absolute path."""
        if not path or not str(path).strip():
            raise ValueError("保存路径不能为空。")
        path = str(path).strip().strip('"').strip("'")
        folder = os.path.dirname(os.path.abspath(path))
        os.makedirs(folder, exist_ok=True)
        payload = [asdict(r) for r in self._records]
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
        return os.path.abspath(path)

    @staticmethod
    def load_from_file(path):
        """Load history records from a JSON file and return them as a list."""
        if not path or not os.path.isfile(path):
            raise ValueError("历史记录文件不存在。")
        with open(path, "r", encoding="utf-8") as handle:
            try:
                data = json.load(handle)
            except json.JSONDecodeError as exc:
                raise ValueError("历史记录文件不是有效的 JSON 文件。") from exc
        if not isinstance(data, list):
            raise ValueError("历史记录文件格式不正确。")
        records = []
        for item in data:
            if not isinstance(item, dict) or any(k not in item for k in REQUIRED_KEYS):
                raise ValueError("历史记录文件内容格式不正确。")
            records.append(HistoryRecord(
                timestamp=str(item["timestamp"]),
                operationType=str(item["operationType"]),
                parameters=str(item["parameters"]),
                resultContent=str(item.get("resultContent", "")),
                savedPath=str(item.get("savedPath", "")),
            ))
        return records

    @staticmethod
    def save_text(content, path):
        """Write result text to a file; returns absolute path."""
        if not path or not str(path).strip():
            raise ValueError("保存路径不能为空。")
        path = str(path).strip().strip('"').strip("'")
        folder = os.path.dirname(os.path.abspath(path))
        os.makedirs(folder, exist_ok=True)
        with open(path, "w", encoding="utf-8-sig") as handle:
            handle.write(content)
        return os.path.abspath(path)
