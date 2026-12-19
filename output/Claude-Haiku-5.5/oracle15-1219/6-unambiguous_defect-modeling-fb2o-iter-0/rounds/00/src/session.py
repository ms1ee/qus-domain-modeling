"""Session state, operation history and result persistence."""

import json
import os
import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import List, Optional

import pandas as pd

from src.config import DEFAULT_PREVIEW_ROWS, OUTPUT_DIR
from src.data_processor import FormattingRule
from src.exporter import sanitize_file_name


@dataclass
class DataFile:
    file_path: str
    file_format: str
    worksheet_count: int


@dataclass
class Operation:
    operation_type: str
    parameters: str
    timestamp: datetime
    result_path: str = ""

    def to_dict(self) -> dict:
        return {
            "operation_type": self.operation_type,
            "parameters": self.parameters,
            "timestamp": self.timestamp.isoformat(timespec="seconds"),
            "result_path": self.result_path,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Operation":
        return cls(
            operation_type=str(data.get("operation_type", "")),
            parameters=str(data.get("parameters", "")),
            timestamp=datetime.fromisoformat(data["timestamp"]),
            result_path=str(data.get("result_path", "")),
        )


class OperationHistory:
    def __init__(self):
        self.operations: List[Operation] = []
        self.saved_file_path: str = ""

    def add(self, operation: Operation) -> None:
        self.operations.append(operation)

    def save(self, path: str) -> str:
        abs_path = os.path.abspath(path)
        os.makedirs(os.path.dirname(abs_path), exist_ok=True)
        with open(abs_path, "w", encoding="utf-8") as fh:
            json.dump([op.to_dict() for op in self.operations], fh, ensure_ascii=False, indent=2)
        self.saved_file_path = abs_path
        return abs_path

    def load(self, path: str) -> int:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        if not isinstance(data, list):
            raise ValueError("历史记录文件格式不正确。")
        self.operations = [Operation.from_dict(item) for item in data]
        self.saved_file_path = os.path.abspath(path)
        return len(self.operations)


class Session:
    def __init__(self, preview_row_count: int = DEFAULT_PREVIEW_ROWS, output_dir: str = OUTPUT_DIR):
        self.session_id = uuid.uuid4().hex[:12]
        self.start_time = datetime.now()
        self.preview_row_count = preview_row_count
        self.output_dir = output_dir
        self.data_files: List[DataFile] = []
        self.worksheets: dict = {}
        self.current_key: Optional[str] = None
        self.formatting_rule = FormattingRule()
        self.history = OperationHistory()
        self._result_seq = 0

    def add_result(self, base_key: str, operation_type: str, df: pd.DataFrame) -> str:
        """Store a transformation result as a new working worksheet and make it current."""
        self._result_seq += 1
        key = f"{base_key}|{operation_type}#{self._result_seq}"
        self.worksheets[key] = df
        self.current_key = key
        return key

    def record(self, operation_type: str, parameters: dict, result_path: str = "") -> Operation:
        op = Operation(
            operation_type=operation_type,
            parameters=json.dumps(parameters, ensure_ascii=False, default=str),
            timestamp=datetime.now(),
            result_path=result_path,
        )
        self.history.add(op)
        return op

    def output_path(self, filename: str) -> str:
        os.makedirs(self.output_dir, exist_ok=True)
        return os.path.abspath(os.path.join(self.output_dir, filename))

    def save_dataframe(self, df: pd.DataFrame, name: str, fmt: str) -> str:
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        base = sanitize_file_name(name)
        if fmt == "xlsx":
            path = self.output_path(f"{base}_{stamp}.xlsx")
            df.to_excel(path, index=False)
        elif fmt == "csv":
            path = self.output_path(f"{base}_{stamp}.csv")
            df.to_csv(path, index=False, encoding="utf-8-sig")
        else:
            raise ValueError("不支持的保存格式。")
        return path
