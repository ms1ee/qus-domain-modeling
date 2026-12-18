"""Session state, operation history and result persistence."""

import json
import os
import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Dict, List, Optional

import pandas as pd

from src.data_importer import DataFile, load_worksheets
from src.data_processor import FormattingRule


@dataclass
class OperationRecord:
    timestamp: datetime
    operation_type: str
    result_data: str

    def to_dict(self) -> dict:
        return {
            "timestamp": self.timestamp.isoformat(timespec="seconds"),
            "operation_type": self.operation_type,
            "result_data": self.result_data,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "OperationRecord":
        return cls(
            timestamp=datetime.fromisoformat(str(data["timestamp"])),
            operation_type=str(data["operation_type"]),
            result_data=str(data.get("result_data", "")),
        )


def summarize_dataframe(df: pd.DataFrame, max_rows: int = 20) -> str:
    """Text summary of a DataFrame used as operation result data."""
    header = f"共 {len(df)} 行 × {df.shape[1]} 列"
    if df.empty:
        return header
    return header + "\n" + df.head(max_rows).to_string(index=False)


class Session:
    """Holds the state of one interactive session."""

    def __init__(self) -> None:
        self.session_id: str = uuid.uuid4().hex[:8]
        self.start_time: datetime = datetime.now()
        self.history: List[OperationRecord] = []
        self.data_file: Optional[DataFile] = None
        self.sheet_names: List[str] = []
        self.original_sheets: Dict[str, pd.DataFrame] = {}
        self.working_sheets: Dict[str, pd.DataFrame] = {}
        self.selected_sheets: List[str] = []
        self.current_sheet: Optional[str] = None
        self.preview_rows: int = 5
        self.format_rule: FormattingRule = FormattingRule()

    # ----- worksheet state -----
    def load_sheets(self, path: str, names: List[str]) -> None:
        data = load_worksheets(path, names)
        for name, df in data.items():
            self.original_sheets[name] = df
            self.working_sheets[name] = df.copy()
        self.selected_sheets = list(names)
        self.current_sheet = names[0]

    def set_current_sheet(self, name: str) -> None:
        if name not in self.selected_sheets:
            raise ValueError(f"工作表未导入：{name}")
        self.current_sheet = name

    def get_df(self) -> pd.DataFrame:
        if self.current_sheet is None or self.current_sheet not in self.working_sheets:
            raise RuntimeError("尚未导入数据，请先在『数据导入』中选择Excel文件和工作表")
        return self.working_sheets[self.current_sheet]

    def set_df(self, df: pd.DataFrame) -> None:
        if self.current_sheet is None:
            raise RuntimeError("尚未选择当前工作表")
        self.working_sheets[self.current_sheet] = df

    def reset_current_sheet(self) -> None:
        if self.current_sheet is None or self.current_sheet not in self.original_sheets:
            raise RuntimeError("尚未导入数据，无法恢复")
        self.working_sheets[self.current_sheet] = self.original_sheets[self.current_sheet].copy()

    # ----- history -----
    def log(self, operation_type: str, result_data: str) -> OperationRecord:
        record = OperationRecord(
            timestamp=datetime.now(),
            operation_type=operation_type,
            result_data=result_data,
        )
        self.history.append(record)
        return record

    def save_history(self, path: str) -> int:
        payload = {
            "session_id": self.session_id,
            "saved_at": datetime.now().isoformat(timespec="seconds"),
            "records": [record.to_dict() for record in self.history],
        }
        absolute = os.path.abspath(path)
        os.makedirs(os.path.dirname(absolute), exist_ok=True)
        with open(absolute, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
        return len(self.history)

    def load_history(self, path: str) -> int:
        if not os.path.isfile(path):
            raise FileNotFoundError(f"历史记录文件不存在：{path}")
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
        records = data.get("records", []) if isinstance(data, dict) else data
        if not isinstance(records, list):
            raise ValueError("历史记录文件格式不正确")
        loaded = [OperationRecord.from_dict(item) for item in records]
        self.history.extend(loaded)
        return len(loaded)

    def export_record_result(self, index: int, path: str) -> str:
        record = self.history[index]
        absolute = os.path.abspath(path)
        os.makedirs(os.path.dirname(absolute), exist_ok=True)
        with open(absolute, "w", encoding="utf-8") as handle:
            handle.write(f"时间：{record.timestamp:%Y-%m-%d %H:%M:%S}\n")
            handle.write(f"操作类型：{record.operation_type}\n")
            handle.write("结果：\n")
            handle.write(record.result_data + "\n")
        return absolute
