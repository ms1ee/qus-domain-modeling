"""会话状态管理：当前数据集、格式规则与操作历史的保存、加载与展示。"""

import datetime
import json
import os

import pandas as pd


class SessionState:
    def __init__(self, results_dir="results"):
        self.results_dir = results_dir
        os.makedirs(results_dir, exist_ok=True)
        self.history_file = os.path.join(results_dir, "history.json")
        self.datasets = {}
        self.active_name = None
        self.source_file = None
        self.format_rules = {"enum": {}, "numeric": {}, "date": {}, "string": {}}
        self.history = self._load_history()

    # ---------- 数据集管理 ----------
    @property
    def current_df(self):
        if self.active_name is None:
            return None
        return self.datasets.get(self.active_name)

    @current_df.setter
    def current_df(self, df):
        if self.active_name is None:
            self.active_name = "当前数据"
        self.datasets[self.active_name] = df

    def load_datasets(self, source_file, datasets):
        if not datasets:
            raise ValueError("没有可加载的数据集")
        self.datasets = dict(datasets)
        self.source_file = source_file
        self.active_name = next(iter(self.datasets))
        self.format_rules = {"enum": {}, "numeric": {}, "date": {}, "string": {}}

    def set_active(self, name):
        if name not in self.datasets:
            raise KeyError(f"数据集不存在：{name}")
        self.active_name = name

    # ---------- 历史记录 ----------
    def record(self, operation, summary, result_df=None):
        """记录一次操作；若提供 result_df 则将结果保存为 CSV 文件。"""
        index = len(self.history) + 1
        entry = {
            "编号": index,
            "时间": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "操作": operation,
            "摘要": summary,
            "结果文件": None,
        }
        if result_df is not None:
            entry["结果文件"] = self._save_result(index, result_df)
        self.history.append(entry)
        self._save_history()
        return entry

    def get_entry(self, index):
        for entry in self.history:
            if entry["编号"] == index:
                return entry
        raise KeyError(f"未找到编号为 {index} 的历史记录")

    def load_result(self, index):
        """加载历史记录保存的结果数据。"""
        entry = self.get_entry(index)
        path = entry.get("结果文件")
        if not path:
            raise ValueError("该历史记录没有保存结果数据")
        if not os.path.isfile(path):
            raise FileNotFoundError(f"结果文件不存在：{path}")
        return pd.read_csv(path, encoding="utf-8-sig")

    def format_history(self):
        lines = []
        for entry in self.history:
            saved = "（已保存结果）" if entry.get("结果文件") else ""
            lines.append(f"[{entry['编号']}] {entry['时间']}  {entry['操作']}  {entry['摘要']}{saved}")
        return lines

    def _save_result(self, index, df):
        stamp = datetime.datetime.now().strftime("%Y%m%d%H%M%S%f")
        path = os.path.join(self.results_dir, f"result_{index}_{stamp}.csv")
        df.to_csv(path, index=False, encoding="utf-8-sig")
        return path

    def _load_history(self):
        if not os.path.isfile(self.history_file):
            return []
        try:
            with open(self.history_file, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            return data if isinstance(data, list) else []
        except (OSError, ValueError):
            return []

    def _save_history(self):
        with open(self.history_file, "w", encoding="utf-8") as fh:
            json.dump(self.history, fh, ensure_ascii=False, indent=2)
