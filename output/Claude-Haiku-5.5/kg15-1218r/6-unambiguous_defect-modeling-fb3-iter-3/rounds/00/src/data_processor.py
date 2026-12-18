"""数据格式操作、格式化规则与缺失值处理模块。"""
import re
import warnings
from dataclasses import dataclass, field
from typing import Optional

import numpy as np
import pandas as pd

DELIMITER_CANDIDATES = (",", ";", " ", "\t")
DELIMITER_LABELS = {",": "逗号", ";": "分号", " ": "空格", "\t": "制表符"}
TEXT_MARKING_MODES = {
    "none": "不加标记",
    "double": "双引号 \"文本\"",
    "single": "单引号 '文本'",
    "text_only": "仅对非数值文本加双引号",
    "bracket": "方括号 [文本]",
}
STRING_MODES = {
    "upper": "转大写",
    "lower": "转小写",
    "title": "首字母大写",
    "trim": "去除首尾空格并合并多余空格",
    "remove_spaces": "去除所有空白字符",
    "filter_special": "过滤特殊字符（保留字母、数字、汉字、空格）",
}
NUMBER_FORMATS = {
    "fixed": "定点小数",
    "percent": "百分比（如 0.256 显示为 25.60%）",
    "scientific": "科学计数法",
}
DATE_FORMAT_OPTIONS = [
    ("%Y-%m-%d", "ISO 8601 日期（YYYY-MM-DD）"),
    ("%Y-%m-%dT%H:%M:%S", "ISO 8601 日期时间（YYYY-MM-DDTHH:MM:SS）"),
    ("%Y/%m/%d", "YYYY/MM/DD"),
    ("%d/%m/%Y", "DD/MM/YYYY"),
    ("%Y年%m月%d日", "中文格式（YYYY年MM月DD日）"),
]
MISSING_FILL_METHODS = ("mean", "median", "mode", "ffill", "bfill", "constant")
MAPPING_EXTENSIONS = (".csv", ".xlsx", ".xls")


def _check_columns(df, columns):
    missing = [str(c) for c in columns if c not in df.columns]
    if missing:
        raise KeyError(f"字段不存在：{'、'.join(missing)}")


def _to_text(value):
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def _is_number_text(text):
    try:
        float(text)
        return True
    except ValueError:
        return False


# ---------------------------------------------------------------------------
# 行列转换
# ---------------------------------------------------------------------------

def row_to_column(df, key_column, value_columns, prefix="", suffix="", connector=None):
    """行转列：按聚合键合并记录。

    connector 为 None 时，每个值字段展开为 字段_1、字段_2 ... 多列；
    否则将同键的值加前后缀后用连接符合并为单列（列名保持原字段名）。
    """
    value_columns = list(value_columns)
    _check_columns(df, [key_column] + value_columns)
    if not value_columns:
        raise ValueError("请至少选择一个值字段。")
    if key_column in value_columns:
        raise ValueError("聚合键字段不能同时作为值字段。")

    max_counts = {c: 0 for c in value_columns}
    records = []
    for key, sub in df.groupby(key_column, sort=False, dropna=False):
        row = {key_column: key}
        for col in value_columns:
            items = [f"{prefix}{_to_text(v)}{suffix}" for v in sub[col] if pd.notna(v)]
            max_counts[col] = max(max_counts[col], len(items))
            if connector is not None:
                row[col] = connector.join(items)
            else:
                for i, item in enumerate(items, 1):
                    row[f"{col}_{i}"] = item
        records.append(row)

    if connector is not None:
        columns = [key_column] + value_columns
    else:
        columns = [key_column] + [
            f"{c}_{i}" for c in value_columns for i in range(1, max_counts[c] + 1)
        ]
    return pd.DataFrame(records, columns=columns)


def detect_delimiter(series):
    """自动识别分隔符：统计各候选分隔符出现次数，取最多者。"""
    counts = {d: 0 for d in DELIMITER_CANDIDATES}
    for value in series.dropna().astype(str):
        for d in DELIMITER_CANDIDATES:
            counts[d] += value.count(d)
    best = max(DELIMITER_CANDIDATES, key=lambda d: counts[d])
    if counts[best] == 0:
        raise ValueError("无法自动识别分隔符（未发现逗号、分号、空格或制表符），请手动指定。")
    return best


def split_items(text, delimiter):
    parts = re.split(re.escape(delimiter), text)
    return [p.strip() for p in parts if p.strip()]


def apply_text_marking(text, mode, raw_item):
    """按文本标记模式包裹文本。"""
    if mode == "none":
        return text
    if mode == "double":
        return f'"{text}"'
    if mode == "single":
        return f"'{text}'"
    if mode == "bracket":
        return f"[{text}]"
    if mode == "text_only":
        return text if _is_number_text(raw_item) else f'"{text}"'
    raise ValueError(f"不支持的文本标记模式：{mode}")


