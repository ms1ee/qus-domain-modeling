"""会话状态管理与操作历史记录。"""
import datetime
import json
import os
import pickle

import pandas as pd

HISTORY_FILE_VERSION = 1


class HistoryManager:
    """操作历史记录的增删查、显示、保存、加载与导出。"""

    def __init__(self):
        self._records = []

    def __len__(self):
        return len(self._records)

    def add(self, operation, result, summary=""):
        index = len(self._records) + 1
        self._records.append({
            "序号": index,
            "时间": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "操作": operation,
            "摘要": summary,
            "结果": result,
        })
        return index

    def records(self):
        return list(self._records)

    def get(self, index):
        if not 1 <= index <= len(self._records):
            raise ValueError("历史记录序号不存在。")
        return self._records[index - 1]

    def show(self):
        if not self._records:
            print("暂无历史记录。")
            return
        print(f"{'序号':<6}{'时间':<22}{'操作':<18}摘要")
        for rec in self._records:
            print(f"{rec['序号']:<6}{rec['时间']:<22}{rec['操作']:<18}{rec['摘要']}")

    def save(self, path):
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "wb") as fh:
            pickle.dump({"version": HISTORY_FILE_VERSION, "records": self._records}, fh)
        return path

    def load(self, path):
        if not os.path.isfile(path):
            raise FileNotFoundError(f"历史记录文件不存在：{path}")
        with open(path, "rb") as fh:
            payload = pickle.load(fh)
        if not isinstance(payload, dict) or not isinstance(payload.get("records"), list):
            raise ValueError("历史记录文件格式不正确。")
        self._records = list(payload["records"])
        return len(self._records)

    def export_result(self, index, path):
        record = self.get(index)
        result = record["结果"]
        ext = os.path.splitext(path)[1].lower()
        if isinstance(result, pd.DataFrame):
            if ext == ".csv":
                result.to_csv(path, index=False, encoding="utf-8-sig")
            elif ext == ".xlsx":
                result.to_excel(path, index=False, engine="openpyxl")
            else:
                raise ValueError("表格结果仅支持导出为 .csv 或 .xlsx 文件。")
        elif isinstance(result, dict):
            if ext != ".json":
                raise ValueError("统计结果仅支持导出为 .json 文件。")
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(result, fh, ensure_ascii=False, indent=2, default=str)
        else:
            raise ValueError("该历史结果不支持导出。")
        return path


class SessionState:
    """保存当前会话的数据集、格式规则与历史记录。"""

    def __init__(self):
        self.workbook_path = None
        self.sheet_names = []
        self.datasets = {}
        self.current_sheet = None
        self.format_rules = []
        self.history = HistoryManager()

    @property
    def df(self):
        if self.current_sheet is None:
            return None
        return self.datasets.get(self.current_sheet)

    def set_df(self, df):
        if self.current_sheet is None:
            raise ValueError("当前没有活动数据集。")
        self.datasets[self.current_sheet] = df
