"""Session state: loaded worksheets, working data, formatting rules, history and results."""
import json
import os
import re
from dataclasses import dataclass, asdict
from datetime import datetime

RESULT_DIR = "results"


@dataclass
class OperationHistoryEntry:
    timestamp: str
    operationType: str
    status: str


@dataclass
class AnalysisResult:
    resultType: str
    content: str
    savedPath: str = ""


class Session:
    def __init__(self, result_dir=RESULT_DIR):
        self.result_dir = result_dir
        self.file_path = ""
        self.raw_sheets = {}
        self.working_sheets = {}
        self.current_sheet = None
        self.formatting_rules = []
        self.history = []
        self.results = []
        self.preview_rows = 10

    def has_data(self):
        return self.current_sheet is not None and self.current_sheet in self.working_sheets

    def require_df(self):
        if not self.has_data():
            raise ValueError("当前没有可用数据，请先在【数据导入】中导入Excel文件")
        return self.working_sheets[self.current_sheet]

    def set_current_df(self, df):
        self.working_sheets[self.current_sheet] = df

    def load_sheets(self, path, sheets):
        self.file_path = path
        for name, df in sheets.items():
            self.raw_sheets[name] = df.copy()
            self.working_sheets[name] = df.copy()
        if sheets:
            self.current_sheet = list(sheets.keys())[0]

    def restore_current(self):
        if not self.has_data():
            raise ValueError("当前没有可恢复的数据")
        self.working_sheets[self.current_sheet] = self.raw_sheets[self.current_sheet].copy()

    def log(self, operation_type, status):
        self.history.append(OperationHistoryEntry(
            timestamp=datetime.now().isoformat(timespec="seconds"),
            operationType=operation_type,
            status=status,
        ))

    def save_result(self, result_type, content):
        os.makedirs(self.result_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        safe_type = re.sub(r"\W+", "_", result_type)
        path = os.path.join(self.result_dir, f"{stamp}_{safe_type}.txt")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        self.results.append(AnalysisResult(result_type, content, path))
        return path

    def list_saved_results(self):
        if not os.path.isdir(self.result_dir):
            return []
        return sorted(name for name in os.listdir(self.result_dir) if name.endswith(".txt"))

    def load_result(self, filename):
        path = os.path.join(self.result_dir, filename)
        if not os.path.isfile(path):
            raise ValueError(f"结果文件不存在: {filename}")
        with open(path, encoding="utf-8") as handle:
            return handle.read()

    def save_history(self):
        os.makedirs(self.result_dir, exist_ok=True)
        path = os.path.join(self.result_dir, "history.json")
        with open(path, "w", encoding="utf-8") as handle:
            json.dump([asdict(entry) for entry in self.history], handle,
                      ensure_ascii=False, indent=2)
        return path
