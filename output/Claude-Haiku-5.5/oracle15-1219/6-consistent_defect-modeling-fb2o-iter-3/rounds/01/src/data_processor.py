"""数据处理：缺失值处理、异常值处理、Z-score 转换、格式化、行列转换、拆分与导出。"""
import codecs
import os
import re
import warnings
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from analysis import compute_iqr_bounds, iqr_outlier_mask, zscore_values
from data_loader import infer_data_type, is_numeric_field, to_numeric_series
from state import safe_file_part, unique_path

FILL_METHODS = ("mean", "median", "mode")
NUMERIC_ONLY_FILL_METHODS = ("mean", "median")
NUMBER_FORMATS = ("decimal", "percent", "scientific")
DATE_FORMATS = {"iso_date": "%Y-%m-%d", "iso_datetime": "%Y-%m-%dT%H:%M:%S"}
STRING_TRANSFORMS = {
    "upper": lambda t: t.upper(),
    "lower": lambda t: t.lower(),
    "title": lambda t: t.title(),
    "trim": lambda t: t.strip(),
    "remove_spaces": lambda t: re.sub(r"\s+", "", t),
    "filter_special": lambda t: re.sub(r"[^\w\s]", "", t),
}
OUTLIER_MODES = ("mark", "clip", "null")
EXCEL_SHEET_MAX_LEN = 31
NULL_GROUP_LABEL = "空值"


def _check_column(df: pd.DataFrame, column: str) -> None:
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")


def _check_numeric(df: pd.DataFrame, column: str) -> None:
    _check_column(df, column)
    if not is_numeric_field(df[column]):
        raise ValueError(f"字段 {column} 不是数值字段。")


# ---------------------------------------------------------------- 缺失值

def missing_statistics(df: pd.DataFrame) -> dict:
    """按记录维度统计缺失情况（含至少一个缺失值的记录）。"""
    total = int(len(df))
    missing = int(df.isna().any(axis=1).sum()) if total else 0
    return {
        "totalRecords": total,
        "missingRecordCount": missing,
        "missingRatio": float(missing / total) if total else 0.0,
    }


def drop_missing_records(df: pd.DataFrame, columns: Optional[List[str]] = None) -> pd.DataFrame:
    """删除含缺失值的记录；columns 为空时判断全部字段。"""
    if columns:
        for col in columns:
            _check_column(df, col)
    return df.dropna(subset=columns if columns else None).reset_index(drop=True)


def handle_missing_values_fill(df, column, method):
    """使用均值、中位数或众数填充缺失值，返回新的 DataFrame。

    均值与中位数仅适用于数值字段；众数适用于任意字段（取出现次数最多的值，
    次数相同时取先出现的值）。
    """
    _check_column(df, column)
    method_key = str(method).strip().lower()
    if method_key not in FILL_METHODS:
        raise ValueError("填充方式必须为 mean / median / mode。")

    result = df.copy()
    if method_key == "mode":
        non_null = df[column].dropna()
        if non_null.empty:
            raise ValueError(f"字段 {column} 没有有效值，无法计算众数。")
        fill_value = non_null.value_counts().index[0]
        result[column] = df[column].fillna(fill_value)
        return result

    _check_numeric(df, column)
    values = to_numeric_series(df[column])
    if values.dropna().empty:
        raise ValueError(f"字段 {column} 没有有效数值，无法计算填充值。")
    if method_key == "mean":
        fill_value = values.mean()
    else:
        fill_value = values.median()
    result[column] = values.fillna(fill_value)
    return result


def fill_missing_with_value(df: pd.DataFrame, column: str, value) -> pd.DataFrame:
    """使用自定义数值填充数值字段的缺失值。"""
    _check_numeric(df, column)
    try:
        fill_value = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError("自定义填充值必须为数值。") from exc
    result = df.copy()
    result[column] = to_numeric_series(df[column]).fillna(fill_value)
    return result


# ---------------------------------------------------------------- 异常值

def handle_outliers(df: pd.DataFrame, column: str, mode: str):
    """IQR 异常值处理。

    mode: mark（新增异常标记列）/ clip（替换为 IQR 边界值）/ null（替换为空值）。
    返回 (处理后的 DataFrame, 异常值数量)。
    """
    if mode not in OUTLIER_MODES:
        raise ValueError("异常值处理方式必须为 mark / clip / null。")
    _check_numeric(df, column)
    mask = iqr_outlier_mask(df, column)
    _, _, lower, upper = compute_iqr_bounds(df, column)
    values = to_numeric_series(df[column])
    result = df.copy()
    if mode == "mark":
        result[f"{column}_IQR异常"] = mask.values
    elif mode == "clip":
        result[column] = values.clip(lower, upper)
    else:
        result[column] = values.mask(mask)
    return result, int(mask.sum())


