"""Application state: loaded datasets, export format rules and operation history."""

import datetime
import json
import os

import pandas as pd


class AppState:
    def __init__(self, results_dir="results"):
        self.results_dir = results_dir
        os.makedirs(results_dir, exist_ok=True)
        self.history_file = os.path.join(results_dir, "history.json")
        self.file_path = None
        self.sheet_names = []
        self.datasets = {}
        self.current_name = None
        self.current_df = None
        self.format_rules = []
        self.preview_rows = 10
        self.history = self._load_history()

    # ----- current data -----
    def set_current(self, name, df):
        self.current_name = name
        self.current_df = df

    # ----- history -----
    def _load_history(self):
        if not os.path.isfile(self.history_file):
            return []
        try:
            with open(self.history_file, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            return data if isinstance(data, list) else []
        except (OSError, ValueError):
            return []

    def _save_history(self):
        with open(self.history_file, "w", encoding="utf-8") as fh:
            json.dump(self.history, fh, ensure_ascii=False, indent=2)

    def record(self, operation, summary, df=None):
        """Append an operation to history; if df is given, its result is saved as CSV."""
        now = datetime.datetime.now()
        entry_id = max((e.get("id", 0) for e in self.history), default=0) + 1
        result_file = None
        if df is not None:
            result_file = os.path.join(self.results_dir,
                                       f"result_{entry_id:04d}_{now:%Y%m%d_%H%M%S}.csv")
            try:
                df.to_csv(result_file, index=False, encoding="utf-8-sig")
            except OSError as exc:
                print(f"警告：结果文件保存失败：{exc}")
                result_file = None
        entry = {
            "id": entry_id,
            "time": now.strftime("%Y-%m-%d %H:%M:%S"),
            "operation": operation,
            "summary": summary,
            "result_file": result_file,
        }
        self.history.append(entry)
        self._save_history()
        return entry

    def load_history_result(self, entry_id):
        """Load a saved historical result as the current dataset and return it."""
        entry = next((e for e in self.history if e.get("id") == entry_id), None)
        if entry is None:
            raise ValueError("记录编号不存在。")
        path = entry.get("result_file")
        if not path:
            raise ValueError("该记录没有保存结果数据。")
        if not os.path.isfile(path):
            raise ValueError("结果文件已丢失，无法加载。")
        df = pd.read_csv(path, encoding="utf-8-sig")
        self.set_current(f"历史结果#{entry_id}", df)
        return df