def column_to_row(df, column, delimiter=None, prefix="", suffix="",
                  text_marking="none", connector=None):
    """列转行：按分隔符拆分单元格，每个拆分项生成一行。

    delimiter 为 None 时自动识别。connector 不为 None 时，额外新增
    「字段_合并」列，内容为该原始单元格各项（加前后缀与标记后）以连接符拼接的结果。
    """
    _check_columns(df, [column])
    if text_marking not in TEXT_MARKING_MODES:
        raise ValueError(f"不支持的文本标记模式：{text_marking}")
    if delimiter is None:
        delimiter = detect_delimiter(df[column])
    elif delimiter not in DELIMITER_LABELS:
        raise ValueError("不支持的分隔符。")

    merged_col = f"{column}_合并"
    rows = []
    for _, row in df.iterrows():
        base = row.to_dict()
        cell = row[column]
        items = [] if pd.isna(cell) else split_items(_to_text(cell), delimiter)
        formatted = [
            apply_text_marking(f"{prefix}{item}{suffix}", text_marking, item)
            for item in items
        ]
        merged = connector.join(formatted) if connector is not None else None
        if not formatted:
            new_row = dict(base)
            new_row[column] = np.nan
            if connector is not None:
                new_row[merged_col] = ""
            rows.append(new_row)
            continue
        for text in formatted:
            new_row = dict(base)
            new_row[column] = text
            if connector is not None:
                new_row[merged_col] = merged
            rows.append(new_row)

    columns = list(df.columns) + ([merged_col] if connector is not None else [])
    return pd.DataFrame(rows, columns=columns)


# ---------------------------------------------------------------------------
# 数据格式化
# ---------------------------------------------------------------------------

def load_mapping_table(file_path):
    """读取映射表（第一列原值，第二列新值），返回字典。"""
    ext = file_path.lower()
    if ext.endswith(".csv"):
        df = pd.read_csv(file_path, dtype=str, encoding="utf-8-sig")
    elif ext.endswith((".xlsx", ".xls")):
        df = pd.read_excel(file_path, dtype=str)
    else:
        raise ValueError("映射表仅支持 .csv、.xlsx 或 .xls 格式。")
    if df.shape[1] < 2:
        raise ValueError("映射表至少需要两列（第一列为原值，第二列为新值）。")
    df = df.iloc[:, :2].dropna(subset=[df.columns[0]])
    mapping = {}
    for key, value in zip(df.iloc[:, 0], df.iloc[:, 1]):
        key_text = str(key).strip()
        value_text = "" if pd.isna(value) else str(value).strip()
        if key_text:
            mapping[key_text] = value_text
    if not mapping:
        raise ValueError("映射表中没有有效的映射记录。")
    return mapping


def replace_enum_values(df, column, mapping):
    """枚举值替换：未在映射表中的值保持不变。"""
    _check_columns(df, [column])
    text_map = {str(k).strip(): v for k, v in mapping.items()}
    result = df.copy()
    result[column] = result[column].map(
        lambda v: text_map.get(str(v).strip(), v) if pd.notna(v) else v
    )
    return result


def format_numeric(df, column, decimal_places=2, number_format="fixed"):
    """数值格式化：定点小数、百分比或科学计数法。"""
    _check_columns(df, [column])
    if decimal_places < 0:
        raise ValueError("小数位数不能为负数。")
    if number_format not in NUMBER_FORMATS:
        raise ValueError(f"不支持的数值格式：{number_format}")
    result = df.copy()
    original = result[column]
    numeric = pd.to_numeric(original, errors="coerce")
    if numeric.notna().sum() == 0 and original.notna().any():
        raise ValueError(f"字段【{column}】不包含可识别的数值，无法格式化。")
    d = decimal_places
    if number_format == "fixed":
        output = numeric.round(d)
    elif number_format == "percent":
        output = numeric.map(lambda v: f"{v * 100:.{d}f}%" if pd.notna(v) else np.nan)
    else:
        output = numeric.map(lambda v: f"{v:.{d}e}" if pd.notna(v) else np.nan)
    result[column] = output
    return result


def standardize_dates(df, column, date_format="%Y-%m-%d"):
    """日期标准化：无法解析的值保持原样。"""
    _check_columns(df, [column])
    result = df.copy()
    series = result[column]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(series, errors="coerce")
    formatted = parsed.dt.strftime(date_format)
    result[column] = formatted.where(parsed.notna(), series)
    return result


def process_strings(df, column, mode):
    """字符串处理：大小写转换、空格处理、特殊字符过滤。"""
    _check_columns(df, [column])
    if mode not in STRING_MODES:
        raise ValueError(f"不支持的字符串处理模式：{mode}")

    def transform(value):
        if pd.isna(value):
            return value
        text = str(value)
        if mode == "upper":
            return text.upper()
        if mode == "lower":
            return text.lower()
        if mode == "title":
            return text.title()
        if mode == "trim":
            return re.sub(r"\s+", " ", text).strip()
        if mode == "remove_spaces":
            return re.sub(r"\s+", "", text)
        return re.sub(r"[^\w\s]", "", text).replace("_", "")

    result = df.copy()
    result[column] = result[column].map(transform)
    return result


