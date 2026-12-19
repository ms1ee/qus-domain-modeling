"""数据格式操作、数据内容清洗与导出格式规则应用模块。"""

import json
import os
import re
import warnings

import numpy as np
import pandas as pd

from analysis import compute_zscore, iqr_bounds, is_numeric_column

FILL_METHODS = {
    "mean": "均值填充（数值字段）",
    "median": "中位数填充（数值字段）",
    "mode": "众数填充",
    "ffill": "前向填充",
    "bfill": "后向填充",
    "zero": "填充为0（数值字段）",
    "unknown": "填充为“未知”",
}
DELIMITER_MAP = {"comma": ",", "semicolon": ";", "space": " ", "tab": "\t"}
DELIMITER_PRIORITY = ("comma", "semicolon", "tab", "space")
QUOTE_MODES = {
    "none": "不加文本标记",
    "double": "双引号 \"文本\"",
    "single": "单引号 '文本'",
    "minimal": "按需加引号（含分隔符/空格/引号时加双引号）",
}
STRING_MODES = ("upper", "lower", "title", "strip", "remove_spaces", "filter_special")
NUMBER_MODES = ("decimal", "percent", "scientific")
MINIMAL_QUOTE_TRIGGERS = (",", ";", " ", "\t", "\n", '"', "'")


def _check_dataframe(df):
    if not isinstance(df, pd.DataFrame):
        raise TypeError("数据必须为表格（DataFrame）类型。")


def _check_columns(df, columns):
    for column in columns:
        if column not in df.columns:
            raise KeyError(f"字段不存在：{column}")


def handle_missing_values_fill(df, column, method):
    """
    对指定字段的缺失值进行填充，返回新的 DataFrame。
    method 可选：mean, median, mode, ffill, bfill, zero, unknown
    """
    _check_dataframe(df)
    _check_columns(df, [column])
    if method not in FILL_METHODS:
        raise ValueError(f"不支持的填充方法：{method}")
    result = df.copy()
    series = result[column]
    numeric = is_numeric_column(series)

    if method in ("mean", "median", "zero") and not numeric:
        raise ValueError("均值、中位数或填0填充仅适用于数值型字段。")

    if method == "mean":
        result[column] = series.fillna(series.mean())
    elif method == "median":
        result[column] = series.fillna(series.median())
    elif method == "mode":
        modes = series.mode(dropna=True)
        if modes.empty:
            raise ValueError("该字段没有有效众数，无法填充。")
        result[column] = series.fillna(modes.iloc[0])
    elif method == "ffill":
        result[column] = series.ffill()
    elif method == "bfill":
        result[column] = series.bfill()
    elif method == "zero":
        result[column] = series.fillna(0)
    else:
        result[column] = series.astype(object).where(series.notna(), "未知")
    return result


def missing_statistics(df):
    """返回 (按字段统计表, 按记录统计表)。"""
    _check_dataframe(df)
    total_rows = len(df)
    null_counts = df.isna().sum()
    if total_rows:
        ratios = null_counts / total_rows
    else:
        ratios = null_counts.astype(float) * 0.0
    field_table = pd.DataFrame({
        "字段名": [str(c) for c in df.columns],
        "缺失数": null_counts.to_numpy(dtype=int),
        "缺失比例": ratios.to_numpy(dtype=float),
    })
    per_row = df.isna().sum(axis=1)
    record_table = (
        per_row.value_counts()
        .sort_index()
        .rename_axis("缺失字段数")
        .reset_index(name="记录数")
    )
    return field_table, record_table


def delete_missing_rows(df, columns=None, how="any"):
    """删除含缺失值的记录。columns 为 None 时针对全部字段。"""
    _check_dataframe(df)
    if how not in ("any", "all"):
        raise ValueError("删除条件仅支持 any 或 all。")
    if columns:
        _check_columns(df, columns)
    return df.dropna(subset=list(columns) if columns else None, how=how).reset_index(drop=True)


def handle_outliers(df, column, action="mark", replace_method="clip"):
    """
    异常值处理。
    action: mark（新增异常标记列）或 replace（替换异常值）
    replace_method: clip（截断至IQR边界）、median（中位数）、nan（空值）
    """
    _check_dataframe(df)
    _check_columns(df, [column])
    if action not in ("mark", "replace"):
        raise ValueError("异常值处理方式仅支持 mark 或 replace。")
    if action == "replace" and replace_method not in ("clip", "median", "nan"):
        raise ValueError("替换方式仅支持 clip、median 或 nan。")

    result = df.copy()
    values = pd.to_numeric(df[column], errors="coerce").astype(float)
    lower, upper = iqr_bounds(values)
    mask = ((values < lower) | (values > upper)).fillna(False).to_numpy(dtype=bool)

    if action == "mark":
        result[f"{column}_异常标记"] = mask
        return result

    if replace_method == "clip":
        replaced = values.clip(lower=lower, upper=upper)
    elif replace_method == "median":
        replaced = values.where(~mask, values.median())
    else:
        replaced = values.where(~mask, np.nan)
    result[column] = replaced.to_numpy()
    return result


