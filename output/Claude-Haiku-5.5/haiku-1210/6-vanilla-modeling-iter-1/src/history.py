"""Operation history recording, persistence, and historical result save/load."""

import json
import os
import re
from dataclasses import asdict, dataclass
from datetime import datetime
from typing import List, Optional

import pandas as pd

from utils import ValidationError


@dataclass
class HistoryEntry:
    timestamp: str
    operationType: str
    resultPath: Optional[str] = None
    workbookPath: Optional[str] = None


class OperationHistory:
    """Keeps the operation history in a JSON file and manages saved results."""

    def __init__(self, base_dir: str = "output"):
        self.base_dir = base_dir
        self.results_dir = os.path.join(base_dir, "results")
        self.history_file = os.path.join(base_dir, "history.json")
        self.entries: List[HistoryEntry] = []
        self._load()

    def _load(self) -> None:
        if not os.path.isfile(self.history_file):
            return
        try:
            with open(self.history_file, "r", encoding="utf-8") as fh:
                raw = json.load(fh)
            self.entries = [HistoryEntry(**item) for item in raw]
        except (OSError, ValueError, TypeError):
            self.entries = []
            print("警告：历史记录文件已损坏，已忽略旧记录。")

    def _save(self) -> None:
        try:
            os.makedirs(self.base_dir, exist_ok=True)
            with open(self.history_file, "w", encoding="utf-8") as fh:
                json.dump([asdict(e) for e in self.entries], fh, ensure_ascii=False, indent=2)
        except OSError as exc:
            print(f"警告：无法保存历史记录：{exc}")

    def record(self, operation_type: str, result_path: Optional[str] = None,
               workbook_path: Optional[str] = None) -> None:
        self.entries.append(HistoryEntry(
            timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            operationType=operation_type,
            resultPath=result_path,
            workbookPath=workbook_path,
        ))
        self._save()

    def entries_frame(self) -> pd.DataFrame:
        columns = ["时间", "操作类型", "结果路径", "数据源"]
        rows = [[e.timestamp, e.operationType, e.resultPath or "", e.workbookPath or ""]
                for e in self.entries]
        return pd.DataFrame(rows, columns=columns)

    def save_result(self, df: pd.DataFrame, name: str) -> str:
        os.makedirs(self.results_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        safe_name = re.sub(r'[\\/:*?"<>|\s]+', "_", str(name).strip()) or "结果"
        path = os.path.join(self.results_dir, f"{stamp}_{safe_name}.csv")
        try:
            df.to_csv(path, index=False, encoding="utf-8-sig")
        except OSError as exc:
            raise ValidationError(f"保存结果失败：{exc}") from exc
        self.record("保存历史结果", path)
        return path

    def list_saved_results(self) -> List[str]:
        if not os.path.isdir(self.results_dir):
            return []
        files = [os.path.join(self.results_dir, f) for f in os.listdir(self.results_dir)
                 if f.lower().endswith(".csv")]
        return sorted(files)

    def load_result(self, path: str) -> pd.DataFrame:
        path = path.strip().strip('"').strip("'")
        if not os.path.isfile(path):
            raise ValidationError(f"结果文件不存在：{path}")
        if not path.lower().endswith(".csv"):
            raise ValidationError("仅支持加载 CSV 格式的历史结果。")
        try:
            df = pd.read_csv(path, encoding="utf-8-sig")
        except Exception as exc:
            raise ValidationError(f"读取历史结果失败：{exc}") from exc
        self.record("加载历史结果", os.path.abspath(path))
        return df
