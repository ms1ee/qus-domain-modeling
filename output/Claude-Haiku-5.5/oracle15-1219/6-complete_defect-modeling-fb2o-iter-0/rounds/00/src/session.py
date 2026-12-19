"""Session state, dataset registry and operation history management."""
import json
from dataclasses import dataclass
from datetime import datetime

MAX_RESULT_CHARS = 5000


@dataclass
class HistoryEntry:
    timestamp: datetime
    operation_type: str
    result_data: str

    def to_dict(self) -> dict:
        return {
            "timestamp": self.timestamp.isoformat(timespec="seconds"),
            "operationType": self.operation_type,
            "resultData": self.result_data,
        }

    @staticmethod
    def from_dict(data: dict) -> "HistoryEntry":
        return HistoryEntry(
            timestamp=datetime.fromisoformat(str(data["timestamp"])),
            operation_type=str(data.get("operationType", "")),
            result_data=str(data.get("resultData", "")),
        )


class Session:
    """Holds imported datasets, the active dataset and operation history."""

    def __init__(self):
        self.started_at = datetime.now()
        self.datasets = {}          # name -> pandas.DataFrame
        self.active_name = None
        self.workbook_info = None   # dict describing the last opened workbook
        self.history = []           # list[HistoryEntry]

    def active_df(self):
        if self.active_name is None:
            return None
        return self.datasets[self.active_name]

    def add_dataset(self, name, df, activate: bool = True) -> str:
        """Register a dataset under a unique name and return the stored name."""
        base = str(name) if name else "数据集"
        unique = base
        counter = 1
        while unique in self.datasets:
            counter += 1
            unique = f"{base}_{counter}"
        self.datasets[unique] = df
        if activate or self.active_name is None:
            self.active_name = unique
        return unique

    def replace_active(self, df) -> None:
        if self.active_name is None:
            raise ValueError("当前没有活动数据集。")
        self.datasets[self.active_name] = df

    def record(self, operation_type: str, result_data: str) -> None:
        text = str(result_data)
        if len(text) > MAX_RESULT_CHARS:
            text = text[:MAX_RESULT_CHARS] + "...(已截断)"
        self.history.append(HistoryEntry(datetime.now(), operation_type, text))

    def save_history(self, path: str) -> int:
        with open(path, "w", encoding="utf-8") as handle:
            json.dump([e.to_dict() for e in self.history], handle, ensure_ascii=False, indent=2)
        return len(self.history)

    def load_history(self, path: str) -> int:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        if not isinstance(data, list):
            raise ValueError("历史记录文件格式错误。")
        entries = [HistoryEntry.from_dict(item) for item in data]
        self.history.extend(entries)
        return len(entries)
