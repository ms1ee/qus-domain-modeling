"""操作历史记录的管理、保存与加载。"""

import datetime
import json
import os
from dataclasses import dataclass
from typing import Any, List

import pandas as pd

HISTORY_INDEX_FILE = "history_index.json"


@dataclass
class HistoryRecord:
    index: int
    timestamp: str
    operation: str
    summary: str
    result: Any = None


class HistoryManager:
    """保存每次操作的记录与结果，支持查看、保存到目录和加载。"""

    def __init__(self) -> None:
        self._records: List[HistoryRecord] = []

    def __len__(self) -> int:
        return len(self._records)

    def add(self, operation: str, summary: str = "", result: Any = None) -> HistoryRecord:
        record = HistoryRecord(
            index=len(self._records) + 1,
            timestamp=datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            operation=str(operation),
            summary=str(summary),
            result=result,
        )
        self._records.append(record)
        return record

    def records(self) -> List[HistoryRecord]:
        return list(self._records)

    def get(self, index: int) -> HistoryRecord:
        if not 1 <= index <= len(self._records):
            raise ValueError(f"历史记录编号无效：{index}")
        return self._records[index - 1]

    def clear(self) -> None:
        self._records.clear()

    def save(self, directory: str) -> str:
        """将历史记录与结果保存到目录。返回索引文件路径。"""
        os.makedirs(directory, exist_ok=True)
        entries = []
        for rec in self._records:
            entry = {
                "index": rec.index,
                "timestamp": rec.timestamp,
                "operation": rec.operation,
                "summary": rec.summary,
                "result_type": "none",
            }
            result = rec.result
            if isinstance(result, pd.DataFrame):
                fname = f"result_{rec.index:04d}.csv"
                result.to_csv(os.path.join(directory, fname), index=False, encoding="utf-8-sig")
                entry["result_type"] = "dataframe"
                entry["result_file"] = fname
            elif isinstance(result, dict):
                fname = f"result_{rec.index:04d}.json"
                with open(os.path.join(directory, fname), "w", encoding="utf-8") as fh:
                    json.dump(result, fh, ensure_ascii=False, indent=2, default=str)
                entry["result_type"] = "dict"
                entry["result_file"] = fname
            elif result is not None:
                entry["result_type"] = "text"
                entry["result_text"] = str(result)
            entries.append(entry)

        index_path = os.path.join(directory, HISTORY_INDEX_FILE)
        with open(index_path, "w", encoding="utf-8") as fh:
            json.dump({"records": entries}, fh, ensure_ascii=False, indent=2)
        return index_path

    def load(self, directory: str) -> int:
        """从目录加载历史记录（追加到当前记录之后）。返回加载的记录数。"""
        index_path = os.path.join(directory, HISTORY_INDEX_FILE)
        if not os.path.isfile(index_path):
            raise FileNotFoundError(f"未找到历史索引文件：{index_path}")
        with open(index_path, "r", encoding="utf-8") as fh:
            data = json.load(fh)

        loaded = 0
        for entry in data.get("records", []):
            rtype = entry.get("result_type", "none")
            result: Any = None
            if rtype == "dataframe":
                result = pd.read_csv(os.path.join(directory, entry["result_file"]), encoding="utf-8-sig")
            elif rtype == "dict":
                with open(os.path.join(directory, entry["result_file"]), "r", encoding="utf-8") as fh:
                    result = json.load(fh)
            elif rtype == "text":
                result = entry.get("result_text")
            self.add(entry.get("operation", ""), entry.get("summary", ""), result)
            self._records[-1].timestamp = entry.get("timestamp", self._records[-1].timestamp)
            loaded += 1
        return loaded
