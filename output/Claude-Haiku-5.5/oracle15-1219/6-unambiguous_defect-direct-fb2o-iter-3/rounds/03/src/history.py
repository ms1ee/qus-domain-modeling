"""操作历史记录管理：记录、保存到磁盘、加载与查询。"""

import json
import os
from datetime import datetime


class HistoryManager:
    """维护操作历史，并以 JSON 文件形式持久化。"""

    def __init__(self, log_path):
        self.log_path = log_path
        self.records = []
        self.load()

    def add(self, operation, detail, result_path=None):
        record = {
            "时间": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "操作": operation,
            "说明": detail,
            "结果文件": result_path or "",
        }
        self.records.append(record)
        self.save()
        return record

    def get(self, index):
        """按1开始的编号获取历史记录，编号无效时返回 None。"""
        if 1 <= index <= len(self.records):
            return self.records[index - 1]
        return None

    def save(self):
        directory = os.path.dirname(os.path.abspath(self.log_path))
        try:
            os.makedirs(directory, exist_ok=True)
            with open(self.log_path, "w", encoding="utf-8") as fh:
                json.dump(self.records, fh, ensure_ascii=False, indent=2)
        except OSError as exc:
            print(f"警告：历史记录保存失败：{exc}")

    def load(self):
        if not os.path.isfile(self.log_path):
            return
        try:
            with open(self.log_path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, json.JSONDecodeError):
            print("警告：历史记录文件无法读取，已忽略。")
            return
        if isinstance(data, list):
            self.records = [item for item in data if isinstance(item, dict)]