@dataclass
class FormattingRule:
    """格式化规则配置，导出时可整体应用。"""
    enum_rules: list = field(default_factory=list)          # [(字段, 映射字典)]
    numeric_columns: list = field(default_factory=list)
    decimal_places: Optional[int] = None
    number_format: Optional[str] = None
    date_columns: list = field(default_factory=list)
    date_format: Optional[str] = None
    string_columns: list = field(default_factory=list)
    string_mode: Optional[str] = None

    def is_empty(self):
        return not (self.enum_rules or self.numeric_columns
                    or self.date_columns or self.string_columns)

    def describe(self):
        lines = []
        for column, mapping in self.enum_rules:
            lines.append(f"枚举替换：字段【{column}】，映射 {len(mapping)} 条")
        if self.numeric_columns:
            lines.append(
                f"数值格式化：字段 {', '.join(self.numeric_columns)}，"
                f"小数位 {self.decimal_places if self.decimal_places is not None else 2}，"
                f"格式 {NUMBER_FORMATS.get(self.number_format or 'fixed')}"
            )
        if self.date_columns:
            lines.append(
                f"日期标准化：字段 {', '.join(self.date_columns)}，"
                f"格式 {self.date_format or '%Y-%m-%d'}"
            )
        if self.string_columns:
            lines.append(
                f"字符串处理：字段 {', '.join(self.string_columns)}，"
                f"模式 {STRING_MODES.get(self.string_mode or 'trim')}"
            )
        return lines

    def apply(self, df):
        result = df.copy()
        for column, mapping in self.enum_rules:
            result = replace_enum_values(result, column, mapping)
        decimals = self.decimal_places if self.decimal_places is not None else 2
        for column in self.numeric_columns:
            result = format_numeric(result, column, decimals, self.number_format or "fixed")
        for column in self.date_columns:
            result = standardize_dates(result, column, self.date_format or "%Y-%m-%d")
        for column in self.string_columns:
            result = process_strings(result, column, self.string_mode or "trim")
        return result


# ---------------------------------------------------------------------------
# 缺失值处理
# ---------------------------------------------------------------------------

def missing_by_field(df):
    """字段维度缺失统计。"""
    total = len(df)
    rows = []
    for col in df.columns:
        count = int(df[col].isna().sum())
        rows.append({
            "字段": str(col),
            "缺失数量": count,
            "缺失比例": count / total if total else 0.0,
        })
    return pd.DataFrame(rows, columns=["字段", "缺失数量", "缺失比例"])


def missing_by_record(df):
    """记录维度缺失统计：按每条记录的缺失字段数分组。"""
    total = len(df)
    missing_counts = df.isna().sum(axis=1)
    rows = []
    for k in range(df.shape[1] + 1):
        count = int((missing_counts == k).sum())
        if count > 0:
            rows.append({
                "缺失字段数": k,
                "记录数": count,
                "记录占比": count / total if total else 0.0,
            })
    return pd.DataFrame(rows, columns=["缺失字段数", "记录数", "记录占比"])


def drop_missing_rows(df, columns=None, how="any"):
    """删除含缺失值的记录。columns 为 None 时检查所有字段。"""
    if how not in ("any", "all"):
        raise ValueError("删除条件仅支持 any 或 all。")
    if columns:
        _check_columns(df, columns)
    return df.dropna(subset=columns or None, how=how)


def _convert_constant(raw, series):
    if pd.api.types.is_numeric_dtype(series):
        try:
            return float(raw)
        except ValueError:
            raise ValueError("数值型字段的常量填充值必须为数字。")
    return raw


def handle_missing_values_fill(df, column, method):
    """填充缺失值。

    method 取值：
      "mean"（均值）、"median"（中位数）、"mode"（众数）、
      "ffill"（前向填充）、"bfill"（后向填充）、
      "constant:<值>"（自定义常量，冒号后为填充值）。
    返回填充后的 DataFrame 副本。
    """
    _check_columns(df, [column])
    result = df.copy()
    series = result[column]
    text = str(method).strip()
    key = text.lower()

    if key.startswith("constant:"):
        raw_value = text.split(":", 1)[1]
        if raw_value == "":
            raise ValueError("常量填充值不能为空。")
        fill_value = _convert_constant(raw_value, series)
    elif key in ("mean", "median"):
        if not pd.api.types.is_numeric_dtype(series):
            raise ValueError(f"字段【{column}】不是数值型，无法使用该填充方式。")
        fill_value = series.mean() if key == "mean" else series.median()
    elif key == "mode":
        modes = series.dropna().mode()
        if modes.empty:
            raise ValueError(f"字段【{column}】没有可用于众数填充的有效值。")
        fill_value = modes.iloc[0]
    elif key in ("ffill", "bfill"):
        result[column] = series.ffill() if key == "ffill" else series.bfill()
        return result
    else:
        raise ValueError(f"不支持的填充方法：{method}")

    if pd.isna(fill_value):
        raise ValueError(f"无法计算填充值，字段【{column}】没有有效数据。")
    result[column] = series.fillna(fill_value)
    return result
