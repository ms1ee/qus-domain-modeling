"""会话状态管理：当前数据、历史操作记录、历史结果的保存与加载。"""
import json
import os
from datetime import datetime

import pandas as pd


class Session:
    def __init__(self):
        self.source_path = None
        self.sheet_names = []
        self.datasets = {}          # 工作表名 -> 原始导入数据
        self.active_sheet = None
        self.current = None         # 当前工作数据（副本）
        self.preview_rows = 5
        self.results = {}           # 结果名称 -> DataFrame
        self.format_rules = []      # 导出时应用的格式化规则
        self.history = []           # 操作历史记录

    def set_active(self, sheet_name):
        if sheet_name not in self.datasets:
            raise KeyError(f"工作表未加载：{sheet_name}")
        self.active_sheet = sheet_name
        self.current = self.datasets[sheet_name].copy()

    def record(self, operation, detail, result_df=None):
        """记录一次操作；若提供结果表则同时保存为历史结果。返回结果名称（无结果则为 None）。"""
        index = len(self.history) + 1
        result_name = None
        if result_df is not None:
            result_name = f"{index:03d}_{operation}"
            self.results[result_name] = result_df.copy()
        self.history.append({
            "序号": index,
            "时间": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "操作": operation,
            "说明": str(detail),
            "结果名称": result_name or "",
        })
        return result_name

    def save_history(self, directory):
        """保存历史记录（history.json）与全部历史结果（results/*.pkl）。返回保存的结果数量。"""
        result_dir = os.path.join(directory, "results")
        os.makedirs(result_dir, exist_ok=True)
        index = {}
        for i, (name, df) in enumerate(self.results.items(), start=1):
            filename = f"result_{i:04d}.pkl"
            df.to_pickle(os.path.join(result_dir, filename))
            index[name] = filename
        payload = {
            "saved_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "history": self.history,
            "results": index,
        }
        with open(os.path.join(directory, "history.json"), "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
        return len(index)

    def load_history(self, directory):
        """加载历史记录与历史结果，返回加载的结果数量。"""
        path = os.path.join(directory, "history.json")
        if not os.path.isfile(path):
            raise FileNotFoundError(f"未找到历史记录文件：{path}")
        with open(path, "r", encoding="utf-8") as f:
            payload = json.load(f)
        results = {}
        for name, filename in payload.get("results", {}).items():
            file_path = os.path.join(directory, "results", filename)
            if os.path.isfile(file_path):
                results[name] = pd.read_pickle(file_path)
        self.history = payload.get("history", [])
        self.results = results
        return len(results)
