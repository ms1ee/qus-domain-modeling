"""数据格式操作（行列转换、枚举替换、数值/日期/字符串格式化）与缺失值处理。"""
import os
import re
import warnings
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence

import pandas as pd

from data_io import TYPE_DATE, engine_for_extension, infer_field_type, is_numeric_series
from utils import OperationError

DATE_FORMAT_ISO = "%Y-%m-%d"
DELIMITER_CHARS = [",", ";", " ", "\t"]
STRING_MODE_LABELS = {
    "upper": "转大写",
    "lower": "转小写",
    "title": "首字母大写",
    "trim": "去除首尾空格",
    "remove_spaces": "去除所有空格",
    "remove_special": "去除特殊字符",
}


@dataclass
class TransformationConfig:
    """行列转换配置。delimiter 为 'auto' 或空时自动识别；text_marking_mode 取 none / single / double。"""
    delimiter: str = ","
    connector: str = ""
    prefix: str = ""
    suffix: str = ""
    text_marking_mode: str = "none"


@dataclass
class FormattingRule:
    """导出或格式化时应用的规则；为 None 表示不处理。"""
    decimal_places: int = 2
    number_format: Optional[str] = None      # decimal / percent / scientific
    date_format: Optional[str] = None        # strftime 格式
    string_processing_mode: Optional[str] = None


def _ensure_columns(df: pd.DataFrame, columns: Sequence[str]) -> None:
    for col in columns:
        if col not in df.columns:
            raise OperationError(f"字段“{col}”不存在。")


def _mark(text: str, mode: str) -> str:
    if mode == "single":
        return f"'{text}'"
    if mode == "double":
        return f'"{text}"'
    return text


def _decorate(text: str, config: TransformationConfig) -> str:
    return f"{config.prefix}{_mark(text, config.text_marking_mode)}{config.suffix}"


def detect_delimiter(series: pd.Series) -> Optional[str]:
    """自动识别逗号/分号/空格/Tab 中出现次数最多的分隔符；无法识别时返回 None。"""
    counts = {d: 0 for d in DELIMITER_CHARS}
    for value in series.dropna().astype(str):
        for d in DELIMITER_CHARS:
            counts[d] += value.count(d)
    best = max(counts, key=counts.get)
    return best if counts[best] > 0 else None


def row_to_column_aggregate(df: pd.DataFrame, key: str, value_column: str, config: TransformationConfig) -> pd.DataFrame:
    """行转列（聚合）：按聚合键分组，将同组值加前后缀/文本标记后，用连接符（为空则用分隔符）合并为一个单元格。"""
    _ensure_columns(df, [key, value_column])
    separator = config.connector if config.connector else (config.delimiter or ",")
    if separator == "auto":
        separator = ","
    rows = []
    for key_value, group in df.groupby(key, sort=False, dropna=False):
        items = [_decorate(str(v), config) for v in group[value_column].dropna()]
        rows.append({key: key_value, f"{value_column}(聚合)": separator.join(items)})
    return pd.DataFrame(rows, columns=[key, f"{value_column}(聚合)"])


def row_to_column_wide(df: pd.DataFrame, key: str, value_columns: Sequence[str], config: TransformationConfig) -> pd.DataFrame:
    """行转列（宽表）：同一聚合键的多行展开为 字段_1、字段_2… 多列。"""
    _ensure_columns(df, [key, *value_columns])
    value_columns = list(value_columns)
    work = df[[key] + value_columns].copy()
    work["_序号"] = work.groupby(key, sort=False, dropna=False).cumcount() + 1
    for col in value_columns:
        work[col] = work[col].map(lambda v: _decorate(str(v), config) if pd.notna(v) else None)
    wide = work.set_index([key, "_序号"])[value_columns].unstack("_序号")
    wide.columns = [f"{c}_{int(s)}" for c, s in wide.columns]
    return wide.reset_index()


