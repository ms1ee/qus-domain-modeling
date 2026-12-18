"""Operation history records and saving/loading of analysis results."""
import json
import os
from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Any, List, Optional

import numpy as np
import pandas as pd


@dataclass
class OperationRecord:
    operation_type: str
    timestamp: str
    status: str
    result_path: Optional[str] = None


def _ensure_dir(path: str) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)


def _to_jsonable(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {str(key): _to_jsonable(value) for key, value in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_to_jsonable(value) for value in obj]
    if isinstance(obj, np.generic):
        return obj.item()
    if isinstance(obj, (pd.Timestamp, datetime)):
        return obj.isoformat()
    if isinstance(obj, pd.DataFrame):
        return obj.to_dict(orient="records")
    if obj is None or isinstance(obj, (str, int, float, bool)):
        return obj
    return str(obj)


class HistoryManager:
    """Keeps the operation history of the current session and persists results."""

    def __init__(self) -> None:
        self.started_at = datetime.now()
        self._records: List[OperationRecord] = []

    def add(self, operation_type: str, status: str = "成功", result_path: Optional[str] = None) -> OperationRecord:
        record = OperationRecord(
            operation_type=operation_type,
            timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            status=status,
            result_path=result_path,
        )
        self._records.append(record)
        return record

    def records(self) -> List[OperationRecord]:
        return list(self._records)

    @staticmethod
    def format_table(records: List[OperationRecord]) -> str:
        if not records:
            return "暂无操作记录。"
        lines = [f"{'序号':<6}{'时间':<22}{'状态':<8}{'操作类型':<28}结果路径"]
        for index, record in enumerate(records, 1):
            lines.append(f"{index:<6}{record.timestamp:<22}{record.status:<8}"
                         f"{record.operation_type:<28}{record.result_path or '-'}")
        return "\n".join(lines)

    def save_result(self, obj: Any, path: str) -> str:
        """Save a DataFrame (.xlsx/.csv) or a dict result (.json). Returns the written path."""
        if isinstance(obj, pd.DataFrame):
            ext = os.path.splitext(path)[1].lower()
            if ext not in (".xlsx", ".csv"):
                path = os.path.splitext(path)[0] + ".xlsx"
                ext = ".xlsx"
            _ensure_dir(path)
            if ext == ".csv":
                obj.to_csv(path, index=False, encoding="utf-8-sig")
            else:
                obj.to_excel(path, index=False)
            return path
        if isinstance(obj, dict):
            if os.path.splitext(path)[1].lower() != ".json":
                path = os.path.splitext(path)[0] + ".json"
            _ensure_dir(path)
            payload = {
                "resultType": "dict",
                "savedAt": datetime.now().isoformat(),
                "content": _to_jsonable(obj),
            }
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, ensure_ascii=False, indent=2)
            return path
        raise TypeError("只能保存 DataFrame 或字典类型的结果")

    @staticmethod
    def load_result(path: str) -> Any:
        """Load a result previously saved by save_result."""
        if not os.path.isfile(path):
            raise FileNotFoundError(f"结果文件不存在: {path}")
        ext = os.path.splitext(path)[1].lower()
        if ext == ".xlsx" or ext == ".xls":
            return pd.read_excel(path)
        if ext == ".csv":
            return pd.read_csv(path, encoding="utf-8-sig")
        if ext == ".json":
            with open(path, "r", encoding="utf-8") as handle:
                payload = json.load(handle)
            if isinstance(payload, dict) and "content" in payload:
                return payload["content"]
            return payload
        raise ValueError("不支持的结果文件格式")

    def save_history(self, path: str) -> str:
        if os.path.splitext(path)[1].lower() != ".json":
            path = os.path.splitext(path)[0] + ".json"
        _ensure_dir(path)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump([asdict(r) for r in self._records], handle, ensure_ascii=False, indent=2)
        return path

    @staticmethod
    def load_history(path: str) -> List[OperationRecord]:
        if not os.path.isfile(path):
            raise FileNotFoundError(f"历史记录文件不存在: {path}")
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        if not isinstance(data, list):
            raise ValueError("历史记录文件格式不正确")
        records = []
        for item in data:
            records.append(OperationRecord(
                operation_type=str(item.get("operation_type", "")),
                timestamp=str(item.get("timestamp", "")),
                status=str(item.get("status", "")),
                result_path=item.get("result_path"),
            ))
        return records
