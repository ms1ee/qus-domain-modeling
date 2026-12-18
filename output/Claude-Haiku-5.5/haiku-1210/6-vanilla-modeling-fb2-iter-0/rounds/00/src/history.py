"""操作历史记录与分析结果的保存、加载、展示。"""
import json
import os
from dataclasses import dataclass
from datetime import datetime
from typing import List, Optional

from utils import OperationError


@dataclass
class OperationRecord:
    timestamp: datetime
    operationType: str
    status: str
    resultId: Optional[str] = None


@dataclass
class AnalysisResult:
    resultId: str
    savedPath: str
    content: str


class HistoryManager:
    """管理会话内的操作记录与分析结果文件。"""

    def __init__(self, results_dir: str):
        self.results_dir = results_dir
        os.makedirs(results_dir, exist_ok=True)
        self.records: List[OperationRecord] = []
        self.results: List[AnalysisResult] = []

    def record(self, operation_type: str, status: str, result_id: Optional[str] = None) -> OperationRecord:
        rec = OperationRecord(datetime.now(), operation_type, status, result_id)
        self.records.append(rec)
        return rec

    def save_result(self, content: str, name: str = "analysis") -> AnalysisResult:
        """将分析结果保存为文本文件。"""
        now = datetime.now()
        result_id = now.strftime("%Y%m%d%H%M%S%f")
        path = os.path.join(self.results_dir, f"{name}_{result_id}.txt")
        try:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(content)
        except OSError as exc:
            raise OperationError(f"保存分析结果失败：{exc}")
        result = AnalysisResult(result_id, path, content)
        self.results.append(result)
        return result

    def list_saved_results(self) -> List[str]:
        """列出结果目录中已保存的分析结果文件（按时间排序）。"""
        if not os.path.isdir(self.results_dir):
            return []
        files = [os.path.join(self.results_dir, f) for f in os.listdir(self.results_dir)
                 if f.lower().endswith(".txt")]
        return sorted(files)

    def load_result(self, path: str) -> str:
        if not os.path.isfile(path):
            raise OperationError("结果文件不存在。")
        try:
            with open(path, "r", encoding="utf-8") as fh:
                return fh.read()
        except OSError as exc:
            raise OperationError(f"读取结果文件失败：{exc}")

    def format_records(self) -> List[str]:
        return [f"{r.timestamp:%Y-%m-%d %H:%M:%S}  {r.operationType}  [{r.status}]"
                + (f"  结果编号: {r.resultId}" if r.resultId else "")
                for r in self.records]

    def save_history(self, path: str) -> str:
        data = [{
            "timestamp": r.timestamp.isoformat(),
            "operationType": r.operationType,
            "status": r.status,
            "resultId": r.resultId,
        } for r in self.records]
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        try:
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(data, fh, ensure_ascii=False, indent=2)
        except OSError as exc:
            raise OperationError(f"保存操作历史失败：{exc}")
        return path

    def load_history(self, path: str) -> int:
        if not os.path.isfile(path):
            raise OperationError("历史文件不存在。")
        try:
            with open(path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            records = [OperationRecord(datetime.fromisoformat(item["timestamp"]),
                                       item["operationType"], item["status"], item.get("resultId"))
                       for item in data]
        except (OSError, ValueError, KeyError, TypeError) as exc:
            raise OperationError(f"加载操作历史失败：文件格式不正确（{exc}）")
        self.records = records
        return len(records)
