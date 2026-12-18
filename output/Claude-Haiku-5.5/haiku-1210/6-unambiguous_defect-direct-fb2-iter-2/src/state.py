"""Operation history management: record, list, save and load results."""

import datetime
import json
import math
import os

import numpy as np
import pandas as pd


def to_jsonable(obj):
    """Recursively convert objects to JSON-serialisable Python types."""
    if isinstance(obj, dict):
        return {str(k): to_jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [to_jsonable(v) for v in obj]
    if isinstance(obj, np.generic):
        obj = obj.item()
    if obj is None or isinstance(obj, bool):
        return obj
    if isinstance(obj, float):
        return None if math.isnan(obj) else obj
    if isinstance(obj, (int, str)):
        return obj
    return str(obj)


def _result_type(result):
    if isinstance(result, pd.DataFrame):
        return "表格"
    if isinstance(result, dict):
        return "统计结果"
    return "文本"


class HistoryManager:
    """Keeps an in-memory list of operation results that can be saved and loaded."""

    def __init__(self):
        self._entries = []

    def __len__(self):
        return len(self._entries)

    def add(self, operation, description, result):
        index = len(self._entries) + 1
        self._entries.append({
            "序号": index,
            "时间": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "操作": operation,
            "描述": description,
            "结果": result,
        })
        return index

    def entries(self):
        return list(self._entries)

    def get(self, index):
        if index < 1 or index > len(self._entries):
            raise ValueError("历史记录序号无效。")
        return self._entries[index - 1]

    def summary_frame(self):
        rows = [{
            "序号": e["序号"],
            "时间": e["时间"],
            "操作": e["操作"],
            "描述": e["描述"],
            "结果类型": _result_type(e["结果"]),
        } for e in self._entries]
        return pd.DataFrame(rows, columns=["序号", "时间", "操作", "描述", "结果类型"])

    def save(self, index, path):
        """Save a history result to a file chosen by extension (.csv/.xlsx/.txt/.json)."""
        entry = self.get(index)
        result = entry["结果"]
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        ext = os.path.splitext(path)[1].lower()
        if isinstance(result, pd.DataFrame):
            if ext == ".xlsx":
                result.to_excel(path, index=False)
            else:
                if ext != ".csv":
                    path += ".csv"
                result.to_csv(path, index=False, encoding="utf-8-sig")
        elif isinstance(result, dict):
            if ext != ".json":
                path += ".json"
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(to_jsonable(result), handle, ensure_ascii=False, indent=2)
        else:
            if ext != ".txt":
                path += ".txt"
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(str(result))
        return path

    def load(self, path):
        """Load a previously saved result file into the history list."""
        if not os.path.isfile(path):
            raise FileNotFoundError("文件不存在，请检查路径。")
        ext = os.path.splitext(path)[1].lower()
        if ext == ".csv":
            result = pd.read_csv(path, encoding="utf-8-sig")
        elif ext == ".xlsx":
            result = pd.read_excel(path)
        elif ext == ".json":
            with open(path, "r", encoding="utf-8") as handle:
                result = json.load(handle)
        elif ext == ".txt":
            with open(path, "r", encoding="utf-8") as handle:
                result = handle.read()
        else:
            raise ValueError("不支持的文件格式，请使用 .csv/.xlsx/.json/.txt。")
        return self.add("加载", f"加载文件：{os.path.basename(path)}", result)
