"""Domain data classes shared across the tool."""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field


@dataclass
class DataFile:
    """An imported Excel file and its worksheet names."""
    file_path: str
    file_format: str
    sheet_count: int
    import_time: dt.datetime
    sheet_names: list[str] = field(default_factory=list)


@dataclass
class Worksheet:
    """A worksheet that has been imported into the working data."""
    name: str
    row_count: int
    column_count: int
    selected: bool = False


@dataclass
class FormattingRule:
    """Formatting rules applied to data (also during export)."""
    decimal_places: int | None = None
    number_format: str | None = None          # decimal / percent / scientific
    date_format: str | None = None            # "iso" or a strftime pattern
    string_processing_mode: str | None = None  # see data_processor.STRING_MODE_LABELS

    def is_empty(self) -> bool:
        return all(v is None for v in (
            self.decimal_places,
            self.number_format,
            self.date_format,
            self.string_processing_mode,
        ))

    def describe(self) -> str:
        return (
            f"小数位数={self.decimal_places if self.decimal_places is not None else '未设置'}; "
            f"数字格式={self.number_format or '未设置'}; "
            f"日期格式={self.date_format or '未设置'}; "
            f"字符串处理={self.string_processing_mode or '未设置'}"
        )


@dataclass
class OperationRecord:
    """One entry of the operation history."""
    operation_type: str
    timestamp: dt.datetime
    content: str = ""
    saved_file_path: str | None = None

    def to_dict(self) -> dict:
        return {
            "operationType": self.operation_type,
            "timestamp": self.timestamp.isoformat(timespec="seconds"),
            "content": self.content,
            "savedFilePath": self.saved_file_path,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "OperationRecord":
        try:
            return cls(
                operation_type=str(data["operationType"]),
                timestamp=dt.datetime.fromisoformat(str(data["timestamp"])),
                content=str(data.get("content", "")),
                saved_file_path=data.get("savedFilePath"),
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError("历史记录文件格式不正确。") from exc
