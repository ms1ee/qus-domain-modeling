"""Application state shared by all menus."""
from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from history import HistoryManager
from models import DataFile, FormattingRule, Worksheet


@dataclass
class AppState:
    data_file: DataFile | None = None
    worksheets: list[Worksheet] = field(default_factory=list)
    working_df: pd.DataFrame | None = None
    preview_rows: int = 10
    formatting_rule: FormattingRule = field(default_factory=FormattingRule)
    mapping: dict[str, str] = field(default_factory=dict)
    history: HistoryManager = field(default_factory=HistoryManager)
