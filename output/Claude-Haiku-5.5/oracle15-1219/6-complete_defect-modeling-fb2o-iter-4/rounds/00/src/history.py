"""Operation history recording, result saving/loading and index persistence."""

import json
import os
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime

import pandas as pd


@dataclass
class HistoryRecord:
    timestamp: str
    operation_type: str
    result_path: str = ""
    rows: int = 0
    columns: int = 0


class OperationHistory:
    """Keeps operation records and (in memory) the resulting DataFrames."""

    def __init__(self, results_dir="results"):
        self.session_id = uuid.uuid4().hex[:8]
        self.results_dir = results_dir
        self.records = []
        self._snapshots = {}

    def record_operation(self, operation_type, df=None, result_path=""):
        """Add a history record. Returns the record index (0-based)."""
        if df is not None:
            rows, columns = int(df.shape[0]), int(df.shape[1])
        else:
            rows, columns = 0, 0
        record = HistoryRecord(
            timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            operation_type=operation_type,
            result_path=result_path or "",
            rows=rows,
            columns=columns,
        )
        self.records.append(record)
        index = len(self.records) - 1
        if df is not None:
            self._snapshots[index] = df.copy()
        return index

    def _check_index(self, index):
        if not isinstance(index, int) or not 0 <= index < len(self.records):
            raise ValueError("历史记录编号无效。")

    def get_result(self, index):
        """Return the result DataFrame of a record (memory first, then file)."""
        self._check_index(index)
        if index in self._snapshots:
            return self._snapshots[index].copy()
        path = self.records[index].result_path
        if path and os.path.isfile(path):
            return pd.read_excel(path)
        return None

    def save_record_result(self, index, path):
        """Save the result of a record to an .xlsx file."""
        self._check_index(index)
        df = self.get_result(index)
        if df is None:
            raise ValueError("该历史记录没有可保存的结果数据。")
        if not path.lower().endswith(".xlsx"):
            path += ".xlsx"
        directory = os.path.dirname(path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        df.to_excel(path, index=False, engine="openpyxl")
        self.records[index].result_path = path
        return path

    def format_lines(self):
        """Human-readable lines describing all records."""
        lines = []
        for i, record in enumerate(self.records, start=1):
            size = f"{record.rows}×{record.columns}" if record.rows or record.columns else "-"
            saved = record.result_path or "未保存到文件"
            lines.append(f"{i}. [{record.timestamp}] {record.operation_type} "
                         f"结果规模：{size}  文件：{saved}")
        return lines

    def save_index(self, path):
        """Persist the history records (not the data) to a JSON file."""
        if not path.lower().endswith(".json"):
            path += ".json"
        directory = os.path.dirname(path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        payload = {
            "session_id": self.session_id,
            "saved_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "records": [asdict(record) for record in self.records],
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
        return path

    def load_index(self, path):
        """Load history records from a JSON file, replacing current records."""
        try:
            with open(path, "r", encoding="utf-8") as handle:
                payload = json.load(handle)
            records = [HistoryRecord(**item) for item in payload["records"]]
        except (OSError, json.JSONDecodeError, KeyError, TypeError) as exc:
            raise ValueError("历史索引文件格式不正确或无法读取。") from exc
        self.records = records
        self._snapshots = {}
        return len(records)
