"""数据格式操作与数据清洗模块：行列转换、格式化、缺失值与异常值处理、标准化。"""
import os
import re
import warnings
from dataclasses import dataclass, field

import pandas as pd

from analysis import CATEGORICAL, DATE, NUMERICAL, detect_field_type, iqr_bounds

DELIMITER_OPTIONS = {"逗号": ",", "分号": ";", "竖线": "|", "制表符": "\t", "空格": " ", "换行": "\n"}
TEXT_MARK_OPTIONS = {"无标记": "none", "单引号": "single", "双引号": "double"}
DATE_FORMAT_OPTIONS = {
    "YYYY-MM-DD": "%Y-%m-%d",
    "YYYY/MM/DD": "%Y/%m/%d",
    "YYYY年MM月DD日": "%Y年%m月%d日",
    "YYYYMMDD": "%Y%m%d",
}
STRING_MODE_OPTIONS = {
    "转大写": "upper",
    "转小写": "lower",
    "首字母大写": "title",
    "去除首尾空格": "strip",
    "去除所有空格": "remove_spaces",
    "过滤特殊字符": "filter_special",
}
OUTLIER_ACTIONS = ("mark", "clip", "nan", "median")
STRING_MODES = tuple(STRING_MODE_OPTIONS.values())


def _ensure_column(df: pd.DataFrame, column) -> None:
    if column not in df.columns:
        raise ValueError(f"字段 '{column}' 不存在")


def _to_text(value) -> str:
    if pd.isna(value):
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def _mark(value: str, mode: str) -> str:
    if mode == "none":
        return value
    if mode == "single":
        return f"'{value}'"
    if mode == "double":
        return f'"{value}"'
    raise ValueError("文本标记方式无效")


# ---------------- 行列转换 ----------------

def row_to_column(df: pd.DataFrame, key_column, value_column, delimiter: str = ",",
                  connector: str = "", prefix: str = "", suffix: str = "") -> pd.DataFrame:
    """行转列：按关键字段聚合值字段，值之间使用分隔符连接，并可添加连接符、前缀与后缀。"""
    _ensure_column(df, key_column)
    _ensure_column(df, value_column)
    if key_column == value_column:
        raise ValueError("关键字段与值字段不能相同")
    rows = []
    for key, group in df.groupby(key_column, sort=False, dropna=False):
        items = [f"{prefix}{_to_text(v)}{suffix}" for v in group[value_column] if not pd.isna(v)]
        aggregated = delimiter.join(items)
        rows.append({
            key_column: key,
            "聚合结果": aggregated,
            "组合文本": f"{_to_text(key)}{connector}{aggregated}",
        })
    return pd.DataFrame(rows, columns=[key_column, "聚合结果", "组合文本"])


def column_to_row(df: pd.DataFrame, columns, delimiter: str = ",", connector: str = "",
                  prefix: str = "", suffix: str = "", mark_mode: str = "none") -> pd.DataFrame:
    """列转行（逐行模式）：每条记录生成一行文本，字段名与值之间使用连接符，值可按选择添加引号标记。"""
    columns = list(columns)
    if not columns:
        raise ValueError("请至少选择一个字段")
    for column in columns:
        _ensure_column(df, column)
    rows = []
    for position, (_, record) in enumerate(df[columns].iterrows(), start=1):
        items = []
        for column in columns:
            text = _mark(_to_text(record[column]), mark_mode)
            items.append(f"{prefix}{column}{connector}{text}{suffix}")
        rows.append({"行号": position, "文本": delimiter.join(items)})
    return pd.DataFrame(rows, columns=["行号", "文本"])


# ---------------- 枚举值替换与格式化 ----------------

def load_mapping_table(path: str) -> dict:
    """读取映射表（csv/xlsx/xls），第一列为源值，第二列为目标值。"""
    cleaned = path.strip().strip('"')
    if not os.path.isfile(cleaned):
        raise ValueError(f"映射表文件不存在：{cleaned}")
    ext = os.path.splitext(cleaned)[1].lower()
    try:
        if ext == ".csv":
            table = pd.read_csv(cleaned, dtype=str)
        elif ext in (".xlsx", ".xls"):
            table = pd.read_excel(cleaned, dtype=str)
        else:
            raise ValueError("映射表仅支持 csv、xlsx、xls 格式")
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError(f"读取映射表失败：{exc}") from exc
    if table.shape[1] < 2:
        raise ValueError("映射表至少需要两列：源值、目标值")
    table = table.iloc[:, :2].dropna()
    mapping = {str(src).strip(): str(dst) for src, dst in zip(table.iloc[:, 0], table.iloc[:, 1])}
    if not mapping:
        raise ValueError("映射表没有有效条目")
    return mapping


def replace_enum_values(df: pd.DataFrame, column, mapping: dict) -> pd.DataFrame:
    _ensure_column(df, column)
    out = df.copy()
    out[column] = out[column].map(
        lambda v: v if pd.isna(v) else mapping.get(_to_text(v).strip(), v)
    )
    return out


def format_numeric(df: pd.DataFrame, column, decimal_places: int = 2,
                   percentage: bool = False, scientific: bool = False) -> pd.DataFrame:
    _ensure_column(df, column)
    if decimal_places < 0:
        raise ValueError("小数位数不能为负数")
    numeric = pd.to_numeric(df[column], errors="coerce")

    def fmt(x):
        if pd.isna(x):
            return None
        value = x * 100 if percentage else x
        text = f"{value:.{decimal_places}e}" if scientific else f"{value:.{decimal_places}f}"
        return text + "%" if percentage else text

    out = df.copy()
    out[column] = numeric.apply(fmt)
    return out