def apply_zscore_conversion(df: pd.DataFrame, column: str, threshold: float):
    """Z-score 标准化，新增 *_zscore 列及 *_Z异常 标记列。返回 (DataFrame, 异常数量)。"""
    if threshold <= 0:
        raise ValueError("Z-score 阈值必须大于 0。")
    _check_numeric(df, column)
    z = zscore_values(df, column)
    result = df.copy()
    result[f"{column}_zscore"] = z
    flag = (z.abs() > threshold).fillna(False).astype(bool)
    result[f"{column}_Z异常"] = flag.values
    return result, int(flag.sum())


# ---------------------------------------------------------------- 格式化

@dataclass
class FormattingRule:
    """格式化规则：按字段记录已配置的格式化设置，供导出时复用。"""
    number_settings: Dict[str, Tuple[int, str]] = field(default_factory=dict)
    date_settings: Dict[str, str] = field(default_factory=dict)
    string_settings: Dict[str, str] = field(default_factory=dict)
    value_mappings: Dict[str, Dict[str, str]] = field(default_factory=dict)

    def is_empty(self) -> bool:
        return not (self.number_settings or self.date_settings
                    or self.string_settings or self.value_mappings)


def apply_value_mapping(df: pd.DataFrame, column: str, mapping: Dict[str, str]) -> pd.DataFrame:
    """枚举值替换：按 原值=新值 映射替换字段取值。"""
    _check_column(df, column)
    if not mapping:
        raise ValueError("映射关系不能为空。")
    result = df.copy()
    result[column] = df[column].map(lambda v: v if pd.isna(v) else mapping.get(str(v), v))
    return result


def apply_number_format(df: pd.DataFrame, column: str, decimal_places: int, number_format: str) -> pd.DataFrame:
    """数值格式化：decimal（小数位）/ percent（百分比）/ scientific（科学计数法）。"""
    _check_numeric(df, column)
    if not isinstance(decimal_places, int) or not 0 <= decimal_places <= 10:
        raise ValueError("小数位数必须为 0-10 之间的整数。")
    if number_format not in NUMBER_FORMATS:
        raise ValueError("数值格式必须为 decimal / percent / scientific。")
    values = to_numeric_series(df[column])
    result = df.copy()
    if number_format == "decimal":
        result[column] = values.round(decimal_places)
        return result

    def _format(v):
        if pd.isna(v):
            return np.nan
        if number_format == "percent":
            return f"{v * 100:.{decimal_places}f}%"
        return f"{v:.{decimal_places}e}"

    result[column] = values.map(_format)
    return result


def apply_date_standardization(df: pd.DataFrame, column: str, date_format: str) -> pd.DataFrame:
    """日期标准化，仅支持 ISO 8601 格式；无法识别的值保持原样。"""
    _check_column(df, column)
    if date_format not in DATE_FORMATS:
        raise ValueError("日期格式必须为 iso_date / iso_datetime。")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(df[column], errors="coerce")
    if parsed.notna().sum() == 0:
        raise ValueError(f"字段 {column} 中没有可识别的日期值。")
    formatted = parsed.dt.strftime(DATE_FORMATS[date_format])
    result = df.copy()
    result[column] = formatted.where(parsed.notna(), df[column])
    return result


def apply_string_processing(df: pd.DataFrame, column: str, mode: str) -> pd.DataFrame:
    """字符串处理：大小写转换、空格去除、特殊字符过滤。"""
    _check_column(df, column)
    if mode not in STRING_TRANSFORMS:
        raise ValueError("字符串处理方式无效。")
    transform = STRING_TRANSFORMS[mode]
    result = df.copy()
    result[column] = df[column].map(lambda v: v if pd.isna(v) else transform(str(v)))
    return result


def apply_formatting_rule(df: pd.DataFrame, rule: FormattingRule) -> pd.DataFrame:
    """按格式化规则处理 DataFrame，返回新对象。"""
    result = df.copy()
    for column, mapping in rule.value_mappings.items():
        if column in result.columns and mapping:
            result = apply_value_mapping(result, column, mapping)
    for column, (places, number_format) in rule.number_settings.items():
        if column in result.columns and is_numeric_field(result[column]):
            result = apply_number_format(result, column, places, number_format)
    for column, date_format in rule.date_settings.items():
        if column in result.columns and infer_data_type(result[column]) == "date":
            result = apply_date_standardization(result, column, date_format)
    for column, mode in rule.string_settings.items():
        if column in result.columns:
            result = apply_string_processing(result, column, mode)
    return result


