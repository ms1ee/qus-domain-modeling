"""操作历史记录的保存、加载与展示模块。"""
import json
import os
from dataclasses import asdict, dataclass
from datetime import datetime

import pandas as pd

from src.exporter import export_dataframe_excel


@dataclass
class HistoryEntry:
    timestamp: str
    operation_type: str
    result_summary: str


class OperationHistory:
    def __init__(self):
        self.entries: list[HistoryEntry] = []
        self.saved_result_path: str | None = None

    def record(self, operation_type: str, result_summary: str) -> None:
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        self.entries.append(HistoryEntry(timestamp, operation_type, result_summary))

    def display(self) -> None:
        if not self.entries:
            print("暂无历史记录。")
        else:
            rows = [
                {"序号": index, "时间": entry.timestamp,
                 "操作类型": entry.operation_type, "结果摘要": entry.result_summary}
                for index, entry in enumerate(self.entries, start=1)
            ]
            print(pd.DataFrame(rows).to_string(index=False))
        if self.saved_result_path:
            print(f"最近保存的结果文件：{self.saved_result_path}")

    def save(self, path: str) -> str:
        if not path.lower().endswith(".json"):
            path += ".json"
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        payload = {
            "entries": [asdict(entry) for entry in self.entries],
            "saved_result_path": self.saved_result_path,
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
        return path

    def load(self, path: str) -> int:
        if not os.path.isfile(path):
            raise FileNotFoundError("历史记录文件不存在，请检查路径。")
        try:
            with open(path, "r", encoding="utf-8") as handle:
                payload = json.load(handle)
            items = payload["entries"]
            loaded = [
                HistoryEntry(str(item["timestamp"]), str(item["operation_type"]),
                             str(item["result_summary"]))
                for item in items
            ]
        except (json.JSONDecodeError, KeyError, TypeError) as exc:
            raise ValueError("历史记录文件格式不正确。") from exc
        self.entries.extend(loaded)
        return len(loaded)

    def save_result(self, df: pd.DataFrame, out_dir: str, name: str) -> str:
        safe_name = "".join(ch if ch not in '\\/:*?"<>|' else "_" for ch in name).strip() or "结果"
        path = os.path.join(out_dir, f"{safe_name}.xlsx")
        export_dataframe_excel(df, path)
        self.saved_result_path = path
        self.record("保存结果", f"结果已保存至 {path}")
        return path
