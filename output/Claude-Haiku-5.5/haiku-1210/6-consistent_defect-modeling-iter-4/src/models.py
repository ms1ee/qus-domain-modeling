"""领域模型（数据类）。"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class DataFile:
    file_path: str
    file_name: str
    format: str  # xlsx / xls


@dataclass
class Worksheet:
    name: str
    row_count: int
    column_count: int


@dataclass
class FieldInfo:
    name: str
    data_type: str  # numerical / text / date
    missing_rate: float
    distinct_count: int
    is_categorical: bool


@dataclass
class Transformation:
    mode: str  # row_to_column / column_to_row
    aggregation_key: str = ""
    delimiter: str = ","
    connector: str = ""
    prefix: str = ""
    suffix: str = ""
    text_marking_mode: str = "none"  # none / single / double


@dataclass
class FormattingRule:
    decimal_places: int | None = None
    number_format: str = "none"            # none / percent / scientific
    date_format: str = "none"              # none / date / datetime（ISO 8601）
    string_processing_mode: str = "none"   # none / upper / lower / title / trim / remove_spaces / filter_special
    enum_mapping: dict = field(default_factory=dict)


@dataclass
class HistoryRecord:
    timestamp: str
    operation_type: str
    result_path: str = ""
    description: str = ""
