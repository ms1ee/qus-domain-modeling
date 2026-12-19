"""会话状态管理与操作历史记录（记录、保存、加载、展示）。"""
import datetime as dt
import json
import os

import pandas as pd


class StateError(Exception):
    """状态或历史操作错误（中文消息）。"""


def _ensure_parent(path):
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)


def _result_type(result):
    if isinstance(result, pd.DataFrame):
        return "表格"
    if isinstance(result, dict):
        return "统计结果"
    return "无"


class HistoryManager:
    """操作历史管理：记录操作、查看、保存结果、加载结果与历史日志。"""

    def __init__(self):
        self._records = []

    def __len__(self):
        return len(self._records)

    def add(self, operation, summary, result=None):
        """添加一条历史记录，返回记录编号（从 1 开始）。"""
        record_id = len(self._records) + 1
        self._records.append({
            "id": record_id,
            "time": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "operation": operation,
            "summary": summary,
            "result": result,
        })
        return record_id

    def records(self):
        return list(self._records)

    def get(self, record_id):
        if not isinstance(record_id, int) or not 1 <= record_id <= len(self._records):
            raise StateError("历史记录编号不存在，请重新输入。")
        return self._records[record_id - 1]

    def save_result(self, record_id, path):
        """将指定历史记录的结果保存到文件（表格：.xlsx/.csv；统计结果：.json）。"""
        result = self.get(record_id)["result"]
        if result is None:
            raise StateError("该历史记录没有可保存的结果。")
        ext = os.path.splitext(path)[1].lower()
        _ensure_parent(path)
        if isinstance(result, pd.DataFrame):
            if ext == ".csv":
                result.to_csv(path, index=False, encoding="utf-8-sig")
            elif ext == ".xlsx":
                result.to_excel(path, index=False, engine="openpyxl")
            else:
                raise StateError("表格结果请保存为 .xlsx 或 .csv 文件。")
        elif isinstance(result, dict):
            if ext != ".json":
                raise StateError("统计结果请保存为 .json 文件。")
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(result, handle, ensure_ascii=False, indent=2, default=str)
        else:
            raise StateError("不支持的结果类型。")
        return path

    def load_result(self, path):
        """从 .xlsx 或 .csv 文件加载表格结果，并作为新历史记录保存。返回 DataFrame。"""
        if not os.path.isfile(path):
            raise StateError("文件不存在，请检查路径。")
        ext = os.path.splitext(path)[1].lower()
        try:
            if ext == ".csv":
                df = pd.read_csv(path, encoding="utf-8-sig")
            elif ext == ".xlsx":
                df = pd.read_excel(path, engine="openpyxl")
            else:
                raise StateError("仅支持加载 .xlsx 或 .csv 格式的结果文件。")
        except StateError:
            raise
        except Exception as exc:
            raise StateError(f"读取文件失败：{exc}") from exc
        self.add("加载结果", f"从文件加载：{os.path.basename(path)}", result=df)
        return df

    def export_log(self, path):
        """将历史记录摘要（不含结果数据）导出为 JSON 日志。"""
        _ensure_parent(path)
        data = []
        for record in self._records:
            item = {key: value for key, value in record.items() if key != "result"}
            item["result_type"] = _result_type(record["result"])
            data.append(item)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
        return path

    @staticmethod
    def load_log(path):
        """加载 JSON 历史日志，返回记录摘要列表。"""
        if not os.path.isfile(path):
            raise StateError("文件不存在，请检查路径。")
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, json.JSONDecodeError) as exc:
            raise StateError(f"读取历史日志失败：{exc}") from exc
        if not isinstance(data, list):
            raise StateError("历史日志格式不正确。")
        return data


class SessionState:
    """会话状态：原始工作表、当前工作数据、导出格式规则与操作历史。"""

    def __init__(self):
        self.workbook_path = None
        self.sheet_names = []
        self.datasets = {}
        self.current_sheet = None
        self.working_df = None
        self.format_rules = {"numeric": {}, "date": {}, "string": {}, "mapping": {}}
        self.history = HistoryManager()

    def set_datasets(self, path, datasets):
        if not datasets:
            raise StateError("没有导入任何工作表。")
        self.workbook_path = path
        self.datasets = dict(datasets)
        self.sheet_names = list(datasets.keys())
        self.select_sheet(self.sheet_names[0])

    def select_sheet(self, name):
        if name not in self.datasets:
            raise StateError(f"工作表不存在：{name}")
        self.current_sheet = name
        self.working_df = self.datasets[name].copy()

    def require_data(self):
        if self.working_df is None:
            raise StateError("请先在“数据导入”中导入数据。")
        return self.working_df
