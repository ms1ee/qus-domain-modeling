"""会话状态管理：数据集、格式化规则与操作历史的保存与加载。"""
import datetime as dt
import os
import pickle

import pandas as pd


class Session:
    def __init__(self):
        self.datasets = {}
        self.active_name = None
        self.source_path = None
        self.format_rules = []
        self.history = []

    # ----- 数据集管理 -----
    def has_data(self):
        return self.active_name is not None and self.active_name in self.datasets

    def active_df(self):
        if not self.has_data():
            raise RuntimeError("当前没有可用数据")
        return self.datasets[self.active_name]

    def set_active_df(self, df):
        if not self.has_data():
            raise RuntimeError("当前没有可用数据")
        self.datasets[self.active_name] = df

    def load_datasets(self, path, datasets):
        if not datasets:
            raise ValueError("没有可加载的工作表")
        self.datasets = {str(name): df for name, df in datasets.items()}
        self.source_path = path
        self.active_name = next(iter(self.datasets))

    def switch_active(self, name):
        if name not in self.datasets:
            raise KeyError(f"工作表不存在：{name}")
        self.active_name = name

    # ----- 历史记录 -----
    def add_history(self, operation, description, result=None):
        record = {
            "序号": len(self.history) + 1,
            "时间": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "操作": operation,
            "说明": description,
            "结果": result.copy() if isinstance(result, pd.DataFrame) else result,
        }
        self.history.append(record)
        return record

    def get_record(self, index):
        for record in self.history:
            if record["序号"] == index:
                return record
        raise KeyError(f"历史记录不存在：{index}")

    def save_history(self, path):
        """将历史记录序列化保存到文件（pickle 格式，仅应加载可信文件）。"""
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        payload = [dict(record) for record in self.history]
        with open(path, "wb") as fh:
            pickle.dump(payload, fh)
        return len(payload)

    def load_history(self, path):
        """从文件加载历史记录并追加到当前历史末尾。"""
        if not os.path.isfile(path):
            raise FileNotFoundError(f"历史记录文件不存在：{path}")
        with open(path, "rb") as fh:
            payload = pickle.load(fh)
        if not isinstance(payload, list) or any(
            not isinstance(r, dict) or "操作" not in r for r in payload
        ):
            raise ValueError("历史记录文件格式不正确")
        for record in payload:
            new_record = dict(record)
            new_record["序号"] = len(self.history) + 1
            self.history.append(new_record)
        return len(payload)
</parser_error>
