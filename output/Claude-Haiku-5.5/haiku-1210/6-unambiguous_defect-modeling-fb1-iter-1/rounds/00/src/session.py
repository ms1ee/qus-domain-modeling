"""会话状态管理：当前数据、格式化规则、操作历史与分析结果的保存、加载。"""
import json
import os
from datetime import datetime


class Session:
    HISTORY_FILE_NAME = "operation_history.json"

    def __init__(self, base_dir):
        self.started_at = datetime.now()
        self.current_function = "main"
        self.output_dir = os.path.join(base_dir, "output")
        self.result_dir = os.path.join(self.output_dir, "results")
        self.history_path = os.path.join(self.output_dir, self.HISTORY_FILE_NAME)
        self.history = []
        self.loaded_history = []
        self.format_rules = []
        self.workbook_path = None
        self.sheet_names = []
        self.datasets = {}
        self.current_sheet = None
        self.df = None
        self.original_df = None

    def add_history(self, operation_name, result_type="", saved_path="", summary=""):
        entry = {
            "timestamp": datetime.now().isoformat(timespec="seconds"),
            "operationName": operation_name,
            "resultType": result_type,
            "savedPath": saved_path,
            "summary": summary,
        }
        self.history.append(entry)
        self._persist()
        return entry

    def _persist(self):
        try:
            os.makedirs(self.output_dir, exist_ok=True)
            payload = {
                "sessionStartedAt": self.started_at.isoformat(timespec="seconds"),
                "records": self.history,
            }
            with open(self.history_path, "w", encoding="utf-8") as fh:
                json.dump(payload, fh, ensure_ascii=False, indent=2)
        except OSError:
            print("[提示] 操作历史文件写入失败，本次记录仅保存在内存中。")

    def save_result(self, result_type, content):
        """将分析结果保存为文本文件，返回保存路径。"""
        os.makedirs(self.result_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        safe_type = "".join(ch if ch.isalnum() else "_" for ch in result_type) or "result"
        path = os.path.join(self.result_dir, f"{safe_type}_{stamp}.txt")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(content)
        return path

    def load_history_file(self, path):
        """加载历史记录文件（JSON），返回记录列表。"""
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        records = data.get("records") if isinstance(data, dict) else None
        if not isinstance(records, list):
            raise ValueError("历史记录文件格式不正确。")
        self.loaded_history = records
        return records

    @staticmethod
    def read_result(path):
        if not os.path.isfile(path):
            raise FileNotFoundError(f"结果文件不存在: {path}")
        with open(path, "r", encoding="utf-8") as fh:
            return fh.read()
