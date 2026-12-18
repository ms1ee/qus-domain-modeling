"""操作历史记录管理，以及分析结果的保存与加载。"""

import json
import os
from dataclasses import asdict, dataclass
from datetime import datetime

import pandas as pd

from utils import safe_filename


@dataclass
class HistoryEntry:
    """单条操作历史记录。"""
    timestamp: str
    operation_type: str
    summary: str
    result_path: str | None = None


class OperationHistory:
    """操作历史记录集合，支持记录、保存为 JSON、加载与展示。"""

    def __init__(self) -> None:
        self.saved_at: str | None = None
        self.entries: list[HistoryEntry] = []

    def record(self, operation_type: str, summary: str = "",
               result_path: str | None = None) -> HistoryEntry:
        entry = HistoryEntry(datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                             operation_type, summary, result_path)
        self.entries.append(entry)
        return entry

    def save_json(self, path: str) -> str:
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        self.saved_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        payload = {
            "savedAt": self.saved_at,
            "entries": [asdict(entry) for entry in self.entries],
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
        return path

    def load_json(self, path: str) -> int:
        """加载 JSON 历史记录并追加到当前历史中，返回加载的条数。"""
        try:
            with open(path, "r", encoding="utf-8") as handle:
                payload = json.load(handle)
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"历史记录文件无效：{exc}") from exc
        items = payload.get("entries") if isinstance(payload, dict) else None
        if not isinstance(items, list):
            raise ValueError("历史记录文件格式不正确。")
        loaded: list[HistoryEntry] = []
        for item in items:
            if not isinstance(item, dict) or "operation_type" not in item:
                raise ValueError("历史记录条目格式不正确。")
            loaded.append(HistoryEntry(
                str(item.get("timestamp", "")),
                str(item["operation_type"]),
                str(item.get("summary", "")),
                item.get("result_path"),
            ))
        self.entries.extend(loaded)
        return len(loaded)

    def format_table(self) -> str:
        if not self.entries:
            return "暂无历史记录。"
        lines = [f"{'序号':<6}{'时间':<22}{'操作类型':<16}摘要"]
        for index, entry in enumerate(self.entries, 1):
            line = f"{index:<6}{entry.timestamp:<22}{entry.operation_type:<16}{entry.summary}"
            if entry.result_path:
                line += f"  -> {entry.result_path}"
            lines.append(line)
        return "\n".join(lines)


def save_result(df: pd.DataFrame, operation: str, result_dir: str) -> str:
    """将操作结果保存为带时间戳的 CSV 文件，返回文件路径。"""
    os.makedirs(result_dir, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    path = os.path.join(result_dir, f"{safe_filename(operation)}_{stamp}.csv")
    df.to_csv(path, index=False, encoding="utf-8-sig")
    return path


def load_result(path: str) -> pd.DataFrame:
    """加载历史结果文件（csv / xlsx / xls）。"""
    ext = os.path.splitext(path)[1].lower()
    if ext == ".csv":
        return pd.read_csv(path, encoding="utf-8-sig")
    if ext in (".xlsx", ".xls"):
        return pd.read_excel(path)
    raise ValueError("不支持的结果文件格式，仅支持 csv / xlsx / xls。")
