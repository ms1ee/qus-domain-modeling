"""Operation history management with JSON persistence and saved result files."""

import json
import os
import re
from dataclasses import asdict, dataclass
from datetime import datetime

import file_io

HISTORY_FILENAME = "history.json"


@dataclass
class HistoryRecord:
    operation_type: str
    timestamp: str
    result_path: str = ""


class OperationHistory:
    """Keeps operation records, saves and loads them, and manages result files."""

    def __init__(self, output_dir):
        self.output_dir = output_dir
        self.records = []
        self.created_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    @property
    def history_file(self):
        return os.path.join(self.output_dir, HISTORY_FILENAME)

    def add_record(self, operation_type, result_path=""):
        record = HistoryRecord(
            operation_type=operation_type,
            timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            result_path=result_path,
        )
        self.records.append(record)
        return record

    def save_result(self, df, operation_type):
        """Save a result DataFrame to an Excel file and record it in the history."""
        os.makedirs(self.output_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        safe_name = re.sub(r"[^0-9A-Za-z\u4e00-\u9fff]+", "_", operation_type).strip("_") or "result"
        path = os.path.abspath(os.path.join(self.output_dir, f"{safe_name}_{stamp}.xlsx"))
        file_io.export_excel({"结果": df}, path)
        return self.add_record(operation_type, path)

    def save_to_file(self):
        os.makedirs(self.output_dir, exist_ok=True)
        with open(self.history_file, "w", encoding="utf-8") as handle:
            json.dump([asdict(r) for r in self.records], handle, ensure_ascii=False, indent=2)
        return self.history_file

    def load_from_file(self):
        if not os.path.isfile(self.history_file):
            raise FileNotFoundError("历史记录文件不存在。")
        with open(self.history_file, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        self.records = [HistoryRecord(**item) for item in data]
        return len(self.records)

    def format_records(self):
        lines = []
        for index, record in enumerate(self.records, 1):
            saved = record.result_path if record.result_path else "(未保存结果文件)"
            lines.append(f"{index}. [{record.timestamp}] {record.operation_type}  {saved}")
        return lines

    def load_result(self, index):
        if not 0 <= index < len(self.records):
            raise ValueError("历史记录编号无效。")
        record = self.records[index]
        if not record.result_path:
            raise ValueError("该记录没有保存结果文件。")
        return file_io.read_result(record.result_path)
