"""Runtime state shared by all function menus."""

from dataclasses import dataclass, field

from history import OperationHistory


@dataclass
class AppState:
    file_path: str = ""
    sheet_names: list = field(default_factory=list)
    datasets: dict = field(default_factory=dict)
    current_sheet: str = ""
    current_df: object = None
    preview_rows: int = 5
    history: OperationHistory = field(default_factory=OperationHistory)
    formatting_rules: list = field(default_factory=list)

    def has_data(self):
        return self.current_df is not None

    def set_current(self, df, operation_type, result_path=""):
        """Replace the current dataset and record the operation in history."""
        self.current_df = df
        self.history.record_operation(operation_type, df, result_path)
