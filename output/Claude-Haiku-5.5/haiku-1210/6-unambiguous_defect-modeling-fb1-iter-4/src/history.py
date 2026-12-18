"""操作历史记录：记录、查看、保存与加载。"""
import datetime
import json
import os
from dataclasses import asdict, dataclass

import pandas as pd


@dataclass
class HistoryRecord:
    """单条操作历史记录。"""
    operationType: str
    timestamp: str
    resultData: str


def summarize_dataframe(df, max_rows=5):
    """生成数据结果的文本摘要，用于历史记录。"""
    header = f"数据形状：{df.shape[0]} 行 × {df.shape[1]} 列"
    body = df.head(max_rows).to_string()
    return f"{header}\n{body}"[:2000]


class OperationHistory:
    """操作历史管理器，超过 max_entries 时丢弃最早记录。"""

    def __init__(self, max_entries=100):
        if max_entries < 1:
            raise ValueError("历史记录上限必须为正整数")
        self.max_entries = max_entries
        self._records = []

    def __len__(self):
        return len(self._records)

    def records(self):
        return list(self._records)

    def add(self, operation_type, result_data=""):
        record = HistoryRecord(
            operationType=str(operation_type),
            timestamp=datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            resultData=str(result_data),
        )
        self._records.append(record)
        overflow = len(self._records) - self.max_entries
        if overflow > 0:
            del self._records[:overflow]
        return record

    def get(self, index):
        """按 1 起始的编号获取记录。"""
        if not 1 <= index <= len(self._records):
            raise ValueError("历史记录编号无效")
        return self._records[index - 1]

    def clear(self):
        self._records = []

    def format_lines(self):
        lines = []
        for i, rec in enumerate(self._records, 1):
            first = rec.resultData.splitlines()[0] if rec.resultData else ""
            lines.append(f"{i}. [{rec.timestamp}] {rec.operationType}  {first}")
        return lines

    def save(self, path):
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        data = {
            "maxEntries": self.max_entries,
            "records": [asdict(r) for r in self._records],
        }
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
        return path

    def load(self, path):
        """从 JSON 文件加载历史记录（替换当前记录），返回加载条数。"""
        try:
            with open(path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"无法读取历史文件：{exc}")
        raw_records = data.get("records") if isinstance(data, dict) else None
        if not isinstance(raw_records, list):
            raise ValueError("历史文件格式不正确")
        required = {"operationType", "timestamp", "resultData"}
        loaded = []
        for item in raw_records:
            if not isinstance(item, dict) or not required <= set(item):
                raise ValueError("历史记录缺少必要字段")
            loaded.append(HistoryRecord(str(item["operationType"]),
                                        str(item["timestamp"]),
                                        str(item["resultData"])))
        self._records = loaded[-self.max_entries:]
        return len(self._records)


def export_record(record, path):
    """将单条历史记录的结果保存为文本文件。"""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    content = (f"操作类型：{record.operationType}\n"
               f"时间：{record.timestamp}\n"
               f"结果：\n{record.resultData}\n")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(content)
    return path
