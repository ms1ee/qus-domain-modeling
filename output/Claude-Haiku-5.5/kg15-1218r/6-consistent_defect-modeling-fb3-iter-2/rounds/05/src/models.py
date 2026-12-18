"""Core data model classes shared by all modules."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List, Optional


@dataclass
class Worksheet:
    """A worksheet inside an Excel workbook."""
    name: str
    index: int
    selected: bool = False


@dataclass
class DataFile:
    """An imported Excel workbook."""
    file_path: str
    file_name: str
    format: str
    worksheets: List[Worksheet] = field(default_factory=list)

    @property
    def worksheet_count(self) -> int:
        return len(self.worksheets)


@dataclass
class FormattingRule:
    """Formatting rules that can be applied to a dataset (e.g. during export)."""
    decimal_places: int = 2
    percentage: bool = False
    scientific_notation: bool = False
    date_include_time: bool = False
    string_processing_mode: Optional[str] = None
    mappings: Dict[str, Dict[str, str]] = field(default_factory=dict)


@dataclass
class HistoryEntry:
    """One record in the operation history."""
    operation_type: str
    timestamp: datetime
    dataset_name: str = ""
    saved_result_path: Optional[str] = None
    summary: str = ""