def column_to_row(df: pd.DataFrame, column: str, config: TransformationConfig) -> pd.DataFrame:
    """列转行（逐行模式）：按分隔符拆分字段值为多行，其他字段保持复制；输出时应用前后缀与文本标记。"""
    _ensure_columns(df, [column])
    delimiter = config.delimiter
    if delimiter in (None, "", "auto"):
        delimiter = detect_delimiter(df[column])
        if delimiter is None:
            raise OperationError("未能识别分隔符，请检查字段内容或手动指定分隔符。")
    pattern = r"\s+" if delimiter.isspace() else re.escape(delimiter)
    records = []
    for _, row in df.iterrows():
        value = row[column]
        if pd.isna(value):
            items = [None]
        else:
            parts = [p.strip().strip("'\"") for p in re.split(pattern, str(value).strip())]
            parts = [p for p in parts if p]
            items = [_decorate(p, config) for p in parts] or [None]
        for item in items:
            new_row = row.to_dict()
            new_row[column] = item
            records.append(new_row)
    return pd.DataFrame(records, columns=df.columns).reset_index(drop=True)


def missing_statistics(df: pd.DataFrame) -> dict:
    """缺失值统计：按字段与按记录两个维度。"""
    total = len(df)
    missing_count = df.isna().sum()
    field_table = pd.DataFrame({
        "字段": list(df.columns),
        "缺失数": [int(v) for v in missing_count.values],
        "缺失率": [float(v) for v in (df.isna().mean().values if total else [0.0] * len(df.columns))],
    })
    record_missing = int(df.isna().any(axis=1).sum())
    return {
        "field_table": field_table,
        "total_records": total,
        "record_missing_count": record_missing,
        "record_missing_rate": (record_missing / total) if total else 0.0,
    }


def handle_missing_values_fill(df, column, method):
    """对指定字段的缺失值进行处理并返回新的 DataFrame。
    method 取值：'drop'（删除该字段缺失记录）、'mean'、'median'、'mode'、'custom:<值>'。"""
    _ensure_columns(df, [column])
    result = df.copy()
    series = result[column]
    if method == "drop":
        return result.dropna(subset=[column]).reset_index(drop=True)
    if method in ("mean", "median"):
        if not is_numeric_series(series):
            raise OperationError("均值/中位数填充仅适用于数值字段。")
        fill_value = series.mean() if method == "mean" else series.median()
    elif method == "mode":
        modes = series.mode(dropna=True)
        if modes.empty:
            raise OperationError("该字段没有可用的众数（可能全部为缺失值）。")
        fill_value = modes.iloc[0]
    elif isinstance(method, str) and method.startswith("custom:"):
        raw = method[len("custom:"):]
        if raw == "":
            raise OperationError("自定义填充值不能为空。")
        if is_numeric_series(series):
            try:
                fill_value = float(raw)
            except ValueError:
                raise OperationError("数值字段的自定义填充值必须为数字。")
        else:
            fill_value = raw
    else:
        raise OperationError(f"不支持的填充方式：{method}")
    if pd.isna(fill_value):
        raise OperationError("无法计算有效的填充值（该字段可能全部缺失）。")
    result[column] = series.fillna(fill_value)
    return result


def load_mapping_file(path: str) -> Dict[str, str]:
    """读取映射表（第一列原值，第二列新值），支持 .csv / .xlsx / .xls。"""
    if not os.path.isfile(path):
        raise OperationError("映射表文件不存在，请检查路径。")
    ext = os.path.splitext(path)[1].lower()
    try:
        if ext == ".csv":
            try:
                table = pd.read_csv(path, dtype=str, encoding="utf-8-sig")
            except UnicodeDecodeError:
                table = pd.read_csv(path, dtype=str, encoding="gbk")
        elif ext in (".xlsx", ".xls"):
            table = pd.read_excel(path, dtype=str, engine=engine_for_extension(ext))
        else:
            raise OperationError("映射表仅支持 .csv、.xlsx、.xls 格式。")
    except OperationError:
        raise
    except Exception as exc:
        raise OperationError(f"读取映射表失败：{exc}")
    if table.shape[1] < 2:
        raise OperationError("映射表至少需要两列（原值、新值）。")
    mapping: Dict[str, str] = {}
    for key, value in zip(table.iloc[:, 0], table.iloc[:, 1]):
        if pd.isna(key):
            continue
        mapping[str(key).strip()] = "" if pd.isna(value) else str(value).strip()
    if not mapping:
        raise OperationError("映射表中没有有效的映射关系。")
    return mapping


