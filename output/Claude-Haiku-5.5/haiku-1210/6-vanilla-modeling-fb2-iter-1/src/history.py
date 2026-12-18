"""操作历史记录的管理、保存与加载，以及分析结果的 Excel 保存与读取。"""

import datetime as dt
import json
import os
import re
from dataclasses import dataclass

import data_io

TIME_FORMAT = "%Y-%m-%d %H:%M:%S"


@dataclass
class HistoryEntry:
    operation_type: str
    timestamp: str
    result_path: str = ""


class OperationHistory:
    """操作历史记录，支持追加、展示、保存与加载。"""

    def __init__(self, entries=None):
        self.entries = list(entries or [])
        self.saved_at = None

    def add(self, operation_type, result_path=""):
        entry = HistoryEntry(
            operation_type=operation_type,
            timestamp=dt.datetime.now().strftime(TIME_FORMAT),
            result_path=result_path or "",
        )
        self.entries.append(entry)
        return entry

    def format_table(self):
        if not self.entries:
            return "暂无操作历史记录。"
        lines = ["序号  操作类型            时间                  结果文件"]
        for i, entry in enumerate(self.entries, 1):
            lines.append("%-5d %-18s %-21s %s"
                         % (i, entry.operation_type, entry.timestamp, entry.result_path or "-"))
        return "\n".join(lines)

    def save(self, path):
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        self.saved_at = dt.datetime.now().strftime(TIME_FORMAT)
        payload = {
            "savedAt": self.saved_at,
            "entries": [
                {"operationType": e.operation_type,
                 "timestamp": e.timestamp,
                 "resultPath": e.result_path}
                for e in self.entries
            ],
        }
        try:
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(payload, fh, ensure_ascii=False, indent=2)
        except OSError as exc:
            raise ValueError("保存历史记录失败（%s）" % exc)
        return path

    @classmethod
    def load(cls, path):
        if not os.path.isfile(path):
            raise ValueError("历史记录文件不存在：%s" % path)
        try:
            with open(path, "r", encoding="utf-8") as fh:
                payload = json.load(fh)
            entries = [
                HistoryEntry(
                    str(item.get("operationType", "")),
                    str(item.get("timestamp", "")),
                    str(item.get("resultPath", "") or ""),
                )
                for item in payload.get("entries", [])
            ]
        except (OSError, ValueError, AttributeError, TypeError):
            raise ValueError("历史记录文件格式不正确")
        history = cls(entries)
        history.saved_at = payload.get("savedAt")
        return history


def save_result_workbook(df, output_dir, label):
    """将分析或处理结果保存为带时间戳的 Excel 文件，返回文件路径。"""
    os.makedirs(output_dir, exist_ok=True)
    stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_label = re.sub(r'[\\/:*?"<>|\s]+', "_", str(label)) or "结果"
    path = os.path.join(output_dir, "%s_%s.xlsx" % (safe_label, stamp))
    data_io.write_excel(path, {safe_label: df})
    return path


def load_result_workbook(path):
    """读取历史结果 Excel 文件（第一个工作表）。"""
    return data_io.load_worksheet(path, 0)
