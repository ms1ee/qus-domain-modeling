"""操作历史模块：记录操作、展示历史、保存与加载历史记录（JSON）。"""

import datetime as dt
import json
import os
from dataclasses import asdict, dataclass

TIME_FORMAT = "%Y-%m-%d %H:%M:%S"


@dataclass
class HistoryRecord:
    """单条操作历史记录。"""
    operation_type: str
    timestamp: str
    result_path: str = ""


class OperationHistory:
    """操作历史管理器。"""

    def __init__(self, session_id=""):
        self.session_id = session_id
        self.saved_at = None
        self.records = []

    def add_record(self, operation_type, result_path=""):
        record = HistoryRecord(
            operation_type=str(operation_type),
            timestamp=dt.datetime.now().strftime(TIME_FORMAT),
            result_path=str(result_path or ""),
        )
        self.records.append(record)
        return record

    def format_table(self):
        """返回历史记录的文本表格。"""
        if not self.records:
            return "暂无操作历史记录。"
        lines = ["序号 | 时间 | 操作类型 | 结果文件"]
        for index, record in enumerate(self.records, 1):
            lines.append(
                f"{index} | {record.timestamp} | {record.operation_type} | "
                f"{record.result_path or '-'}"
            )
        return "\n".join(lines)

    def save(self, file_path):
        """将历史记录保存为 JSON 文件，返回保存路径。"""
        path = os.path.abspath(str(file_path).strip().strip('"').strip("'"))
        parent = os.path.dirname(path)
        if parent:
            os.makedirs(parent, exist_ok=True)
        if not path.lower().endswith(".json"):
            path += ".json"
        self.saved_at = dt.datetime.now().strftime(TIME_FORMAT)
        payload = {
            "sessionId": self.session_id,
            "savedAt": self.saved_at,
            "records": [asdict(record) for record in self.records],
        }
        try:
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, ensure_ascii=False, indent=2)
        except OSError as exc:
            raise ValueError(f"保存历史记录失败：{exc}") from exc
        return path

    def load(self, file_path):
        """从 JSON 文件加载历史记录并追加到当前历史中，返回加载的记录数。"""
        path = os.path.abspath(str(file_path).strip().strip('"').strip("'"))
        if not os.path.isfile(path):
            raise ValueError(f"历史记录文件不存在：{path}")
        try:
            with open(path, "r", encoding="utf-8") as handle:
                payload = json.load(handle)
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError("历史记录文件格式错误，无法解析。") from exc
        if not isinstance(payload, dict) or not isinstance(payload.get("records"), list):
            raise ValueError("历史记录文件结构不正确。")
        loaded = []
        for item in payload["records"]:
            if not isinstance(item, dict) or "operationType" not in item or "timestamp" not in item:
                raise ValueError("历史记录条目缺少必要字段。")
            loaded.append(HistoryRecord(
                operation_type=str(item["operationType"]),
                timestamp=str(item["timestamp"]),
                result_path=str(item.get("resultPath", "") or ""),
            ))
        self.records.extend(loaded)
        return len(loaded)
