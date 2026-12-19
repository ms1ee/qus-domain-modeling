"""操作历史与分析结果的记录、保存、加载与展示模块。"""
import json
import os
import re
from dataclasses import asdict, dataclass, field
from datetime import datetime

import pandas as pd


@dataclass
class OperationRecord:
    operation_type: str
    timestamp: str
    status: str
    parameters: dict = field(default_factory=dict)


class OperationHistory:
    """操作历史记录，支持保存为 JSON 文件和从 JSON 文件加载。"""

    def __init__(self):
        self.records = []
        self.saved_path = None
        self.saved_at = None

    def add(self, operation_type, status, parameters=None):
        record = OperationRecord(
            operation_type=str(operation_type),
            timestamp=datetime.now().isoformat(timespec="seconds"),
            status=str(status),
            parameters=dict(parameters or {}),
        )
        self.records.append(record)
        return record

    def save(self, path):
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        saved_at = datetime.now().isoformat(timespec="seconds")
        payload = {
            "savedAt": saved_at,
            "records": [asdict(r) for r in self.records],
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2, default=str)
        self.saved_path = path
        self.saved_at = saved_at
        return path

    def load(self, path):
        """从 JSON 文件加载历史记录（追加到当前记录之后），返回加载的记录条数。"""
        if not os.path.isfile(path):
            raise ValueError("历史记录文件不存在。")
        try:
            with open(path, "r", encoding="utf-8") as handle:
                payload = json.load(handle)
        except json.JSONDecodeError:
            raise ValueError("历史记录文件格式错误，无法解析。")
        records = payload.get("records") if isinstance(payload, dict) else None
        if not isinstance(records, list):
            raise ValueError("历史记录文件缺少 records 列表。")
        loaded = []
        for item in records:
            if not isinstance(item, dict):
                raise ValueError("历史记录条目格式错误。")
            loaded.append(OperationRecord(
                operation_type=str(item.get("operation_type", "")),
                timestamp=str(item.get("timestamp", "")),
                status=str(item.get("status", "")),
                parameters=dict(item.get("parameters") or {}),
            ))
        self.records.extend(loaded)
        self.saved_path = path
        return len(loaded)

    def format_lines(self):
        lines = []
        for index, record in enumerate(self.records, 1):
            lines.append(f"{index:>3}. [{record.timestamp}] {record.operation_type}  状态：{record.status}")
            for key, value in record.parameters.items():
                lines.append(f"       {key}: {value}")
        return lines


class ResultStore:
    """分析结果的保存、列表与读取（CSV 表格 / TXT 文本）。"""

    def __init__(self, directory):
        self.directory = directory

    def _make_path(self, name, extension):
        os.makedirs(self.directory, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        safe = re.sub(r'[\\/:*?"<>|\s]+', "_", str(name)).strip("_") or "结果"
        return os.path.join(self.directory, f"{safe}_{stamp}{extension}")

    def save_dataframe(self, name, df):
        path = self._make_path(name, ".csv")
        df.to_csv(path, index=False, encoding="utf-8-sig")
        return path

    def save_text(self, name, text):
        path = self._make_path(name, ".txt")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
        return path

    def list_results(self):
        if not os.path.isdir(self.directory):
            return []
        files = [
            os.path.join(self.directory, f)
            for f in os.listdir(self.directory)
            if f.lower().endswith((".csv", ".txt"))
        ]
        return sorted(files)

    def read_result(self, path):
        if not os.path.isfile(path):
            raise ValueError("结果文件不存在。")
        if path.lower().endswith(".csv"):
            table = pd.read_csv(path, encoding="utf-8-sig")
            return table.to_string(index=False)
        with open(path, "r", encoding="utf-8") as handle:
            return handle.read()
