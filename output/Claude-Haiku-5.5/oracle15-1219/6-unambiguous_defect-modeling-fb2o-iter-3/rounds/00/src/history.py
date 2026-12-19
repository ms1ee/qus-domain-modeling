"""操作历史记录模块：记录操作、保存结果快照、加载与展示历史。"""
import json
import os
from dataclasses import dataclass
from datetime import datetime

import pandas as pd

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_HISTORY_DIR = os.path.join(BASE_DIR, "history_data")
INDEX_FILE_NAME = "history_index.json"


@dataclass
class HistoryEntry:
    operation_type: str
    timestamp: datetime
    parameters: str
    result_snapshot_path: str


class OperationHistory:
    """操作历史管理器：索引保存在 JSON 中，结果快照保存为 CSV。"""

    def __init__(self, directory=DEFAULT_HISTORY_DIR):
        self.directory = directory
        self.created_at = datetime.now()
        os.makedirs(directory, exist_ok=True)
        self.index_path = os.path.join(directory, INDEX_FILE_NAME)
        self.entries = self._load_index()

    def _load_index(self):
        if not os.path.isfile(self.index_path):
            return []
        try:
            with open(self.index_path, "r", encoding="utf-8") as handle:
                raw = json.load(handle)
            return [HistoryEntry(
                operation_type=item["operation_type"],
                timestamp=datetime.fromisoformat(item["timestamp"]),
                parameters=item.get("parameters", ""),
                result_snapshot_path=item.get("result_snapshot_path", ""),
            ) for item in raw]
        except (OSError, ValueError, KeyError, TypeError):
            return []

    def _save_index(self):
        payload = [{
            "operation_type": e.operation_type,
            "timestamp": e.timestamp.isoformat(),
            "parameters": e.parameters,
            "result_snapshot_path": e.result_snapshot_path,
        } for e in self.entries]
        with open(self.index_path, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)

    def record(self, operation_type, parameters, result=None):
        """记录一次操作；若提供结果 DataFrame，则保存为快照文件。"""
        now = datetime.now()
        snapshot = ""
        if result is not None:
            snapshot = os.path.join(self.directory, f"snapshot_{now:%Y%m%d_%H%M%S_%f}.csv")
            result.to_csv(snapshot, index=False, encoding="utf-8-sig")
        entry = HistoryEntry(
            operation_type=operation_type,
            timestamp=now,
            parameters=json.dumps(parameters, ensure_ascii=False, default=str),
            result_snapshot_path=snapshot,
        )
        self.entries.append(entry)
        self._save_index()
        return entry

    def load_snapshot(self, position):
        """按位置（从0开始）加载历史结果快照。"""
        entry = self.entries[position]
        if not entry.result_snapshot_path or not os.path.isfile(entry.result_snapshot_path):
            raise FileNotFoundError("该历史记录没有可用的结果快照。")
        return pd.read_csv(entry.result_snapshot_path, encoding="utf-8-sig")