def standardize_dates(df: pd.DataFrame, column, date_format: str = "%Y-%m-%d") -> pd.DataFrame:
    _ensure_column(df, column)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(df[column], errors="coerce")
    formatted = parsed.dt.strftime(date_format)
    out = df.copy()
    out[column] = formatted.where(parsed.notna(), df[column])
    return out


def process_strings(df: pd.DataFrame, column, mode: str) -> pd.DataFrame:
    _ensure_column(df, column)
    if mode not in STRING_MODES:
        raise ValueError("字符串处理方式无效")

    def convert(value):
        if pd.isna(value):
            return value
        text = str(value)
        if mode == "upper":
            return text.upper()
        if mode == "lower":
            return text.lower()
        if mode == "title":
            return text.title()
        if mode == "strip":
            return text.strip()
        if mode == "remove_spaces":
            return re.sub(r"\s+", "", text)
        return re.sub(r"[^\w\s]", "", text)

    out = df.copy()
    out[column] = df[column].map(convert)
    return out


# ---------------- 格式规则 ----------------

@dataclass
class FormattingRule:
    decimal_places: int | None = 2
    percentage: bool = False
    scientific: bool = False
    date_format: str = "%Y-%m-%d"
    string_mode: str | None = None
    mapping: dict = field(default_factory=dict)
    mapping_column: str | None = None


def apply_formatting_rule(df: pd.DataFrame, rule: FormattingRule) -> pd.DataFrame:
    """按格式规则处理数据：映射替换、数值格式化、日期标准化与字符串处理。"""
    types = {column: detect_field_type(df[column]) for column in df.columns}
    out = df.copy()
    for column in df.columns:
        if rule.mapping and column == rule.mapping_column:
            out = replace_enum_values(out, column, rule.mapping)
        elif types[column] == NUMERICAL and rule.decimal_places is not None:
            out = format_numeric(out, column, rule.decimal_places, rule.percentage, rule.scientific)
        elif types[column] == DATE:
            out = standardize_dates(out, column, rule.date_format)
        elif rule.string_mode and types[column] == CATEGORICAL:
            out = process_strings(out, column, rule.string_mode)
    return out


# ---------------- 缺失值处理 ----------------

def missing_statistics(df: pd.DataFrame) -> tuple:
    """返回字段维度缺失统计表与记录维度缺失统计摘要。"""
    per_field = pd.DataFrame({
        "字段名": [str(c) for c in df.columns],
        "缺失数": df.isna().sum().values,
        "缺失率": df.isna().mean().values,
    })
    per_record = df.isna().sum(axis=1)
    total = len(df)
    summary = {
        "总记录数": total,
        "含缺失值记录数": int((per_record > 0).sum()),
        "记录缺失率": float((per_record > 0).mean()) if total else 0.0,
    }
    return per_field, summary


def delete_missing_rows(df: pd.DataFrame, columns=None) -> pd.DataFrame:
    if columns is not None:
        for column in columns:
            _ensure_column(df, column)
    return df.dropna(subset=columns)


def handle_missing_values_fill(df, column, method) -> pd.DataFrame:
    """缺失值填充。method 可选：mean、median、mode、ffill、bfill、constant:<值>。"""
    _ensure_column(df, column)
    out = df.copy()
    series = out[column]
    if method in ("mean", "median"):
        numeric = pd.to_numeric(series, errors="coerce")
        if numeric.dropna().empty:
            raise ValueError("该字段没有有效数值，无法使用均值或中位数填充")
        fill_value = numeric.mean() if method == "mean" else numeric.median()
        out[column] = numeric.fillna(fill_value)
    elif method == "mode":
        modes = series.dropna().mode()
        if modes.empty:
            raise ValueError("该字段全部为缺失值，无法计算众数")
        out[column] = series.fillna(modes.iloc[0])
    elif method == "ffill":
        out[column] = series.ffill()
    elif method == "bfill":
        out[column] = series.bfill()
    elif isinstance(method, str) and method.startswith("constant:"):
        raw = method[len("constant:"):]
        if pd.api.types.is_numeric_dtype(series):
            try:
                value = float(raw)
            except ValueError as exc:
                raise ValueError("数值字段的常量填充值必须为数字") from exc
        else:
            value = raw
        out[column] = series.fillna(value)
    else:
        raise ValueError("不支持的填充方法，可选：mean、median、mode、ffill、bfill、constant:<值>")
    return out


# ---------------- 异常值处理与标准化 ----------------

def handle_outliers(df: pd.DataFrame, column, action: str) -> pd.DataFrame:
    """异常值处理：mark 标记、clip 截断至边界、nan 置空、median 替换为中位数。"""
    _ensure_column(df, column)
    if action not in OUTLIER_ACTIONS:
        raise ValueError("异常值处理方式无效")
    lower, upper = iqr_bounds(df, column)
    out = df.copy()
    numeric = pd.to_numeric(out[column], errors="coerce")
    mask = (numeric < lower) | (numeric > upper)
    if action == "mark":
        out[f"{column}_是否异常"] = mask.map({True: "是", False: "否"})
    elif action == "clip":
        out[column] = numeric.clip(lower, upper)
    elif action == "nan":
        out[column] = numeric.mask(mask)
    else:
        median = numeric[~mask].median()
        out[column] = numeric.mask(mask, median)
    return out


def zscore_normalize(df: pd.DataFrame, column) -> pd.DataFrame:
    """Z-score 标准化：新增 <字段>_zscore 列，z = (x - 均值) / 标准差。"""
    _ensure_column(df, column)
    numeric = pd.to_numeric(df[column], errors="coerce")
    mean = numeric.mean()
    std = numeric.std()
    out = df.copy()
    if pd.isna(std) or std == 0:
        out[f"{column}_zscore"] = numeric * 0.0
    else:
        out[f"{column}_zscore"] = (numeric - mean) / std
    return out
