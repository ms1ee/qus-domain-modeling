"""会话状态管理：当前数据、格式化规则、操作历史与结果集的保存/加载。"""
import datetime
import json
import os

import pandas as pd

from .data_io import read_sheets
from .utils import sanitize_filename

HISTORY_FILE = "history.json"
RESULT_DIR = "results"


class Session:
    """保存程序运行期间的全部状态。"""

    def __init__(self, output_dir="output"):
        self.output_dir = output_dir
        self.preview_rows = 5
        self.file_path = None
        self.workbook = {}
        self.current_sheet = None
        self.data_label = "未导入"
        self.df = None
        self.rules = []
        self.history = []
        self.results = {}

    # ------------------------------------------------------------ 数据

    def load_sheets(self, path, sheet_names):
        """导入指定工作表并将第一个设为当前工作表。"""
        data = read_sheets(path, sheet_names)
        self.file_path = path
        self.workbook.update(data)
        self.rules = []
        self.set_current_sheet(sheet_names[0])
        self.record("数据导入", f"文件：{os.path.basename(path)}；工作表：{', '.join(sheet_names)}")

    def set_current_sheet(self, name):
        if name not in self.workbook:
            raise ValueError(f"工作表不存在：{name}")
        self.current_sheet = name
        self.data_label = name
        self.df = self.workbook[name].copy().reset_index(drop=True)

    def set_working_data(self, df, label):
        self.df = df.reset_index(drop=True)
        self.data_label = label

    # ------------------------------------------------------------ 历史与结果

    def record(self, operation, detail, result_name=None):
        self.history.append({
            "time": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "operation": operation,
            "detail": detail,
            "result": result_name,
        })

    def keep_result(self, name, df, detail):
        """将分析结果存入内存结果集并记录历史。"""
        self.results[name] = df.copy()
        self.record("分析结果", detail, name)

    def results_dir(self):
        return os.path.join(self.output_dir, RESULT_DIR)

    def save_result(self, name, df):
        """将结果保存为 Excel 文件到结果目录，返回文件路径。"""
        directory = self.results_dir()
        os.makedirs(directory, exist_ok=True)
        path = os.path.join(directory, f"{sanitize_filename(name)}.xlsx")
        df.to_excel(path, index=False)
        self.results[name] = df.copy()
        self.record("保存结果", f"保存至 {path}", name)
        return path

    def list_saved_results(self):
        directory = self.results_dir()
        if not os.path.isdir(directory):
            return []
        return sorted(f for f in os.listdir(directory) if f.lower().endswith(".xlsx"))

    def load_saved_result(self, filename):
        """读取已保存的结果文件，返回 (结果名, DataFrame)。"""
        path = os.path.join(self.results_dir(), filename)
        if not os.path.isfile(path):
            raise ValueError(f"结果文件不存在：{filename}")
        df = pd.read_excel(path)
        name = os.path.splitext(filename)[0]
        self.results[name] = df
        return name, df

    def save_history(self):
        os.makedirs(self.output_dir, exist_ok=True)
        path = os.path.join(self.output_dir, HISTORY_FILE)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.history, handle, ensure_ascii=False, indent=2, default=str)
        return path

    def load_history(self):
        path = os.path.join(self.output_dir, HISTORY_FILE)
        if not os.path.isfile(path):
            raise FileNotFoundError(f"历史记录文件不存在：{path}")
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        if not isinstance(data, list):
            raise ValueError("历史记录文件格式错误。")
        self.history = data
        return path
