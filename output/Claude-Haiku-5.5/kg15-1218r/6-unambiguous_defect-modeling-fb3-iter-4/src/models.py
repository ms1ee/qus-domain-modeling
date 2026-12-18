"""Data classes shared across the application."""
from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class DataFile:
    """An imported Excel file and its worksheet information."""
    file_path: str
    file_format: str
    sheet_count: int
    sheet_names: list[str] = field(default_factory=list)


@dataclass
class FieldMetadata:
    """Metadata of a single field (column)."""
    name: str
    data_type: str            # "numerical" / "categorical" / "date"
    missing_proportion: float


@dataclass
class FormattingRule:
    """Formatting rules that can be applied during export."""
    decimal_places: int | None = None
    number_format: str | None = None          # "fixed" / "percent" / "scientific"
    date_format: str | None = None
    string_processing_mode: str | None = None


@dataclass
class OutputFile:
    """A file produced by a split/export job."""
    file_path: str
    format: str
    sheet_name: str


@dataclass
class HistoryEntry:
    """A record of an operation in the operation history."""
    operation_type: str
    timestamp: datetime
    summary: str = ""
    saved_result_path: str | None = None
