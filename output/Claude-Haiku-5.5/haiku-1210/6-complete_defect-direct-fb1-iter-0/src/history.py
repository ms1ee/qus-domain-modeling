"""操作历史记录模块：记录、保存、加载与导出历史结果。"""

import datetime
import json
import os
import uuid

import pandas as pd

RECORD_FIELDS = ("id", "time", "operation", "summary", "result_file")


class HistoryManager:
    """管理操作历史。结果数据以 CSV 保存在历史目录中，索引以 JSON 保存。"""

    def __init__(self, directory="history"):
        self.directory = directory
        self.index_file = os.path.join(directory, "index.json")
        self.records = []

    def add(self, operation, summary, result=None):
        """新增一条历史记录。result 为 DataFrame 时将结果保存到文件。返回记录字典。"""
        os.makedirs(self.directory, exist_ok=True)
        record_id = uuid.uuid4().hex[:8]
        result_file = None
        if isinstance(result, pd.DataFrame):
            result_file = os.path.join(self.directory, f"result_{record_id}.csv")
            result.to_csv(result_file, index=False, encoding="utf-8-sig")
        record = {
            "id": record_id,
            "time": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "operation": operation,
            "summary": summary,
            "result_file": result_file,
        }
        self.records.append(record)
        self.save_index()
        return record

    def list_records(self):
        return list(self.records)

    def get_record(self, index):
        """按 0 起始的下标获取记录。"""
        if not 0 <= index < len(self.records):
            raise IndexError("历史记录序号无效。")
        return self.records[index]

    def load_result(self, index):
        """加载某条记录保存的结果数据。"""
        record = self.get_record(index)
        if not record.get("result_file") or not os.path.isfile(record["result_file"]):
            raise ValueError("该记录没有可读取的结果数据。")
        return pd.read_csv(record["result_file"], encoding="utf-8-sig")

    def export_result(self, index, path):
        """将某条记录的结果导出为 Excel 文件。"""
        result = self.load_result(index)
        if not path.lower().endswith(".xlsx"):
            path = path + ".xlsx"
        folder = os.path.dirname(os.path.abspath(path))
        os.makedirs(folder, exist_ok=True)
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            result.to_excel(writer, index=False, sheet_name="历史结果")
        return path

    def save_index(self, path=None):
        """将历史记录索引保存为 JSON 文件。"""
        target = path or self.index_file
        folder = os.path.dirname(os.path.abspath(target))
        os.makedirs(folder, exist_ok=True)
        with open(target, "w", encoding="utf-8") as fh:
            json.dump(self.records, fh, ensure_ascii=False, indent=2)
        return target

    def load_index(self, path=None):
        """从 JSON 文件加载历史记录索引，替换当前记录。返回记录数量。"""
        target = path or self.index_file
        if not os.path.isfile(target):
            raise FileNotFoundError(f"历史记录文件不存在：{target}")
        with open(target, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        if not isinstance(data, list):
            raise ValueError("历史记录文件格式错误。")
        for item in data:
            if not isinstance(item, dict) or any(f not in item for f in RECORD_FIELDS):
                raise ValueError("历史记录文件格式错误。")
        self.records = data
        return len(self.records)
