"""操作历史记录：记录、查看、结果快照保存与 JSON 加载。"""
import json
import os
from dataclasses import asdict, dataclass
from datetime import datetime


@dataclass
class OperationRecord:
    operation_name: str
    timestamp: str
    parameters: str
    workbook_path: str = ""
    saved_file_path: str = ""
    content: str = ""


class OperationHistory:
    def __init__(self, session_id=None, records=None):
        self.session_id = session_id or datetime.now().strftime("%Y%m%d%H%M%S")
        self.records = list(records) if records else []

    def __len__(self):
        return len(self.records)

    def add(self, operation_name, parameters="", workbook_path="", content=""):
        record = OperationRecord(
            operation_name=operation_name,
            timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            parameters=parameters,
            workbook_path=workbook_path,
            saved_file_path="",
            content=content,
        )
        self.records.append(record)
        return record

    def get(self, number):
        """按 1 开始的编号获取记录。"""
        if not 1 <= number <= len(self.records):
            raise IndexError("记录编号超出范围。")
        return self.records[number - 1]

    def format_lines(self):
        lines = []
        for number, record in enumerate(self.records, 1):
            snapshot = f" | 快照: {record.saved_file_path}" if record.saved_file_path else ""
            lines.append(
                f"{number}. [{record.timestamp}] {record.operation_name} | 参数: {record.parameters}{snapshot}"
            )
        return lines

    def save_snapshot(self, number, directory):
        """将指定记录的结果内容保存为 CSV 文件，返回文件路径。"""
        record = self.get(number)
        if not record.content:
            raise ValueError("该记录没有可保存的结果内容。")
        os.makedirs(directory, exist_ok=True)
        path = os.path.join(directory, f"snapshot_{self.session_id}_{number}.csv")
        with open(path, "w", encoding="utf-8-sig", newline="") as handle:
            handle.write(record.content)
        record.saved_file_path = path
        return path

    def save_to_json(self, path):
        directory = os.path.dirname(path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        payload = {
            "session_id": self.session_id,
            "records": [asdict(record) for record in self.records],
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
        return path

    @classmethod
    def load_from_json(cls, path):
        with open(path, "r", encoding="utf-8") as handle:
            payload = json.load(handle)
        try:
            records = [OperationRecord(**item) for item in payload.get("records", [])]
        except TypeError as exc:
            raise ValueError("历史记录文件格式不正确。") from exc
        return cls(payload.get("session_id"), records)