def zscore_normalize(df, column, threshold=3.0):
    """计算Z-score标准化列，并依据阈值标记异常记录。"""
    _check_dataframe(df)
    _check_columns(df, [column])
    if threshold <= 0:
        raise ValueError("Z-score 阈值必须大于0。")
    z_values = compute_zscore(df, column)
    result = df.copy()
    result[f"{column}_Z分数"] = z_values.to_numpy()
    result[f"{column}_Z异常"] = (z_values.abs() > threshold).fillna(False).to_numpy(dtype=bool)
    return result


def detect_delimiter(series):
    """自动识别分隔符（逗号/分号/Tab/空格），无法识别时返回 None。"""
    texts = series.dropna().astype(str).head(500)
    best_delim, best_count = None, 0
    for name in DELIMITER_PRIORITY:
        delim = DELIMITER_MAP[name]
        count = sum(text.count(delim) for text in texts)
        if count > best_count:
            best_delim, best_count = delim, count
    return best_delim


def resolve_delimiter(choice, series):
    """根据用户选择返回实际分隔符字符。"""
    if choice == "auto":
        delim = detect_delimiter(series)
        if delim is None:
            raise ValueError("未能自动识别分隔符（逗号/分号/空格/Tab），请手动指定。")
        return delim
    if choice in DELIMITER_MAP:
        return DELIMITER_MAP[choice]
    raise ValueError(f"不支持的分隔符选项：{choice}")


def _apply_quote(text, mode):
    if mode == "double":
        return '"' + text.replace('"', '""') + '"'
    if mode == "single":
        return "'" + text.replace("'", "''") + "'"
    if mode == "minimal" and any(ch in text for ch in MINIMAL_QUOTE_TRIGGERS):
        return '"' + text.replace('"', '""') + '"'
    return text


def _wrap_text(series, prefix, suffix):
    return series.map(lambda v: v if pd.isna(v) else f"{prefix}{v}{suffix}")


def column_to_rows(df, column, delimiter="auto", prefix="", suffix="", quote="none"):
    """列转行：按分隔符拆分字段内容并展开为多行，可加前后缀与文本标记。"""
    _check_dataframe(df)
    _check_columns(df, [column])
    if quote not in QUOTE_MODES:
        raise ValueError(f"不支持的文本标记方式：{quote}")
    delim = resolve_delimiter(delimiter, df[column])

    def split_cell(value):
        if pd.isna(value):
            return [value]
        parts = [part.strip() for part in str(value).split(delim)]
        parts = [part for part in parts if part]
        if not parts:
            return [value]
        return [_apply_quote(f"{prefix}{part}{suffix}", quote) for part in parts]

    result = df.copy()
    result[column] = result[column].map(split_cell)
    return result.explode(column, ignore_index=True)


def rows_to_columns(df, key_columns, value_column, mode="merge", connector=",",
                    prefix="", suffix="", pivot_column=None):
    """
    行转列。
    merge：按聚合键分组，将值字段用连接符合并为一个单元格。
    pivot：以 pivot_column 的取值作为新列名进行透视。
    """
    _check_dataframe(df)
    key_columns = list(key_columns)
    if not key_columns:
        raise ValueError("请至少指定一个聚合键字段。")
    _check_columns(df, key_columns + [value_column])
    if value_column in key_columns:
        raise ValueError("值字段不能同时作为聚合键。")
    if mode not in ("merge", "pivot"):
        raise ValueError("行转列方式仅支持 merge 或 pivot。")

    if mode == "merge":
        work = df[key_columns + [value_column]].dropna(subset=[value_column]).copy()
        work[value_column] = _wrap_text(work[value_column].astype(str), prefix, suffix)
        merged = (
            work.groupby(key_columns, sort=False)[value_column]
            .agg(lambda s: connector.join(s.astype(str)))
            .reset_index()
        )
        return merged

    if not pivot_column:
        raise ValueError("透视模式需要指定列名来源字段。")
    _check_columns(df, [pivot_column])
    if pivot_column in key_columns or pivot_column == value_column:
        raise ValueError("列名来源字段不能与聚合键或值字段相同。")
    work = df[key_columns + [pivot_column, value_column]].copy()
    work[pivot_column] = work[pivot_column].astype(str)
    work[value_column] = _wrap_text(work[value_column], prefix, suffix)
    pivoted = work.pivot_table(
        index=key_columns,
        columns=pivot_column,
        values=value_column,
        aggfunc="first",
    )
    pivoted.columns = [str(c) for c in pivoted.columns]
    return pivoted.reset_index()


