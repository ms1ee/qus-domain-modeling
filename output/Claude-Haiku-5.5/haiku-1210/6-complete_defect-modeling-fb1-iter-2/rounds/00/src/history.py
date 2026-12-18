"""操作历史记录：查看、保存与加载分析结果。"""
import os
import re
from dataclasses import dataclass
from datetime import datetime

_INVALID_FILENAME_CHARS = re.compile(r'[\\/:*?"<>|\s]+')


@dataclass
class HistoryEntry:
    """单条历史记录。"""
    timestamp: datetime
    operation_type: str
    content: str
    result_type: str = "文本"
    saved_file_path: str | None = None


class OperationHistory:
    """操作历史，超过 max_entries 时淘汰最早的记录。"""

    def __init__(self, max_entries=50):
        if max_entries < 1:
            raise ValueError("历史记录上限必须为正整数")
        self.max_entries = max_entries
        self._entries = []

    def add(self, operation_type, content, result_type="文本"):
        entry = HistoryEntry(datetime.now(), operation_type, content, result_type)
        self._entries.append(entry)
        overflow = len(self._entries) - self.max_entries
        if overflow > 0:
            del self._entries[0:overflow]
        return entry

    def entries(self):
        return list(self._entries)

    def __len__(self):
        return len(self._entries)

    def get(self, index):
        """按 0 起始索引获取记录。"""
        if not 0 <= index < len(self._entries):
            raise IndexError("历史记录编号无效")
        return self._entries[index]

    def save(self, index, output_dir):
        """将指定记录保存为文本文件，返回文件路径。"""
        entry = self.get(index)
        os.makedirs(output_dir, exist_ok=True)
        safe_type = _INVALID_FILENAME_CHARS.sub("_", entry.operation_type)
        file_name = f"{entry.timestamp:%Y%m%d_%H%M%S}_{safe_type}.txt"
        path = os.path.join(output_dir, file_name)
        header = (f"操作类型：{entry.operation_type}\n"
                  f"时间：{entry.timestamp:%Y-%m-%d %H:%M:%S}\n"
                  f"{'-' * 40}\n")
        with open(path, "w", encoding="utf-8-sig") as handle:
            handle.write(header + entry.content + "\n")
        entry.saved_file_path = path
        return path

    @staticmethod
    def load_result(path):
        """读取已保存的结果文件内容。"""
        if not os.path.isfile(path):
            raise ValueError(f"结果文件不存在：{path}")
        with open(path, "r", encoding="utf-8-sig") as handle:
            return handle.read()

    def add_loaded(self, path):
        """加载已保存结果文件并作为新的历史记录。"""
        content = self.load_result(path)
        entry = self.add(f"加载结果({os.path.basename(path)})", content, "加载结果")
        entry.saved_file_path = path
        return entry
