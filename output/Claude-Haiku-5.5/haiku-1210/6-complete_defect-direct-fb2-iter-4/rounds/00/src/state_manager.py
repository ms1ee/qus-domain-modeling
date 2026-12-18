"""操作历史记录管理：记录、查看、保存与加载历史结果。"""
import datetime
import json
import math
import os
import time
from dataclasses import dataclass
from typing import Any

import pandas as pd

from .utils import print_dict, print_error, print_info, print_table

HISTORY_FILE = "history.json"


@dataclass
class HistoryRecord:
    record_id: int
    timestamp: str
    operation: str
    summary: str
    result: Any = None


def _sanitize(obj):
    """将结果转换为可 JSON 序列化的普通 Python 对象。"""
    if isinstance(obj, dict):
        return {str(k): _sanitize(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, set)):
        return [_sanitize(v) for v in obj]
    if obj is None or isinstance(obj, (str, bool)):
        return obj
    if isinstance(obj, (pd.Timestamp, datetime.date)):
        return str(obj)
    if isinstance(obj, float):
        return None if math.isnan(obj) else obj
    if isinstance(obj, int):
        return obj
    if hasattr(obj, "item"):
        try:
            return _sanitize(obj.item())
        except (ValueError, TypeError):
            pass
    return str(obj)


class HistoryManager:
    """管理操作历史记录，结果可为 DataFrame、dict 或 None。"""

    def __init__(self):
        self._records = []
        self._next_id = 1

    @property
    def records(self):
        return list(self._records)

    def add(self, operation, summary, result=None):
        if isinstance(result, pd.Series):
            result = result.to_frame()
        if isinstance(result, pd.DataFrame):
            result = result.copy()
        elif isinstance(result, dict):
            result = dict(result)
        elif result is not None:
            raise TypeError("历史结果仅支持 DataFrame、dict 或 None。")
        record = HistoryRecord(
            record_id=self._next_id,
            timestamp=time.strftime("%Y-%m-%d %H:%M:%S"),
            operation=operation,
            summary=summary,
            result=result,
        )
        self._records.append(record)
        self._next_id += 1
        return record

    def get(self, record_id):
        for rec in self._records:
            if rec.record_id == record_id:
                return rec
        raise KeyError(f"不存在编号为 {record_id} 的历史记录。")

    def clear(self):
        self._records = []

    def display_list(self):
        if not self._records:
            print_info("暂无历史记录。")
            return
        rows = []
        for rec in self._records:
            if isinstance(rec.result, pd.DataFrame):
                kind = f"表格({len(rec.result)}行)"
            elif isinstance(rec.result, dict):
                kind = "统计结果"
            else:
                kind = "无"
            rows.append({"编号": rec.record_id, "时间": rec.timestamp,
                         "操作": rec.operation, "摘要": rec.summary, "结果类型": kind})
        print_table(pd.DataFrame(rows), max_rows=len(rows))

    def show_result(self, record_id):
        rec = self.get(record_id)
        print_info(f"编号 {rec.record_id} | {rec.timestamp} | {rec.operation}：{rec.summary}")
        if isinstance(rec.result, pd.DataFrame):
            print_table(rec.result, max_rows=100)
        elif isinstance(rec.result, dict):
            print_dict(rec.result)
        else:
            print("（该记录没有保存结果数据）")

    def save(self, directory):
        """保存全部历史：history.json 保存索引与统计结果，表格结果保存为 xlsx 文件。"""
        os.makedirs(directory, exist_ok=True)
        entries = []
        for rec in self._records:
            entry = {
                "record_id": rec.record_id,
                "timestamp": rec.timestamp,
                "operation": rec.operation,
                "summary": rec.summary,
            }
            if isinstance(rec.result, pd.DataFrame):
                file_name = f"result_{rec.record_id}.xlsx"
                rec.result.to_excel(os.path.join(directory, file_name), index=False)
                entry.update(kind="dataframe", file=file_name)
            elif isinstance(rec.result, dict):
                entry.update(kind="dict", payload=_sanitize(rec.result))
            else:
                entry.update(kind="none")
            entries.append(entry)
        payload = {"next_id": self._next_id, "records": entries}
        with open(os.path.join(directory, HISTORY_FILE), "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False, indent=2)
        return len(entries)

    def load(self, directory):
        """从目录加载历史记录（替换当前记录），返回加载条数。"""
        index_path = os.path.join(directory, HISTORY_FILE)
        if not os.path.isfile(index_path):
            raise FileNotFoundError(f"目录中未找到历史文件：{index_path}")
        try:
            with open(index_path, "r", encoding="utf-8") as fh:
                payload = json.load(fh)
        except json.JSONDecodeError as exc:
            raise ValueError("历史文件格式错误，无法解析。") from exc

        records = []
        for entry in payload.get("records", []):
            kind = entry.get("kind", "none")
            if kind == "dataframe":
                file_path = os.path.join(directory, entry["file"])
                if not os.path.isfile(file_path):
                    raise FileNotFoundError(f"历史结果文件缺失：{file_path}")
                result = pd.read_excel(file_path)
            elif kind == "dict":
                result = entry.get("payload", {})
            else:
                result = None
            records.append(HistoryRecord(
                record_id=int(entry["record_id"]),
                timestamp=entry.get("timestamp", ""),
                operation=entry.get("operation", ""),
                summary=entry.get("summary", ""),
                result=result,
            ))
        self._records = records
        max_id = max((r.record_id for r in records), default=0)
        self._next_id = max(int(payload.get("next_id", 1)), max_id + 1)
        return len(records)
