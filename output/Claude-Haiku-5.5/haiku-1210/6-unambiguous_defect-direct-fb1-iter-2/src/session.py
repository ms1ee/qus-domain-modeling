"""会话状态与操作历史管理模块：数据集状态、导出格式规则、历史记录的保存与加载。"""

import json
import os
from datetime import datetime

import pandas as pd

DEFAULT_OUTPUT_DIR = os.path.join(os.getcwd(), "output")


class Session:
    """保存程序运行期间的全部状态。"""

    def __init__(self, output_dir=None):
        self.output_dir = os.path.abspath(output_dir or DEFAULT_OUTPUT_DIR)
        os.makedirs(self.output_dir, exist_ok=True)
        self.file_path = None
        self.datasets = {}
        self.current_name = None
        self.format_rules = []
        self.history = []

    # ----- 数据集管理 -----
    def has_data(self):
        return self.current_name is not None and self.current_name in self.datasets

    @property
    def current_df(self):
        if not self.has_data():
            raise ValueError("请先导入数据（主菜单 1）。")
        return self.datasets[self.current_name]

    def load_datasets(self, file_path, frames, current=None):
        """加载一个或多个工作表数据。"""
        if not frames:
            raise ValueError("没有读取到任何工作表数据。")
        self.file_path = file_path
        self.datasets.update(frames)
        self.current_name = current if current in frames else next(iter(frames))

    def set_current(self, name):
        if name not in self.datasets:
            raise ValueError(f"数据集不存在：{name}")
        self.current_name = name

    def replace_current(self, df):
        if not self.has_data():
            raise ValueError("请先导入数据（主菜单 1）。")
        self.datasets[self.current_name] = df

    def add_dataset(self, name, df):
        self.datasets[name] = df
        self.current_name = name

    # ----- 历史记录 -----
    def add_history(self, operation, detail, result=None):
        """记录一次操作。若提供结果数据，则保存为 CSV 文件并记录路径。"""
        entry = {
            "编号": len(self.history) + 1,
            "时间": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "操作": operation,
            "详情": detail,
            "结果文件": None,
        }
        if result is not None:
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            path = os.path.join(self.output_dir, f"result_{entry['编号']}_{stamp}.csv")
            result.to_csv(path, index=False, encoding="utf-8-sig")
            entry["结果文件"] = path
        self.history.append(entry)
        return entry

    def load_result(self, entry):
        """读取历史记录中保存的结果数据。"""
        path = entry.get("结果文件")
        if not path or not os.path.isfile(path):
            raise ValueError("该历史记录没有可用的结果文件。")
        return pd.read_csv(path, encoding="utf-8-sig")

    def save_history(self, path):
        """将历史记录保存为 JSON 文件。"""
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.history, handle, ensure_ascii=False, indent=2, default=str)
        return os.path.abspath(path)

    def load_history(self, path):
        """从 JSON 文件加载历史记录（替换当前历史）。"""
        if not os.path.isfile(path):
            raise FileNotFoundError(f"历史记录文件不存在：{path}")
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        if not isinstance(data, list):
            raise ValueError("历史记录文件格式不正确。")
        for item in data:
            if not isinstance(item, dict) or "操作" not in item:
                raise ValueError("历史记录文件格式不正确。")
        self.history = data
        return len(data)

    def save_current(self, path):
        """将当前数据集保存为 CSV 文件。"""
        df = self.current_df
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        df.to_csv(path, index=False, encoding="utf-8-sig")
        return os.path.abspath(path)