def replace_enum_values(df: pd.DataFrame, column: str, mapping: Dict[str, str]) -> pd.DataFrame:
    """枚举值替换：未在映射表中的值保持不变。"""
    _ensure_columns(df, [column])
    out = df.copy()

    def _map(value):
        if pd.isna(value):
            return value
        return mapping.get(str(value).strip(), value)

    out[column] = out[column].map(_map)
    return out


def format_numbers(df: pd.DataFrame, columns: Sequence[str], decimals: int, number_format: str) -> pd.DataFrame:
    """数值格式化：decimal（小数位四舍五入）、percent（百分比字符串）、scientific（科学计数法字符串）。"""
    _ensure_columns(df, columns)
    for col in columns:
        if not is_numeric_series(df[col]):
            raise OperationError(f"字段“{col}”不是数值型，无法进行数值格式化。")
    if decimals < 0:
        raise OperationError("小数位数不能为负数。")
    out = df.copy()
    for col in columns:
        values = pd.to_numeric(out[col], errors="coerce")
        if number_format == "decimal":
            out[col] = values.round(decimals)
        elif number_format == "percent":
            out[col] = values.map(lambda v: f"{v * 100:.{decimals}f}%" if pd.notna(v) else None)
        elif number_format == "scientific":
            out[col] = values.map(lambda v: f"{v:.{decimals}e}" if pd.notna(v) else None)
        else:
            raise OperationError(f"不支持的数值格式：{number_format}")
    return out


def standardize_dates(df: pd.DataFrame, column: str, date_format: str = DATE_FORMAT_ISO) -> pd.DataFrame:
    """日期标准化：无法解析的值输出为空，其余按 date_format 输出。"""
    _ensure_columns(df, [column])
    out = df.copy()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(out[column], errors="coerce")
    formatted = parsed.dt.strftime(date_format)
    out[column] = formatted.where(parsed.notna(), None)
    return out


def _string_func(mode: str):
    funcs = {
        "upper": lambda s: s.upper(),
        "lower": lambda s: s.lower(),
        "title": lambda s: s.title(),
        "trim": lambda s: s.strip(),
        "remove_spaces": lambda s: re.sub(r"\s+", "", s),
        "remove_special": lambda s: re.sub(r"[^\w\s]", "", s),
    }
    if mode not in funcs:
        raise OperationError(f"不支持的字符串处理方式：{mode}")
    return funcs[mode]


def process_strings(df: pd.DataFrame, columns: Sequence[str], mode: str) -> pd.DataFrame:
    """字符串处理：大小写转换、去空格、去特殊字符。"""
    _ensure_columns(df, columns)
    func = _string_func(mode)
    out = df.copy()
    for col in columns:
        out[col] = out[col].map(lambda v: func(str(v)) if pd.notna(v) else v)
    return out


def apply_formatting_rule(df: pd.DataFrame, rule: FormattingRule) -> pd.DataFrame:
    """按格式化规则处理数据（数值、日期、字符串三类字段）。"""
    out = df.copy()
    numeric_cols = [c for c in df.columns if is_numeric_series(df[c])]
    date_cols = [c for c in df.columns if c not in numeric_cols and infer_field_type(df[c]) == TYPE_DATE]
    text_cols = [c for c in df.columns if c not in numeric_cols and c not in date_cols]
    if rule.number_format and numeric_cols:
        out = format_numbers(out, numeric_cols, rule.decimal_places, rule.number_format)
    if rule.date_format and date_cols:
        for col in date_cols:
            out = standardize_dates(out, col, rule.date_format)
    if rule.string_processing_mode and text_cols:
        out = process_strings(out, text_cols, rule.string_processing_mode)
    return out
