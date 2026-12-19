"""数据格式操作与数据清洗处理模块。"""

import re

import numpy as np
import pandas as pd

try:
    from . import analysis
except ImportError:  # 作为顶层模块加载时（src 目录在 sys.path 中）
    import analysis

MARKING_MODES = {"none": "", "single": "'", "double": '"'}
DATE_FORMATS = {"date": "%Y-%m-%d", "datetime": "%Y-%m-%dT%H:%M:%S"}   # ISO 8601
CASE_MODES = ("none", "upper", "lower", "title")
OUTLIER_ACTIONS = ("mark", "clip", "nan")

FILL_METHOD_ALIASES = {
    "mean": "mean", "average": "mean", "avg": "mean", "均值": "mean", "平均值": "mean",
    "median": "median", "中位数": "median",
    "mode": "mode", "众数": "mode",
}


def _text(value):
    return "" if pd.isna(value) else str(value)


def _check_columns(df, columns):
    missing = [c for c in columns if c not in df.columns]
    if missing:
        raise ValueError("字段不存在：" + "、".join(str(c) for c in missing))


# ---------------------------------------------------------------------------
# 行列转换
# ---------------------------------------------------------------------------

def row_to_column(df, key_column, value_column, delimiter=",", connector="",
                  prefix="", suffix=""):
    """行转列：按聚合键分组，将值字段的取值用分隔符合并为一个单元格。"""
    _check_columns(df, [key_column, value_column])
    if key_column == value_column:
        raise ValueError("聚合键字段与值字段不能相同。")
    if not delimiter:
        raise ValueError("分隔符不能为空。")
    separator = f"{connector}{delimiter}{connector}"
    work = df[[key_column, value_column]].dropna(subset=[key_column])
    rows = []
    for key, group in work.groupby(key_column, sort=False):
        values = [_text(v) for v in group[value_column] if not pd.isna(v)]
        rows.append({key_column: key, "合并值": f"{prefix}{separator.join(values)}{suffix}"})
    return pd.DataFrame(rows, columns=[key_column, "合并值"])


def column_to_row(df, columns, marking="none", connector="", prefix="", suffix=""):
    """列转行（逐行模式）：每行将所选字段的值以英文逗号连接成一条文本。"""
    if not columns:
        raise ValueError("请至少选择一个字段。")
    _check_columns(df, columns)
    if marking not in MARKING_MODES:
        raise ValueError("文本标记方式无效，可选：none、single、double。")
    mark = MARKING_MODES[marking]
    separator = f"{connector},{connector}"
    results = []
    for _, row in df[list(columns)].iterrows():
        parts = [f"{mark}{_text(v)}{mark}" for v in row]
        results.append(f"{prefix}{separator.join(parts)}{suffix}")
    return pd.DataFrame({"行合并结果": results})


# ---------------------------------------------------------------------------
# 枚举映射、数值、日期、字符串格式化
# ---------------------------------------------------------------------------

def parse_mapping_text(text):
    """解析交互输入的映射关系，格式：原值=新值，多组以逗号分隔。"""
    result = {}
    for part in re.split(r"[,，;；]", text or ""):
        part = part.strip()
        if not part:
            continue
        if "=" not in part:
            raise ValueError(f"映射格式错误（应为 原值=新值）：{part}")
        source, target = part.split("=", 1)
        source = source.strip()
        if not source:
            raise ValueError(f"映射的原值不能为空：{part}")
        result[source] = target.strip()
    if not result:
        raise ValueError("映射内容为空，请按 原值=新值 的格式输入。")
    return result


def apply_value_mapping(df, column, mapping):
    """枚举值替换：将字段中的原值替换为映射的新值。"""
    _check_columns(df, [column])
    out = df.copy()

    def convert(value):
        if pd.isna(value):
            return value
        keys = [str(value)]
        if isinstance(value, float) and value.is_integer():
            keys.append(str(int(value)))
        for key in keys:
            if key in mapping:
                return mapping[key]
        return value

    out[column] = out[column].map(convert)
    return out


def format_numeric(df, column, decimal_places=2, percentage=False, scientific=False):
    """数值格式化：小数位数、百分比或科学计数法。"""
    _check_columns(df, [column])
    if not analysis.is_numeric_column(df[column]):
        raise ValueError("数值格式化仅适用于数值字段。")
    if not isinstance(decimal_places, int) or not 0 <= decimal_places <= 15:
        raise ValueError("小数位数必须为 0 至 15 之间的整数。")
    if percentage and scientific:
        raise ValueError("百分比与科学计数法不能同时使用。")
    out = df.copy()
    series = out[column]
    if scientific:
        out[column] = series.map(lambda v: None if pd.isna(v) else f"{v:.{decimal_places}e}")
    elif percentage:
        out[column] = series.map(
            lambda v: None if pd.isna(v) else f"{v * 100:.{decimal_places}f}%"
        )
    else:
        out[column] = series.round(decimal_places)
    return out


def standardize_dates(df, column, fmt="date"):
    """日期标准化，输出 ISO 8601 格式（date: YYYY-MM-DD；datetime: YYYY-MM-DDTHH:MM:SS）。"""
    _check_columns(df, [column])
    if fmt not in DATE_FORMATS:
        raise ValueError("日期格式仅支持 date 或 datetime（ISO 8601）。")
    out = df.copy()
    parsed = pd.to_datetime(out[column], errors="coerce")
    out[column] = parsed.dt.strftime(DATE_FORMATS[fmt])
    return out


