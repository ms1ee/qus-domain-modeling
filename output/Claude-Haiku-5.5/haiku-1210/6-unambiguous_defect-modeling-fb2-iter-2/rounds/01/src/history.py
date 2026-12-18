"""Operation history recording, saving and loading."""
import json
import os
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

import pandas as pd


@dataclass
class OperationRecord:
    timestamp: datetime
    operation_type: str
    result_path: Optional[str] = None
    saved: bool = False
    rows: int = 0
    columns: int = 0
    data: Optional[pd.DataFrame] = field(default=None, repr=False)


class OperationHistory:
    """In-session history of operations and their results."""

    def __init__(self, max_entries=50):
        self.session_id = uuid.uuid4().hex[:8]
        self.started_at = datetime.now()
        self.max_entries = max_entries
        self.records = []

    def add(self, operation_type, result_df=None):
        data = result_df.copy() if result_df is not None else None
        record = OperationRecord(
            timestamp=datetime.now(),
            operation_type=operation_type,
            rows=len(data) if data is not None else 0,
            columns=data.shape[1] if data is not None else 0,
            data=data,
        )
        self.records.append(record)
        while len(self.records) > self.max_entries:
            self.records.pop(0)
        return record

    def get(self, index):
        if not 1 <= index <= len(self.records):
            raise ValueError("历史记录编号无效。")
        return self.records[index - 1]

    def show(self):
        if not self.records:
            print("暂无操作历史。")
            return
        print(f"会话编号：{self.session_id}  开始时间：{self.started_at:%Y-%m-%d %H:%M:%S}")
        print(f"{'序号':<6}{'时间':<22}{'操作':<18}{'行数':<8}{'列数':<8}{'已保存':<8}结果路径")
        for i, rec in enumerate(self.records, 1):
            print(f"{i:<6}{rec.timestamp:%Y-%m-%d %H:%M:%S}  {rec.operation_type:<18}"
                  f"{rec.rows:<8}{rec.columns:<8}{'是' if rec.saved else '否':<8}"
                  f"{rec.result_path or '-'}")

    def save_result(self, index, path):
        """Save the result of a history record as CSV."""
        record = self.get(index)
        if record.data is None:
            raise ValueError("该记录没有可保存的结果数据。")
        if not path.lower().endswith(".csv"):
            path += ".csv"
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        record.data.to_csv(path, index=False, encoding="utf-8-sig")
        record.result_path = path
        record.saved = True
        return path

    def export_log(self, path):
        """Save the history log (metadata of all records) as JSON."""
        if not path.lower().endswith(".json"):
            path += ".json"
        payload = {
            "session_id": self.session_id,
            "started_at": self.started_at.isoformat(),
            "records": [
                {
                    "timestamp": rec.timestamp.isoformat(),
                    "operation_type": rec.operation_type,
                    "result_path": rec.result_path,
                    "saved": rec.saved,
                    "rows": rec.rows,
                    "columns": rec.columns,
                }
                for rec in self.records
            ],
        }
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
        return path

    @staticmethod
    def load_log(path):
        """Load a history log JSON and return its record dictionaries."""
        if not os.path.isfile(path):
            raise FileNotFoundError(f"历史日志文件不存在：{path}")
        with open(path, "r", encoding="utf-8") as f:
            payload = json.load(f)
        records = payload.get("records")
        if not isinstance(records, list):
            raise ValueError("历史日志格式不正确。")
        return records

    @staticmethod
    def show_log_records(records):
        if not records:
            print("历史日志为空。")
            return
        print(f"{'序号':<6}{'时间':<28}{'操作':<18}{'行数':<8}{'列数':<8}结果路径")
        for i, rec in enumerate(records, 1):
            print(f"{i:<6}{str(rec.get('timestamp', '')):<28}"
                  f"{str(rec.get('operation_type', '')):<18}{str(rec.get('rows', '')):<8}"
                  f"{str(rec.get('columns', '')):<8}{rec.get('result_path') or '-'}")
