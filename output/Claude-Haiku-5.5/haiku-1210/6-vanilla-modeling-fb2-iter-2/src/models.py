"""数据模型定义：用于描述转换配置、格式化规则、导出任务与历史记录。"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict


@dataclass
class TransformationConfig:
    """行列转换配置。"""

    mode: str = "column_to_row"          # row_to_column / column_to_row
    delimiter: str = "auto"              # auto / comma / semicolon / space / tab
    connector: str = ", "                # 中间连接符
    prefix: str = ""                     # 前缀文本
    suffix: str = ""                     # 后缀文本
    text_marking_mode: str = "none"      # none / single / double


@dataclass
class FormattingRule:
    """数据格式化规则。"""

    decimal_places: int = 2
    number_format: str = "fixed"         # fixed / percent / scientific
    date_format: str = "iso"             # iso 或自定义 strftime 格式
    string_processing_mode: str = "none"  # none / upper / lower / title / remove_spaces / remove_special
    mapping: Dict[str, str] = field(default_factory=dict)
    mapping_file: str = ""


@dataclass
class ExportJob:
    """导出任务配置。"""

    format: str = "csv"                  # csv / excel
    delimiter: str = ","
    encoding: str = "utf-8"
    apply_formatting: bool = False


@dataclass
class HistoryEntry:
    """操作历史记录条目。"""

    timestamp: datetime
    operation_type: str
    result_summary: str
