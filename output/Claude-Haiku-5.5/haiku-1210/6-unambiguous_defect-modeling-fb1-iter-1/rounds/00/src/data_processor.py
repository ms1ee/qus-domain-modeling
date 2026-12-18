"""数据格式操作与数据清洗处理模块：行列转换、格式化规则、缺失值与异常值处理。"""
import os
import re
import warnings
from datetime import datetime

import numpy as np
import pandas as pd

import analysis

FILL_METHODS = ("mean", "median", "mode", "zero", "ffill", "bfill")
NUMERIC_ONLY_FILL_METHODS = ("mean", "median", "zero")
DELIMITERS = {",": "逗号", ";": "分号", " ": "空格", "\t": "制表符"}
QUOTE_MODES = {
    "none": "不加文本限定符",
    "all": "所有值加文本限定符",
    "minimal": "仅包含分隔符/限定符/换行的值加限定符",
    "nonnumeric": "非数值的值加文本限定符",
}
NUMERIC_FORMATS = {
    "fixed": "定点小数",
    "percent": "百分比",
    "scientific": "科学计数法",
}
STRING_MODES = {
    "upper": "转大写",
    "lower": "转小写",
    "title": "首字母大写",
    "trim": "去除首尾空格",
    "remove_spaces": "去除所有空白字符",
    "filter_special": "过滤特殊字符（保留字母、数字、汉字、空白）",
}
DATE_PATTERN_ALIASES = {
    "ISO": "%Y-%m-%d",
    "ISO_DATETIME": "%Y-%m-%dT%H:%M:%S",
}
RULE_TYPE_LABELS = {
    "enum_mapping": "枚举值替换",
    "numeric": "数值格式化",
    "date": "日期标准化",
    "string": "字符串处理",
}


def _check_column(df, column):
    if column not in df.columns:
        raise ValueError(f"字段不存在: {column}")


def _require_numeric(df, column):
    if not analysis.is_numeric_column(df[column]):
        raise ValueError(f"字段“{column}”不是数值型字段，无法使用该操作。")


# ---------------------------------------------------------------------------
# 缺失值处理
# ---------------------------------------------------------------------------

def handle_missing_values_fill(df, column, method):
    """使用指定方法填充字段缺失值，返回填充后的新 DataFrame。

    method: mean(均值) / median(中位数) / mode(众数) / zero(0) / ffill(前向) / bfill(后向)
    """
    _check_column(df, column)
    if method not in FILL_METHODS:
        raise ValueError(f"不支持的填充方法: {method}")
    if method in NUMERIC_ONLY_FILL_METHODS:
        _require_numeric(df, column)
    result = df.copy()
    series = result[column]
    if method == "mean":
        value = series.mean()
        if pd.isna(value):
            raise ValueError(f"字段“{column}”没有有效数值，无法计算均值。")
        result[column] = series.fillna(value)
    elif method == "median":
        value = series.median()
        if pd.isna(value):
            raise ValueError(f"字段“{column}”没有有效数值，无法计算中位数。")
        result[column] = series.fillna(value)
    elif method == "mode":
        modes = series.mode(dropna=True)
        if modes.empty:
            raise ValueError(f"字段“{column}”没有有效值，无法计算众数。")
        result[column] = series.fillna(modes.iloc[0])
    elif method == "zero":
        result[column] = series.fillna(0)
    elif method == "ffill":
        result[column] = series.ffill()
    else:
        result[column] = series.bfill()
    return result


def fill_missing_with_constant(df, column, value):
    """使用自定义常量填充缺失值。"""
    _check_column(df, column)
    result = df.copy()
    fill_value = value
    if analysis.is_numeric_column(result[column]):
        try:
            fill_value = float(value)
        except ValueError as exc:
            raise ValueError("数值型字段的填充常量必须为数字。") from exc
    result[column] = result[column].fillna(fill_value)
    return result


def delete_missing_rows(df, columns=None, how="any"):
    """删除含缺失值的记录。columns 为 None 时检查全部字段。"""
    if how not in ("any", "all"):
        raise ValueError("删除规则必须为 any 或 all。")
    if columns:
        for column in columns:
            _check_column(df, column)
    return df.dropna(subset=columns or None, how=how).reset_index(drop=True)


def missing_value_statistics(df):
    """缺失值统计：按字段与按记录两个维度。"""
    total = len(df)
    columns = list(df.columns)
    counts = [int(df[c].isna().sum()) for c in columns]
    rates = [(count / total if total else 0.0) for count in counts]
    by_field = pd.DataFrame({"字段": columns, "缺失数": counts, "缺失率": rates})
    rows_with_missing = int(df.isna().any(axis=1).sum()) if columns else 0
    by_record = {
        "总记录数": total,
        "含缺失值记录数": rows_with_missing,
        "缺失记录占比": (rows_with_missing / total if total else 0.0),
    }
    return {"by_field": by_field, "by_record": by_record}


# ---------------------------------------------------------------------------
# 异常值处理
# ---------------------------------------------------------------------------

OUTLIER_HANDLING_MODES = ("mark", "clip", "remove")


