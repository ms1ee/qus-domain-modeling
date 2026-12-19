"""应用状态管理：当前数据、工作表、导出格式规则、操作历史，以及结果与历史的保存和加载。"""

import json
import os
from datetime import datetime

import pandas as pd

from .exporter import export_dataframe


class AppState:
    def __init__(self, output_dir="output"):
        self.output_dir = output_dir
        self.source_path = None
        self.sheets = {}
        self.current_sheet = None
        self.df = None
        self.formatting_rules = []
        self.history = []

    def has_data(self):
        return self.df is not None

    def set_imported(self, path, sheets):
        if not sheets:
            raise ValueError("未读取到任何工作表。")
        self.source_path = path
        self.sheets = dict(sheets)
        self.current_sheet = next(iter(self.sheets))
        self.df = self.sheets[self.current_sheet].copy()
        self.add_history("导入数据", f"文件={path}; 工作表={', '.join(str(s) for s in self.sheets)}")

    def switch_sheet(self, name):
        if name not in self.sheets:
            raise ValueError(f"工作表不存在：{name}")
        if self.df is not None and self.current_sheet is not None:
            self.sheets[self.current_sheet] = self.df
        self.current_sheet = name
        self.df = self.sheets[name].copy()
        self.add_history("切换工作表", f"当前工作表={name}")

    def update(self, new_df, operation, detail):
        self.df = new_df
        self.add_history(operation, detail)

    def add_history(self, operation, detail, result_file=None):
        rows, cols = (len(self.df), self.df.shape[1]) if self.df is not None else (0, 0)
        self.history.append({
            "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "operation": operation,
            "detail": detail,
            "rows": rows,
            "cols": cols,
            "result_file": result_file,
        })

    def format_history(self):
        if not self.history:
            return "暂无历史记录。"
        lines = []
        for idx, item in enumerate(self.history, 1):
            line = (f"{idx:>3}. [{item.get('time', '')}] {item.get('operation', '')} | "
                    f"{item.get('detail', '')} | {item.get('rows', 0)}行×{item.get('cols', 0)}列")
            if item.get("result_file"):
                line += f" | 结果文件：{item['result_file']}"
            lines.append(line)
        return "\n".join(lines)

    def save_current_result(self):
        if self.df is None:
            raise ValueError("当前没有可保存的数据。")
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        path = os.path.join(self.output_dir, f"结果_{stamp}.xlsx")
        export_dataframe(self.df, path, sheet_name="结果")
        self.add_history("保存结果", f"文件={path}", result_file=path)
        return path

    def load_result_from_history(self, index):
        if index < 0 or index >= len(self.history):
            raise ValueError("历史记录编号超出范围。")
        entry = self.history[index]
        path = entry.get("result_file")
        if not path:
            raise ValueError("该历史记录没有关联的结果文件。")
        if not os.path.isfile(path):
            raise FileNotFoundError(f"结果文件不存在：{path}")
        self.df = pd.read_excel(path)
        self.add_history("加载历史结果", f"来源记录={index + 1}; 文件={path}")

    def save_history(self, path):
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(self.history, fh, ensure_ascii=False, indent=2)
        return path

    def load_history(self, path):
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        if not isinstance(data, list) or not all(
                isinstance(item, dict) and "operation" in item for item in data):
            raise ValueError("历史记录文件格式不正确。")
        self.history.extend(data)
        self.add_history("加载历史记录", f"文件={path}; 条数={len(data)}")
        return len(data)
