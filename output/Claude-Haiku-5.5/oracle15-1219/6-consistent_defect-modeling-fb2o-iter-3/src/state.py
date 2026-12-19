"""操作历史记录，以及结果的保存与加载。"""
import json
import os
import re
from datetime import datetime
from typing import List

import pandas as pd

OUTPUT_DIR = "outputs"
HISTORY_FILE_NAME = "operation_history.json"
SUPPORTED_SAVE_FORMATS = ("xlsx", "csv")


def safe_file_part(text) -> str:
    cleaned = re.sub(r'[\\/:*?"<>|\s]+', "_", str(text)).strip("._")
    return cleaned or "unnamed"


def unique_path(path: str) -> str:
    base, ext = os.path.splitext(path)
    candidate = path
    index = 1
    while os.path.exists(candidate):
        candidate = f"{base}_{index}{ext}"
        index += 1
    return candidate


class OperationHistory:
    """操作历史，持久化为 JSON 文件。"""

    def __init__(self, file_path: str):
        self.file_path = file_path
        self.records = self._load()

    def _load(self) -> List[dict]:
        if not os.path.isfile(self.file_path):
            return []
        try:
            with open(self.file_path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            return data if isinstance(data, list) else []
        except (OSError, ValueError):
            return []

    def _save(self) -> None:
        directory = os.path.dirname(self.file_path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(self.file_path, "w", encoding="utf-8") as fh:
            json.dump(self.records, fh, ensure_ascii=False, indent=2)

    def add(self, operation_type: str, saved_result_path: str = "", function_code: str = "") -> dict:
        record = {
            "timestamp": datetime.now().isoformat(timespec="seconds"),
            "operationType": operation_type,
            "savedResultPath": saved_result_path,
            "functionCode": function_code,
        }
        self.records.append(record)
        self._save()
        return record

    def list_records(self) -> List[dict]:
        return list(self.records)


def save_dataframe(df: pd.DataFrame, output_dir: str, operation_label: str, fmt: str) -> str:
    """将结果保存为 xlsx 或 csv，返回保存路径。"""
    if fmt not in SUPPORTED_SAVE_FORMATS:
        raise ValueError("保存格式必须为 xlsx 或 csv。")
    os.makedirs(output_dir, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = unique_path(os.path.join(output_dir, f"{safe_file_part(operation_label)}_{stamp}.{fmt}"))
    if fmt == "xlsx":
        df.to_excel(path, index=False, engine="openpyxl")
    else:
        df.to_csv(path, index=False, encoding="utf-8-sig")
    return path


def load_saved_result(path: str) -> pd.DataFrame:
    """加载已保存的结果文件（xlsx 读取第一个工作表，csv 使用 utf-8-sig）。"""
    if not path or not os.path.isfile(path):
        raise FileNotFoundError(f"结果文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext == ".xlsx":
        return pd.read_excel(path, sheet_name=0, engine="openpyxl")
    if ext == ".csv":
        return pd.read_csv(path, encoding="utf-8-sig")
    raise ValueError("不支持加载该类型的结果文件。")