def load_mapping_file(path):
    """读取枚举映射文件（csv/xlsx/json）。表格文件前两列为：原值、新值。"""
    if not path or not os.path.isfile(path):
        raise FileNotFoundError("映射文件不存在，请检查路径。")
    ext = os.path.splitext(path)[1].lower()
    if ext == ".json":
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        if not isinstance(data, dict) or not data:
            raise ValueError("JSON 映射文件必须为非空的对象（键值对）。")
        return {str(k): v for k, v in data.items()}
    if ext in (".xlsx", ".xls"):
        table = pd.read_excel(path, dtype=str)
    elif ext == ".csv":
        try:
            table = pd.read_csv(path, dtype=str, encoding="utf-8-sig")
        except UnicodeDecodeError:
            table = pd.read_csv(path, dtype=str, encoding="gbk")
    else:
        raise ValueError("映射文件仅支持 .csv、.xlsx、.xls 或 .json 格式。")
    if table.shape[1] < 2:
        raise ValueError("映射表至少需要两列（原值、新值），第一行为表头。")
    mapping = {}
    for old, new in zip(table.iloc[:, 0], table.iloc[:, 1]):
        if pd.isna(old):
            continue
        mapping[str(old).strip()] = new
    if not mapping:
        raise ValueError("映射文件中没有有效的映射记录。")
    return mapping


def apply_enum_mapping(df, column, mapping):
    """按映射表替换枚举值，未在映射表中的值保持不变。"""
    _check_dataframe(df)
    _check_columns(df, [column])
    if not mapping:
        raise ValueError("映射表不能为空。")
    result = df.copy()

    def convert(value):
        if pd.isna(value):
            return value
        return mapping.get(str(value).strip(), value)

    result[column] = result[column].map(convert)
    return result


def format_numeric(df, column, decimals=2, mode="decimal"):
    """数值格式化：decimal（保留小数位）、percent（百分比字符串）、scientific（科学计数法字符串）。"""
    _check_dataframe(df)
    _check_columns(df, [column])
    if mode not in NUMBER_MODES:
        raise ValueError("数值格式化方式仅支持 decimal、percent 或 scientific。")
    if not isinstance(decimals, int) or decimals < 0:
        raise ValueError("小数位数必须为非负整数。")
    values = pd.to_numeric(df[column], errors="coerce")
    result = df.copy()
    if mode == "decimal":
        result[column] = values.round(decimals)
    elif mode == "percent":
        result[column] = values.map(
            lambda v: np.nan if pd.isna(v) else f"{v * 100:.{decimals}f}%"
        )
    else:
        result[column] = values.map(
            lambda v: np.nan if pd.isna(v) else f"{v:.{decimals}e}"
        )
    return result


def standardize_dates(df, column, date_format="%Y-%m-%d"):
    """日期标准化：统一转换为指定格式（默认 ISO 8601 日期格式 %Y-%m-%d）。无法识别的值置为空。"""
    _check_dataframe(df)
    _check_columns(df, [column])
    if not date_format:
        raise ValueError("日期格式不能为空。")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(df[column], errors="coerce")
    result = df.copy()
    result[column] = parsed.dt.strftime(date_format)
    return result


def process_strings(df, column, mode):
    """字符串处理：大小写转换、去空格、过滤特殊字符。"""
    _check_dataframe(df)
    _check_columns(df, [column])
    if mode not in STRING_MODES:
        raise ValueError(f"不支持的字符串处理方式：{mode}")
    functions = {
        "upper": lambda t: t.upper(),
        "lower": lambda t: t.lower(),
        "title": lambda t: t.title(),
        "strip": lambda t: t.strip(),
        "remove_spaces": lambda t: re.sub(r"\s+", "", t),
        "filter_special": lambda t: re.sub(r"[^0-9A-Za-z\u4e00-\u9fff\s]", "", t),
    }
    func = functions[mode]
    result = df.copy()
    result[column] = result[column].map(lambda v: v if pd.isna(v) else func(str(v)))
    return result


def apply_format_rules(df, rules):
    """依次应用已配置的格式规则（用于导出时的格式化）。"""
    _check_dataframe(df)
    result = df
    for rule in rules:
        op = rule.get("op")
        column = rule.get("column")
        if op == "enum":
            result = apply_enum_mapping(result, column, rule["mapping"])
        elif op == "number":
            result = format_numeric(result, column, rule.get("decimals", 2), rule.get("mode", "decimal"))
        elif op == "date":
            result = standardize_dates(result, column, rule.get("date_format", "%Y-%m-%d"))
        elif op == "string":
            result = process_strings(result, column, rule.get("mode", "strip"))
        else:
            raise ValueError(f"未知的格式规则：{op}")
    return result


def describe_rule(rule):
    """返回格式规则的中文描述。"""
    op = rule.get("op")
    column = rule.get("column")
    if op == "enum":
        return f"枚举值替换：字段“{column}”，映射 {len(rule.get('mapping', {}))} 条"
    if op == "number":
        return f"数值格式化：字段“{column}”，方式={rule.get('mode')}，小数位={rule.get('decimals')}"
    if op == "date":
        return f"日期标准化：字段“{column}”，格式={rule.get('date_format')}"
    if op == "string":
        return f"字符串处理：字段“{column}”，方式={rule.get('mode')}"
    return f"未知规则：{op}"