def process_string_column(df, column, case="none", remove_spaces=False, filter_special=False):
    """字符串处理：大小写转换、去除空格、过滤特殊字符。"""
    _check_columns(df, [column])
    if case not in CASE_MODES:
        raise ValueError("大小写转换方式无效，可选：none、upper、lower、title。")
    out = df.copy()

    def convert(value):
        if pd.isna(value):
            return value
        text = str(value)
        if filter_special:
            text = re.sub(r"[^\w\s]", "", text)
        if remove_spaces:
            text = re.sub(r"\s+", "", text)
        if case == "upper":
            text = text.upper()
        elif case == "lower":
            text = text.lower()
        elif case == "title":
            text = text.title()
        return text

    out[column] = out[column].map(convert)
    return out


def apply_formatting(df, config):
    """按格式化配置处理整张表（用于导出时可选应用）。"""
    out = df.copy()
    if not config:
        return out
    types = {c: analysis.field_type(out[c]) for c in out.columns}

    for column, mapping in (config.get("mappings") or {}).items():
        if column in out.columns and mapping:
            out = apply_value_mapping(out, column, mapping)

    date_format = config.get("date_format")
    if date_format:
        for column in out.columns:
            if types.get(column) == "日期":
                out = standardize_dates(out, column, date_format)

    numeric = config.get("numeric")
    if numeric:
        for column in out.columns:
            if types.get(column) == "数值" and analysis.is_numeric_column(out[column]):
                out = format_numeric(out, column, **numeric)

    string_rule = config.get("string")
    if string_rule:
        for column in out.columns:
            if types.get(column) == "文本":
                out = process_string_column(out, column, **string_rule)
    return out


# ---------------------------------------------------------------------------
# 缺失值处理
# ---------------------------------------------------------------------------

def delete_missing_rows(df, columns=None):
    """删除含缺失值的记录；columns 为空时检查全部字段。"""
    subset = list(columns) if columns else None
    if subset:
        _check_columns(df, subset)
    return df.dropna(subset=subset).reset_index(drop=True)


def handle_missing_values_fill(df, column, method):
    """缺失值填充。

    method 取值：
      "mode"（众数，适用于任意字段；大小写不敏感，也接受中文别名：众数）
      "mean" / "median"（均值、中位数，仅适用于数值字段；也接受别名：均值、中位数）
      "custom=<数值>"（自定义数值，仅适用于数值字段）
    众数并列时取在数据中最先出现的取值。返回填充后的 DataFrame（不修改原始 df）。
    """
    _check_columns(df, [column])
    raw_method = str(method).strip()
    is_custom = raw_method.lower().startswith("custom=")
    key = None if is_custom else FILL_METHOD_ALIASES.get(raw_method.lower())
    if not is_custom and key is None:
        raise ValueError("不支持的填充方式，可选：mode、mean、median 或 custom=数值。")

    if key == "mode":
        series = df[column]
        counter = {}
        for item in series.dropna():
            counter[item] = counter.get(item, 0) + 1
        if not counter:
            raise ValueError("该字段没有可用的众数。")
        value = max(counter, key=counter.get)
        out = df.copy()
        out[column] = series.fillna(value)
        return out

    numeric = analysis.numeric_view(df[column])
    if numeric is None:
        raise ValueError("均值、中位数与自定义值填充仅适用于数值字段。")

    out = df.copy()
    series = numeric.astype(float)
    out[column] = series

    if is_custom:
        text_value = raw_method[len("custom="):].strip()
        try:
            value = float(text_value)
        except ValueError:
            raise ValueError("自定义填充值必须为数字。") from None
    elif key == "mean":
        value = series.mean()
    else:
        value = series.median()

    if pd.isna(value):
        raise ValueError("该字段没有有效数据，无法计算填充值。")
    out[column] = series.fillna(float(value))
    return out


# ---------------------------------------------------------------------------
# 异常值处理
# ---------------------------------------------------------------------------

def mark_outliers_iqr(df, column, action="mark"):
    """IQR 异常值处理。

    action: mark（新增 '<字段>_IQR异常' 标记列）、clip（截断至上下界）、nan（置为缺失值）。
    """
    _check_columns(df, [column])
    if not analysis.is_numeric_column(df[column]):
        raise ValueError("异常值处理仅适用于数值字段。")
    if action not in OUTLIER_ACTIONS:
        raise ValueError("异常值处理方式无效，可选：mark、clip、nan。")
    lower, upper, _, _ = analysis.iqr_bounds(df, column)
    mask = analysis.iqr_outlier_mask(df, column)
    out = df.copy()
    if action == "mark":
        out[f"{column}_IQR异常"] = mask
    elif action == "clip":
        out[column] = pd.to_numeric(out[column], errors="coerce").clip(lower, upper)
    else:
        out.loc[mask, column] = np.nan
    return out


def zscore_transform(df, column, threshold):
    """Z-score 标准化：新增 '<字段>_Z分数' 列与 '<字段>_Z异常' 标记列（|Z| > 阈值）。"""
    _check_columns(df, [column])
    if not analysis.is_numeric_column(df[column]):
        raise ValueError("Z-score 标准化仅适用于数值字段。")
    if threshold is None or threshold <= 0:
        raise ValueError("Z-score 阈值必须大于 0。")
    out = df.copy()
    out[f"{column}_Z分数"] = analysis.zscore_series(df, column)
    out[f"{column}_Z异常"] = analysis.zscore_outlier_mask(df, column, threshold)
    return out
