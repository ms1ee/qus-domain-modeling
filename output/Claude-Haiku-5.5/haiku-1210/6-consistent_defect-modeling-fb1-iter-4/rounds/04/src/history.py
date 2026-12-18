"""会话与操作历史管理模块：记录操作、保存/加载历史与结果文件。"""

import json
import os
from dataclasses import dataclass
from datetime import datetime

from exporter import sanitize_filename, save_dataframe


@dataclass
class OperationRecord:
    """单条操作记录。"""
    timestamp: datetime
    operation_type: str
    result_path: str = ""

    def to_dict(self):
        return {
            "timestamp": self.timestamp.isoformat(timespec="seconds"),
            "operation_type": self.operation_type,
            "result_path": self.result_path,
        }

    @classmethod
    def from_dict(cls, data):
        try:
            stamp = datetime.fromisoformat(str(data.get("timestamp", "")))
        except ValueError:
            stamp = datetime.now()
        return cls(
            timestamp=stamp,
            operation_type=str(data.get("operation_type", "")),
            result_path=str(data.get("result_path", "")),
        )


class Session:
    """命令行会话：保存启动时间、操作历史与输出目录。"""

    def __init__(self, output_dir="output"):
        self.started_at = datetime.now()
        self.output_dir = output_dir
        self.history = []
        self.loaded_history = []

    def record(self, operation_type, result_path=""):
        """记录一次操作。"""
        self.history.append(OperationRecord(datetime.now(), operation_type, result_path))

    def save_result(self, df, operation_type, fmt="xlsx"):
        """保存结果为 xlsx 或 csv 文件，并记录到历史中，返回文件路径。"""
        if fmt not in ("xlsx", "csv"):
            raise ValueError("结果格式必须为 xlsx 或 csv")
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        file_name = f"{sanitize_filename(operation_type)}_{stamp}.{fmt}"
        path = os.path.join(self.output_dir, file_name)
        save_dataframe(df, path)
        self.record(operation_type, os.path.abspath(path))
        return path

    def save_history(self, path):
        """将操作历史保存为 JSON 文件。"""
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        data = [record.to_dict() for record in self.history]
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
        return path

    def load_history(self, path):
        """从 JSON 文件加载历史记录（作为已加载历史保存并返回）。"""
        if not os.path.isfile(path):
            raise ValueError(f"文件不存在：{path}")
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except json.JSONDecodeError as exc:
            raise ValueError("历史记录文件不是有效的 JSON 格式") from exc
        if not isinstance(data, list):
            raise ValueError("历史记录文件格式不正确")
        self.loaded_history = [OperationRecord.from_dict(item) for item in data if isinstance(item, dict)]
        return self.loaded_history
