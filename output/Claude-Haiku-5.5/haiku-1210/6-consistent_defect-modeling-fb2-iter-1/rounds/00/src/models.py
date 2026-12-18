"""数据模型定义：工作簿、工作表、数据集、格式化规则、转换配置、操作记录等。"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List, Optional

import pandas as pd


@dataclass
class Workbook:
    file_path: str
    format: str
    worksheet_count: int


@dataclass
class Worksheet:
    name: str
    index: int


@dataclass
class Dataset:
    name: str
    df: pd.DataFrame
    source: str = ""

    @property
    def row_count(self) -> int:
        return int(len(self.df))

    @property
    def column_count(self) -> int:
        return int(self.df.shape[1])


@dataclass
class FormattingRule:
    decimal_places: int = 2
    number_format: str = "decimal"          # decimal / percent / scientific
    date_format: str = "ISO 8601"           # 仅支持 ISO 8601
    string_mode: str = "none"               # none / upper / lower / title / no_space / filter_special
    enum_mappings: Dict[str, Dict[str, str]] = field(default_factory=dict)


@dataclass
class TransformationConfig:
    mode: str = "row_to_column"             # row_to_column / column_to_row
    aggregation_key: str = ""
    value_columns: List[str] = field(default_factory=list)
    delimiter: str = ","
    connector: str = ""
    prefix: str = ""
    suffix: str = ""
    text_marking: str = "none"              # none / single / double


@dataclass
class OperationRecord:
    timestamp: datetime
    operation_type: str
    status: str
    detail: str = ""
    snapshot_path: Optional[str] = None


@dataclass
class ResultSnapshot:
    file_path: str
    saved_at: datetime
    label: str = ""