def handle_outliers(df, column, handling, k=1.5):
    """IQR 异常值处理：mark(标记) / clip(替换为边界值) / remove(删除记录)。"""
    _check_column(df, column)
    _require_numeric(df, column)
    if handling not in OUTLIER_HANDLING_MODES:
        raise ValueError(f"不支持的异常值处理方式: {handling}")
    mask = analysis.iqr_outlier_mask(df, column, k)
    if handling == "mark":
        result = df.copy()
        result[f"{column}_is_outlier"] = mask
        return result
    if handling == "clip":
        lower, upper, _, _ = analysis.compute_iqr_bounds(df[column], k)
        result = df.copy()
        result[column] = df[column].astype(float).clip(lower, upper)
        return result
    return df[~mask].reset_index(drop=True)


# ---------------------------------------------------------------------------
# 行列转换
# ---------------------------------------------------------------------------

def _wrap_text(text, prefix, suffix):
    return f"{prefix}{text}{suffix}"


def row_to_column(df, key_column, value_columns, connector=", ", prefix="", suffix=""):
    """行转列（聚合）：按聚合键分组，将各值字段的多行值用连接符合并为一个单元格。"""
    _check_column(df, key_column)
    if not value_columns:
        raise ValueError("请至少选择一个值字段。")
    for column in value_columns:
        _check_column(df, column)
        if column == key_column:
            raise ValueError("值字段不能与聚合键字段相同。")
    rows = []
    for key, group in df.groupby(key_column, sort=False, dropna=False):
        row = {key_column: key}
        for column in value_columns:
            parts = [_wrap_text(str(v), prefix, suffix) for v in group[column].dropna()]
            row[column] = connector.join(parts)
        rows.append(row)
    return pd.DataFrame(rows, columns=[key_column] + list(value_columns))


def detect_delimiter(series):
    """自动识别常见分隔符（逗号/分号/空格/制表符），返回出现次数最多的分隔符。"""
    sample = [str(v) for v in series.dropna().head(500)]
    if not sample:
        raise ValueError("字段没有有效数据，无法识别分隔符。")
    best_symbol = None
    best_score = 0
    for symbol in DELIMITERS:
        score = sum(text.count(symbol) for text in sample)
        if score > best_score:
            best_symbol, best_score = symbol, score
    if best_symbol is None:
        raise ValueError("未能自动识别分隔符，请手动指定。")
    return best_symbol


def _is_number(text):
    try:
        float(text)
        return True
    except ValueError:
        return False


def apply_text_qualifier(text, mode, delimiter="", quote_char='"'):
    """按文本限定模式为单个值添加限定符。"""
    if mode == "none":
        return text
    if mode == "all":
        needs_quote = True
    elif mode == "minimal":
        needs_quote = bool(
            (delimiter and delimiter in text)
            or quote_char in text
            or "\n" in text
            or "\r" in text
        )
    elif mode == "nonnumeric":
        needs_quote = not _is_number(text)
    else:
        raise ValueError(f"不支持的文本限定模式: {mode}")
    if not needs_quote:
        return text
    escaped = text.replace(quote_char, quote_char * 2)
    return f"{quote_char}{escaped}{quote_char}"


def _split_cell(value, delimiter):
    if pd.isna(value):
        return [np.nan]
    text = str(value)
    parts = text.split() if delimiter == " " else text.split(delimiter)
    cleaned = [p.strip() for p in parts if p.strip() != ""]
    return cleaned if cleaned else [np.nan]


def column_to_row(df, column, delimiter=None, quote_mode="none", quote_char='"'):
    """列转行：按分隔符拆分单元格内容，每个拆分项生成一行，其他字段保持不变。"""
    _check_column(df, column)
    if quote_mode not in QUOTE_MODES:
        raise ValueError(f"不支持的文本限定模式: {quote_mode}")
    if len(quote_char) != 1:
        raise ValueError("文本限定符必须为单个字符。")
    symbol = delimiter if delimiter is not None else detect_delimiter(df[column])
    result = df.copy()
    result[column] = result[column].apply(lambda v: _split_cell(v, symbol))
    exploded = result.explode(column, ignore_index=True)
    if quote_mode != "none":
        exploded[column] = exploded[column].apply(
            lambda v: apply_text_qualifier(v, quote_mode, symbol, quote_char)
            if isinstance(v, str) else v
        )
    return exploded


# ---------------------------------------------------------------------------
# 数据格式化
# ---------------------------------------------------------------------------

def load_mapping_table(path):
    """读取枚举值映射表（csv/xlsx），首行为表头，第一列为原值，第二列为替换值。"""
    if not os.path.isfile(path):
        raise ValueError(f"映射文件不存在: {path}")
    ext = os.path.splitext(path)[1].lower()
    try:
        if ext == ".csv":
            try:
                raw = pd.read_csv(path, header=None, dtype=str,
                                  encoding="utf-8-sig", keep_default_na=False)
            except UnicodeDecodeError:
                raw = pd.read_csv(path, header=None, dtype=str,
                                  encoding="gbk", keep_default_na=False)
        elif ext in (".xlsx", ".xls"):
            raw = pd.read_excel(path, header=None, dtype=str)
        else:
            raise ValueError("映射文件仅支持 csv/xlsx/xls 格式。")
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError(f"读取映射文件失败: {exc}") from exc
    if raw.shape[1] < 2:
        raise ValueError("映射文件至少需要两列（原值、替换值）。")
    mapping = {}
    for _, row in raw.iloc[1:, :2].iterrows():
        key = row.iloc[0]
        value = row.iloc[1]
        if pd.isna(key) or str(key).strip() == "":
            continue
        mapping[str(key).strip()] = "" if pd.isna(value) else str(value).strip()
    if not mapping:
        raise ValueError("映射文件中没有有效的映射记录。")
    return mapping


