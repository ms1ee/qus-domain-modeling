"""操作历史记录管理：记录、查看、保存与加载。"""

import json
from datetime import datetime

import pandas as pd


def format_result(result):
    """将结果转换为可打印的文本。"""
    if result is None:
        return ""
    if isinstance(result, pd.DataFrame):
        return result.to_string(max_rows=50)
    if isinstance(result, dict):
        return json.dumps(result, ensure_ascii=False, indent=2, default=str)
    return str(result)


def _serialize(result):
    if result is None:
        return None
    if isinstance(result, pd.DataFrame):
        frame = result.copy()
        frame.columns = [str(column) for column in frame.columns]
        return {"type": "dataframe", "data": frame.to_dict(orient="records")}
    if isinstance(result, dict):
        return {"type": "dict", "data": result}
    return {"type": "text", "data": str(result)}


def _deserialize(payload):
    if payload is None:
        return None
    kind = payload.get("type")
    data = payload.get("data")
    if kind == "dataframe":
        return pd.DataFrame(data)
    if kind == "dict":
        return data
    return data


class HistoryManager:
    """保存每次操作的时间、操作名称、摘要与结果。"""

    def __init__(self):
        self._records = []

    def __len__(self):
        return len(self._records)

    def add(self, operation, summary, result=None):
        self._records.append({
            "时间": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "操作": operation,
            "摘要": summary,
            "结果": result,
        })

    def list_records(self):
        return list(self._records)

    def _check_index(self, index):
        if not 0 <= index < len(self._records):
            raise IndexError("历史记录编号无效。")

    def get_result(self, index):
        self._check_index(index)
        return self._records[index]["结果"]

    def describe(self, index):
        self._check_index(index)
        record = self._records[index]
        header = f"[{index + 1}] {record['时间']}  {record['操作']}：{record['摘要']}"
        body = format_result(record["结果"])
        return f"{header}\n{body}" if body else header

    def save(self, path):
        payload = []
        for record in self._records:
            payload.append({
                "时间": record["时间"],
                "操作": record["操作"],
                "摘要": record["摘要"],
                "结果": _serialize(record["结果"]),
            })
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2, default=str)
        return len(payload)

    def load(self, path):
        with open(path, "r", encoding="utf-8") as handle:
            payload = json.load(handle)
        if not isinstance(payload, list):
            raise ValueError("历史记录文件格式错误。")
        count = 0
        for item in payload:
            if not isinstance(item, dict) or "操作" not in item:
                raise ValueError("历史记录文件格式错误。")
            self._records.append({
                "时间": item.get("时间", ""),
                "操作": item.get("操作", ""),
                "摘要": item.get("摘要", ""),
                "结果": _deserialize(item.get("结果")),
            })
            count += 1
        return count
