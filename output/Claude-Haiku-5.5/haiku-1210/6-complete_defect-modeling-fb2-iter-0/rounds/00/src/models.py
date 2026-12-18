"""Domain model dataclasses shared by all modules."""
from dataclasses import dataclass
from datetime import datetime
from typing import Optional


@dataclass
class DataFile:
    file_name: str
    file_path: str
    format: str


@dataclass
class Worksheet:
    name: str
    row_count: int
    column_count: int


@dataclass
class Field:
    name: str
    data_type: str
    missing_proportion: float


@dataclass
class TransformationOperation:
    mode: str
    delimiter: str = ","
    connector: str = ""
    prefix: str = ""
    suffix: str = ""
    marking_mode: str = "none"


@dataclass
class FormattingRule:
    decimal_places: Optional[int] = None
    number_format: Optional[str] = None
    date_format: Optional[str] = None
    string_processing_mode: Optional[str] = None
    mapping_file_path: Optional[str] = None


@dataclass
class ExportFile:
    file_name: str
    sheet_name: str
    formatting_applied: bool


@dataclass
class HistoryEntry:
    timestamp: datetime
    operation_type: str
    result_path: str


@dataclass
class MenuItem:
    label: str
    command_key: str