def apply_enum_mapping(df, column, mapping):
    """枚举值替换：按映射表替换字段值，未匹配的值保持不变。"""
    _check_column(df, column)
    result = df.copy()
    result[column] = result[column].apply(
        lambda v: mapping.get(str(v).strip(), v) if pd.notna(v) else v
    )
    return result


def format_numeric(df, column, decimals=2, mode="fixed"):
    """数值格式化：定点小数 / 百分比 / 科学计数法。"""
    _check_column(df, column)
    _require_numeric(df, column)
    if not isinstance(decimals, int) or not 0 <= decimals <= 10:
        raise ValueError("小数位数必须为 0-10 之间的整数。")
    if mode not in NUMERIC_FORMATS:
        raise ValueError(f"不支持的数值格式: {mode}")
    result = df.copy()
    series = result[column].astype(float)
    if mode == "fixed":
        result[column] = series.round(decimals)
    elif mode == "percent":
        result[column] = series.apply(
            lambda v: f"{v * 100:.{decimals}f}%" if pd.notna(v) else v
        )
    else:
        result[column] = series.apply(
            lambda v: f"{v:.{decimals}e}" if pd.notna(v) else v
        )
    return result


def resolve_date_pattern(pattern):
    """将日期格式名称解析为 strftime 格式，并校验其有效性。"""
    fmt = DATE_PATTERN_ALIASES.get(pattern, pattern)
    if not isinstance(fmt, str) or not fmt.strip():
        raise ValueError("日期格式不能为空。")
    try:
        datetime(2024, 1, 2, 3, 4, 5).strftime(fmt)
    except ValueError as exc:
        raise ValueError(f"无效的日期格式: {pattern}") from exc
    return fmt


def standardize_dates(df, column, pattern="ISO"):
    """日期标准化：统一为 ISO 8601 或自定义格式，无法解析的值保持原样。"""
    _check_column(df, column)
    fmt = resolve_date_pattern(pattern)
    result = df.copy()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(result[column], errors="coerce")
    formatted = parsed.dt.strftime(fmt)
    result[column] = formatted.where(parsed.notna(), result[column])
    return result


def _filter_special(text):
    return re.sub(r"[^\w\s]", "", text)


STRING_FUNCTIONS = {
    "upper": str.upper,
    "lower": str.lower,
    "title": str.title,
    "trim": lambda t: t.strip(),
    "remove_spaces": lambda t: re.sub(r"\s+", "", t),
    "filter_special": _filter_special,
}


def string_process(df, column, mode):
    """字符串处理：大小写转换、空格处理、特殊字符过滤。"""
    _check_column(df, column)
    if mode not in STRING_FUNCTIONS:
        raise ValueError(f"不支持的字符串处理方式: {mode}")
    function = STRING_FUNCTIONS[mode]
    result = df.copy()
    result[column] = result[column].apply(
        lambda v: function(str(v)) if pd.notna(v) else v
    )
    return result


def describe_rule(rule):
    """返回格式化规则的中文描述。"""
    label = RULE_TYPE_LABELS.get(rule.get("ruleType"), str(rule.get("ruleType")))
    params = rule.get("params", {})
    rtype = rule.get("ruleType")
    if rtype == "enum_mapping":
        detail = f"映射 {len(params.get('mapping', {}))} 条"
    elif rtype == "numeric":
        detail = f"{NUMERIC_FORMATS.get(params.get('mode'), '')}, {params.get('decimals')} 位小数"
    elif rtype == "date":
        detail = f"格式 {params.get('pattern')}"
    elif rtype == "string":
        detail = STRING_MODES.get(params.get("mode"), "")
    else:
        detail = ""
    return f"字段“{rule.get('column')}”: {label} ({detail})"


def apply_formatting_rules(df, rules):
    """依次应用已配置的格式化规则，返回新的 DataFrame。字段不存在的规则将被跳过。"""
    result = df.copy()
    for rule in rules:
        column = rule.get("column")
        if column not in result.columns:
            continue
        params = rule.get("params", {})
        rtype = rule.get("ruleType")
        if rtype == "enum_mapping":
            result = apply_enum_mapping(result, column, params["mapping"])
        elif rtype == "numeric":
            result = format_numeric(result, column, params["decimals"], params["mode"])
        elif rtype == "date":
            result = standardize_dates(result, column, params["pattern"])
        elif rtype == "string":
            result = string_process(result, column, params["mode"])
        else:
            raise ValueError(f"不支持的格式化规则类型: {rtype}")
    return result
