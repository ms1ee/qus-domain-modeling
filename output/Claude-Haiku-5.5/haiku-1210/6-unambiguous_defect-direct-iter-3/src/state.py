"""应用状态管理与操作历史记录（含结果保存、加载与展示支持）。"""
import datetime as _dt
import json
import os

import pandas as pd


class StateError(Exception):
    """状态相关错误。"""


class AppState:
    """保存已导入数据、当前工作数据、导出规则以及操作历史。"""

    def __init__(self, output_dir=None):
        self.output_dir = output_dir or os.path.join(os.getcwd(), "output")
        self.source_path = None
        self.sheet_names = []
        self.datasets = {}
        self.current_sheet = None
        self.current_df = None
        self.format_rules = []
        self.history = []

    # ----- 数据状态 -----
    def require_data(self):
        if self.current_df is None:
            raise StateError("请先在【数据导入】中导入数据")
        return self.current_df

    def set_source(self, path, datasets):
        if not datasets:
            raise StateError("没有可用的数据集")
        self.source_path = path
        self.datasets = dict(datasets)
        self.sheet_names = list(self.datasets.keys())
        self.current_sheet = self.sheet_names[0]
        self.current_df = self.datasets[self.current_sheet].copy()

    def switch_sheet(self, name):
        if name not in self.datasets:
            raise StateError(f"工作表不存在：{name}")
        self.current_sheet = name
        self.current_df = self.datasets[name].copy()

    def update_current(self, df, operation, detail, save_result=True):
        """更新当前数据并记录历史。"""
        self.current_df = df
        return self.record(operation, detail, df if save_result else None)

    # ----- 历史记录 -----
    def record(self, operation, detail, result_df=None):
        entry_id = max([e.get("id", 0) for e in self.history], default=0) + 1
        entry = {
            "id": entry_id,
            "time": _dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "operation": operation,
            "detail": detail,
            "result_file": None,
        }
        if result_df is not None:
            entry["result_file"] = self._write_result(result_df, entry_id, operation)
        self.history.append(entry)
        return entry

    def _write_result(self, df, entry_id, operation):
        results_dir = os.path.join(self.output_dir, "results")
        os.makedirs(results_dir, exist_ok=True)
        safe_op = "".join(ch if (ch.isalnum() or ch in "_-") else "_" for ch in operation)
        path = os.path.join(results_dir, f"{entry_id:03d}_{safe_op}.csv")
        df.to_csv(path, index=False, encoding="utf-8-sig")
        return os.path.abspath(path)

    def get_entry(self, entry_id):
        for entry in self.history:
            if entry.get("id") == entry_id:
                return entry
        raise StateError(f"不存在编号为 {entry_id} 的历史记录")

    def load_result(self, entry_id):
        """加载某条历史记录保存的结果数据。"""
        entry = self.get_entry(entry_id)
        path = entry.get("result_file")
        if not path or not os.path.isfile(path):
            raise StateError(f"记录 {entry_id} 没有可用的结果文件")
        return pd.read_csv(path, encoding="utf-8-sig")

    def save_history(self, path=None):
        """将历史记录保存为 JSON 文件。"""
        path = path or os.path.join(self.output_dir, "history.json")
        parent = os.path.dirname(os.path.abspath(path))
        os.makedirs(parent, exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(self.history, fh, ensure_ascii=False, indent=2)
        return path

    def load_history(self, path):
        """从 JSON 文件加载历史记录（替换当前记录）。"""
        if not os.path.isfile(path):
            raise StateError(f"历史记录文件不存在：{path}")
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        if not isinstance(data, list):
            raise StateError("历史记录文件格式错误")
        for item in data:
            if not isinstance(item, dict) or "id" not in item or "operation" not in item:
                raise StateError("历史记录文件内容格式错误")
        self.history = data
        return len(data)
