"""Session state, operation history records and result persistence."""

import json
import os
import re
import uuid
from dataclasses import dataclass
from datetime import datetime

import pandas as pd


@dataclass
class HistoryRecord:
    operation: str
    timestamp: datetime
    result_path: str = ""


class Session:
    def __init__(self, base_dir=None):
        self.session_id = uuid.uuid4().hex[:8]
        self.start_time = datetime.now()
        self.base_dir = os.path.abspath(base_dir or os.path.join(os.getcwd(), "outputs"))
        self.results_dir = os.path.join(self.base_dir, "results")
        self.records = []

    def log(self, operation, result_path=""):
        record = HistoryRecord(operation=operation, timestamp=datetime.now(), result_path=result_path)
        self.records.append(record)
        return record

    def save_result(self, df, operation):
        """Save a DataFrame as an Excel result file and log it in the history."""
        os.makedirs(self.results_dir, exist_ok=True)
        safe = re.sub(r'[\\/:*?"<>|\s]+', "_", str(operation)).strip("_") or "result"
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        path = os.path.join(self.results_dir, f"{safe}_{stamp}.xlsx")
        df.to_excel(path, index=False)
        self.log(operation, path)
        return path

    def load_result(self, path):
        if not os.path.isfile(path):
            raise FileNotFoundError(f"结果文件不存在：{path}")
        return pd.read_excel(path)

    def list_result_files(self):
        """Result files sorted from newest to oldest."""
        if not os.path.isdir(self.results_dir):
            return []
        files = [
            os.path.join(self.results_dir, name)
            for name in os.listdir(self.results_dir)
            if name.lower().endswith(".xlsx")
        ]
        return sorted(files, key=os.path.getmtime, reverse=True)

    def save_history(self, path=None):
        """Write the operation history to a JSON file and return its path."""
        if path is None:
            os.makedirs(self.base_dir, exist_ok=True)
            path = os.path.join(self.base_dir, f"history_{self.session_id}.json")
        else:
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        payload = {
            "sessionId": self.session_id,
            "startTime": self.start_time.isoformat(timespec="seconds"),
            "records": [
                {
                    "operation": r.operation,
                    "timestamp": r.timestamp.isoformat(timespec="seconds"),
                    "resultPath": r.result_path,
                }
                for r in self.records
            ],
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
        return path

    def load_history(self, path):
        """Load history records from a JSON file and append them. Returns the number loaded."""
        try:
            with open(path, encoding="utf-8") as handle:
                payload = json.load(handle)
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"历史记录文件无法读取：{exc}") from exc
        items = payload.get("records") if isinstance(payload, dict) else None
        if not isinstance(items, list):
            raise ValueError("历史记录文件格式不正确。")
        count = 0
        for item in items:
            try:
                timestamp = datetime.fromisoformat(item["timestamp"])
            except (KeyError, TypeError, ValueError):
                continue
            self.records.append(HistoryRecord(
                operation=str(item.get("operation", "")),
                timestamp=timestamp,
                result_path=str(item.get("resultPath", "")),
            ))
            count += 1
        return count

    def records_table(self):
        rows = [
            {
                "序号": i,
                "操作": r.operation,
                "时间": r.timestamp.strftime("%Y-%m-%d %H:%M:%S"),
                "结果路径": r.result_path or "-",
            }
            for i, r in enumerate(self.records, 1)
        ]
        return pd.DataFrame(rows, columns=["序号", "操作", "时间", "结果路径"])
