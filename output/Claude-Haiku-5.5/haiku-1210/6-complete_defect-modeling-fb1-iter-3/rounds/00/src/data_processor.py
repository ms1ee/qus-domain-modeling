"""数据格式操作与数据内容清洗模块。"""

import os
import re
import warnings
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

import pandas as pd

from analysis import compute_iqr_bounds
from data_io import detect_field_type

FILL_METHODS = ("mean", "median", "mode", "ffill", "bfill", "zero", "constant")
OUTLIER_MODES = ("mark", "clip", "nan", "median")
NUMBER_FORMATS = ("decimal", "percent", "scientific")
STRING_MODES = ("upper", "lower", "title", "trim", "remove_spaces", "filter_special")
TEXT_MARKING_MODES = ("none", "single", "double")
TRANSFORM_MODES = ("row_to_column", "column_to_row")

NUMBER_FORMAT_LABELS = {"decimal": "普通小数", "percent": "百分比", "scientific": "科学计数法"}
STRING_MODE_LABELS = {
    "upper": "转为大写", "lower": "转为小写", "title": "首字母大写",
    "trim": "去除首尾空格", "remove_spaces": "去除所有空格",
    "filter_special": "过滤特殊字符",
}


# ---------------------------------------------------------------- 辅助函数

def _require_column(df: pd.DataFrame, column: Any) -> None:
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")


def _require_numeric(series: pd.Series) -> None:
    if not pd.api.types.is_numeric_dtype(series) or pd.api.types.is_bool_dtype(series):
        raise ValueError(f"字段“{series.name}”不是数值型字段，无法执行该操作。")


def _normalize_key(value: Any) -> str:
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


# ---------------------------------------------------------------- 缺失值处理

def handle_missing_values_fill(df: pd.DataFrame, column: str, method: str) -> pd.DataFrame:
    """使用指定方法填充字段缺失值，返回填充后的新 DataFrame。

    method 可取：mean、median、mode、ffill、bfill、zero，
    或 "constant:<值>" 表示使用自定义常量填充。
    """
    _require_column(df, column)
    result = df.copy()
    series = result[column]

    if method.startswith("constant:"):
        raw = method[len("constant:"):]
        if pd.api.types.is_numeric_dtype(series):
            try:
                value: Any = float(raw)
            except ValueError as exc:
                raise ValueError("数值型字段的填充常量必须为数字。") from exc
        else:
            value = raw
        result[column] = series.fillna(value)
        return result

    if method in ("mean", "median"):
        _require_numeric(series)
        if series.dropna().empty:
            raise ValueError("该字段全部为缺失值，无法计算统计量。")
        value = series.mean() if method == "mean" else series.median()
        result[column] = series.fillna(value)
    elif method == "mode":
        modes = series.mode(dropna=True)
        if modes.empty:
            raise ValueError("该字段没有可用的众数（全部为缺失值）。")
        result[column] = series.fillna(modes.iloc[0])
    elif method == "ffill":
        result[column] = series.ffill()
    elif method == "bfill":
        result[column] = series.bfill()
    elif method == "zero":
        _require_numeric(series)
        result[column] = series.fillna(0)
    else:
        raise ValueError(f"不支持的填充方法：{method}")
    return result


def missing_value_statistics(df: pd.DataFrame) -> Dict[str, Any]:
    """缺失值统计：按字段与按记录两个维度。"""
    total = len(df)
    fields = []
    for col in df.columns:
        count = int(df[col].isna().sum())
        fields.append({
            "field": col,
            "missing_count": count,
            "missing_rate": (count / total) if total else 0.0,
        })
    row_counts = df.isna().sum(axis=1)
    records_with = int((row_counts > 0).sum())
    return {
        "total_records": total,
        "records_with_missing": records_with,
        "records_missing_rate": (records_with / total) if total else 0.0,
        "fields": fields,
        "record_missing_counts": row_counts,
    }


def delete_missing_values(df: pd.DataFrame, columns: Optional[List[Any]] = None) -> pd.DataFrame:
    """删除含缺失值的记录；columns 为空时检查全部字段。"""
    if columns:
        for col in columns:
            _require_column(df, col)
    return df.dropna(subset=columns if columns else None).reset_index(drop=True)


# ---------------------------------------------------------------- 异常值与标准化

