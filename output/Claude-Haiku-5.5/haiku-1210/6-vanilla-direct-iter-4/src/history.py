"""历史结果记录模块：记录、查看、保存与加载分析结果。

注意：历史文件采用 pickle 格式，请仅加载由本工具生成的文件。
"""
import os
import pickle
from datetime import datetime


class HistoryManager:
    """管理会话内的操作历史记录。"""

    def __init__(self, storage_dir="outputs/history"):
        self.storage_dir = storage_dir
        self._records = []

    def __len__(self):
        return len(self._records)

    def add(self, action, result, summary=""):
        """新增一条历史记录，返回记录编号（从 1 开始）。"""
        record = {
            "编号": len(self._records) + 1,
            "时间": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "操作": action,
            "摘要": summary,
            "结果": result,
        }
        self._records.append(record)
        return record["编号"]

    def list_records(self):
        """返回记录概要列表（不包含结果内容）。"""
        summaries = []
        for rec in self._records:
            result = rec["结果"]
            if hasattr(result, "shape"):
                kind = f"表格 {result.shape[0]}行x{result.shape[1]}列"
            elif isinstance(result, dict):
                kind = f"字典 {len(result)}项"
            else:
                kind = type(result).__name__
            summaries.append({
                "编号": rec["编号"],
                "时间": rec["时间"],
                "操作": rec["操作"],
                "摘要": rec["摘要"],
                "结果类型": kind,
            })
        return summaries

    def get(self, index):
        """按编号获取记录。"""
        if not isinstance(index, int) or not 1 <= index <= len(self._records):
            raise ValueError("历史记录编号不存在。")
        return self._records[index - 1]

    def save_record(self, index, path):
        """将指定编号的记录保存到文件。"""
        record = self.get(index)
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "wb") as fh:
            pickle.dump(record, fh)
        return path

    def load_record(self, path):
        """从文件加载历史记录，并追加到当前历史中，返回新记录。"""
        if not path or not os.path.isfile(path):
            raise ValueError("历史记录文件不存在，请检查路径。")
        try:
            with open(path, "rb") as fh:
                record = pickle.load(fh)
        except Exception as exc:
            raise ValueError(f"读取历史记录失败：{exc}")
        if not isinstance(record, dict) or "结果" not in record:
            raise ValueError("历史记录文件格式不正确。")
        record = dict(record)
        record["编号"] = len(self._records) + 1
        self._records.append(record)
        return record
