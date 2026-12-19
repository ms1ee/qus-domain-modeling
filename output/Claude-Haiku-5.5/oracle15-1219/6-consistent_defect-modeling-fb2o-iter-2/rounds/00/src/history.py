"""操作历史记录：记录、保存、加载、展示，以及历史结果文件的读取。"""

import json
import os
from dataclasses import dataclass
from datetime import datetime
from typing import List

import pandas as pd


@dataclass
class OperationRecord:
    operation_type: str
    timestamp: datetime
    result_path: str = ""

    def to_dict(self) -> dict:
        return {
            "operation_type": self.operation_type,
            "timestamp": self.timestamp.isoformat(timespec="seconds"),
            "result_path": self.result_path,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "OperationRecord":
        try:
            timestamp = datetime.fromisoformat(str(data["timestamp"]))
        except (KeyError, ValueError) as exc:
            raise ValueError("历史记录格式错误：时间戳无效。") from exc
        return cls(
            operation_type=str(data.get("operation_type", "未知操作")),
            timestamp=timestamp,
            result_path=str(data.get("result_path", "")),
        )


class OperationHistory:
    """操作历史集合，支持追加、查看、保存与加载。"""

    def __init__(self) -> None:
        self._records: List[OperationRecord] = []

    def add(self, operation_type: str, result_path: str = "") -> OperationRecord:
        record = OperationRecord(operation_type, datetime.now(), result_path or "")
        self._records.append(record)
        return record

    def records(self) -> List[OperationRecord]:
        return list(self._records)

    def get_record(self, number: int) -> OperationRecord:
        """按 1 起始的编号获取历史记录。"""
        if not 1 <= number <= len(self._records):
            raise ValueError(f"历史编号无效，请输入 1 到 {len(self._records)} 之间的编号。")
        return self._records[number - 1]

    def clear(self) -> None:
        self._records = []

    def __len__(self) -> int:
        return len(self._records)

    def to_table(self) -> pd.DataFrame:
        rows = [
            {
                "编号": index,
                "时间": record.timestamp.strftime("%Y-%m-%d %H:%M:%S"),
                "操作类型": record.operation_type,
                "结果路径": record.result_path or "-",
            }
            for index, record in enumerate(self._records, start=1)
        ]
        return pd.DataFrame(rows, columns=["编号", "时间", "操作类型", "结果路径"])

    def save(self, path: str) -> str:
        folder = os.path.dirname(os.path.abspath(path))
        os.makedirs(folder, exist_ok=True)
        payload = [record.to_dict() for record in self._records]
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
        return path

    def load(self, path: str, replace: bool = True) -> int:
        if not os.path.isfile(path):
            raise ValueError(f"历史记录文件不存在：{path}")
        try:
            with open(path, "r", encoding="utf-8") as handle:
                payload = json.load(handle)
        except json.JSONDecodeError as exc:
            raise ValueError("历史记录文件不是有效的 JSON 文件。") from exc
        if not isinstance(payload, list):
            raise ValueError("历史记录文件格式错误：应为记录列表。")
        loaded = [OperationRecord.from_dict(item) for item in payload]
        if replace:
            self._records = loaded
        else:
            self._records.extend(loaded)
        return len(loaded)


def load_result_file(path: str) -> pd.DataFrame:
    """读取历史保存的结果文件（CSV 或 Excel）。"""
    if not os.path.isfile(path):
        raise ValueError(f"结果文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext == ".csv":
        for encoding in ("utf-8-sig", "gbk"):
            try:
                return pd.read_csv(path, sep=None, engine="python", encoding=encoding)
            except UnicodeDecodeError:
                continue
        raise ValueError("无法识别 CSV 文件的编码。")
    if ext in (".xlsx", ".xls"):
        return pd.read_excel(path)
    raise ValueError("不支持的结果文件格式。")
