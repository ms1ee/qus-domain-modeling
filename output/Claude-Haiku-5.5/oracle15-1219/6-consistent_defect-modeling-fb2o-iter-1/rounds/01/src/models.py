"""领域模型数据结构定义。"""
from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class DataFile:
    """已导入的Excel数据文件。"""
    file_path: str
    file_name: str
    file_format: str  # "xlsx" 或 "xls"
    imported_at: datetime


@dataclass
class FormattingRule:
    """导出时应用的格式化规则。"""
    decimal_places: int | None = None
    percentage: bool = False
    scientific_notation: bool = False
    date_format: str | None = None      # "date" 或 "datetime"（ISO 8601）
    string_mode: str | None = None      # upper / lower / title / space / special
    value_mappings: dict = field(default_factory=dict)  # {字段名: {原值: 新值}}


@dataclass
class HistoryEntry:
    """操作历史记录条目。"""
    operation_type: str
    timestamp: datetime
    result_path: str = ""

    def to_dict(self) -> dict:
        return {
            "operation_type": self.operation_type,
            "timestamp": self.timestamp.isoformat(),
            "result_path": self.result_path,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "HistoryEntry":
        return cls(
            operation_type=str(data.get("operation_type", "")),
            timestamp=datetime.fromisoformat(data["timestamp"]),
            result_path=str(data.get("result_path", "")),
        )