# ---------------------------------------------------------------- 行列转换

def _cell_text(value) -> str:
    return "" if pd.isna(value) else str(value)


def _wrap_item(value, prefix: str, suffix: str, qualifier: str = "") -> str:
    return f"{prefix}{qualifier}{_cell_text(value)}{qualifier}{suffix}"


def row_to_column(df: pd.DataFrame, aggregation_key: str, value_column: str, delimiter: str,
                  connector: str = "", prefix: str = "", suffix: str = "") -> pd.DataFrame:
    """行转列：按聚合字段分组，将同组值用分隔符(+连接符)拼接为一个单元格。"""
    _check_column(df, aggregation_key)
    _check_column(df, value_column)
    separator = delimiter + connector
    rows = []
    for key, group in df.groupby(aggregation_key, sort=False, dropna=False):
        items = [_wrap_item(v, prefix, suffix) for v in group[value_column]]
        rows.append({aggregation_key: key, value_column: separator.join(items)})
    return pd.DataFrame(rows, columns=[aggregation_key, value_column])


def column_to_row(df: pd.DataFrame, columns: List[str], qualifier: str = "",
                  connector: str = "", prefix: str = "", suffix: str = "") -> pd.DataFrame:
    """列转行（逐行模式）：每条记录的所选字段以逗号拼接为一行文本，可加文本标记。"""
    for col in columns:
        _check_column(df, col)
    separator = "," + connector
    result = []
    for _, row in df[columns].iterrows():
        items = [_wrap_item(v, prefix, suffix, qualifier) for v in row.tolist()]
        result.append(separator.join(items))
    return pd.DataFrame({"转换结果": result})


# ---------------------------------------------------------------- 拆分与导出

def make_legal_sheet_name(name) -> str:
    """将字段值转换为合法的 Excel 工作表名（去除非法字符，限制 31 字符）。"""
    text = re.sub(r"[\[\]:*?/\\]", "_", str(name)).strip().strip("'")
    return text[:EXCEL_SHEET_MAX_LEN].strip() or "Sheet"


def _key_text(value) -> str:
    if pd.isna(value):
        return NULL_GROUP_LABEL
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def split_by_field(df: pd.DataFrame, field_name: str) -> Dict[str, pd.DataFrame]:
    """按字段取值拆分数据，返回 {字段值: 子数据集}。"""
    _check_column(df, field_name)
    keys = df[field_name].map(_key_text)
    groups = {}
    for key, sub in df.groupby(keys, sort=False):
        groups[str(key)] = sub.copy()
    return groups


def export_split_excel(groups: Dict[str, pd.DataFrame], output_dir: str, base_name: str,
                       rule: Optional[FormattingRule] = None) -> List[str]:
    """每个拆分组输出一个独立 Excel 文件，工作表名使用合法化后的字段值。"""
    os.makedirs(output_dir, exist_ok=True)
    paths = []
    for key, sub in groups.items():
        data = apply_formatting_rule(sub, rule) if rule is not None else sub
        sheet_name = make_legal_sheet_name(key)
        file_name = f"{safe_file_part(base_name)}_{safe_file_part(key)}.xlsx"
        path = unique_path(os.path.join(output_dir, file_name))
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            data.to_excel(writer, sheet_name=sheet_name, index=False)
        paths.append(path)
    return paths


def validate_encoding(encoding: str) -> str:
    try:
        codecs.lookup(encoding)
    except LookupError as exc:
        raise ValueError(f"不支持的编码：{encoding}") from exc
    return encoding


def export_split_csv(groups: Dict[str, pd.DataFrame], output_dir: str, base_name: str,
                     delimiter: str = ",", encoding: str = "utf-8-sig",
                     rule: Optional[FormattingRule] = None) -> List[str]:
    """批量导出 CSV，每个拆分组一个文件，需指定分隔符与编码。"""
    validate_encoding(encoding)
    if len(delimiter) != 1:
        raise ValueError("CSV 分隔符必须为单个字符。")
    os.makedirs(output_dir, exist_ok=True)
    paths = []
    for key, sub in groups.items():
        data = apply_formatting_rule(sub, rule) if rule is not None else sub
        file_name = f"{safe_file_part(base_name)}_{safe_file_part(key)}.csv"
        path = unique_path(os.path.join(output_dir, file_name))
        data.to_csv(path, index=False, sep=delimiter, encoding=encoding)
        paths.append(path)
    return paths
