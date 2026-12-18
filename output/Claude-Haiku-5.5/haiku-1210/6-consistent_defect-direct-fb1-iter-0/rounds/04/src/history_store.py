"""操作历史记录的保存与加载。"""

import json
import os
import re

import numpy as np
import pandas as pd

from src.data_io import read_csv_file, read_excel_sheets


def _safe(text) -> str:
    return re.sub(r'[\\/:*?"<>|\s]+', "_", str(text))[:40]


def _json_default(obj):
    if isinstance(obj, np.generic):
        return obj.item()
    if isinstance(obj, pd.DataFrame):
        return obj.to_dict(orient="records")
    return str(obj)


def save_entry(entry, directory) -> str:
    """保存单条历史记录结果：DataFrame 存为 xlsx，文本存为 txt，其他存为 json。返回文件路径。"""
    os.makedirs(directory, exist_ok=True)
    base = f"history_{entry.entry_id:03d}_{_safe(entry.operation)}"
    result = entry.result
    if isinstance(result, pd.DataFrame):
        path = os.path.join(directory, base + ".xlsx")
        result.to_excel(path, index=False)
    elif isinstance(result, str):
        path = os.path.join(directory, base + ".txt")
        with open(path, "w", encoding="utf-8") as f:
            f.write(result)
    else:
        path = os.path.join(directory, base + ".json")
        payload = {
            "id": entry.entry_id,
            "time": entry.time,
            "operation": entry.operation,
            "summary": entry.summary,
            "result": result,
        }
        with open(path, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2, default=_json_default)
    return path


def save_all(entries, directory) -> list:
    """保存全部历史记录及索引文件 history_index.json，返回所有文件路径。"""
    os.makedirs(directory, exist_ok=True)
    paths = []
    index = []
    for entry in entries:
        path = save_entry(entry, directory)
        paths.append(path)
        index.append({
            "id": entry.entry_id,
            "time": entry.time,
            "operation": entry.operation,
            "summary": entry.summary,
            "file": os.path.basename(path),
        })
    index_path = os.path.join(directory, "history_index.json")
    with open(index_path, "w", encoding="utf-8") as f:
        json.dump(index, f, ensure_ascii=False, indent=2, default=_json_default)
    paths.append(index_path)
    return paths


def load_file(state, path) -> str:
    """加载文件：xlsx/xls 与 csv 作为新数据集导入；history_index.json 恢复历史摘要。返回处理说明。"""
    if not os.path.isfile(path):
        raise FileNotFoundError("文件不存在，请检查路径。")
    ext = os.path.splitext(path)[1].lower()
    base = os.path.splitext(os.path.basename(path))[0]

    if ext in (".xlsx", ".xls"):
        sheets = read_excel_sheets(path, None)
        names = []
        for sheet, df in sheets.items():
            names.append(state.add_dataset(f"{base}-{sheet}", df, activate=True))
        state.record("加载结果文件", f"加载 {path}，新增数据集 {len(names)} 个")
        return f"已加载 {len(names)} 个工作表为数据集：{', '.join(names)}"

    if ext == ".csv":
        df = read_csv_file(path)
        name = state.add_dataset(base, df, activate=True)
        state.record("加载结果文件", f"加载 {path} 为数据集 {name}")
        return f"已加载CSV为数据集：{name}"

    if ext == ".json":
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, list):
            raise ValueError("JSON 文件格式不是历史记录索引。")
        count = 0
        for item in data:
            state.record(str(item.get("operation", "")),
                         str(item.get("summary", "")) + f"（来自文件 {os.path.basename(path)}，原编号 {item.get('id')}）",
                         None)
            count += 1
        return f"已从索引恢复 {count} 条历史摘要记录（结果明细需重新操作生成）。"

    raise ValueError("不支持的文件格式，仅支持 xlsx、xls、csv、json。")
