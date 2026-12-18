"""用户会话状态：保存工作簿、数据集、预览设置、格式规则与操作历史。"""
import os
import uuid
from datetime import datetime

from history import OperationHistory


class UserSession:
    def __init__(self, output_dir: str, history_max_entries: int = 100) -> None:
        self.session_id = uuid.uuid4().hex
        self.start_time = datetime.now()
        self.language = "zh-CN"
        self.output_dir = output_dir
        os.makedirs(output_dir, exist_ok=True)

        self.workbook_path: str | None = None
        self.sheet_names: list = []
        self.datasets: dict = {}
        self.current_name: str | None = None

        self.preview_rows: int = 5
        self.history = OperationHistory(max_entries=history_max_entries)

        self.last_result = None
        self.last_result_name: str | None = None
        self.formatting_rule = None

    @property
    def current_df(self):
        if self.current_name is None:
            return None
        return self.datasets.get(self.current_name)

    def set_dataset(self, name: str, df) -> None:
        """以指定名称设置数据集（覆盖同名数据集）并设为当前数据集。"""
        self.datasets[name] = df
        self.current_name = name

    def add_dataset(self, name: str, df) -> str:
        """新增数据集（名称冲突时自动追加序号），并设为当前数据集。"""
        unique = name
        index = 1
        while unique in self.datasets:
            unique = f"{name}_{index}"
            index += 1
        self.datasets[unique] = df
        self.current_name = unique
        return unique
