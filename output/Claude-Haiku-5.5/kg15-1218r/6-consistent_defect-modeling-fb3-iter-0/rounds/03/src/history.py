"""操作历史记录：记录、查看、保存与加载。"""

import json
import os
from dataclasses import asdict, dataclass
from datetime import datetime

from .utils import InputError, ensure_dir


@dataclass
class HistoryEntry:
    operationType: str
    timestamp: str
    resultPath: str = ""


class OperationHistory:
    def __init__(self, session_id=None):
        self.sessionId = session_id or datetime.now().strftime("%Y%m%d%H%M%S")
        self.entries = []

    def record(self, operation_type, result_path=None):
        self.entries.append(HistoryEntry(
            operationType=operation_type,
            timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            resultPath=str(result_path) if result_path else "",
        ))

    def format_lines(self):
        lines = []
        for i, entry in enumerate(self.entries, 1):
            line = f"{i:>3}. [{entry.timestamp}] {entry.operationType}"
            if entry.resultPath:
                line += f" -> {entry.resultPath}"
            lines.append(line)
        return lines

    def save(self, path):
        directory = os.path.dirname(os.path.abspath(path))
        ensure_dir(directory)
        payload = {
            "sessionId": self.sessionId,
            "entries": [asdict(entry) for entry in self.entries],
        }
        try:
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, ensure_ascii=False, indent=2)
        except OSError as exc:
            raise InputError(f"历史记录保存失败：{exc}") from exc
        return path

    @classmethod
    def load(cls, path):
        if not os.path.isfile(path):
            raise InputError(f"历史记录文件不存在：{path}")
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, json.JSONDecodeError) as exc:
            raise InputError(f"历史记录文件无法解析：{exc}") from exc
        history = cls(data.get("sessionId"))
        for item in data.get("entries", []):
            history.entries.append(HistoryEntry(
                operationType=str(item.get("operationType", "")),
                timestamp=str(item.get("timestamp", "")),
                resultPath=str(item.get("resultPath", "")),
            ))
        return history
