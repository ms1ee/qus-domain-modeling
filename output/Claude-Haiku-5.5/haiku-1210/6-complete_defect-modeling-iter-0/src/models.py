"""Domain model data classes shared across the tool."""
from dataclasses import dataclass, field
from datetime import datetime
from typing import List, Optional


@dataclass
class Workbook:
    file_path: str
    file_format: str
    sheet_count: int


@dataclass
class Worksheet:
    name: str
    index: int


@dataclass
class Dataset:
    name: str
    row_count: int
    column_count: int


@dataclass
class FieldMetadata:
    name: str
    data_type: str
    missing_value_ratio: float


@dataclass
class OutputFile:
    file_path: str
    sheet_name: str


@dataclass
class HistoryEntry:
    timestamp: datetime
    operation_type: str
    result_path: Optional[str] = None


@dataclass
class MenuItem:
    label: str
    command: str


@dataclass
class Menu:
    title: str
    items: List[MenuItem] = field(default_factory=list)
