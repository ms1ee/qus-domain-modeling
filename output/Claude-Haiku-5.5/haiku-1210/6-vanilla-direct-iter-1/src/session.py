"""Application state shared by all menus."""

import os

import pandas as pd

from history import History

OUTPUT_DIR_NAME = "output"


class Session:
    def __init__(self):
        self.file_path = None
        self.sheets = {}
        self.active_sheet = None
        self.df = None
        self.format_rules = []
        self.history = History()
        self.preview_rows = 10
        self.output_dir = os.path.abspath(os.path.join(os.getcwd(), OUTPUT_DIR_NAME))

    def has_data(self):
        return self.df is not None

    def require_data(self):
        if self.df is None:
            raise ValueError("当前没有可用数据，请先在【数据导入】中导入Excel文件。")
        return self.df

    def commit(self, new_df: pd.DataFrame, operation, detail):
        """Make new_df the working data and record the operation in history."""
        self.df = new_df
        self.history.add(operation, detail, result=new_df)
