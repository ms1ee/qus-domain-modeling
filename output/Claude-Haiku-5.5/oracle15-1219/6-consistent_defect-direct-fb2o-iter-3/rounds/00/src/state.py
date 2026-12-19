"""全局状态管理：当前数据集、导出格式规则、操作历史（记录、展示、保存与加载）。"""

import datetime
import json
import os

import numpy as np
import pandas as pd


def to_jsonable(obj):
    """将任意结果对象转换为可 JSON 序列化的结构。"""
    if isinstance(obj, dict):
        return {str(k): to_jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [to_jsonable(v) for v in obj]
    if isinstance(obj, np.bool_):
        return bool(obj)
    if isinstance(obj, np.integer):
        return int(obj)
    if isinstance(obj, np.floating):
        value = float(obj)
        return None if value != value else value
    if isinstance(obj, float):
        return None if obj != obj else obj
    if obj is None or isinstance(obj, (str, int, bool)):
        return obj
    if isinstance(obj, pd.DataFrame):
        return to_jsonable(obj.to_dict(orient="records"))
    return str(obj)


class History:
    """操作历史记录。每条记录包含编号、时间、操作名称、说明与结果（DataFrame / 字典 / None）。"""

    def __init__(self):
        self._entries = []
        self._next_id = 1

    def __len__(self):
        return len(self._entries)

    def add(self, operation, description, result=None):
        entry = {
            "id": self._next_id,
            "time": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "operation": operation,
            "description": description,
            "result": result,
        }
        self._entries.append(entry)
        self._next_id += 1
        return entry["id"]

    def entries(self):
        return list(self._entries)

    def get(self, entry_id):
        for entry in self._entries:
            if entry["id"] == entry_id:
                return entry
        return None

    def save(self, folder):
        """将历史记录保存到目录：history.json 为索引，结果分别保存为 CSV 或 JSON。"""
        if not self._entries:
            raise ValueError("当前没有可保存的历史记录。")
        os.makedirs(folder, exist_ok=True)
        index = []
        for entry in self._entries:
            rec = {k: entry[k] for k in ("id", "time", "operation", "description")}
            result = entry["result"]
            if result is None:
                rec["kind"] = "none"
            elif isinstance(result, pd.DataFrame):
                fname = f"result_{entry['id']}.csv"
                result.to_csv(os.path.join(folder, fname), index=False, encoding="utf-8-sig")
                rec["kind"] = "dataframe"
                rec["file"] = fname
            else:
                fname = f"result_{entry['id']}.json"
                with open(os.path.join(folder, fname), "w", encoding="utf-8") as fh:
                    json.dump(to_jsonable(result), fh, ensure_ascii=False, indent=2)
                rec["kind"] = "json"
                rec["file"] = fname
            index.append(rec)
        with open(os.path.join(folder, "history.json"), "w", encoding="utf-8") as fh:
            json.dump({"version": 1, "entries": index}, fh, ensure_ascii=False, indent=2)
        return len(index)

    def load(self, folder):
        """从目录加载历史记录，替换当前历史。返回加载的记录数。"""
        index_path = os.path.join(folder, "history.json")
        if not os.path.isfile(index_path):
            raise FileNotFoundError(f"未找到历史记录索引文件：{index_path}")
        with open(index_path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        entries = []
        for rec in data.get("entries", []):
            kind = rec.get("kind")
            result = None
            file_name = rec.get("file")
            file_path = os.path.join(folder, file_name) if file_name else None
            if file_path and os.path.isfile(file_path):
                if kind == "dataframe":
                    result = pd.read_csv(file_path, encoding="utf-8-sig")
                elif kind == "json":
                    with open(file_path, "r", encoding="utf-8") as fh:
                        result = json.load(fh)
            entries.append({
                "id": int(rec.get("id", 0)),
                "time": rec.get("time", ""),
                "operation": rec.get("operation", ""),
                "description": rec.get("description", ""),
                "result": result,
            })
        self._entries = entries
        self._next_id = max([e["id"] for e in entries], default=0) + 1
        return len(entries)


class AppState:
    """应用全局状态。"""

    def __init__(self):
        self.source_path = None
        self.sheet_names = []
        self.workbook = {}
        self.current_name = None
        self.current_df = None
        self.history = History()
        self.format_rules = {
            "decimals": None,
            "date_columns": [],
            "date_with_time": False,
            "string_mode": None,
            "string_columns": [],
        }

    def has_data(self):
        return self.current_df is not None

    def set_current(self, name, df):
        self.current_name = name
        self.current_df = df

    def update_current(self, df, operation, description):
        """更新当前数据集并记录历史。"""
        self.current_df = df
        self.history.add(operation, description, df)

    def record(self, operation, description, result):
        """仅记录分析/转换结果，不改变当前数据集。"""
        self.history.add(operation, description, result)
</replace>