def handle_outliers(df: pd.DataFrame, column: str, mode: str) -> pd.DataFrame:
    """异常值处理。mode: mark（新增标记列）、clip（截断到上下界）、nan（置为缺失）、median（替换为中位数）。"""
    _require_column(df, column)
    _require_numeric(df[column])
    if mode not in OUTLIER_MODES:
        raise ValueError("异常值处理方式无效。")
    lower, upper, _, _ = compute_iqr_bounds(df[column])
    numeric = pd.to_numeric(df[column], errors="coerce")
    mask = ((numeric < lower) | (numeric > upper)).fillna(False).astype(bool)
    result = df.copy()
    if mode == "mark":
        result[f"{column}_异常标记"] = mask
    elif mode == "clip":
        result[column] = numeric.clip(lower, upper)
    elif mode == "nan":
        result[column] = numeric.mask(mask)
    else:
        result[column] = numeric.mask(mask, numeric.median())
    return result


def zscore_normalize(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """Z-score 标准化，新增列 "<字段>_zscore"。"""
    _require_column(df, column)
    _require_numeric(df[column])
    values = df[column].astype(float)
    mean = values.mean()
    std = values.std(ddof=1)
    if pd.isna(std) or std == 0:
        raise ValueError("字段标准差为 0 或样本不足，无法进行 Z-score 标准化。")
    result = df.copy()
    result[f"{column}_zscore"] = (values - mean) / std
    return result


# ---------------------------------------------------------------- 格式化

def load_mapping_table(path: str) -> Dict[str, str]:
    """读取映射表（.xlsx/.xls/.csv），第一列为原值，第二列为新值。"""
    if not os.path.isfile(path):
        raise FileNotFoundError(f"映射表文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext == ".csv":
        table = None
        for encoding in ("utf-8-sig", "gbk"):
            try:
                table = pd.read_csv(path, dtype=str, encoding=encoding)
                break
            except UnicodeDecodeError:
                continue
        if table is None:
            raise ValueError("无法识别映射表文件的编码。")
    elif ext in (".xlsx", ".xls"):
        table = pd.read_excel(path, dtype=str)
    else:
        raise ValueError("映射表仅支持 .xlsx、.xls 或 .csv 格式。")
    if table.shape[1] < 2:
        raise ValueError("映射表至少需要两列：第一列为原值，第二列为新值。")
    mapping: Dict[str, str] = {}
    for old, new in zip(table.iloc[:, 0], table.iloc[:, 1]):
        if pd.isna(old):
            continue
        mapping[_normalize_key(old)] = "" if pd.isna(new) else str(new).strip()
    if not mapping:
        raise ValueError("映射表中没有有效的映射关系。")
    return mapping


def apply_enum_mapping(df: pd.DataFrame, column: str, mapping: Dict[str, str]) -> pd.DataFrame:
    """枚举值替换：按映射表将字段中的原值替换为新值，未匹配的值保持不变。"""
    _require_column(df, column)
    normalized = {_normalize_key(k): v for k, v in mapping.items()}
    result = df.copy()
    result[column] = result[column].map(
        lambda v: v if pd.isna(v) else normalized.get(_normalize_key(v), v)
    )
    return result


def format_numeric(df: pd.DataFrame, column: str, decimal_places: int = 2,
                   number_format: str = "decimal") -> pd.DataFrame:
    """数值格式化：普通小数（四舍五入）、百分比、科学计数法。"""
    _require_column(df, column)
    _require_numeric(df[column])
    if not 0 <= decimal_places <= 10:
        raise ValueError("小数位数必须在 0 到 10 之间。")
    if number_format not in NUMBER_FORMATS:
        raise ValueError("数值格式类型无效。")
    result = df.copy()
    series = result[column]
    if number_format == "decimal":
        result[column] = series.round(decimal_places)
    elif number_format == "percent":
        result[column] = series.map(
            lambda v: f"{v * 100:.{decimal_places}f}%" if pd.notna(v) else v
        )
    else:
        result[column] = series.map(
            lambda v: f"{v:.{decimal_places}e}" if pd.notna(v) else v
        )
    return result


def standardize_dates(df: pd.DataFrame, column: str, date_format: str = "%Y-%m-%d") -> pd.DataFrame:
    """日期标准化：无法识别的日期置为空值，其余按 date_format 输出。"""
    _require_column(df, column)
    result = df.copy()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(result[column], errors="coerce")
    result[column] = parsed.dt.strftime(date_format)
    return result


def process_strings(df: pd.DataFrame, column: str, mode: str) -> pd.DataFrame:
    """字符串处理：大小写转换、空格去除、特殊字符过滤。"""
    _require_column(df, column)
    if mode not in STRING_MODES:
        raise ValueError("字符串处理模式无效。")
    funcs = {
        "upper": lambda t: t.upper(),
        "lower": lambda t: t.lower(),
        "title": lambda t: t.title(),
        "trim": lambda t: t.strip(),
        "remove_spaces": lambda t: re.sub(r"\s+", "", t),
        "filter_special": lambda t: re.sub(r"[^\w]", "", t),
    }
    func = funcs[mode]
    result = df.copy()
    result[column] = result[column].map(lambda v: v if pd.isna(v) else func(str(v)))
    return result


@dataclass
class FormattingRule:
    """格式化规则：用于导出时统一应用。columns 为 None 表示作用于全部字段。"""
    decimal_places: Optional[int] = None
    number_format: Optional[str] = None
    date_format: Optional[str] = None
    string_mode: Optional[str] = None
    columns: Optional[List[Any]] = None

    def is_empty(self) -> bool:
        return (self.decimal_places is None and self.number_format is None
                and self.date_format is None and self.string_mode is None)

    def describe(self) -> str:
        if self.is_empty():
            return "未配置任何格式化规则。"
        parts = []
        if self.decimal_places is not None:
            parts.append(f"小数位数：{self.decimal_places}")
        if self.number_format:
            parts.append(f"数值格式：{NUMBER_FORMAT_LABELS.get(self.number_format, self.number_format)}")
        if self.date_format:
            parts.append(f"日期格式：{self.date_format}")
        if self.string_mode:
            parts.append(f"字符串处理：{STRING_MODE_LABELS.get(self.string_mode, self.string_mode)}")
        scope = "全部字段" if self.columns is None else "、".join(str(c) for c in self.columns)
        parts.append(f"作用字段：{scope}")
        return "；".join(parts)


def apply_formatting_rule(df: pd.DataFrame, rule: FormattingRule) -> pd.DataFrame:
    """按格式化规则处理 DataFrame（日期、数值、字符串三类）。"""
    result = df.copy()
    targets = list(result.columns) if rule.columns is None else list(rule.columns)
    for col in targets:
        if col not in result.columns:
            continue
        series = result[col]
        if rule.date_format and series.dtype == object and detect_field_type(series) == "date":
            result = standardize_dates(result, col, rule.date_format)
            continue
        if (pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)
                and (rule.number_format or rule.decimal_places is not None)):
            places = rule.decimal_places if rule.decimal_places is not None else 2
            result = format_numeric(result, col, places, rule.number_format or "decimal")
            continue
        if rule.string_mode and series.dtype == object:
            result = process_strings(result, col, rule.string_mode)
    return result


# ---------------------------------------------------------------- 行列转换

@dataclass
class TransformationConfig:
    """行列转换配置。

    delimiter：多个值之间的分隔符；connector：键与值、字段名与值之间的连接符；
    prefix/suffix：包裹每个值的前后缀；text_marking：行转列逐行模式下的文本标记。
    """
    mode: str = "column_to_row"
    delimiter: str = ","
    connector: str = ":"
    prefix: str = ""
    suffix: str = ""
    text_marking: str = "none"


def mark_text(text: str, mode: str) -> str:
    """文本标记：单引号、双引号或不加标记。"""
    if mode == "none":
        return text
    if mode == "single":
        return f"'{text}'"
    if mode == "double":
        return f"\"{text}\""
    raise ValueError("文本标记模式无效。")


def _format_value(value: Any) -> str:
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def _wrap_item(value: Any, config: TransformationConfig, marking: bool) -> str:
    text = _format_value(value)
    if marking:
        text = mark_text(text, config.text_marking)
    return f"{config.prefix}{text}{config.suffix}"


def row_to_column(df: pd.DataFrame, key_column: Any, value_column: Any,
                  config: TransformationConfig) -> pd.DataFrame:
    """行转列：按关键字段聚合，每个关键字段输出一行文本。

    输出格式：关键字段值 + 连接符 + 值1 + 分隔符 + 值2 ...
    """
    _require_column(df, key_column)
    _require_column(df, value_column)
    subset = df[[key_column, value_column]].dropna(subset=[value_column])
    rows = []
    for key, group in subset.groupby(key_column, sort=False):
        items = [_wrap_item(v, config, marking=False) for v in group[value_column]]
        joined = config.delimiter.join(items)
        rows.append({"转换结果": f"{key}{config.connector}{joined}"})
    return pd.DataFrame(rows, columns=["转换结果"])


def column_to_row(df: pd.DataFrame, columns: List[Any], config: TransformationConfig) -> pd.DataFrame:
    """列转行（逐行模式）：每条记录输出一行文本。

    输出格式：字段名 + 连接符 + 值（可加前后缀与文本标记），字段之间用分隔符连接。
    """
    for col in columns:
        _require_column(df, col)
    rows = []
    for _, record in df[columns].iterrows():
        parts = []
        for col in columns:
            value = record[col]
            if pd.isna(value):
                continue
            parts.append(f"{col}{config.connector}{_wrap_item(value, config, marking=True)}")
        rows.append({"转换结果": config.delimiter.join(parts)})
    return pd.DataFrame(rows, columns=["转换结果"])
