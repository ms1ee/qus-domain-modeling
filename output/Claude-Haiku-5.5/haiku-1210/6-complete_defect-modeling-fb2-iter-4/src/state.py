"""应用状态、数据集管理与操作历史（含结果保存/加载）。"""
import datetime
import json
import math
import os

import numpy as np
import pandas as pd


def to_jsonable(obj):
    """将对象转换为可 JSON 序列化的结构。"""
    if isinstance(obj, dict):
        return {str(k): to_jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [to_jsonable(v) for v in obj]
    if isinstance(obj, pd.DataFrame):
        return to_jsonable(obj.to_dict(orient="records"))
    if isinstance(obj, np.generic):
        obj = obj.item()
    if obj is None or isinstance(obj, (str, bool, int)):
        return obj
    if isinstance(obj, float):
        return None if math.isnan(obj) else obj
    return str(obj)


def load_result_file(path):
    """读取历史结果文件：CSV -> DataFrame，JSON -> dict/list，其他 -> 文本。"""
    ext = os.path.splitext(path)[1].lower()
    if ext == ".csv":
        return pd.read_csv(path, encoding="utf-8-sig")
    if ext == ".json":
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


class AppState:
    """保存导入的数据集、当前工作数据和操作历史。"""

    def __init__(self):
        self.file_path = None
        self.datasets = {}          # 数据集名 -> 当前工作数据（DataFrame）
        self.dataset_info = {}      # 数据集名 -> 导入信息
        self.current_name = None
        self.history = []           # HistoryEntry 字典列表
        self.history_results = {}   # 历史序号 -> 内存中的结果对象

    def has_data(self):
        return self.current_name is not None and self.current_name in self.datasets

    @property
    def working_df(self):
        return self.datasets[self.current_name] if self.has_data() else None

    def set_working_df(self, df):
        if not self.has_data():
            raise ValueError("当前没有可用的数据集")
        self.datasets[self.current_name] = df.copy()

    def add_dataset(self, name, df, file_path=None):
        final = name
        counter = 2
        while final in self.datasets:
            final = f"{name}_{counter}"
            counter += 1
        self.datasets[final] = df.copy()
        self.dataset_info[final] = {
            "importedAt": datetime.datetime.now().isoformat(timespec="seconds"),
            "rowCount": int(len(df)),
            "columnCount": int(len(df.columns)),
        }
        self.current_name = final
        if file_path:
            self.file_path = file_path
        return final

    def switch_dataset(self, name):
        if name not in self.datasets:
            raise ValueError(f"数据集不存在：{name}")
        self.current_name = name

    def add_history(self, operation_type, summary, result=None):
        """新增历史记录，返回记录序号（从0开始）。"""
        entry = {
            "operationType": operation_type,
            "timestamp": datetime.datetime.now().isoformat(timespec="seconds"),
            "datasetName": self.current_name,
            "summary": summary,
            "resultSaved": False,
            "savedPath": None,
        }
        self.history.append(entry)
        index = len(self.history) - 1
        if result is not None:
            self.history_results[index] = result
        return index

    def get_result(self, index):
        if index in self.history_results:
            return self.history_results[index]
        entry = self.history[index]
        path = entry.get("savedPath")
        if path and os.path.isfile(path):
            return load_result_file(path)
        return None

    def save_result(self, index, output_dir):
        """将某条历史记录的结果保存到文件，返回文件路径。"""
        result = self.get_result(index)
        if result is None:
            raise ValueError("该记录没有可保存的结果")
        os.makedirs(output_dir, exist_ok=True)
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        if isinstance(result, pd.DataFrame):
            path = os.path.join(output_dir, f"history_{index + 1}_{stamp}.csv")
            result.to_csv(path, index=False, encoding="utf-8-sig")
        elif isinstance(result, (dict, list)):
            path = os.path.join(output_dir, f"history_{index + 1}_{stamp}.json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump(to_jsonable(result), f, ensure_ascii=False, indent=2)
        else:
            path = os.path.join(output_dir, f"history_{index + 1}_{stamp}.txt")
            with open(path, "w", encoding="utf-8") as f:
                f.write(str(result))
        entry = self.history[index]
        entry["resultSaved"] = True
        entry["savedPath"] = path
        return path

    def save_history(self, path):
        """将操作历史保存为 JSON 文件。"""
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        data = {"version": 1, "entries": to_jsonable(self.history)}
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        return path

    def load_history(self, path):
        """从 JSON 文件加载操作历史，返回记录条数。"""
        if not path or not os.path.isfile(path):
            raise ValueError("历史记录文件不存在")
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except json.JSONDecodeError as exc:
            raise ValueError("历史记录文件不是有效的 JSON 格式") from exc
        entries = data.get("entries") if isinstance(data, dict) else None
        if not isinstance(entries, list):
            raise ValueError("历史记录文件格式无效")
        self.history = entries
        self.history_results = {}
        return len(entries)
