"""操作历史管理模块：记录分析结果，支持查看、保存为 JSON 文件与加载。"""
import io
import json
import os
from datetime import datetime

import pandas as pd

HISTORY_VERSION = 1
MAX_DISPLAY_ROWS = 50


def _jsonable(obj):
    """将对象递归转换为可 JSON 序列化的形式。"""
    if isinstance(obj, dict):
        return {str(k): _jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_jsonable(v) for v in obj]
    if hasattr(obj, "item") and not isinstance(obj, (str, bytes)):
        try:
            obj = obj.item()
        except (ValueError, TypeError):
            pass
    if isinstance(obj, float) and (obj != obj or obj in (float("inf"), float("-inf"))):
        return None
    if obj is None or isinstance(obj, (str, int, float, bool)):
        return obj
    return str(obj)


class HistoryManager:
    """历史记录管理器：每条记录包含编号、时间、操作类型、描述与结果。"""

    def __init__(self):
        self._records = []
        self._next_id = 1

    def add(self, operation, description, result=None):
        """添加一条历史记录，返回记录编号。result 可为 DataFrame、字符串或字典/列表。"""
        if isinstance(result, pd.DataFrame):
            kind, stored = "table", result.copy()
        elif isinstance(result, str):
            kind, stored = "text", result
        elif result is None:
            kind, stored = "text", ""
        else:
            kind, stored = "json", result
        record = {
            "id": self._next_id,
            "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "operation": operation,
            "description": description,
            "kind": kind,
            "result": stored,
        }
        self._records.append(record)
        self._next_id += 1
        return record["id"]

    def records(self):
        return list(self._records)

    def max_id(self):
        return self._next_id - 1

    def get(self, record_id):
        for rec in self._records:
            if rec["id"] == record_id:
                return rec
        raise KeyError(f"未找到编号为 {record_id} 的历史记录。")

    @staticmethod
    def summary(record):
        return f"[{record['id']}] {record['time']}  {record['operation']}  {record['description']}"

    @staticmethod
    def render(record):
        """返回记录结果的可读文本。"""
        kind = record["kind"]
        result = record["result"]
        if kind == "table":
            total = len(result)
            body = result.head(MAX_DISPLAY_ROWS).to_string(index=False) if total else "（空表）"
            if total > MAX_DISPLAY_ROWS:
                body += f"\n... 共 {total} 行，仅显示前 {MAX_DISPLAY_ROWS} 行"
            return body
        if kind == "json":
            return json.dumps(_jsonable(result), ensure_ascii=False, indent=2)
        return str(result)

    def save(self, path):
        """将全部历史记录保存为 JSON 文件，返回保存的记录数。"""
        items = []
        for rec in self._records:
            item = {k: rec[k] for k in ("id", "time", "operation", "description", "kind")}
            if rec["kind"] == "table":
                item["result"] = rec["result"].to_json(
                    orient="split", force_ascii=False, date_format="iso", default_handler=str
                )
            elif rec["kind"] == "json":
                item["result"] = _jsonable(rec["result"])
            else:
                item["result"] = rec["result"]
            items.append(item)
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"version": HISTORY_VERSION, "records": items}, f, ensure_ascii=False, indent=2)
        return len(items)

    def load(self, path, replace=True):
        """从 JSON 文件加载历史记录；replace=True 时清空原有记录，否则追加。返回加载的记录数。"""
        with open(path, encoding="utf-8") as f:
            payload = json.load(f)
        if not isinstance(payload, dict) or not isinstance(payload.get("records"), list):
            raise ValueError("历史记录文件格式不正确。")
        loaded = []
        for item in payload["records"]:
            kind = item.get("kind", "text")
            if kind == "table":
                result = pd.read_json(io.StringIO(item["result"]), orient="split")
            else:
                result = item.get("result", "")
            loaded.append({
                "id": None,
                "time": item.get("time", ""),
                "operation": item.get("operation", ""),
                "description": item.get("description", ""),
                "kind": kind,
                "result": result,
            })
        if replace:
            self._records = []
            self._next_id = 1
        for rec in loaded:
            rec["id"] = self._next_id
            self._next_id += 1
            self._records.append(rec)
        return len(loaded)
